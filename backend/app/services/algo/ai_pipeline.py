"""AI-Screened Opportunity -> 9-Agent Committee -> Prompt-Matched Algo Bot Pipeline."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from app.domain.schemas.agents import MultiAgentAnalyzeRequest
from app.services.agents.graph import MultiAgentGraphRunner
from app.services.algo.compiler import compile_prompt_to_ast
from app.services.algo.schema import AlgoStrategyAST
from app.services.intelligence.scanner import scan_opportunities

_SECTOR_KEYWORDS: dict[str, tuple[str, ...]] = {
    "defense": ("defense", "defence", "aerospace", "electronic technology", "producer manufacturing"),
    "defence": ("defense", "defence", "aerospace", "electronic technology", "producer manufacturing"),
    "pharma": ("pharma", "health technology", "health services", "healthcare", "biotech", "drug"),
    "healthcare": ("health", "pharma", "biotech", "hospital", "medical"),
    "bank": ("finance", "bank", "financial", "nbfc", "insurance"),
    "finance": ("finance", "bank", "financial", "nbfc", "insurance"),
    "it": ("technology services", "electronic technology", "software", "information technology"),
    "tech": ("technology", "software", "semiconductor", "electronic", "ai", "cloud"),
    "chip": ("semiconductor", "electronic technology", "hardware"),
    "semiconductor": ("semiconductor", "electronic technology", "hardware"),
    "ai": ("technology services", "electronic technology", "semiconductor", "software"),
    "auto": ("consumer durables", "motor", "auto", "vehicle"),
    "energy": ("energy minerals", "utilities", "oil", "gas", "power", "renewable"),
    "metal": ("non-energy minerals", "steel", "metal", "mining", "process industries"),
    "fmcg": ("consumer non-durables", "food", "beverage", "household"),
}

_ALL_9_AGENTS = [
    "technical",
    "chartpattern",
    "fundamental",
    "news",
    "forecast",
    "macro",
    "competitor",
    "backtest",
    "quanthedgefund",
]


def _extract_sector_terms(prompt: str) -> tuple[str | None, tuple[str, ...]]:
    low = (prompt or "").lower()
    for key, terms in _SECTOR_KEYWORDS.items():
        if re.search(rf"\b{re.escape(key)}", low):
            return key.title(), terms
    return None, ()


def _matches_sector(item: dict[str, Any], terms: tuple[str, ...]) -> bool:
    if not terms:
        return True
    hay = f"{item.get('sector', '')} {item.get('industry', '')} {item.get('name', '')}".lower()
    return any(t in hay for t in terms)


def _strip_em_dashes(text: str) -> str:
    return text.replace("\u2014", "-").strip()


async def discover_vet_and_build_algo(
    *,
    prompt: str,
    market_data: Any,
    top_n: int = 5,
    use_llm: bool = False,
    default_market: str = "IN",
    horizon: str = "medium",
) -> dict[str, Any]:
    """Full Pipeline: Opportunities Scanner -> Top N -> 9 Specialist Agents -> Prompt Filter -> Algo AST."""
    t0 = time.perf_counter()
    clean_prompt = (prompt or "").strip()
    compiled = compile_prompt_to_ast(clean_prompt, default_market=default_market)
    base_ast = AlgoStrategyAST.model_validate(compiled["ast"])

    # Determine scanner scope from compiled AST market
    scan_market = base_ast.universe.market if base_ast.universe.market in ("IN", "US") else "ALL"
    low_prompt = clean_prompt.lower()
    if not re.search(r"\b(nse|bse|india|indian|nifty|us|usa|nasdaq|nyse|s&p)\b", low_prompt):
        scan_market = "ALL"

    # Stage 1: Scan Opportunities
    opp_res = await scan_opportunities(market=scan_market, force=False)
    all_opps = list(opp_res.get("opportunities") or [])
    total_scanned = len(all_opps)

    # Stage 2: Filter by prompt sector keywords (if any) & pick Top N by conviction score
    sector_label, sector_terms = _extract_sector_terms(clean_prompt)
    if sector_terms:
        sector_pool = [o for o in all_opps if _matches_sector(o, sector_terms)]
    else:
        sector_pool = all_opps

    fallback_used = False
    if len(sector_pool) < 2 and all_opps:
        sector_pool = all_opps
        fallback_used = True

    sorted_pool = sorted(
        sector_pool,
        key=lambda o: (float(o.get("conviction_score") or 0.0), float(o.get("relative_strength_60d") or 0.0)),
        reverse=True,
    )
    cap_n = max(2, min(8, int(top_n)))
    shortlist = sorted_pool[:cap_n]

    if not shortlist:
        return {
            "ok": False,
            "error": "Opportunities scanner returned zero candidates right now. Try rescanning or specifying tickers.",
        }

    # Stage 3: Run all 9 Specialist Agents on every shortlisted stock (bounded concurrency)
    sem = asyncio.Semaphore(2)
    wants_dip = bool(re.search(r"\b(dip|dips|oversold|pullback|rebound|mean\s*reversion|range)\b", low_prompt))
    wants_short = bool(re.search(r"\b(short|bearish|sell|breakdown|put)\b", low_prompt))

    async def _vet_one(opp: dict[str, Any]) -> dict[str, Any]:
        sym = str(opp.get("symbol") or "").strip().upper()
        opp_score = float(opp.get("conviction_score") or 0.0)
        opp_grade = str(opp.get("grade") or "C")
        try:
            async with sem:
                runner = MultiAgentGraphRunner(market_data=market_data)
                req = MultiAgentAnalyzeRequest(
                    symbol=sym,
                    question=clean_prompt,
                    horizon=horizon if horizon in ("short", "medium", "long") else "medium",  # type: ignore[arg-type]
                    use_llm=use_llm,
                    enabled_agents=list(_ALL_9_AGENTS),
                    force_refresh=False,
                )
                analysis = await runner.run(req)

            reports = [r for r in analysis.agent_reports if "marketdata" not in r.agent.lower()]
            bullish_cnt = sum(1 for r in reports if str(r.direction).upper() == "BULLISH")
            bearish_cnt = sum(1 for r in reports if str(r.direction).upper() == "BEARISH")
            neutral_cnt = max(0, len(reports) - bullish_cnt - bearish_cnt)

            decision_action = str(analysis.decision.action).upper()
            risk_action = str(analysis.risk_validation.decision_after_risk).upper()
            conv_score = float(analysis.conviction.score_0_100) if analysis.conviction else opp_score
            conv_grade = str(analysis.conviction.grade) if analysis.conviction else opp_grade

            # Determine prompt fit + clear plain-English rationale
            channels = [
                {
                    "agent": r.agent.replace("Agent", ""),
                    "direction": str(r.direction).upper(),
                    "confidence_pct": int(round(float(r.confidence) * 100)),
                    "summary": _strip_em_dashes(str(r.summary))[:180],
                }
                for r in reports
            ]

            if wants_short:
                included = risk_action == "SELL" or bearish_cnt >= 5
                why = (
                    f"Matched bearish/short prompt: {bearish_cnt}/{len(reports)} agents bearish ({risk_action}, {conv_score:.0f}/100)."
                    if included
                    else f"Filtered out: only {bearish_cnt}/{len(reports)} agents bearish (verdict {risk_action})."
                )
            else:
                strong_buy = risk_action == "BUY" or decision_action == "BUY"
                dip_ok = wants_dip and risk_action == "HOLD" and bearish_cnt <= 2 and conv_score >= 48
                majority_bull = bullish_cnt >= max(4, (len(reports) + 1) // 2) and risk_action != "SELL" and risk_action != "NO-TRADE"
                included = bool(strong_buy or dip_ok or majority_bull)
                if included:
                    why = f"Passed 9-agent filter: {bullish_cnt}/{len(reports)} bullish ({risk_action}, Grade {conv_grade}, {conv_score:.0f}/100)."
                else:
                    why = f"Filtered out: {bullish_cnt} bullish / {bearish_cnt} bearish ({risk_action}, {conv_score:.0f}/100)."

            return {
                "symbol": sym,
                "name": str(opp.get("name") or sym),
                "sector": str(opp.get("sector") or "Equities"),
                "industry": str(opp.get("industry") or ""),
                "market": str(opp.get("market") or ("IN" if sym.endswith((".NS", ".BO")) else "US")),
                "price": opp.get("price"),
                "opportunity_score": round(opp_score, 1),
                "opportunity_grade": opp_grade,
                "ai_conviction_score": round(conv_score, 1),
                "ai_grade": conv_grade,
                "decision_action": risk_action,
                "bullish_agents": bullish_cnt,
                "neutral_agents": neutral_cnt,
                "bearish_agents": bearish_cnt,
                "total_agents": len(reports),
                "stop_loss": analysis.risk_validation.stop_loss,
                "target_1": analysis.risk_validation.take_profit,
                "included": included,
                "why": why,
                "channels": channels,
            }
        except Exception as exc:
            return {
                "symbol": sym,
                "name": str(opp.get("name") or sym),
                "sector": str(opp.get("sector") or "Equities"),
                "industry": str(opp.get("industry") or ""),
                "market": str(opp.get("market") or "IN"),
                "price": opp.get("price"),
                "opportunity_score": round(opp_score, 1),
                "opportunity_grade": opp_grade,
                "ai_conviction_score": round(opp_score, 1),
                "ai_grade": opp_grade,
                "decision_action": "ERROR",
                "bullish_agents": 0,
                "neutral_agents": 0,
                "bearish_agents": 0,
                "total_agents": 0,
                "stop_loss": opp.get("stop_loss"),
                "target_1": opp.get("target_1"),
                "included": False,
                "why": f"9-agent run unavailable: {str(exc)[:110]}",
                "channels": [],
            }

    vetted = list(await asyncio.gather(*(_vet_one(o) for o in shortlist)))
    vetted.sort(key=lambda c: (c["included"], c["ai_conviction_score"], c["bullish_agents"]), reverse=True)

    passed = [c for c in vetted if c["included"]]
    # If strict prompt gate filtered everyone out, surface top 2 by AI score for user review
    selected_symbols = (
        [c["symbol"] for c in passed]
        if passed
        else [c["symbol"] for c in vetted if c["decision_action"] != "ERROR"][:2]
    )
    used_soft_fallback = len(passed) == 0 and len(selected_symbols) > 0

    if selected_symbols:
        base_ast.universe.symbols = selected_symbols
        base_ast.universe.label = (
            f"AI-Vetted {sector_label}" if sector_label and not fallback_used else "AI-Vetted Top Picks"
        )
        has_in = any(s.endswith((".NS", ".BO")) for s in selected_symbols)
        has_us = any(not s.endswith((".NS", ".BO")) for s in selected_symbols)
        base_ast.universe.market = "MIXED" if (has_in and has_us) else ("IN" if has_in else "US")
        base_ast.allocation.max_positions = max(1, min(base_ast.allocation.max_positions, len(selected_symbols)))

    elapsed_sec = round(time.perf_counter() - t0, 2)
    return {
        "ok": True,
        "elapsed_sec": elapsed_sec,
        "funnel": {
            "opportunities_scanned": total_scanned,
            "sector_matched": len(sector_pool),
            "sector_label": sector_label if not fallback_used else None,
            "sector_fallback_used": fallback_used,
            "top_n_analyzed": len(vetted),
            "passed_prompt_gate": len(passed),
            "loaded_into_bot": len(selected_symbols),
            "soft_fallback_used": used_soft_fallback,
        },
        "ast": base_ast.model_dump(),
        "white_box_rules": base_ast.white_box_rules(),
        "candidates": vetted,
    }

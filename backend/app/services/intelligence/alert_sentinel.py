"""Agentic Watchlist Alert Sentinel with Red / Orange / Yellow severity tiers.

Gathers batched multi-timeframe market telemetry, volatility shifts, ML win probabilities,
upcoming earnings dates, and live news headlines across a user's watched symbols, then
uses the local GPU-hosted Qwen3-8B Alert Sentinel Agent to synthesize contextual,
non-hardcoded, evidence-backed warnings classified into RED / ORANGE / YELLOW tiers.
"""

from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import numpy as np

_ALERT_CACHE_TTL_SECONDS = 180.0
_ALERT_CACHE: dict[tuple[str, ...], tuple[float, dict[str, Any]]] = {}


def _tier_to_legacy_severity(tier: str) -> str:
    t = tier.upper()
    if t == "RED":
        return "HIGH"
    if t == "ORANGE":
        return "MEDIUM"
    return "INFO"


def _normalize_tier(raw: Any) -> str:
    val = str(raw or "").strip().upper()
    if val in {"RED", "CRITICAL", "HIGH", "SEVERE", "DANGER"}:
        return "RED"
    if val in {"ORANGE", "WARNING", "WARN", "ELEVATED", "MEDIUM"}:
        return "ORANGE"
    return "YELLOW"


def _build_symbol_dossier_sync(
    symbols: list[str],
    batch_ohlcv: dict[str, tuple[np.ndarray, np.ndarray]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build compact quantitative telemetry dossiers + baseline safety alerts."""
    from app.services.decision.horizons import currency_symbol_for
    from app.services.intelligence.scanner import _compute_rsi14
    from external.yahoo_finance.client import YahooFinanceClient

    yf_client = YahooFinanceClient()

    try:
        from app.ml.features import compute_live_feature_vector
        from app.ml.registry import get_quant_registry

        quant_reg = get_quant_registry()
        ml_ready = quant_reg.is_ready()
    except Exception:
        quant_reg = None
        ml_ready = False

    def _one(sym: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        closes, vols = batch_ohlcv.get(sym, (np.array([], dtype=float), np.array([], dtype=float)))
        if len(closes) < 30:
            return None, []

        price = float(closes[-1])
        prev = float(closes[-2]) if len(closes) >= 2 else price
        cur = currency_symbol_for(sym)
        day_chg = round(((price / max(prev, 1e-9)) - 1.0) * 100.0, 2)
        ret_5d = round(((price / float(closes[-6])) - 1.0) * 100.0, 2) if len(closes) >= 6 else 0.0
        ret_20d = round(((price / float(closes[-21])) - 1.0) * 100.0, 2) if len(closes) >= 21 else 0.0
        ret_60d = round(((price / float(closes[-60])) - 1.0) * 100.0, 2) if len(closes) >= 60 else 0.0

        rsi = _compute_rsi14(closes)
        sma20 = float(np.mean(closes[-20:]))
        sma50 = float(np.mean(closes[-50:])) if len(closes) >= 50 else sma20
        sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else sma50
        dist_sma20 = round(((price / max(sma20, 1e-9)) - 1.0) * 100.0, 1)
        dist_sma200 = round(((price / max(sma200, 1e-9)) - 1.0) * 100.0, 1)

        high_52 = float(np.max(closes))
        low_52 = float(np.min(closes))
        dd_from_52w = round(((price / max(high_52, 1e-9)) - 1.0) * 100.0, 1)

        avg_vol20 = float(np.mean(vols[-21:-1])) if len(vols) >= 21 else 0.0
        vol_ratio = round(float(vols[-1]) / max(avg_vol20, 1.0), 2) if avg_vol20 > 0 else 1.0

        # Realized volatility regime shift (10d vs 60d daily return std)
        rets = np.diff(closes) / np.maximum(closes[:-1], 1e-9)
        vol10 = float(np.std(rets[-10:])) * np.sqrt(252.0) * 100.0 if len(rets) >= 10 else 0.0
        vol60 = float(np.std(rets[-60:])) * np.sqrt(252.0) * 100.0 if len(rets) >= 60 else vol10
        vol_expansion = round(vol10 / max(vol60, 1e-6), 2) if vol60 > 0 else 1.0

        # Consecutive losing/winning sessions
        streak = 0
        for d in rets[-6:][::-1]:
            if streak == 0:
                streak = 1 if d > 0 else -1 if d < 0 else 0
            elif streak > 0 and d > 0:
                streak += 1
            elif streak < 0 and d < 0:
                streak -= 1
            else:
                break

        ml_win_prob: float | None = None
        if ml_ready and quant_reg is not None and len(closes) >= 60:
            try:
                fvec = compute_live_feature_vector(closes, volumes=vols, bench_ret_60d=0.0)
                if fvec is not None:
                    mp = quant_reg.predict_meta_win_prob(fvec)
                    if mp is not None:
                        ml_win_prob = round(float(mp["calibrated_win_prob"]) * 100.0, 1)
            except Exception:
                pass

        days_to_earnings: int | None = None
        earnings_date_str: str | None = None
        try:
            cal = yf_client.fetch_calendar(sym)
            if isinstance(cal, dict):
                ed = cal.get("Earnings Date")
                ed_val = ed[0] if isinstance(ed, (list, tuple)) and ed else ed
                if ed_val is not None:
                    ed_date = (
                        ed_val.date()
                        if hasattr(ed_val, "date")
                        else datetime.fromisoformat(str(ed_val)[:10]).date()
                    )
                    days = (ed_date - datetime.now(UTC).date()).days
                    if 0 <= days <= 14:
                        days_to_earnings = days
                        earnings_date_str = ed_date.isoformat()
        except Exception:
            pass

        dossier: dict[str, Any] = {
            "symbol": sym,
            "currency": cur,
            "price": round(price, 2),
            "day_chg_pct": day_chg,
            "ret_5d_pct": ret_5d,
            "ret_20d_pct": ret_20d,
            "ret_60d_pct": ret_60d,
            "rsi14": rsi,
            "dist_sma20_pct": dist_sma20,
            "dist_sma200_pct": dist_sma200,
            "below_50dma": price < sma50,
            "below_200dma": price < sma200,
            "crossed_below_200dma": len(closes) >= 200 and price < sma200 and float(closes[-2]) >= sma200,
            "dd_from_52w_high_pct": dd_from_52w,
            "near_52w_low": low_52 > 0 and price <= low_52 * 1.05,
            "vol_ratio": vol_ratio,
            "ann_vol_10d_pct": round(vol10, 1),
            "vol_expansion_ratio": vol_expansion,
            "streak_days": streak,
            "ml_win_prob_pct": ml_win_prob,
            "days_to_earnings": days_to_earnings,
            "earnings_date": earnings_date_str,
        }

        # Deterministic baseline fallback alerts (used if LLM is unavailable or misses critical risks)
        fallback_alerts: list[dict[str, Any]] = []
        if dossier["crossed_below_200dma"] or (dd_from_52w <= -28.0 and price < sma50 and day_chg <= -2.5):
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "RED",
                "severity": "HIGH",
                "direction": "BEARISH",
                "type": "STRUCTURAL_BREAKDOWN",
                "category": "Structural Breakdown",
                "title": "Major Trend Breakdown",
                "detail": (
                    f"{sym} ({cur}{price:,.2f}, {day_chg:+.1f}% today) broke below key long-term support "
                    f"({dist_sma200:+.1f}% vs 200-DMA, {dd_from_52w:.1f}% off 52W high)."
                ),
                "recommended_action": "Review stop-loss immediately and avoid averaging down",
                "source": "Sentinel Telemetry",
            })
        elif day_chg <= -5.0 and vol_ratio >= 1.6:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "RED",
                "severity": "HIGH",
                "direction": "BEARISH",
                "type": "HEAVY_DISTRIBUTION",
                "category": "Heavy Selling Pressure",
                "title": f"Sharp Sell-Off ({day_chg:+.1f}% on {vol_ratio:.1f}x Vol)",
                "detail": (
                    f"{sym} dropped {day_chg:.1f}% on {vol_ratio:.1f}x average volume — "
                    f"signals institutional distribution rather than routine noise."
                ),
                "recommended_action": "Protect capital; wait for selling volume to exhaust",
                "source": "Sentinel Telemetry",
            })
        elif days_to_earnings is not None and days_to_earnings <= 5:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "RED" if vol10 >= 45.0 else "ORANGE",
                "severity": "HIGH" if vol10 >= 45.0 else "MEDIUM",
                "direction": "CAUTION",
                "type": "EARNINGS_EVENT_RISK",
                "category": "Earnings Gap Risk",
                "title": f"Earnings in {days_to_earnings}d ({earnings_date_str})",
                "detail": (
                    f"{sym} reports in {days_to_earnings} day(s) with {vol10:.0f}% annualized volatility — "
                    f"elevated overnight gap risk."
                ),
                "recommended_action": "Trim oversized exposure or hedge ahead of results",
                "source": "Sentinel Telemetry",
            })
        elif day_chg >= 9.0 or dist_sma20 >= 18.0:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "ORANGE",
                "severity": "MEDIUM",
                "direction": "CAUTION",
                "type": "PARABOLIC_EXTENSION",
                "category": "Overextended Move",
                "title": f"Stretched Surge ({day_chg:+.1f}% 1d · {dist_sma20:+.1f}% vs 20-DMA)",
                "detail": (
                    f"{sym} ({cur}{price:,.2f}) is trading {dist_sma20:+.1f}% above its 20-DMA with RSI {rsi:.0f} — "
                    f"high risk of sharp mean-reversion pullback."
                ),
                "recommended_action": "Avoid chasing at highs; trail stops tighter",
                "source": "Sentinel Telemetry",
            })
        elif vol_expansion >= 1.65 and abs(ret_5d) >= 4.0:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "ORANGE",
                "severity": "MEDIUM",
                "direction": "CAUTION",
                "type": "VOLATILITY_SPIKE",
                "category": "Volatility Regime Shift",
                "title": f"Volatility Expanding ({vol_expansion:.1f}x Normal)",
                "detail": (
                    f"{sym} 10-day volatility jumped to {vol10:.0f}% ({vol_expansion:.1f}x its 60-day baseline) "
                    f"after a {ret_5d:+.1f}% 5-day swing."
                ),
                "recommended_action": "Reduce position size to match wider ATR swings",
                "source": "Sentinel Telemetry",
            })
        elif streak <= -4:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "ORANGE",
                "severity": "MEDIUM",
                "direction": "BEARISH",
                "type": "LOSING_STREAK",
                "category": "Sustained Weakness",
                "title": f"{abs(streak)} Consecutive Red Sessions ({ret_5d:+.1f}% 5d)",
                "detail": f"{sym} ({cur}{price:,.2f}) has closed lower for {abs(streak)} straight days with RSI {rsi:.0f}.",
                "recommended_action": "Monitor support hold before adding exposure",
                "source": "Sentinel Telemetry",
            })
        elif rsi >= 72.0:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "YELLOW",
                "severity": "INFO",
                "direction": "CAUTION",
                "type": "OVERBOUGHT_WATCH",
                "category": "Momentum Stretch",
                "title": f"Overbought RSI ({rsi:.1f})",
                "detail": f"{sym} ({cur}{price:,.2f}) is stretched short term ({ret_20d:+.1f}% in 20d).",
                "recommended_action": "Watch for consolidation or partial profit booking",
                "source": "Sentinel Telemetry",
            })
        elif rsi <= 33.0:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "YELLOW",
                "severity": "INFO",
                "direction": "BULLISH",
                "type": "OVERSOLD_WATCH",
                "category": "Oversold Watch",
                "title": f"Oversold RSI ({rsi:.1f})",
                "detail": f"{sym} ({cur}{price:,.2f}) entered oversold territory ({ret_20d:+.1f}% 20d) — watch for stabilization.",
                "recommended_action": "Wait for a green reversal candle before entry",
                "source": "Sentinel Telemetry",
            })
        elif high_52 > 0 and price >= high_52 * 0.98 and vol_ratio >= 1.25:
            fallback_alerts.append({
                "symbol": sym,
                "severity_tier": "YELLOW",
                "severity": "INFO",
                "direction": "BULLISH",
                "type": "BREAKOUT_WATCH",
                "category": "52W Breakout Watch",
                "title": f"Pressing 52W High on {vol_ratio:.1f}x Volume",
                "detail": f"{sym} ({cur}{price:,.2f}) is within 2% of its 52-week high ({cur}{high_52:,.2f}) with institutional volume.",
                "recommended_action": "Monitor breakout close above resistance",
                "source": "Sentinel Telemetry",
            })

        return dossier, fallback_alerts

    dossiers: list[dict[str, Any]] = []
    fallbacks: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for d, fb in pool.map(_one, symbols):
            if d is not None:
                dossiers.append(d)
            fallbacks.extend(fb)
    return dossiers, fallbacks


async def _fetch_recent_headlines(symbols: list[str]) -> dict[str, list[str]]:
    """Fetch 1-2 fresh headlines per watched symbol (strict 3.5s total timeout)."""
    from app.services.research.providers import GoogleNewsSymbolRSSProvider

    provider = GoogleNewsSymbolRSSProvider()
    target = symbols[:10]

    async def _one(sym: str) -> tuple[str, list[str]]:
        try:
            arts = await asyncio.wait_for(provider.search(sym, sym.split(".")[0], 2), timeout=3.0)
            return sym, [a.title[:120] for a in arts[:2] if a.title]
        except Exception:
            return sym, []

    pairs = await asyncio.gather(*(_one(s) for s in target), return_exceptions=True)
    out: dict[str, list[str]] = {}
    for p in pairs:
        if isinstance(p, tuple) and p[1]:
            out[p[0]] = p[1]
    return out


async def run_alert_sentinel_agent(
    symbols: list[str],
    *,
    force: bool = False,
) -> dict[str, Any]:
    """Run the Agentic Alert Sentinel across watched symbols with Red/Orange/Yellow tiers."""
    from app.services.intelligence.scanner import (
        _batch_download_closes_and_vol,
        get_market_regime,
    )

    clean = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))[:25]
    if not clean:
        return {
            "count": 0,
            "mode": "agentic",
            "summary": "Add stocks to your watchlist to activate the AI Alert Sentinel.",
            "tier_counts": {"RED": 0, "ORANGE": 0, "YELLOW": 0},
            "alerts": [],
            "generated_at": datetime.now(UTC).isoformat(),
        }

    cache_key = tuple(clean)
    now = time.monotonic()
    if not force:
        cached = _ALERT_CACHE.get(cache_key)
        if cached is not None and (now - cached[0]) < _ALERT_CACHE_TTL_SECONDS:
            return cached[1]

    # Parallel fetch: batch OHLCV + global macro regime + top recent headlines
    batch_ohlcv, regime, headlines_map = await asyncio.gather(
        asyncio.to_thread(_batch_download_closes_and_vol, clean, "1y"),
        get_market_regime(force=False),
        _fetch_recent_headlines(clean),
    )

    dossiers, baseline_alerts = await asyncio.to_thread(
        _build_symbol_dossier_sync, clean, batch_ohlcv
    )
    for d in dossiers:
        if d["symbol"] in headlines_map:
            d["headlines"] = headlines_map[d["symbol"]]

    # Prioritize the 12 most interesting/volatile tickers for the LLM Sentinel prompt
    ranked_dossiers = sorted(
        dossiers,
        key=lambda d: (
            1 if d.get("crossed_below_200dma") else 0,
            1 if (d.get("days_to_earnings") is not None and d["days_to_earnings"] <= 7) else 0,
            abs(float(d.get("day_chg_pct") or 0.0))
            + abs(float(d.get("dist_sma20_pct") or 0.0)) * 0.4
            + max(0.0, float(d.get("vol_expansion_ratio") or 1.0) - 1.0) * 6.0,
        ),
        reverse=True,
    )[:12]

    ai_alerts: list[dict[str, Any]] = []
    agent_summary = ""
    used_llm = False

    if ranked_dossiers:
        try:
            from app.services.rag.runtime import get_llm_provider

            llm = get_llm_provider()
            system_prompt = (
                "You are TradeAI's Live Alert Sentinel Agent — an institutional risk & opportunity monitor. "
                "Analyze the provided live quantitative telemetry, ML win probabilities, volatility shifts, "
                "earnings dates, and fresh news headlines for the user's watched stocks. "
                "Generate concise, valid, NON-HARDCODED contextual alerts (do NOT invent prices or symbols not in the input). "
                "Assign every alert an exact severity_tier:\n"
                "- RED: Urgent risk — structural breakdown, heavy institutional sell-off, severe drawdown/catalyst danger, or imminent high-vol earnings risk.\n"
                "- ORANGE: Elevated warning — overextended parabolic spike, volatility expansion, losing streak, low ML win probability divergence, or upcoming earnings caution.\n"
                "- YELLOW: Early watch — notable breakout attempt, oversold bounce setup, moderate RSI stretch, or early news/volume shift to monitor.\n"
                "Return ONLY valid JSON with schema:\n"
                '{"watchlist_summary": "1-sentence portfolio risk takeaway", '
                '"alerts": [{"symbol": "TICKER", "severity_tier": "RED|ORANGE|YELLOW", '
                '"direction": "BEARISH|CAUTION|BULLISH|INFO", "category": "2-3 word label", '
                '"title": "Short punchy headline", "detail": "1-2 sentences citing exact numbers/headlines from input", '
                '"recommended_action": "Short concrete action"}]}\n'
                "Emit 3 to 9 highest-value alerts ordered RED -> ORANGE -> YELLOW."
            )
            user_payload = {
                "market_regime": {
                    "regime": regime.get("regime"),
                    "us_vix": regime.get("us_vix"),
                    "india_vix": regime.get("india_vix"),
                    "guidance": regime.get("guidance"),
                },
                "watched_stocks": ranked_dossiers,
            }
            raw = await asyncio.wait_for(
                llm.generate_json(
                    system_prompt,
                    json.dumps(user_payload, separators=(",", ":"), default=str),
                ),
                timeout=22.0,
            )
            allowed_syms = set(clean)
            agent_summary = str(raw.get("watchlist_summary") or "").strip()
            for item in raw.get("alerts") or []:
                if not isinstance(item, dict):
                    continue
                sym = str(item.get("symbol") or "").strip().upper()
                if sym not in allowed_syms:
                    continue
                tier = _normalize_tier(item.get("severity_tier") or item.get("severity"))
                title = str(item.get("title") or "").strip()
                detail = str(item.get("detail") or "").strip()
                if not title or not detail:
                    continue
                ai_alerts.append({
                    "symbol": sym,
                    "severity_tier": tier,
                    "severity": _tier_to_legacy_severity(tier),
                    "direction": str(item.get("direction") or "CAUTION").strip().upper(),
                    "type": f"AGENT_{tier}",
                    "category": str(item.get("category") or "AI Risk Signal").strip()[:40],
                    "title": title[:90],
                    "detail": detail[:260],
                    "recommended_action": str(item.get("recommended_action") or "").strip()[:120],
                    "source": "AI Alert Sentinel",
                })
            if ai_alerts:
                used_llm = True
        except Exception:
            used_llm = False

    # Merge any critical RED baseline alerts not already covered by AI for that symbol
    covered_syms = {(a["symbol"], a["severity_tier"]) for a in ai_alerts}
    final_alerts = list(ai_alerts)
    for fb in baseline_alerts:
        if not used_llm or (fb["severity_tier"] == "RED" and (fb["symbol"], "RED") not in covered_syms):
            if not any(a["symbol"] == fb["symbol"] and a["title"] == fb["title"] for a in final_alerts):
                final_alerts.append(fb)

    tier_order = {"RED": 0, "ORANGE": 1, "YELLOW": 2}
    final_alerts.sort(key=lambda a: (tier_order.get(a["severity_tier"], 3), a["symbol"]))
    final_alerts = final_alerts[:12]

    tier_counts = {
        "RED": sum(1 for a in final_alerts if a["severity_tier"] == "RED"),
        "ORANGE": sum(1 for a in final_alerts if a["severity_tier"] == "ORANGE"),
        "YELLOW": sum(1 for a in final_alerts if a["severity_tier"] == "YELLOW"),
    }
    if not agent_summary:
        agent_summary = (
            f"Monitored {len(dossiers)} watched stocks under {regime.get('regime', 'LIVE')} regime: "
            f"{tier_counts['RED']} critical (Red), {tier_counts['ORANGE']} warning (Orange), "
            f"{tier_counts['YELLOW']} watch (Yellow)."
        )

    payload = {
        "count": len(final_alerts),
        "mode": "agentic_llm" if used_llm else "telemetry_fallback",
        "summary": agent_summary,
        "tier_counts": tier_counts,
        "alerts": final_alerts,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    _ALERT_CACHE[cache_key] = (time.monotonic(), payload)
    if len(_ALERT_CACHE) > 64:
        oldest = min(_ALERT_CACHE, key=lambda k: _ALERT_CACHE[k][0])
        _ALERT_CACHE.pop(oldest, None)
    return payload

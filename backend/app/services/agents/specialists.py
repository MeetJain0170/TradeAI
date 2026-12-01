"""Concrete Phase 9 specialist, governance, and reflection agents."""

from __future__ import annotations

import json
from typing import Any

from app.domain.schemas.agents import AgentDirection, AgentReport
from app.services.agents.base import (
    AgentExecutionContext,
    BaseAgent,
    parse_agent_direction,
)


def _direction_from_score(score: float, threshold: float = 0.15) -> AgentDirection:
    if score >= threshold:
        return "BULLISH"
    if score <= -threshold:
        return "BEARISH"
    return "NEUTRAL"


class MarketDataAgent(BaseAgent):
    name = "MarketDataAgent"
    role = "Market snapshot & liquidity verification"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        m = ctx.market_snapshot
        price = m.get("price")
        if price is None:
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=f"Live market quote is unavailable for {ctx.symbol}.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=["missing_live_quote"],
            )
        prev = m.get("prev_close")
        chg_pct = (
            round(((float(price) - float(prev)) / float(prev)) * 100, 2)
            if prev and float(prev) > 0
            else None
        )
        direction: AgentDirection = (
            "BULLISH"
            if chg_pct is not None and chg_pct > 0.5
            else "BEARISH"
            if chg_pct is not None and chg_pct < -0.5
            else "NEUTRAL"
        )
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"{ctx.canonical_name} ({ctx.symbol}) last price {price}"
                + (f" ({chg_pct:+.2f}% vs prev close)" if chg_pct is not None else "")
                + "."
            ),
            direction=direction,
            confidence=0.85,
            signals=[f"price:{price}"]
            + ([f"change_pct:{chg_pct:+.2f}%"] if chg_pct is not None else []),
            supporting_data={
                "price": price,
                "prev_close": prev,
                "change_pct": chg_pct,
                "volume": m.get("volume"),
            },
        )


class TechnicalAnalysisAgent(BaseAgent):
    name = "TechnicalAnalysisAgent"
    role = "Technical indicators & F&O derivatives structure"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        m = ctx.market_snapshot
        price = m.get("price")
        if price is None:
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary="Technical indicators unavailable without price history.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=["missing_ohlcv_features"],
            )

        votes = 0.0
        signals: list[str] = []
        p = float(price)
        for ma_key in ("ma20", "ma50", "ma200"):
            val = m.get(ma_key)
            if isinstance(val, (int, float)):
                if p > float(val):
                    votes += 0.25
                    signals.append(f"Price above {ma_key.upper()} ({float(val):.2f})")
                else:
                    votes -= 0.25
                    signals.append(f"Price below {ma_key.upper()} ({float(val):.2f})")

        rsi = m.get("rsi")
        if isinstance(rsi, (int, float)):
            if rsi >= 70:
                votes -= 0.15
                signals.append(f"RSI overbought ({rsi:.1f})")
            elif rsi <= 30:
                votes += 0.15
                signals.append(f"RSI oversold ({rsi:.1f})")
            else:
                signals.append(f"RSI neutral ({rsi:.1f})")

        deriv = ctx.derivatives
        if deriv.get("status") == "AVAILABLE" and deriv.get("bias"):
            bias = str(deriv["bias"]).upper()
            signals.append(f"Derivatives bias: {bias}")
            if "BULL" in bias:
                votes += 0.2
            elif "BEAR" in bias:
                votes -= 0.2

        direction = _direction_from_score(votes, threshold=0.2)
        sup_vals = [
            f"{float(x):,.2f}"
            for x in (m.get("support") or [])
            if isinstance(x, (int, float))
        ]
        res_vals = [
            f"{float(x):,.2f}"
            for x in (m.get("resistance") or [])
            if isinstance(x, (int, float))
        ]
        sup_text = ", ".join(sup_vals[:2]) if sup_vals else "N/A"
        res_text = ", ".join(res_vals[:2]) if res_vals else "N/A"
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"Price trend is {direction.lower()}, with key floor (support) near {sup_text} "
                f"and ceiling (resistance) near {res_text}."
            ),
            direction=direction,
            confidence=round(min(0.85, 0.45 + abs(votes) * 0.4), 3),
            signals=signals[:6],
            supporting_data={
                "rsi": rsi,
                "macd": m.get("macd"),
                "ma20": m.get("ma20"),
                "ma50": m.get("ma50"),
                "ma200": m.get("ma200"),
                "support": m.get("support", []),
                "resistance": m.get("resistance", []),
                "derivatives": deriv,
            },
        )


class ForecastAgent(BaseAgent):
    name = "ForecastAgent"
    role = "Time-series forecast ensemble interpretation"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        fc = ctx.forecast
        if not fc or fc.get("status") == "UNAVAILABLE":
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary="Forecast models are unavailable for this horizon.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=["forecast_unavailable"],
            )
        direction = parse_agent_direction(fc.get("direction"))
        single = bool(fc.get("single_model_only"))
        conf = float(fc.get("confidence") or 0.0)
        exp_ret = fc.get("expected_return")
        limitations = ["single_model_only_no_consensus"] if single else []
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"{fc.get('horizon', ctx.horizon).title()} forecast indicates {direction} "
                + (
                    f"({float(exp_ret) * 100:+.2f}% expected return) "
                    if isinstance(exp_ret, (int, float))
                    else ""
                )
                + (
                    "[Single Model Only - no multi-model consensus]."
                    if single
                    else f"[{fc.get('agreement', 'UNKNOWN')} agreement]."
                )
            ),
            direction=direction,
            confidence=round(min(0.65 if single else 0.85, conf), 4),
            signals=[
                f"consensus_status:{fc.get('consensus_status', 'UNKNOWN')}",
                f"available_models:{fc.get('available_model_count', 0)}/{fc.get('model_count', 0)}",
            ],
            supporting_data=fc,
            limitations=limitations,
        )


class FundamentalAnalysisAgent(BaseAgent):
    name = "FundamentalAnalysisAgent"
    role = "Fundamental KPIs & filings synthesis"
    prompt_name = "fundamental_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        def fallback() -> AgentReport:
            f = ctx.fundamentals or {}
            if not f:
                return AgentReport(
                    agent=self.name,
                    role=self.role,
                    summary="Structured fundamentals unavailable.",
                    direction="UNAVAILABLE",
                    confidence=0.0,
                    limitations=["missing_fundamentals"],
                )
            rev_g = f.get("revenue_growth")
            roe = f.get("roe")
            dte = f.get("debt_to_equity")
            score = 0.0
            signals: list[str] = []
            if isinstance(rev_g, (int, float)):
                signals.append(f"Revenue growth: {rev_g:.1%}")
                score += 0.35 if rev_g > 0.05 else (-0.3 if rev_g < 0 else 0.0)
            if isinstance(roe, (int, float)):
                signals.append(f"ROE: {roe:.1%}")
                score += 0.25 if roe >= 0.12 else 0.0
            if isinstance(dte, (int, float)):
                signals.append(f"Debt/Equity: {dte:.2f}")
                score -= 0.25 if dte > 1.5 else 0.0
            direction = _direction_from_score(score)
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=f"Fundamental profile shows {direction.lower()} balance-sheet & growth indicators.",
                direction=direction,
                confidence=round(min(0.8, 0.35 + len(signals) * 0.12), 3),
                signals=signals,
                supporting_data=f,
                evidence_ids=[c.citation_id for c in ctx.citations[:3]],
            )

        if not ctx.fundamentals and not ctx.evidence:
            return fallback()
        is_india = ctx.symbol.upper().endswith((".NS", ".BO"))
        currency_label = "INR (₹)" if is_india else "USD ($)"
        return await self._synthesize_or_fallback(
            ctx,
            prompt_inputs={
                "symbol": ctx.symbol,
                "company": ctx.canonical_name,
                "currency": currency_label,
                "horizon": ctx.horizon,
                "fundamentals": json.dumps(ctx.fundamentals, default=str)[:1400],
                "events": json.dumps(ctx.events[:4], default=str)[:600],
                "evidence": ctx.evidence_context_block(3),
            },
            fallback=fallback,
        )


class NewsAnalysisAgent(BaseAgent):
    name = "NewsAnalysisAgent"
    role = "Corroborated news & catalysts synthesis"
    prompt_name = "news_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        def fallback() -> AgentReport:
            if not ctx.evidence:
                return AgentReport(
                    agent=self.name,
                    role=self.role,
                    summary="Insufficient verified company news met entity and quality thresholds.",
                    direction="UNAVAILABLE",
                    confidence=0.0,
                    limitations=["insufficient_news_evidence"],
                )
            titles = [f"{item.source}: {item.title}" for item in ctx.evidence[:4]]
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=f"Retrieved {len(ctx.evidence)} qualified evidence item(s) across news & filings.",
                direction="NEUTRAL",
                confidence=round(
                    min(0.75, ctx.evidence_gate.score if ctx.evidence_gate else 0.45),
                    3,
                ),
                signals=titles,
                supporting_data={"evidence_count": len(ctx.evidence)},
                evidence_ids=[c.citation_id for c in ctx.citations[:4]],
            )

        if not ctx.evidence:
            return fallback()
        headlines = "\n".join(
            f"- {item.source}: {item.title}" for item in ctx.evidence[:6]
        )
        return await self._synthesize_or_fallback(
            ctx,
            prompt_inputs={
                "symbol": ctx.symbol,
                "company": ctx.canonical_name,
                "horizon": ctx.horizon,
                "sentiment": (
                    ctx.evidence_gate.status if ctx.evidence_gate else "UNKNOWN"
                ),
                "headlines": headlines,
                "evidence": ctx.evidence_context_block(5),
            },
            fallback=fallback,
        )


class MacroAnalysisAgent(BaseAgent):
    name = "MacroAnalysisAgent"
    role = "Sector & macro context"
    prompt_name = "macro_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        sector = str(ctx.fundamentals.get("sector") or "Unknown")
        industry = str(ctx.fundamentals.get("industry") or "Unknown")

        def fallback() -> AgentReport:
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=f"Operating in {sector} ({industry}), region {ctx.region}.",
                direction="NEUTRAL",
                confidence=0.4 if sector != "Unknown" else 0.2,
                signals=[f"sector:{sector}", f"region:{ctx.region}"],
                supporting_data={"sector": sector, "industry": industry, "region": ctx.region},
            )

        if not ctx.evidence:
            return fallback()
        return await self._synthesize_or_fallback(
            ctx,
            prompt_inputs={
                "symbol": ctx.symbol,
                "company": ctx.canonical_name,
                "sector": sector,
                "industry": industry,
                "region": ctx.region,
                "evidence": ctx.evidence_context_block(3),
            },
            fallback=fallback,
        )


class PortfolioManagerAgent(BaseAgent):
    name = "PortfolioManagerAgent"
    role = "Position sizing context (paper/advisory)"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        headroom = max(0.0, round(0.10 - ctx.existing_position_pct, 4))
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"Portfolio equity {ctx.portfolio_equity:,.0f}; current symbol exposure "
                f"{ctx.existing_position_pct:.1%}; remaining cap headroom {headroom:.1%}."
            ),
            direction="NEUTRAL",
            confidence=0.8,
            signals=[
                f"equity:{ctx.portfolio_equity:.0f}",
                f"existing_exposure:{ctx.existing_position_pct:.2%}",
                f"headroom:{headroom:.2%}",
            ],
            supporting_data={
                "portfolio_equity": ctx.portfolio_equity,
                "existing_position_pct": ctx.existing_position_pct,
                "max_single_position_pct": 0.10,
                "headroom_pct": headroom,
            },
        )


class RiskManagerAgent(BaseAgent):
    name = "RiskManagerAgent"
    role = "Advisory risk & invalidation analysis (non-binding)"
    prompt_name = "risk_advisory_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        def fallback() -> AgentReport:
            risks: list[str] = []
            limitations: list[str] = []
            if ctx.evidence_gate and not ctx.evidence_gate.passed:
                risks.append(f"Evidence gate status: {ctx.evidence_gate.status}")
                limitations.extend(ctx.evidence_gate.reasons[:3])
            if ctx.forecast.get("single_model_only"):
                risks.append("Forecast relies on a single statistical model only.")
            dte = ctx.fundamentals.get("debt_to_equity")
            if isinstance(dte, (int, float)) and dte >= 1.5:
                risks.append(f"Elevated leverage (debt/equity {dte:.2f}).")
            support = ctx.market_snapshot.get("support") or []
            if support:
                risks.append(
                    f"Key technical invalidation near support {float(support[0]):,.2f}."
                )
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"Advisory risk review flagged {len(risks)} risk factor(s); "
                    "final approval remains with the deterministic Risk Engine."
                ),
                direction="NEUTRAL",
                confidence=0.75,
                signals=risks[:3],
                supporting_data={"advisory_only": True, "risk_flags": risks},
                risks=risks[:3],
                limitations=limitations,
            )

        # Deterministic risk review executes in <2ms so Qwen3 budget stays focused
        # on Fundamental, News, and Coordinator synthesis.
        return fallback()


class CoordinatorAgent(BaseAgent):
    name = "CoordinatorAgent"
    role = "Cross-agent thesis synthesis & conflict detection"
    prompt_name = "coordinator_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        def fallback() -> AgentReport:
            reports = [r for r in ctx.specialist_reports if r.direction != "UNAVAILABLE"]
            bulls = [r.agent for r in reports if r.direction == "BULLISH"]
            bears = [r.agent for r in reports if r.direction == "BEARISH"]
            if len(bulls) > len(bears):
                direction: AgentDirection = "BULLISH"
            elif len(bears) > len(bulls):
                direction = "BEARISH"
            else:
                direction = "NEUTRAL"

            avg_conf = (
                sum(r.confidence for r in reports) / len(reports) if reports else 0.0
            )
            if ctx.evidence_gate and not ctx.evidence_gate.passed:
                avg_conf = min(avg_conf, max(0.35, ctx.evidence_gate.score))

            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"Coordinated {len(ctx.specialist_reports)} specialist reports: "
                    f"{len(bulls)} bullish ({', '.join(bulls) or 'none'}), "
                    f"{len(bears)} bearish ({', '.join(bears) or 'none'})."
                ),
                direction=direction,
                confidence=round(avg_conf, 4),
                signals=[
                    f"bullish_agents:{len(bulls)}",
                    f"bearish_agents:{len(bears)}",
                    f"evidence_gate:{ctx.evidence_gate.status if ctx.evidence_gate else 'UNKNOWN'}",
                ],
                supporting_data={"bullish_agents": bulls, "bearish_agents": bears},
                evidence_ids=[c.citation_id for c in ctx.citations[:4]],
            )

        if not ctx.specialist_reports:
            return fallback()
        summaries = "\n".join(
            f"- {r.agent} [{r.direction}, conf={r.confidence:.2f}]: {r.summary}"
            for r in ctx.specialist_reports
        )
        return await self._synthesize_or_fallback(
            ctx,
            prompt_inputs={
                "symbol": ctx.symbol,
                "company": ctx.canonical_name,
                "horizon": ctx.horizon,
                "question": ctx.question,
                "evidence_status": (
                    ctx.evidence_gate.status if ctx.evidence_gate else "UNKNOWN"
                ),
                "deterministic_context": json.dumps(
                    {
                        "price": ctx.market_snapshot.get("price"),
                        "forecast": ctx.forecast,
                    },
                    default=str,
                )[:900],
                "agent_reports": summaries,
            },
            fallback=fallback,
        )


class ReflectionAgent(BaseAgent):
    name = "ReflectionAgent"
    role = "Post-decision outcome evaluation"
    prompt_name = "reflection_agent"

    def __init__(
        self,
        decision_snapshot: dict[str, Any] | None = None,
        realized_outcome: dict[str, Any] | None = None,
    ) -> None:
        self.decision_snapshot = decision_snapshot or {}
        self.realized_outcome = realized_outcome or {}

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        def fallback() -> AgentReport:
            ret = self.realized_outcome.get("realized_return_pct")
            action = self.decision_snapshot.get("action", "UNKNOWN")
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"Reflection on prior {action} decision for {ctx.symbol}: "
                    + (
                        f"realized return {float(ret):+.2f}%."
                        if isinstance(ret, (int, float))
                        else "outcome pending."
                    )
                ),
                direction="NEUTRAL",
                confidence=0.6 if ret is not None else 0.2,
                supporting_data={
                    "decision_snapshot": self.decision_snapshot,
                    "realized_outcome": self.realized_outcome,
                },
            )

        return await self._synthesize_or_fallback(
            ctx,
            prompt_inputs={
                "symbol": ctx.symbol,
                "horizon": ctx.horizon,
                "decision_snapshot": json.dumps(self.decision_snapshot, default=str),
                "realized_outcome": json.dumps(self.realized_outcome, default=str),
            },
            fallback=fallback,
        )

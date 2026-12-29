"""Concrete Phase 9 specialist, governance, and reflection agents."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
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
        risks: list[str] = []
        p = float(price)
        ind = dict(m.get("indicators") or {})
        for ma_key in ("ma20", "ma50", "ma200"):
            val = m.get(ma_key)
            if isinstance(val, (int, float)):
                if p > float(val):
                    votes += 0.24
                    signals.append(f"Price above {ma_key.upper()} ({float(val):.2f})")
                else:
                    votes -= 0.24
                    signals.append(f"Price below {ma_key.upper()} ({float(val):.2f})")

        # SuperTrend (10, 3x ATR) regime
        st_dir = ind.get("SUPERTREND_DIR")
        st_val = ind.get("SUPERTREND")
        if isinstance(st_dir, (int, float)) and isinstance(st_val, (int, float)):
            if float(st_dir) > 0:
                votes += 0.20
                signals.append(f"SuperTrend Bullish ({float(st_val):.2f})")
            elif float(st_dir) < 0:
                votes -= 0.20
                signals.append(f"SuperTrend Bearish ({float(st_val):.2f})")

        rsi = m.get("rsi")
        if isinstance(rsi, (int, float)):
            if rsi >= 70:
                votes -= 0.15
                signals.append(f"RSI overbought ({rsi:.1f})")
                risks.append(f"Overbought RSI ({rsi:.1f}) - pullback risk")
            elif rsi <= 30:
                votes += 0.15
                signals.append(f"RSI oversold ({rsi:.1f})")
            else:
                signals.append(f"RSI neutral ({rsi:.1f})")

        # Wilder RSI Divergence detection across last 35 bars
        closes = list(m.get("_closes") or [])
        if len(closes) >= 35 and isinstance(rsi, (int, float)):
            import numpy as np

            c_arr = np.asarray(closes[-35:], dtype=float)
            diffs = np.diff(c_arr)
            prev_hi, curr_hi = float(np.max(c_arr[-25:-10])), float(np.max(c_arr[-10:]))
            prev_lo, curr_lo = float(np.min(c_arr[-25:-10])), float(np.min(c_arr[-10:]))
            g_old = float(np.mean(np.maximum(diffs[-26:-12], 0.0)))
            l_old = float(np.mean(np.maximum(-diffs[-26:-12], 0.0)))
            rsi_old = 100.0 if l_old <= 1e-9 else 100.0 - (100.0 / (1.0 + g_old / l_old))
            if curr_hi > prev_hi * 1.015 and float(rsi) < rsi_old - 6.0 and float(rsi) >= 55.0:
                votes -= 0.18
                risks.append("Bearish RSI divergence (higher price high on fading momentum)")
            elif curr_lo < prev_lo * 0.985 and float(rsi) > rsi_old + 6.0 and float(rsi) <= 45.0:
                votes += 0.18
                signals.append("Bullish RSI divergence (higher momentum low)")

        # ADX-14 Trend Strength & +DI/-DI filter (Wilder)
        adx = ind.get("ADX14")
        adx_pos = ind.get("ADX_POSITIVE")
        adx_neg = ind.get("ADX_NEGATIVE")
        adx_mult = 1.0
        if isinstance(adx, (int, float)):
            adx_v = float(adx)
            if adx_v >= 25.0:
                adx_mult = 1.12
                if isinstance(adx_pos, (int, float)) and isinstance(adx_neg, (int, float)):
                    votes += 0.12 if float(adx_pos) > float(adx_neg) else -0.12
                signals.append(f"Strong trend ADX {adx_v:.1f}")
            elif adx_v < 18.0:
                adx_mult = 0.80
                risks.append(f"Choppy range regime (ADX {adx_v:.1f} < 18)")

        deriv = ctx.derivatives or {}
        if deriv.get("status") == "AVAILABLE" and deriv.get("bias"):
            bias = str(deriv["bias"]).upper()
            signals.append(f"Derivatives bias: {bias}")
            if "BULL" in bias:
                votes += 0.2
            elif "BEAR" in bias:
                votes -= 0.2
        elif isinstance(deriv.get("pcr"), (int, float)):
            pcr_val = float(deriv["pcr"])
            signals.append(f"Options PCR: {pcr_val:.2f}")
            if pcr_val < 0.65:
                votes += 0.12
            elif pcr_val > 1.35:
                votes -= 0.12
            if isinstance(deriv.get("atm_iv_pct"), (int, float)):
                signals.append(f"ATM IV: {float(deriv['atm_iv_pct']):.1f}%")
            if isinstance(deriv.get("call_wall"), (int, float)):
                signals.append(f"Call OI Wall: {float(deriv['call_wall']):,.2f}")
            if isinstance(deriv.get("put_wall"), (int, float)):
                signals.append(f"Put OI Wall: {float(deriv['put_wall']):,.2f}")

        scaled_votes = votes * adx_mult
        direction = _direction_from_score(scaled_votes, threshold=0.2)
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
        adx_note = (
            f" ADX(14) at {float(adx):.1f} signals {'strong trend conviction' if float(adx) >= 25 else 'choppy/sideways conditions' if float(adx) < 18 else 'moderate trend'}."
            if isinstance(adx, (int, float))
            else ""
        )
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"Price trend is {direction.lower()}, with key floor (support) near {sup_text} "
                f"and ceiling (resistance) near {res_text}.{adx_note}"
            ),
            direction=direction,
            confidence=round(min(0.88, max(0.40, 0.45 + abs(scaled_votes) * 0.35)), 3),
            signals=signals[:8],
            risks=risks[:3],
            supporting_data={
                "rsi": rsi,
                "adx14": adx,
                "supertrend": st_val,
                "supertrend_dir": st_dir,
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
            roce = f.get("roce")
            dte = f.get("debt_to_equity")
            pe = f.get("pe")
            pb = f.get("pb")
            ev_ebitda = f.get("ev_ebitda")
            fcf = f.get("free_cash_flow")
            op_m = f.get("operating_margin")
            net_m = f.get("net_margin")
            trends = f.get("trends") if isinstance(f.get("trends"), dict) else {}
            score = 0.0
            signals: list[str] = []

            # 1. Growth & momentum quality
            if isinstance(rev_g, (int, float)):
                signals.append(f"Revenue growth: {rev_g:.1%}")
                if rev_g >= 0.12:
                    score += 0.30
                elif rev_g >= 0.04:
                    score += 0.15
                elif rev_g < 0:
                    score -= 0.30

            # 2. Profitability & capital efficiency
            if isinstance(roe, (int, float)):
                signals.append(f"ROE: {roe:.1%}")
                score += 0.20 if roe >= 0.15 else (0.08 if roe >= 0.10 else -0.18)
            elif isinstance(roce, (int, float)):
                signals.append(f"ROCE: {roce:.1%}")
                score += 0.18 if roce >= 0.14 else (-0.12 if roce < 0.08 else 0.0)

            if isinstance(op_m, (int, float)):
                signals.append(f"Operating margin: {op_m:.1%}")
                score += 0.12 if op_m >= 0.16 else (-0.18 if op_m < 0.05 else 0.0)
            elif isinstance(net_m, (int, float)):
                signals.append(f"Net margin: {net_m:.1%}")
                score += 0.12 if net_m >= 0.10 else (-0.18 if net_m < 0.02 else 0.0)

            # 3. Balance sheet & free cash flow discipline
            if isinstance(dte, (int, float)):
                signals.append(f"Debt/Equity: {dte:.2f}")
                if dte > 1.5:
                    score -= 0.25
                elif dte > 0.8:
                    score -= 0.10
                elif dte <= 0.35:
                    score += 0.08

            if isinstance(fcf, (int, float)):
                if fcf < 0:
                    score -= 0.20
                    signals.append("Negative Free Cash Flow")
                elif fcf > 0:
                    score += 0.08

            # 4. Valuation discipline + PEG-adjusted growth fairness (GARP)
            if isinstance(pe, (int, float)) and pe > 0:
                signals.append(f"P/E: {pe:.1f}x")
                peg: float | None = None
                if isinstance(rev_g, (int, float)) and rev_g > 0.05:
                    peg = pe / (rev_g * 100.0)
                if pe <= 22:
                    score += 0.18
                elif pe <= 32:
                    score += 0.06
                elif pe >= 60:
                    # Still penalize extreme valuations, slightly tempered only if hyper-growth (PEG < 1.5)
                    score -= 0.18 if (peg is not None and peg <= 1.5) else 0.26
                elif pe >= 42:
                    score -= 0.06 if (peg is not None and peg <= 1.6) else 0.15
                if peg is not None and peg <= 1.3 and pe <= 45:
                    score += 0.08
                    signals.append(f"Attractive Growth/P/E (PEG ~{peg:.2f})")
            if isinstance(pb, (int, float)) and pb >= 12.0:
                score -= 0.12
                signals.append(f"Rich P/B: {pb:.1f}x")
            if isinstance(ev_ebitda, (int, float)) and ev_ebitda >= 30.0:
                score -= 0.12
            if isinstance(fcf, (int, float)) and fcf > 0 and isinstance(op_m, (int, float)) and op_m >= 0.15:
                score += 0.06
                signals.append("High Cash-Flow Quality")

            # 5. Quarterly fundamental trajectory (improving vs deteriorating)
            rev_trend = (trends.get("revenue") or {}).get("status")
            pat_trend = (trends.get("net_profit") or {}).get("status")
            if rev_trend == "deteriorating":
                score -= 0.16
                signals.append("QoQ Revenue Slowing")
            elif rev_trend == "improving":
                score += 0.08
            if pat_trend == "deteriorating":
                score -= 0.18
                signals.append("QoQ Profit Contracting")
            elif pat_trend == "improving":
                score += 0.08

            if not signals and not f.get("market_cap"):
                return AgentReport(
                    agent=self.name,
                    role=self.role,
                    summary="Structured fundamentals unavailable.",
                    direction="UNAVAILABLE",
                    confidence=0.0,
                    limitations=["missing_fundamentals"],
                )
            direction = _direction_from_score(score, threshold=0.22)
            conf = round(min(0.84, max(0.42, 0.44 + abs(score) * 0.45)), 3)
            val_note = (
                "stretched valuation"
                if (isinstance(pe, (int, float)) and pe >= 42)
                else "reasonable valuation"
                if (isinstance(pe, (int, float)) and 0 < pe <= 28)
                else "mixed valuation"
            )
            from app.services.rag.ta_playbook import retrieve_ta_playbook_rules

            ftags: list[str] = ["fund_value", "fund_moat"]
            if isinstance(roe, (int, float)) and roe >= 0.15:
                ftags.append("fund_roe_high")
            if isinstance(fcf, (int, float)):
                ftags.append("fund_fcf_strong" if fcf > 0 else "fund_fcf_negative")
            if isinstance(pe, (int, float)) and pe >= 42:
                ftags.append("pe_high")
            elif isinstance(pe, (int, float)) and 0 < pe <= 22:
                ftags.append("pe_low")
            if isinstance(dte, (int, float)) and dte > 1.0:
                ftags.append("debt_high")
            if rev_trend == "deteriorating" or pat_trend == "deteriorating":
                ftags.append("fund_qoq_weak")
            fund_rules = retrieve_ta_playbook_rules(ftags, top_k=2)

            # Specific, data-backed narrative instead of generic boilerplate
            highlights: list[str] = []
            if isinstance(rev_g, (int, float)):
                highlights.append(
                    f"{'strong' if rev_g >= 0.15 else 'steady' if rev_g >= 0.05 else 'sluggish'} revenue growth ({rev_g * 100:+.1f}%)"
                )
            if isinstance(op_m, (int, float)):
                highlights.append(
                    f"{'healthy' if op_m >= 0.15 else 'moderate' if op_m >= 0.08 else 'thin'} operating margins ({op_m * 100:.1f}%)"
                )
            if isinstance(roe, (int, float)):
                highlights.append(
                    f"{'high' if roe >= 0.18 else 'moderate' if roe >= 0.10 else 'modest'} ROE ({roe * 100:.1f}%)"
                )
            if isinstance(dte, (int, float)) and dte > 1.2:
                highlights.append(f"elevated leverage ({dte:.2f}x D/E)")
            elif isinstance(dte, (int, float)) and dte <= 0.35:
                highlights.append("low-debt balance sheet")

            detail_phrase = ", ".join(highlights[:3]) if highlights else "mixed financial metrics"
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"{ctx.canonical_name} shows {detail_phrase}, with {val_note} "
                    f"({direction.lower()} fundamental score {score:+.2f})."
                ),
                direction=direction,
                confidence=conf,
                signals=signals[:6],
                supporting_data={
                    **f,
                    "fundamental_score_raw": round(score, 3),
                    "fundamental_playbook": fund_rules,
                },
                evidence_ids=[c.citation_id for c in ctx.citations[:3]],
            )

        if not ctx.fundamentals and not ctx.evidence:
            return fallback()
        from app.services.decision.horizons import currency_symbol_for

        cur_sym = currency_symbol_for(
            ctx.symbol,
            str(ctx.fundamentals.get("currency")) if ctx.fundamentals.get("currency") else None,
        )
        cur_code = str(ctx.fundamentals.get("currency") or "").upper()
        currency_label = f"{cur_code} ({cur_sym.strip()})" if cur_code else cur_sym.strip()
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
        from app.services.research.sentiment import _event_type, classify, score_text

        cal = ctx.market_snapshot.get("calendar")
        cal_dict = cal if isinstance(cal, dict) else {}
        next_earnings = cal_dict.get("next_earnings_date")
        days_to_earnings = cal_dict.get("days_until_earnings")

        # Recency-weighted & source-tier-weighted sentiment across all 20-25+ verified articles
        now_utc = datetime.now(UTC)
        weighted_scores: list[tuple[float, float]] = []
        pos_n = 0
        neg_n = 0
        neu_n = 0
        catalysts: list[str] = []
        distinct_sources: set[str] = set()
        from app.services.research.evidence_selection import classify_strategic_tier

        _POS_CATALYST_TERMS = (
            "bagging",
            "receiving of orders",
            "order win",
            "contract award",
            "new contract",
            "order book",
            "acquisition",
            "controlling stake",
            "credit rating upgrade",
            "rating upgraded",
            "dividend",
            "buyback",
            "bonus issue",
            "capacity expansion",
            "capex",
            "new plant",
            "expansion plan",
            "beats estimates",
            "guidance raised",
            "record revenue",
            "record profit",
        )
        _NEG_CATALYST_TERMS = (
            "rating downgrade",
            "downgraded",
            "auditor resignation",
            "default",
            "penalty",
            "subpoena",
            "misses estimates",
            "guidance cut",
            "profit warning",
            "fraud",
            "insolvency",
        )
        strategic_count = 0
        oldest_age_days = 0.0
        for item in ctx.evidence:
            text = f"{item.title}. {item.content[:500]}"
            low_text = text.lower()
            strat_tier = classify_strategic_tier(item)
            sc = score_text(text)
            if any(term in low_text for term in _POS_CATALYST_TERMS):
                sc = max(sc + 0.35, 0.32)
            if any(term in low_text for term in _NEG_CATALYST_TERMS):
                sc = min(sc - 0.35, -0.32)
            ev_kind = _event_type(text)
            mat = "high" if (strat_tier == "STRATEGIC_HIGH" or ev_kind in {"credit_rating", "regulatory", "legal", "earnings", "order_contract"}) else "normal"
            lbl = classify(sc, materiality=mat)
            # Multi-horizon weighting: value both recent catalysts AND 2-12M strategic growth trajectory
            recency_w = 1.0
            pub = getattr(item, "published_at", None)
            if isinstance(pub, datetime):
                pub_utc = pub if pub.tzinfo is not None else pub.replace(tzinfo=UTC)
                age_days = max(0.0, (now_utc - pub_utc).total_seconds() / 86400.0)
                oldest_age_days = max(oldest_age_days, age_days)
                if strat_tier == "STRATEGIC_HIGH":
                    # Strategic expansion / M&A / order wins remain highly relevant across 12 months
                    recency_w = 1.25 if age_days <= 90 else (1.05 if age_days <= 365 else 0.80)
                else:
                    recency_w = 1.15 if age_days <= 30 else (0.90 if age_days <= 180 else 0.70)
            strat_w = 1.8 if strat_tier == "STRATEGIC_HIGH" else (0.15 if strat_tier == "ROUTINE_NOISE" else 1.0)
            if strat_tier == "STRATEGIC_HIGH":
                strategic_count += 1
            tier_w = 1.2 if (getattr(item, "source_primary", False) or getattr(item, "source_tier", 2) == 1) else 1.0
            w = recency_w * tier_w * strat_w
            weighted_scores.append((sc, w))
            if item.source:
                distinct_sources.add(item.source)
            if lbl == "positive":
                pos_n += 1
            elif lbl == "negative":
                neg_n += 1
            else:
                neu_n += 1
            if ev_kind != "general_news":
                pretty = ev_kind.replace("_", " ").title()
                if pretty not in catalysts:
                    catalysts.append(pretty)

        total_w = sum(w for _, w in weighted_scores)
        avg_pol = round(sum(s * w for s, w in weighted_scores) / total_w, 3) if total_w > 0 else 0.0
        source_breadth = len(distinct_sources)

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
            if avg_pol >= 0.08 or (pos_n >= 2 and pos_n > neg_n):
                direction: AgentDirection = "BULLISH"
            elif avg_pol <= -0.08 or (neg_n >= 2 and neg_n > pos_n):
                direction = "BEARISH"
            else:
                direction = "NEUTRAL"

            base_conf = ctx.evidence_gate.score if ctx.evidence_gate else 0.45
            polarity_boost = min(0.20, abs(avg_pol) * 0.6)
            conf = round(min(0.82, max(0.38, base_conf + polarity_boost)), 3)

            signals: list[str] = [
                f"Sentiment: {pos_n} Positive · {neu_n} Neutral · {neg_n} Negative ({avg_pol:+.2f})"
            ]
            if catalysts:
                signals.append(f"Catalysts: {', '.join(catalysts[:3])}")
            risks: list[str] = []
            if next_earnings:
                if isinstance(days_to_earnings, int) and 0 <= days_to_earnings <= 14:
                    signals.append(f"Upcoming Earnings: {next_earnings} ({days_to_earnings}d)")
                    if days_to_earnings <= 10:
                        risks.append(
                            f"Earnings scheduled in {days_to_earnings} day(s) ({next_earnings}) - elevated event gap risk."
                        )
                else:
                    signals.append(f"Next Earnings: {next_earnings}")
            for item in ctx.evidence[:3]:
                signals.append(f"{item.source}: {item.title[:90]}")

            tone = (
                "constructively positive"
                if direction == "BULLISH"
                else "cautious/negative"
                if direction == "BEARISH"
                else "balanced/neutral"
            )
            cat_phrase = (
                f" Key themes: {', '.join(catalysts[:3])}."
                if catalysts
                else ""
            )
            earn_phrase = (
                f" Next earnings expected {next_earnings}."
                if next_earnings
                else ""
            )
            span_months = max(1, round(oldest_age_days / 30.0)) if oldest_age_days >= 20 else 0
            span_phrase = f" spanning ~{span_months} month(s)" if span_months >= 2 else ""
            strat_phrase = (
                f" including {strategic_count} strategic growth/catalyst item(s)"
                if strategic_count > 0
                else ""
            )
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"Reviewed {len(ctx.evidence)} verified item(s) across {source_breadth} source(s)"
                    f"{span_phrase}{strat_phrase}. Overall tone is {tone} ({pos_n} positive, {neg_n} negative)."
                    f"{cat_phrase}{earn_phrase}"
                ),
                direction=direction,
                confidence=round(min(0.86, conf + (0.04 if len(ctx.evidence) >= 15 else 0.0)), 3),
                signals=signals[:6],
                risks=risks,
                supporting_data={
                    "evidence_count": len(ctx.evidence),
                    "source_breadth": source_breadth,
                    "strategic_count": strategic_count,
                    "time_span_days": round(oldest_age_days, 1),
                    "sentiment_score": avg_pol,
                    "positive": pos_n,
                    "neutral": neu_n,
                    "negative": neg_n,
                    "catalysts": catalysts,
                    "next_earnings_date": next_earnings,
                    "days_until_earnings": days_to_earnings,
                },
                evidence_ids=[c.citation_id for c in ctx.citations[:6]],
            )

        if not ctx.evidence:
            return fallback()
        headlines = "\n".join(
            f"- [{item.source}] {item.title[:110]}" for item in ctx.evidence[:14]
        )
        sentiment_meta = (
            f"total_articles={len(ctx.evidence)} across {source_breadth} sources; "
            f"weighted_polarity={avg_pol:+.2f} (pos={pos_n}, neu={neu_n}, neg={neg_n}); "
            f"catalysts={', '.join(catalysts[:4]) or 'general'}; "
            f"next_earnings={next_earnings or 'unknown'}; "
            f"gate={ctx.evidence_gate.status if ctx.evidence_gate else 'UNKNOWN'}"
        )
        return await self._synthesize_or_fallback(
            ctx,
            prompt_inputs={
                "symbol": ctx.symbol,
                "company": ctx.canonical_name,
                "horizon": ctx.horizon,
                "sentiment": sentiment_meta,
                "headlines": headlines,
                "evidence": ctx.evidence_context_block(6),
            },
            fallback=fallback,
        )


class ChartPatternAgent(BaseAgent):
    name = "ChartPatternAgent"
    role = "Candlestick patterns, bands & TA Playbook RAG chartist"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.rag.ta_playbook import retrieve_ta_playbook_rules

        m = ctx.market_snapshot
        price = m.get("price")
        if price is None:
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary="Chart pattern analysis unavailable without OHLCV bars.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=["missing_ohlcv_bars"],
            )

        p = float(price)
        ind = dict(m.get("indicators") or {})
        bars = list(m.get("_bars") or [])
        patterns: list[str] = []
        playbook_tags: list[str] = []
        votes = 0.0
        selected_indicators: list[str] = []
        signals: list[str] = []
        risks: list[str] = []

        # 1. Expanded Candlestick Pattern Recognition (1-, 2-, and 3-bar patterns - Nison)
        if len(bars) >= 2:
            curr = bars[-1]
            prev = bars[-2]
            co, ch, cl, cc = float(curr["open"]), float(curr["high"]), float(curr["low"]), float(curr["close"])
            po, ph, pl, pc = float(prev["open"]), float(prev["high"]), float(prev["low"]), float(prev["close"])
            body = abs(cc - co)
            rng = max(1e-9, ch - cl)
            upper_wick = ch - max(co, cc)
            lower_wick = min(co, cc) - cl

            if body / rng <= 0.12:
                patterns.append("Doji Indecision")
                playbook_tags.append("doji")
            if lower_wick >= body * 2.0 and upper_wick <= body * 0.6 and body > 0:
                patterns.append("Hammer (Bullish Reversal)")
                playbook_tags.append("hammer")
                votes += 0.25
            elif upper_wick >= body * 2.0 and lower_wick <= body * 0.6 and body > 0:
                patterns.append("Shooting Star (Bearish Rejection)")
                playbook_tags.append("shooting_star")
                votes -= 0.25
            if cc > co and pc < po and cc >= po and co <= pc:
                patterns.append("Bullish Engulfing")
                playbook_tags.append("bullish_engulfing")
                votes += 0.35
            elif cc < co and pc > po and cc <= po and co >= pc:
                patterns.append("Bearish Engulfing")
                playbook_tags.append("bearish_engulfing")
                votes -= 0.35
            elif body / rng >= 0.78:
                if cc > co:
                    patterns.append("Bullish Marubozu Momentum")
                    votes += 0.22
                else:
                    patterns.append("Bearish Marubozu Pressure")
                    votes -= 0.22
            # Inside Bar / Volatility Contraction (Minervini VCP trigger)
            if ch <= ph and cl >= pl:
                patterns.append("Inside Bar Contraction")
                playbook_tags.append("inside_bar")

        if len(bars) >= 3:
            b1, b2, b3 = bars[-3], bars[-2], bars[-1]
            c1, o1 = float(b1["close"]), float(b1["open"])
            c2, o2 = float(b2["close"]), float(b2["open"])
            c3, o3 = float(b3["close"]), float(b3["open"])
            # Morning Star / Evening Star
            if c1 < o1 and abs(c2 - o2) < abs(c1 - o1) * 0.4 and c3 > o3 and c3 > (o1 + c1) / 2.0:
                patterns.append("Morning Star (3-Bar Bullish Reversal)")
                playbook_tags.append("morning_star")
                votes += 0.35
            elif c1 > o1 and abs(c2 - o2) < abs(c1 - o1) * 0.4 and c3 < o3 and c3 < (o1 + c1) / 2.0:
                patterns.append("Evening Star (3-Bar Bearish Reversal)")
                playbook_tags.append("evening_star")
                votes -= 0.35
            elif c1 > o1 and c2 > o2 and c3 > o3 and c3 > c2 > c1:
                patterns.append("Three White Soldiers")
                votes += 0.25
            elif c1 < o1 and c2 < o2 and c3 < o3 and c3 < c2 < c1:
                patterns.append("Three Black Crows")
                votes -= 0.25

        # 2. Full Upstox/TradingView Indicator Suite: MAs, SuperTrend, Bollinger/Keltner Squeeze, Donchian, Ichimoku, VWAP, MACD, RSI, ADX
        ema9 = ind.get("EMA9") or ind.get("ema_9")
        ema20 = ind.get("EMA20") or ind.get("ema_20")
        ema50 = ind.get("EMA50") or ind.get("ema_50") or m.get("ma50")
        sma200 = ind.get("SMA200") or ind.get("sma_200") or m.get("ma200")
        vwap = ind.get("VWAP") or ind.get("vwap")
        rsi = ind.get("RSI14") or ind.get("rsi_14") or m.get("rsi")
        macd = ind.get("MACD") or ind.get("macd")
        macd_sig = ind.get("MACD_SIGNAL") or ind.get("macd_signal")
        adx = ind.get("ADX14") or ind.get("adx_14")
        st_val = ind.get("SUPERTREND")
        st_dir = ind.get("SUPERTREND_DIR")
        bb_u, bb_l = ind.get("BB_UPPER"), ind.get("BB_LOWER")
        bb_pct, bb_w = ind.get("BB_PERCENT"), ind.get("BB_WIDTH")
        kc_u, kc_l = ind.get("KELTNER_UPPER"), ind.get("KELTNER_LOWER")
        dc_u, dc_l = ind.get("DONCHIAN_UPPER"), ind.get("DONCHIAN_LOWER")
        ichi_a, ichi_b = ind.get("ICHIMOKU_SPAN_A"), ind.get("ICHIMOKU_SPAN_B")

        # MA Stack check (Murphy / Minervini)
        if isinstance(ema20, (int, float)) and isinstance(ema50, (int, float)) and isinstance(sma200, (int, float)):
            if p > float(ema20) > float(ema50) > float(sma200):
                playbook_tags.append("ma_bull_stack")
            elif p < float(ema20) < float(ema50) < float(sma200):
                playbook_tags.append("ma_bear_stack")

        if ctx.horizon == "short":
            if isinstance(ema9, (int, float)) and isinstance(ema20, (int, float)):
                selected_indicators.extend(["ema9", "ema20"])
                if float(ema9) > float(ema20):
                    votes += 0.22
                    signals.append("EMA9 > EMA20 bullish cross")
                else:
                    votes -= 0.22
                    signals.append("EMA9 < EMA20 bearish cross")
            if isinstance(vwap, (int, float)):
                selected_indicators.append("vwap")
                if p >= float(vwap):
                    votes += 0.18
                    playbook_tags.append("above_vwap")
                    signals.append(f"Above VWAP ({float(vwap):.2f})")
                else:
                    votes -= 0.18
                    playbook_tags.append("below_vwap")
                    signals.append(f"Below VWAP ({float(vwap):.2f})")
        else:
            if isinstance(ema20, (int, float)):
                selected_indicators.append("ema20")
                votes += 0.18 if p > float(ema20) else -0.18
            if isinstance(ema50, (int, float)):
                selected_indicators.append("ema50")
                if p > float(ema50):
                    votes += 0.22
                    playbook_tags.append("above_50dma")
                    signals.append(f"Above 50-DMA ({float(ema50):.2f})")
                else:
                    votes -= 0.22
                    playbook_tags.append("below_50dma")
                    signals.append(f"Below 50-DMA ({float(ema50):.2f})")
            if isinstance(sma200, (int, float)):
                selected_indicators.append("sma200")
                if p > float(sma200):
                    votes += 0.18
                    playbook_tags.append("above_200dma")
                    signals.append(f"Above 200-DMA ({float(sma200):.2f})")
                else:
                    votes -= 0.18
                    playbook_tags.append("below_200dma")
                    signals.append(f"Below 200-DMA ({float(sma200):.2f})")

        # SuperTrend (10,3)
        if isinstance(st_dir, (int, float)) and isinstance(st_val, (int, float)):
            selected_indicators.append("supertrend")
            if float(st_dir) > 0:
                votes += 0.22
                playbook_tags.append("supertrend_bull")
                signals.append(f"SuperTrend Bullish ({float(st_val):.2f})")
            else:
                votes -= 0.22
                playbook_tags.append("supertrend_bear")
                signals.append(f"SuperTrend Bearish ({float(st_val):.2f})")

        # Bollinger Bands + Keltner TTM Volatility Squeeze
        if (
            isinstance(bb_u, (int, float))
            and isinstance(bb_l, (int, float))
            and isinstance(kc_u, (int, float))
            and isinstance(kc_l, (int, float))
            and float(bb_u) < float(kc_u)
            and float(bb_l) > float(kc_l)
        ):
            selected_indicators.extend(["bollinger", "keltner"])
            playbook_tags.extend(["ttm_squeeze", "bb_squeeze"])
            signals.append("TTM Squeeze: Bollinger inside Keltner (breakout imminent)")
        elif isinstance(bb_pct, (int, float)):
            if float(bb_pct) >= 0.95:
                selected_indicators.append("bollinger")
                playbook_tags.append("bb_upper_touch")
                signals.append(f"Walking/testing Upper Bollinger Band (%B {float(bb_pct):.2f})")
            elif float(bb_pct) <= 0.08:
                selected_indicators.append("bollinger")
                playbook_tags.append("bb_lower_touch")
                signals.append(f"Testing Lower Bollinger Band (%B {float(bb_pct):.2f})")

        # Donchian 20-Day Channel Breakout
        if isinstance(dc_u, (int, float)) and p >= float(dc_u) * 0.995:
            selected_indicators.append("donchian")
            playbook_tags.append("donchian_breakout")
            votes += 0.20
            signals.append(f"20-Day Donchian Breakout ({float(dc_u):.2f})")
        elif isinstance(dc_l, (int, float)) and p <= float(dc_l) * 1.005:
            selected_indicators.append("donchian")
            votes -= 0.20
            signals.append(f"20-Day Donchian Breakdown ({float(dc_l):.2f})")

        # Ichimoku Cloud Bias
        if isinstance(ichi_a, (int, float)) and isinstance(ichi_b, (int, float)):
            cloud_top = max(float(ichi_a), float(ichi_b))
            cloud_bot = min(float(ichi_a), float(ichi_b))
            if p > cloud_top:
                votes += 0.14
                playbook_tags.append("ichimoku_bull")
            elif p < cloud_bot:
                votes -= 0.14
                playbook_tags.append("ichimoku_bear")
            else:
                playbook_tags.append("ichimoku_cloud")
                risks.append("Price trapped inside Ichimoku Kumo cloud (chop zone)")

        if isinstance(macd, (int, float)) and isinstance(macd_sig, (int, float)):
            selected_indicators.append("macd")
            if float(macd) > float(macd_sig):
                votes += 0.18
                playbook_tags.append("macd_bull")
                signals.append("MACD bullish above signal")
            else:
                votes -= 0.18
                playbook_tags.append("macd_bear")
                signals.append("MACD bearish below signal")

        if isinstance(rsi, (int, float)):
            if float(rsi) >= 68:
                selected_indicators.append("rsi")
                playbook_tags.append("rsi_overbought")
                signals.append(f"RSI(14) overbought at {float(rsi):.1f}")
            elif float(rsi) <= 35:
                selected_indicators.append("rsi")
                playbook_tags.append("rsi_oversold")
                signals.append(f"RSI(14) oversold at {float(rsi):.1f}")

        if isinstance(adx, (int, float)):
            if float(adx) >= 25:
                selected_indicators.append("adx")
                playbook_tags.append("adx_strong")
                signals.append(f"Strong trend ADX {float(adx):.1f}")
            elif float(adx) < 18:
                playbook_tags.append("adx_weak")
                risks.append(f"Low ADX ({float(adx):.1f}) - range-bound regime")

        # 3. Retrieve matching TA Playbook RAG Rules (Murphy, Bollinger, Wilder, Nison, Minervini, etc.)
        playbook_hits = retrieve_ta_playbook_rules(playbook_tags, top_k=3)
        playbook_note = ""
        if playbook_hits:
            top_rule = playbook_hits[0]
            playbook_note = f" Playbook ({top_rule['citation']}): {top_rule['topic']}."
            signals.append(f"RAG Playbook: {top_rule['topic']} ({top_rule['citation'].split(' (')[0]})")

        # Deduplicate while preserving priority, cap at 5 crisp indicators for CandlestickChart auto-sync
        dedup_ind = list(dict.fromkeys(selected_indicators))[:5] or ["ema20", "supertrend", "rsi"]
        direction = _direction_from_score(votes, threshold=0.20)
        pat_text = ", ".join(patterns) if patterns else "No reversal candle pattern"
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"Chart trend is {direction.lower()} ({pat_text}). "
                f"Active indicators: {', '.join(i.upper() for i in dedup_ind)}.{playbook_note}"
            ),
            direction=direction,
            confidence=round(min(0.88, max(0.42, 0.46 + abs(votes) * 0.28)), 3),
            signals=(patterns + signals)[:6],
            risks=risks[:3],
            supporting_data={
                "recommended_indicators": dedup_ind,
                "detected_patterns": patterns,
                "trend_verdict": direction,
                "bb_width": bb_w,
                "bb_percent": bb_pct,
                "supertrend": st_val,
                "ta_playbook_citations": playbook_hits,
            },
        )


class MacroAnalysisAgent(BaseAgent):
    name = "MacroAnalysisAgent"
    role = "Region-aware benchmark, FX & macro context"
    prompt_name = "macro_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        sector = str(ctx.fundamentals.get("sector") or "Equities")
        industry = str(ctx.fundamentals.get("industry") or "Broad Market")
        reg = dict(ctx.macro_regime or {})
        regime_label = str(reg.get("regime") or "CAUTIOUS")
        risk_mult = float(reg.get("risk_multiplier") or 0.75)
        us_vix = reg.get("us_vix")
        in_vix = reg.get("india_vix")
        us_10y = reg.get("us_10y_yield")
        fx_rates = dict(reg.get("fx_rates") or {})
        vix_val = in_vix if ctx.region == "IN" and in_vix is not None else us_vix

        regional_indices = dict(reg.get("regional_indices") or {})
        home_idx = regional_indices.get(ctx.region)
        if not isinstance(home_idx, dict) or not home_idx.get("available"):
            home_idx = regional_indices.get("US") or next(
                (i for i in (reg.get("indices") or []) if isinstance(i, dict) and i.get("available")),
                None,
            )

        # Compute stock's 60-day relative strength vs its home regional benchmark
        closes = list(ctx.market_snapshot.get("_closes") or [])
        stock_ret_60: float | None = None
        if len(closes) >= 60 and float(closes[-60]) > 0:
            stock_ret_60 = round(((float(closes[-1]) / float(closes[-60])) - 1.0) * 100.0, 2)

        bench_ret_60 = (
            float(home_idx["ret_60_pct"])
            if isinstance(home_idx, dict) and isinstance(home_idx.get("ret_60_pct"), (int, float))
            else None
        )
        rel_strength_60: float | None = (
            round(stock_ret_60 - bench_ret_60, 2)
            if stock_ret_60 is not None and bench_ret_60 is not None
            else None
        )

        # Combine home regional index trend + stock relative strength + global volatility regime
        score = 0.0
        if isinstance(home_idx, dict) and home_idx.get("available"):
            home_trend = str(home_idx.get("trend") or "MIXED")
            if home_trend == "BULLISH":
                score += 0.35
            elif home_trend == "BEARISH":
                score -= 0.35
        if rel_strength_60 is not None:
            if rel_strength_60 >= 5.0:
                score += 0.30
            elif rel_strength_60 <= -5.0:
                score -= 0.30
        if regime_label == "RISK_ON":
            score += 0.20
        elif regime_label == "RISK_OFF":
            score -= 0.25

        # Sector × Rate / FX / Volatility sensitivity
        macro_risks: list[str] = []
        sec_low = sector.lower()
        if isinstance(us_10y, (int, float)) and float(us_10y) >= 4.55:
            if any(k in sec_low for k in ("tech", "real estate", "utilities", "communication")):
                score -= 0.10
                macro_risks.append(f"High US 10Y yield ({float(us_10y):.2f}%) pressures {sector} multiples")
        if isinstance(vix_val, (int, float)) and float(vix_val) >= 22.0:
            macro_risks.append(f"Elevated volatility (VIX {float(vix_val):.1f}) - tighter risk sizing")
        if ctx.region == "IN" and isinstance(fx_rates.get("USD/INR"), (int, float)):
            if any(k in sec_low for k in ("tech", "software", "health", "pharma")) and float(fx_rates["USD/INR"]) >= 83.5:
                score += 0.08
                macro_fx_note = f"Weak INR ({fx_rates['USD/INR']}) provides export tailwind for {sector}."
            else:
                macro_fx_note = ""
        else:
            macro_fx_note = ""

        peer_data: dict[str, Any] = {"available": False, "peers": []}
        try:
            from app.services.intelligence.sector_peers import (
                get_sector_peers_telemetry,
            )

            peer_data = await asyncio.wait_for(
                get_sector_peers_telemetry(ctx.symbol, ctx.region, sector, industry),
                timeout=3.5,
            )
            if peer_data.get("available"):
                alpha_p20 = peer_data.get("alpha_vs_peers_20d_pct")
                if isinstance(alpha_p20, (int, float)):
                    if alpha_p20 >= 3.0:
                        score += 0.15
                    elif alpha_p20 <= -3.0:
                        score -= 0.15
        except Exception:
            peer_data = {"available": False, "peers": []}

        # Layer 2 Hedge Fund Markov + Forward-HMM + Statistical Jump Model Consensus
        markov_snap: dict[str, Any] = {"available": False}
        try:
            ohlcv_dict = ctx.market_snapshot.get("_ohlcv") or {}
            c_list = ohlcv_dict.get("closes") or []
            if len(c_list) >= 65:
                from app.services.quant.markov_regime import analyze_markov_regime

                markov_snap = analyze_markov_regime(ctx.symbol, c_list, mode="vol_normalized")
                if markov_snap.get("available"):
                    mk_cons = str((markov_snap.get("current_state") or {}).get("consensus") or "")
                    if mk_cons == "CONSENSUS_BULL":
                        score += 0.18
                    elif mk_cons == "LEAN_BULL":
                        score += 0.08
                    elif mk_cons == "CONSENSUS_BEAR":
                        score -= 0.18
                    elif mk_cons == "LEAN_BEAR":
                        score -= 0.08
        except Exception:
            markov_snap = {"available": False}

        if score >= 0.25:
            direction: AgentDirection = "BULLISH"
        elif score <= -0.25:
            direction = "BEARISH"
        else:
            direction = "NEUTRAL"
        conf = round(min(0.84, max(0.54, 0.56 + abs(score) * 0.32)), 3)

        signals = [f"Regime: {regime_label}", f"Sector: {sector}"]
        if peer_data.get("available"):
            p_rank = peer_data.get("peer_rank_20d")
            p_med20 = peer_data.get("peer_median_ret_20d_pct")
            alpha_p20 = peer_data.get("alpha_vs_peers_20d_pct")
            if p_rank is not None and p_med20 is not None and alpha_p20 is not None:
                signals.append(
                    f"Sector Peers ({sector} rank {p_rank}): Median 20d {p_med20:+.1f}%, Alpha {alpha_p20:+.1f}%"
                )
        if isinstance(home_idx, dict) and home_idx.get("available"):
            signals.append(
                f"{home_idx.get('name')}: {home_idx.get('trend')} ({home_idx.get('day_change_pct'):+}%)"
            )
        if rel_strength_60 is not None:
            signals.append(f"60d Rel Strength: {rel_strength_60:+.1f}%")
        if vix_val is not None:
            signals.append(f"VIX: {vix_val}")

        fx_map = {"IN": "USD/INR", "EU": "EUR/USD", "JP": "USD/JPY", "CA": "USD/CAD"}
        fx_key = fx_map.get(ctx.region)
        fx_val = fx_rates.get(fx_key) if fx_key else None
        if fx_key and fx_val is not None:
            signals.append(f"{fx_key}: {fx_val}")
        elif us_10y is not None:
            signals.append(f"US 10Y: {us_10y:.2f}%")

        home_name = str(home_idx.get("name")) if isinstance(home_idx, dict) and home_idx.get("name") else "the broader market"
        regime_plain = {
            "RISK_ON": "Healthy market environment",
            "RISK_OFF": "Cautious, risk-off market environment",
            "CAUTIOUS": "Mixed, watchful market environment",
        }.get(regime_label, f"{regime_label.replace('_', ' ').title()} market environment")
        summary_parts = [regime_plain]
        if vix_val is not None:
            vix_desc = "low volatility" if float(vix_val) < 16 else ("elevated volatility" if float(vix_val) >= 22 else "moderate volatility")
            summary_parts[0] += f" ({vix_desc}, VIX {vix_val})"
        if isinstance(home_idx, dict) and home_idx.get("available"):
            b60_str = f", {bench_ret_60:+.1f}% over 60 days" if bench_ret_60 is not None else ""
            summary_parts[0] += f" with {home_name} trending {str(home_idx.get('trend') or 'steady').lower()} ({home_idx.get('day_change_pct'):+}% today{b60_str})."
        else:
            summary_parts[0] += "."
        if rel_strength_60 is not None:
            rel_word = "beating" if rel_strength_60 >= 0 else "trailing"
            summary_parts.append(
                f"{ctx.canonical_name} ({sector}) is {rel_word} {home_name} by {abs(rel_strength_60):.1f}% over the past 60 trading days."
            )
        else:
            summary_parts.append(f"{ctx.canonical_name} operates in {sector} ({industry}).")

        if peer_data.get("available"):
            p_rank = peer_data.get("peer_rank_20d")
            alpha_p20 = peer_data.get("alpha_vs_peers_20d_pct")
            rank_str = f"rank {p_rank}" if p_rank else "peer cohort"
            alpha_str = f"{float(alpha_p20):+.1f}% vs peer median" if isinstance(alpha_p20, (int, float)) else ""
            summary_parts.append(
                f"Among {sector} peers, it sits at {rank_str}" + (f" ({alpha_str})." if alpha_str else ".")
            )

        if macro_fx_note:
            summary_parts.append(macro_fx_note)

        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=" ".join(summary_parts),
            direction=direction,
            confidence=conf,
            signals=signals[:6],
            risks=macro_risks[:2],
            supporting_data={
                "regime": regime_label,
                "risk_multiplier": risk_mult,
                "vix": vix_val,
                "us_10y_yield": us_10y,
                "home_benchmark": home_idx,
                "relative_strength_60d_pct": rel_strength_60,
                "sector_peers": peer_data,
                "fx_pair": fx_key,
                "fx_rate": fx_val,
                "sector": sector,
                "industry": industry,
                "region": ctx.region,
            },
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


class BacktestValidationAgent(BaseAgent):
    """Automatically backtests 4 historical strategies on the stock during AI analysis."""

    name = "BacktestValidationAgent"
    role = "Historical strategy backtest validation"
    prompt_name = "technical_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.backtesting.engine import evaluate_strategies_from_arrays

        ohlcv = ctx.market_snapshot.get("_ohlcv") or {}
        closes = ohlcv.get("closes") or []
        if len(closes) < 80:
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary="Historical backtest validation requires at least 80 daily OHLCV bars.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=["insufficient_ohlcv_for_backtest"],
            )

        res = evaluate_strategies_from_arrays(
            symbol=ctx.symbol,
            closes=closes,
            highs=ohlcv.get("highs") or closes,
            lows=ohlcv.get("lows") or closes,
            volumes=ohlcv.get("volumes") or [0.0] * len(closes),
            dates=ohlcv.get("dates") or [str(i) for i in range(len(closes))],
        )
        if not res.get("available"):
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary="Strategy backtest could not be computed for this ticker.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=[str(res.get("reason") or "backtest_unavailable")],
            )

        best = res["best_metrics"]
        strat_label = str(best["strategy"]).replace("_", " ").title()
        ret = float(best["total_return_pct"])
        bh = float(best["benchmark_return_pct"])
        sharpe = float(best["sharpe_ratio"])
        win_rate = float(best["win_rate_pct"])
        max_dd = float(best["max_drawdown_pct"])
        trades = int(best["total_trades"])
        pf = float(best["profit_factor"])
        active_strats = [str(s).replace("_", " ").title() for s in res.get("active_strategies") or []]
        in_pos = bool(best.get("in_position_now"))

        if sharpe >= 0.55 and ret > 5.0 and (win_rate >= 48.0 or pf >= 1.35):
            direction = "BULLISH"
            conf = min(0.84, 0.54 + min(0.20, sharpe * 0.12) + (0.08 if in_pos else 0.0))
        elif sharpe <= -0.25 and ret < -5.0:
            direction = "BEARISH"
            conf = min(0.78, 0.52 + min(0.18, abs(sharpe) * 0.12))
        else:
            direction = "NEUTRAL"
            conf = 0.50

        signals = [
            f"Best: {strat_label} ({ret:+.1f}% vs B&H {bh:+.1f}%)",
            f"Win Rate {win_rate:.0f}% · Sharpe {sharpe:.2f} ({trades} trades)",
            f"Max DD {max_dd:.1f}% · PF {pf:.2f}",
        ]
        risks: list[str] = []
        if abs(max_dd) >= 22.0:
            risks.append(f"Deep historical drawdown ({max_dd:.1f}%)")
        if trades >= 3 and win_rate < 42.0:
            risks.append(f"Low historical win rate ({win_rate:.0f}%)")
        if not in_pos and direction == "BULLISH":
            risks.append(f"{strat_label} is currently flat (waiting for entry trigger)")

        active_note = (
            f" Active live entry signal in: {', '.join(active_strats)}."
            if active_strats
            else " No strategy currently triggered on the latest bar."
        )
        strat_count = len(res.get("strategy_breakdown") or []) or 9
        summary = (
            f"2Y cost-aware backtest across {strat_count} strategies identifies {strat_label} as strongest "
            f"({ret:+.1f}% return vs {bh:+.1f}% buy-and-hold, Sharpe {sharpe:.2f}, "
            f"Win Rate {win_rate:.0f}% over {trades} trades, Max DD {max_dd:.1f}%).{active_note}"
        )

        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=summary,
            direction=direction,
            confidence=round(conf, 4),
            signals=signals,
            risks=risks,
            supporting_data=res,
        )


class CompetitorBenchmarkAgent(BaseAgent):
    """Dedicated Competitor Standing Agent benchmarking the stock against its live industry peers."""

    name = "CompetitorBenchmarkAgent"
    role = "Competitor standing & peer relative-strength benchmark"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.intelligence.sector_peers import get_sector_peers_telemetry

        fund = ctx.fundamentals or {}
        sector = str(fund.get("sector") or "Equities")
        industry = str(fund.get("industry") or "")
        try:
            peer_data = await asyncio.wait_for(
                get_sector_peers_telemetry(ctx.symbol, ctx.region, sector, industry),
                timeout=12.0,
            )
        except Exception:
            peer_data = {"available": False, "peers": []}

        if not peer_data.get("available"):
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=f"Direct competitor peer data is currently limited for {ctx.canonical_name} ({sector}).",
                direction="NEUTRAL",
                confidence=0.35,
                limitations=["peer_cohort_unavailable"],
            )

        alpha_20 = peer_data.get("alpha_vs_peers_20d_pct")
        alpha_60 = peer_data.get("alpha_vs_peers_60d_pct")
        peer_rank = peer_data.get("peer_rank_20d")
        peer_cnt = int(peer_data.get("peer_count") or 0)
        top_peer = peer_data.get("top_peer")
        pct_20 = peer_data.get("industry_percentile_20d")

        ref_alpha = float(alpha_60) if isinstance(alpha_60, (int, float)) else (float(alpha_20) if isinstance(alpha_20, (int, float)) else 0.0)
        if ref_alpha >= 4.0:
            direction = "BULLISH"
            stance_word = "outperforming"
        elif ref_alpha <= -4.0:
            direction = "BEARISH"
            stance_word = "lagging behind"
        else:
            direction = "NEUTRAL"
            stance_word = "tracking in line with"

        conf = round(min(0.86, max(0.48, 0.52 + abs(ref_alpha) * 0.015)), 3)
        rank_phrase = f" (ranked {peer_rank}" + (f", {pct_20:.0f}th percentile" if isinstance(pct_20, (int, float)) else "") + ")" if peer_rank else ""
        leader_phrase = f" Top rival in this group is {top_peer}." if top_peer and top_peer != ctx.symbol else ""
        signals = [
            f"Peer Rank: {peer_rank or 'N/A'} ({peer_cnt} rivals)",
            f"Alpha vs Peers (20D): {float(alpha_20):+.1f}%" if isinstance(alpha_20, (int, float)) else "Alpha vs Peers: N/A",
        ]
        if top_peer:
            signals.append(f"Top Competitor: {top_peer}")

        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"{ctx.canonical_name} is {stance_word} its {sector} competitors by {ref_alpha:+.1f}% "
                f"across {peer_cnt} peers{rank_phrase}.{leader_phrase}"
            ),
            direction=direction,
            confidence=conf,
            signals=signals,
            supporting_data=peer_data,
        )


class QuantHedgeFundAgent(BaseAgent):
    """9th Specialist: Markov 3x3 + Causal Forward-HMM + Statistical Jump Model + 5-Pod Carver Factory."""

    name = "QuantHedgeFundAgent"
    role = "Markov/HMM/Jump regime odds & 5-Pod Carver institutional quant stack"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.quant.markov_regime import analyze_markov_regime
        from app.services.quant.pod_engine import evaluate_institutional_pods

        ohlcv = ctx.market_snapshot.get("_ohlcv") or {}
        closes = ohlcv.get("closes") or []
        volumes = ohlcv.get("volumes") or []
        if len(closes) < 65:
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary="Quantitative regime & 5-pod hedge fund model requires at least 65 daily OHLCV bars.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=["insufficient_ohlcv_for_quant"],
            )

        is_in = ctx.symbol.strip().upper().endswith((".NS", ".BO"))
        mk = analyze_markov_regime(
            ctx.symbol,
            closes,
            mode="vol_normalized",
            cost_bps=25.0 if is_in else 10.0,
        )
        pods = (
            evaluate_institutional_pods(
                ctx.symbol,
                closes,
                volumes if len(volumes) == len(closes) else None,
                fundamentals=ctx.fundamentals,
            )
            if len(closes) >= 100
            else {"available": False}
        )

        if not mk.get("available"):
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary="Quantitative Markov/HMM model unavailable for this price history.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=["markov_unavailable"],
            )

        cs = mk["current_state"]
        consensus = str(cs.get("consensus") or "SIDEWAYS_OR_TRANSITION")
        next_odds = mk["next_day_odds_pct"]
        bull_pct = float(next_odds.get("BULL") or 33.3)
        bear_pct = float(next_odds.get("BEAR") or 33.3)
        mk_sig = float((mk.get("signals") or {}).get("markov_signal_1d") or 0.0)
        stick = float(mk.get("current_stickiness_pct") or 50.0)
        agree = float(cs.get("agreement_score") or 0.5)

        pod_verdict = "NEUTRAL"
        carver_f = round(mk_sig * 20.0, 1)
        bull_pods = 0
        tot_pods = 0
        comb_sr = 0.0
        comb_dd = 0.0
        if pods.get("available"):
            pc = pods["pod_consensus"]
            pod_verdict = str(pc.get("verdict") or "NEUTRAL")
            carver_f = float(pods.get("combined_carver_forecast") or 0.0)
            bull_pods = int(pc.get("bullish_pods") or 0)
            tot_pods = int(pc.get("total_pods") or 5)
            cm = pods["combined_portfolio_metrics"]
            comb_sr = float(cm.get("sharpe") or 0.0)
            comb_dd = float(cm.get("max_drawdown_pct") or 0.0)

        # Combine Markov/HMM/Jump consensus with 5-Pod Carver forecast
        quant_score = 0.55 * mk_sig + 0.45 * max(-1.0, min(1.0, carver_f / 20.0))
        if consensus == "CONSENSUS_BULL" or (quant_score >= 0.22 and pod_verdict == "BULLISH"):
            direction: AgentDirection = "BULLISH"
        elif consensus == "CONSENSUS_BEAR" or (quant_score <= -0.22 and pod_verdict == "BEARISH"):
            direction = "BEARISH"
        elif quant_score >= 0.28:
            direction = "BULLISH"
        elif quant_score <= -0.28:
            direction = "BEARISH"
        else:
            direction = "NEUTRAL"

        conf = round(
            min(0.88, max(0.45, 0.48 + 0.22 * agree + 0.18 * abs(quant_score))),
            3,
        )

        signals = [
            f"Next-Day Odds: {bull_pct:.0f}% Bull · {bear_pct:.0f}% Bear ({stick:.0f}% Sticky)",
            f"3-Model Regime: {consensus.replace('_', ' ')}",
        ]
        if pods.get("available"):
            signals.append(f"5-Pod Stack: {bull_pods}/{tot_pods} Bullish · Carver {carver_f:+.1f}/20")
            signals.append(f"Walk-Forward 5-Pod: Sharpe {comb_sr:.2f} · Max DD {comb_dd:.1f}%")

        risks: list[str] = []
        if consensus in ("CONSENSUS_BEAR", "LEAN_BEAR"):
            risks.append(f"Regime models warn of bear persistence ({bear_pct:.0f}% next-day bear odds).")
        elif agree < 0.6:
            risks.append("Regime transition detected - Observable Markov, HMM, and Jump Model are split.")

        pod_phrase = (
            f" Across our 5-Pod Hedge Fund Stack, {bull_pods}/{tot_pods} pods are bullish "
            f"(Carver forecast {carver_f:+.1f}/20, OOS Sharpe {comb_sr:.2f}, Max DD {comb_dd:.1f}%)."
            if pods.get("available")
            else ""
        )
        summary = (
            f"{mk.get('plain_english_summary', '')}{pod_phrase}"
        ).strip()

        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=summary,
            direction=direction,
            confidence=conf,
            signals=signals[:5],
            risks=risks[:2],
            supporting_data={
                "markov_consensus": consensus,
                "agreement_score": agree,
                "next_day_odds_pct": next_odds,
                "stickiness_pct": stick,
                "markov_signal_1d": mk_sig,
                "carver_forecast": carver_f,
                "bullish_pods": bull_pods,
                "total_pods": tot_pods,
                "pod_sharpe": comb_sr,
                "pod_max_dd_pct": comb_dd,
                "observable_state": cs.get("observable"),
                "hmm_forward_state": cs.get("hmm_forward"),
                "jump_model_state": cs.get("jump_model"),
            },
        )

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
    role = "Institutional market structure, MTF stage, volume & derivatives"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.quant.technical_structure import analyze_technical_structure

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

        p = float(price)
        ind = dict(m.get("indicators") or {})
        deriv = ctx.derivatives or {}
        ohlcv = m.get("_ohlcv") if isinstance(m.get("_ohlcv"), dict) else {}
        closes = list(ohlcv.get("closes") or m.get("_closes") or [])
        highs = list(ohlcv.get("highs") or closes)
        lows = list(ohlcv.get("lows") or closes)
        volumes = list(ohlcv.get("volumes") or [])

        if len(closes) >= 15:
            ts = analyze_technical_structure(
                price=p,
                highs=highs,
                lows=lows,
                closes=closes,
                volumes=volumes,
                indicators=ind,
                derivatives=deriv,
            )
            score = float(ts["composite_score"])
            direction = _direction_from_score(score, threshold=0.16)
            confidence = round(min(0.90, max(0.42, 0.48 + abs(score) * 0.44)), 3)

            stage_human = {
                "STAGE_1_BASE": "Weekly Stage 1 (Basing)",
                "STAGE_2_MARKUP": "Weekly Stage 2 (Advancing Uptrend)",
                "STAGE_3_DISTRIBUTION": "Weekly Stage 3 (Topping/Distribution)",
                "STAGE_4_MARKDOWN": "Weekly Stage 4 (Declining Downtrend)",
            }.get(ts["weinstein_stage"], ts["weinstein_stage"])

            struct_human = {
                "UPTREND_HH_HL": "Higher Highs & Higher Lows",
                "DOWNTREND_LH_LL": "Lower Highs & Lower Lows",
                "BOS_BULLISH": "Bullish Break of Structure",
                "BOS_BEARISH": "Bearish Break of Structure",
                "RANGE_CONSOLIDATION": "Sideways Consolidation",
            }.get(ts["market_structure"], ts["market_structure"])

            sup_zones = ts.get("support_zones") or []
            res_zones = ts.get("resistance_zones") or []
            sup_text = (
                f"{sup_zones[0]['low']:,.2f}-{sup_zones[0]['high']:,.2f}"
                if sup_zones
                else "N/A"
            )
            res_text = (
                f"{res_zones[0]['low']:,.2f}-{res_zones[0]['high']:,.2f}"
                if res_zones
                else "N/A"
            )
            avwap_note = (
                f" Anchored VWAP (52W low) sits at {ts['anchored_vwap_52w_low']:,.2f}."
                if ts.get("anchored_vwap_52w_low") is not None
                else ""
            )
            vcp_note = " Volatility Contraction (VCP) coil detected." if ts.get("vcp_coil") else ""

            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"{stage_human} with {struct_human} on the daily chart. "
                    f"Demand zone near {sup_text}, supply zone near {res_text}, "
                    f"and thesis invalidation below {ts['invalidation_price']:,.2f} "
                    f"(Zone R:R {ts['zone_rr_ratio']:.2f}x).{avwap_note}{vcp_note}"
                ),
                direction=direction,
                confidence=confidence,
                signals=ts["signals"][:8],
                risks=ts["risks"][:4],
                supporting_data={
                    "composite_score": ts["composite_score"],
                    "pillar_scores": ts["pillar_scores"],
                    "weinstein_stage": ts["weinstein_stage"],
                    "market_structure": ts["market_structure"],
                    "mtf_alignment": ts["mtf_alignment"],
                    "sma_30w": ts["sma_30w"],
                    "support_zones": sup_zones,
                    "resistance_zones": res_zones,
                    "clv_3d": ts["clv_3d"],
                    "rvol": ts["rvol"],
                    "obv_trend": ts["obv_trend"],
                    "anchored_vwap_52w_high": ts["anchored_vwap_52w_high"],
                    "anchored_vwap_52w_low": ts["anchored_vwap_52w_low"],
                    "rsi": ts["rsi"],
                    "rsi_regime_interpretation": ts["rsi_regime_interpretation"],
                    "pct_from_52w_high": ts["pct_from_52w_high"],
                    "kaufman_er": ts["kaufman_er"],
                    "vcp_coil": ts["vcp_coil"],
                    "invalidation_price": ts["invalidation_price"],
                    "stop_distance_atr": ts["stop_distance_atr"],
                    "zone_rr_ratio": ts["zone_rr_ratio"],
                    "amihud_illiq_flag": ts["amihud_illiq_flag"],
                    "ma20": m.get("ma20"),
                    "ma50": m.get("ma50"),
                    "ma200": m.get("ma200"),
                    "support": [z["mid"] for z in sup_zones],
                    "resistance": [z["mid"] for z in res_zones],
                    "derivatives": deriv,
                },
            )

        # Fallback if fewer than 15 bars exist
        votes = 0.0
        signals: list[str] = []
        risks: list[str] = []
        for ma_key in ("ma20", "ma50", "ma200"):
            val = m.get(ma_key)
            if isinstance(val, (int, float)):
                if p > float(val):
                    votes += 0.24
                    signals.append(f"Price above {ma_key.upper()} ({float(val):.2f})")
                else:
                    votes -= 0.24
                    signals.append(f"Price below {ma_key.upper()} ({float(val):.2f})")
        direction = _direction_from_score(votes, threshold=0.2)
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=f"Price trend is {direction.lower()} based on limited price history.",
            direction=direction,
            confidence=round(min(0.70, max(0.40, 0.45 + abs(votes) * 0.3)), 3),
            signals=signals[:6],
            risks=risks[:3],
            supporting_data={
                "rsi": m.get("rsi"),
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
    role = "Probabilistic return cone (P10/P50/P90), HAR-RV vol & fundamental drift"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.quant.probabilistic_forecast import run_probabilistic_forecast

        fc = dict(ctx.forecast or {})
        m = ctx.market_snapshot or {}
        price = m.get("price")
        closes = list(m.get("_closes") or [])

        pf: dict[str, Any] = {}
        if price is not None and len(closes) >= 30:
            pf = run_probabilistic_forecast(
                price=float(price),
                closes=closes,
                horizon=ctx.horizon,
                fundamentals=ctx.fundamentals,
                macro_regime=ctx.macro_regime,
            )

        if pf.get("available"):
            q = pf["quantiles"]
            prob_up = float(pf["prob_up"])
            skew = float(pf["payoff_skew_ratio"])
            base_ret = float(pf["expected_return_pct"])
            direction: AgentDirection = (
                "BULLISH" if (prob_up >= 0.56 and base_ret >= 1.0)
                else "BEARISH" if (prob_up <= 0.44 and base_ret <= -1.0)
                else "NEUTRAL"
            )
            signals = [
                f"Scenario Cone ({pf['horizon_days']}d): Bear {q['p10_price']:,.2f} ({q['p10_return_pct']:+.1f}%) | Base {q['p50_price']:,.2f} ({q['p50_return_pct']:+.1f}%) | Bull {q['p90_price']:,.2f} ({q['p90_return_pct']:+.1f}%)",
                f"Probability of Gain: {prob_up * 100:.0f}% · Upside/Downside Skew: {skew:.2f}x",
                f"HAR-RV Volatility: {pf['har_rv_annual_vol_pct']:.1f}% ann ({pf['vol_regime'].replace('_', ' ').title()})",
                f"4-Family Ensemble Agreement: {pf['model_agreement']} · OOS MASE: {pf['mase_vs_random_walk']:.2f}",
            ]
            risks: list[str] = []
            if pf["mase_vs_random_walk"] > 1.05:
                risks.append(
                    f"Noisy price regime (MASE {pf['mase_vs_random_walk']:.2f} > 1.05) - confidence capped honestly"
                )
            if pf["downside_tail_multiplier"] > 1.05:
                risks.append("Regime-conditioned fat-tail risk: downside P10 cone widened for elevated volatility")
            if skew < 0.85:
                risks.append(f"Unfavorable payoff skew ({skew:.2f}x upside vs downside)")

            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"{pf['horizon'].title()} ({pf['horizon_days']}d) probabilistic cone projects "
                    f"Base {q['p50_price']:,.2f} ({q['p50_return_pct']:+.1f}%), "
                    f"Bear {q['p10_price']:,.2f} ({q['p10_return_pct']:+.1f}%), "
                    f"Bull {q['p90_price']:,.2f} ({q['p90_return_pct']:+.1f}%) "
                    f"with {prob_up * 100:.0f}% probability of gain and {skew:.2f}x payoff skew."
                ),
                direction=direction,
                confidence=float(pf["confidence"]),
                signals=signals,
                risks=risks[:3],
                supporting_data={
                    **fc,
                    **pf,
                    "expected_return": round(base_ret / 100.0, 4),
                    "direction": direction,
                },
            )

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
    role = "Institutional fundamentals, Piotroski F-Score & forensic accounting"
    prompt_name = "fundamental_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.quant.fundamental_forensics import analyze_fundamental_forensics
        from app.services.rag.ta_playbook import retrieve_ta_playbook_rules

        f = ctx.fundamentals or {}
        ff = analyze_fundamental_forensics(f, region=ctx.region) if f else None

        def fallback() -> AgentReport:
            if not f or ff is None or (not ff["signals"] and not ff["risks"] and not f.get("market_cap")):
                return AgentReport(
                    agent=self.name,
                    role=self.role,
                    summary="Structured fundamentals unavailable.",
                    direction="UNAVAILABLE",
                    confidence=0.0,
                    limitations=["missing_fundamentals"],
                )

            score = float(ff["composite_score"])
            direction = _direction_from_score(score, threshold=0.18)
            conf = round(min(0.88, max(0.42, 0.46 + abs(score) * 0.44)), 3)

            ftags: list[str] = ["fund_value", "fund_moat"]
            if ff["piotroski_f_score"] >= 7:
                ftags.append("fund_roe_high")
            if ff["valuation_verdict"] == "EXPENSIVE":
                ftags.append("pe_high")
            elif ff["valuation_verdict"] == "ATTRACTIVE":
                ftags.append("pe_low")
            if ff["distress_gate_triggered"]:
                ftags.append("debt_high")
            fund_rules = retrieve_ta_playbook_rules(ftags, top_k=2)

            flag_note = (
                f" Forensic flags: {', '.join(ff['forensic_flags'][:2])}."
                if ff["forensic_flags"]
                else " Clean forensic screen."
            )
            spread_note = (
                f" ROIC-WACC spread {ff['roic_wacc_spread_pct']:+.1f}%."
                if ff["roic_wacc_spread_pct"] is not None
                else ""
            )
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"{ctx.canonical_name} earns Quality Grade {ff['quality_grade']} "
                    f"(Piotroski F-Score {ff['piotroski_f_score']}/9) with "
                    f"{ff['valuation_verdict'].lower()} valuation.{spread_note}{flag_note}"
                ),
                direction=direction,
                confidence=conf,
                signals=ff["signals"][:8],
                risks=ff["risks"][:4],
                supporting_data={
                    **f,
                    "fundamental_score_raw": score,
                    "quality_grade": ff["quality_grade"],
                    "valuation_verdict": ff["valuation_verdict"],
                    "piotroski_f_score": ff["piotroski_f_score"],
                    "roic_wacc_spread_pct": ff["roic_wacc_spread_pct"],
                    "cash_conversion_ratio": ff["cash_conversion_ratio"],
                    "earnings_yield_pct": ff["earnings_yield_pct"],
                    "fcf_yield_pct": ff["fcf_yield_pct"],
                    "peg_ratio": ff["peg_ratio"],
                    "forensic_flags": ff["forensic_flags"],
                    "pillar_scores": ff["pillar_scores"],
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
        enriched_fund = {**f, "_forensic_summary": ff} if ff else f
        return await self._synthesize_or_fallback(
            ctx,
            prompt_inputs={
                "symbol": ctx.symbol,
                "company": ctx.canonical_name,
                "currency": currency_label,
                "horizon": ctx.horizon,
                "fundamentals": json.dumps(enriched_fund, default=str)[:1800],
                "events": json.dumps(ctx.events[:4], default=str)[:600],
                "evidence": ctx.evidence_context_block(3),
            },
            fallback=fallback,
        )


class NewsAnalysisAgent(BaseAgent):
    name = "NewsAnalysisAgent"
    role = "10-year qualitative news, filings, entity salience & governance intelligence"
    prompt_name = "news_agent"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.research.qualitative_intelligence import (
            analyze_qualitative_intelligence,
        )

        cal = ctx.market_snapshot.get("calendar")
        cal_dict = cal if isinstance(cal, dict) else {}
        next_earnings = cal_dict.get("next_earnings_date")
        days_to_earnings = cal_dict.get("days_until_earnings")

        qi = analyze_qualitative_intelligence(
            list(ctx.evidence or []),
            symbol=ctx.symbol,
            canonical_name=ctx.canonical_name,
        )
        avg_pol = float(qi["composite_score"])
        pos_n = int(qi["positive"])
        neg_n = int(qi["negative"])
        neu_n = int(qi["neutral"])
        source_breadth = int(qi["source_breadth"])
        canonical_n = int(qi["canonical_count"])
        dropped_n = int(qi["passing_mentions_dropped"])
        reprints_n = int(qi["reprints_collapsed"])
        arc = str(qi["corporate_arc"])
        gov_flags = list(qi["governance_red_flags"])
        strat_cats = list(qi["strategic_catalysts"])

        def fallback() -> AgentReport:
            if not ctx.evidence or canonical_n == 0:
                return AgentReport(
                    agent=self.name,
                    role=self.role,
                    summary=(
                        f"Insufficient primary-subject company news met entity salience thresholds "
                        f"({dropped_n} passing mention(s) filtered out)."
                    ),
                    direction="UNAVAILABLE",
                    confidence=0.0,
                    limitations=["insufficient_primary_subject_news"],
                )

            if avg_pol >= 0.10 or (pos_n >= 2 and pos_n > neg_n and not qi["governance_gate_triggered"]):
                direction: AgentDirection = "BULLISH"
            elif avg_pol <= -0.10 or qi["governance_gate_triggered"] or (neg_n >= 2 and neg_n > pos_n):
                direction = "BEARISH"
            else:
                direction = "NEUTRAL"

            base_conf = ctx.evidence_gate.score if ctx.evidence_gate else 0.45
            polarity_boost = min(0.24, abs(avg_pol) * 0.65)
            conf = round(min(0.88, max(0.40, base_conf + polarity_boost)), 3)

            signals: list[str] = [
                f"Corporate Arc: {arc.replace('_', ' ').title()} ({pos_n} pos · {neu_n} neu · {neg_n} neg, score {avg_pol:+.2f})",
                f"Signal Hygiene: {canonical_n} novel primary stories ({dropped_n} passing mentions dropped, {reprints_n} reprints collapsed)",
            ]
            for c_item in strat_cats[:3]:
                signals.append(f"Catalyst: {c_item}")

            risks: list[str] = []
            for gf in gov_flags[:3]:
                risks.append(f"Governance/Litigious Alert: {gf}")
            if next_earnings:
                if isinstance(days_to_earnings, int) and 0 <= days_to_earnings <= 14:
                    signals.append(f"Upcoming Earnings: {next_earnings} ({days_to_earnings}d)")
                    if days_to_earnings <= 10:
                        risks.append(
                            f"Earnings scheduled in {days_to_earnings} day(s) ({next_earnings}) - elevated event gap risk."
                        )
                else:
                    signals.append(f"Next Earnings: {next_earnings}")

            span_phrase = (
                f" across ~{qi['span_years']:.1f} year(s)"
                if qi["span_years"] >= 0.5
                else ""
            )
            gov_note = (
                f" Governance/regulatory alert flagged ({len(gov_flags)} item(s))."
                if gov_flags
                else " No major regulatory or governance red flags detected."
            )
            return AgentReport(
                agent=self.name,
                role=self.role,
                summary=(
                    f"Analyzed {canonical_n} novel primary-subject story(ies) from {source_breadth} source(s)"
                    f"{span_phrase} (filtered out {dropped_n} passing mentions & {reprints_n} reprints). "
                    f"Corporate narrative: {arc.replace('_', ' ').lower()}.{gov_note}"
                ),
                direction=direction,
                confidence=conf,
                signals=signals[:7],
                risks=risks[:4],
                supporting_data={
                    "evidence_count": len(ctx.evidence),
                    "canonical_count": canonical_n,
                    "passing_mentions_dropped": dropped_n,
                    "reprints_collapsed": reprints_n,
                    "source_breadth": source_breadth,
                    "corporate_arc": arc,
                    "horizon_buckets": qi["horizon_buckets"],
                    "span_years": qi["span_years"],
                    "sentiment_score": avg_pol,
                    "positive": pos_n,
                    "neutral": neu_n,
                    "negative": neg_n,
                    "governance_gate_triggered": qi["governance_gate_triggered"],
                    "governance_red_flags": gov_flags,
                    "strategic_catalysts": strat_cats,
                    "next_earnings_date": next_earnings,
                    "days_until_earnings": days_to_earnings,
                    "event_timeline": [
                        {
                            "headline": str(st.get("title") or "")[:180],
                            "date": str(st.get("published_at") or st.get("date") or ""),
                            "source": str(st.get("source") or "News"),
                            "bucket": str(st.get("bucket") or ""),
                            "polarity": str(st.get("polarity") or ""),
                            "citation_id": str(st.get("citation_id") or ""),
                        }
                        for st in (qi.get("curated_stories") or [])[:30]
                        if isinstance(st, dict) and st.get("title")
                    ],
                },
                evidence_ids=[c.citation_id for c in ctx.citations[:6]],
            )

        if not ctx.evidence or canonical_n == 0:
            return fallback()
        headlines = "\n".join(
            f"- [{st['bucket'].replace('_', '-')}] [{st['source']}] {st['title'][:110]}"
            for st in qi["curated_stories"][:14]
        )
        sentiment_meta = (
            f"total_articles={len(ctx.evidence)} across {source_breadth} sources; "
            f"canonical={canonical_n}, passing_dropped={dropped_n}, reprints_collapsed={reprints_n}; "
            f"weighted_polarity={avg_pol:+.2f} (pos={pos_n}, neu={neu_n}, neg={neg_n}); "
            f"arc={arc}; catalysts={', '.join(strat_cats[:4]) or 'general'}; "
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
    role = "Classical chart geometry, kernel patterns, candlesticks & TA Playbook RAG"

    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        from app.services.quant.chart_patterns import analyze_chart_patterns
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
        if not bars and isinstance(m.get("_ohlcv"), dict):
            ohlcv = m["_ohlcv"]
            cs = list(ohlcv.get("closes") or [])
            hs = list(ohlcv.get("highs") or cs)
            ls = list(ohlcv.get("lows") or cs)
            vs = list(ohlcv.get("volumes") or [0.0] * len(cs))
            bars = [
                {"open": cs[i], "high": hs[i], "low": ls[i], "close": cs[i], "volume": vs[i]}
                for i in range(len(cs))
            ]

        cp = analyze_chart_patterns(price=p, bars=bars, indicators=ind)
        score = float(cp["score"])
        direction = _direction_from_score(score, threshold=0.16)
        confidence = round(min(0.90, max(0.42, 0.48 + abs(score) * 0.44)), 3)

        playbook_hits = retrieve_ta_playbook_rules(cp["playbook_tags"], top_k=3)
        signals = list(cp["signals"])
        playbook_note = ""
        if playbook_hits:
            top_rule = playbook_hits[0]
            playbook_note = f" Playbook ({top_rule['citation']}): {top_rule['topic']}."
            signals.append(f"RAG Playbook: {top_rule['topic']} ({top_rule['citation'].split(' (')[0]})")

        dedup_ind = list(dict.fromkeys(cp["selected_indicators"]))[:5] or ["bollinger", "donchian", "supertrend"]
        primary = cp.get("primary_pattern")
        if primary:
            summary = (
                f"Primary geometry: {primary['name']} ({primary['status'].replace('_', ' ').title()}), "
                f"trigger near {primary['trigger_price']:,.2f}, measured-move target {primary['measured_move_target']:,.2f}, "
                f"invalidation {primary['invalidation_price']:,.2f} "
                f"(Bulkowski base fail rate ~{primary['bulkowski_failure_rate_pct']}%).{playbook_note}"
            )
        elif cp["detected_patterns"]:
            summary = (
                f"Chartist reading is {direction.lower()} with {', '.join(cp['detected_patterns'][:3])}. "
                f"Active overlays: {', '.join(i.upper() for i in dedup_ind)}.{playbook_note}"
            )
        else:
            summary = (
                f"No high-conviction classical chart pattern or context-gated reversal candle detected "
                f"(avoiding forced trades in mid-range chop).{playbook_note}"
            )

        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=summary,
            direction=direction,
            confidence=confidence,
            signals=signals[:8],
            risks=cp["risks"][:4],
            supporting_data={
                "recommended_indicators": dedup_ind,
                "detected_patterns": cp["detected_patterns"],
                "macro_patterns": cp["macro_patterns"],
                "candlestick_patterns": cp["candlestick_patterns"],
                "primary_pattern": primary,
                "squeeze_active": cp["squeeze_active"],
                "trend_verdict": direction,
                "bb_width": ind.get("BB_WIDTH"),
                "bb_percent": ind.get("BB_PERCENT"),
                "supertrend": ind.get("SUPERTREND"),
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

        # Layer 1: Institutional Dalio 4-Quadrant + Murphy Intermarket + Stovall Sector Fit + De Kempenaer RRG
        from app.services.quant.macro_sector_engine import analyze_macro_and_sector

        alpha_p20_val = (
            float(peer_data["alpha_vs_peers_20d_pct"])
            if peer_data.get("available")
            and isinstance(peer_data.get("alpha_vs_peers_20d_pct"), (int, float))
            else None
        )
        ms = analyze_macro_and_sector(
            region=ctx.region,
            sector=sector,
            industry=industry,
            macro_regime=reg,
            closes=closes,
            alpha_vs_peers_20d_pct=alpha_p20_val,
        )
        score = float(ms["composite_score"])
        macro_risks = list(ms["risks"])
        macro_fx_note = f"Dalio Quadrant: {ms['dalio_quadrant'].replace('_', ' ').title()} ({ms['sector_cycle_fit'].title()} for {sector}); RRG: {ms['rrg_quadrant']}."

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

        signals = list(ms["signals"]) + [f"Regime: {regime_label}", f"Sector: {sector}"]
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

        dedup_signals = list(dict.fromkeys(signals))[:8]
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=" ".join(summary_parts),
            direction=direction,
            confidence=conf,
            signals=dedup_signals,
            risks=macro_risks[:3],
            supporting_data={
                "regime": regime_label,
                "dalio_quadrant": ms["dalio_quadrant"],
                "sector_cycle_fit": ms["sector_cycle_fit"],
                "rrg_quadrant": ms["rrg_quadrant"],
                "rs_ratio": ms["rs_ratio"],
                "rs_momentum": ms["rs_momentum"],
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
            dte_raw = ctx.fundamentals.get("debt_to_equity")
            fund_src = str(ctx.fundamentals.get("source") or "").lower()
            if isinstance(dte_raw, (int, float)):
                # Yahoo Finance reports debtToEquity as a percentage (e.g. 2.97 = 0.0297x)
                dte_ratio = dte_raw / 100.0 if (fund_src == "yfinance" and dte_raw > 1.5) else (dte_raw / 100.0 if dte_raw > 10.0 else dte_raw)
                if dte_ratio >= 1.5:
                    risks.append(f"Elevated leverage (debt/equity {dte_ratio:.2f}x).")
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

        strat_count = len(res.get("strategy_breakdown") or []) or 9
        # Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio (DSR) multiple-testing guard
        dsr_prob = 0.50
        try:
            import math
            n_trials = max(2, strat_count)
            n_bars = max(40, len(closes))
            # Expected max Sharpe under null across n_trials independent strategies
            sr_star = math.sqrt(2.0 * math.log(n_trials)) / math.sqrt(max(1.0, n_bars / 252.0))
            se_sr = math.sqrt((1.0 + 0.5 * (sharpe ** 2)) / max(1.0, n_bars / 252.0))
            z_dsr = (sharpe - sr_star * 0.5) / max(1e-6, se_sr)
            dsr_prob = round(0.5 * (1.0 + math.erf(z_dsr / math.sqrt(2.0))), 3)
        except Exception:
            dsr_prob = 0.50

        res["deflated_sharpe_prob"] = dsr_prob
        if sharpe > 0.5 and dsr_prob < 0.45:
            risks.append(f"Multiple-testing caution across {strat_count} strategies (DSR {dsr_prob * 100:.0f}%)")
            conf = min(conf, 0.62)
        elif dsr_prob >= 0.70 and direction == "BULLISH":
            signals.append(f"Overfitting Gate Passed (DSR {dsr_prob * 100:.0f}% across {strat_count} presets)")

        active_note = (
            f" Active live entry signal in: {', '.join(active_strats)}."
            if active_strats
            else " No strategy currently triggered on the latest bar."
        )
        summary = (
            f"2Y cost-aware backtest across {strat_count} strategies identifies {strat_label} as strongest "
            f"({ret:+.1f}% return vs {bh:+.1f}% buy-and-hold, Sharpe {sharpe:.2f}, DSR {dsr_prob * 100:.0f}%, "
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

        from app.services.quant.peer_benchmark_engine import analyze_peer_standing

        ps = analyze_peer_standing(target_fundamentals=fund, peer_data=peer_data)
        comp_score = float(ps["composite_score"])
        archetype = str(ps["competitive_archetype"])
        alpha_20 = peer_data.get("alpha_vs_peers_20d_pct")
        alpha_60 = peer_data.get("alpha_vs_peers_60d_pct")
        peer_rank = peer_data.get("peer_rank_20d")
        peer_cnt = int(peer_data.get("peer_count") or 0)
        top_peer = peer_data.get("top_peer")
        pct_20 = peer_data.get("industry_percentile_20d")

        ref_alpha = float(alpha_60) if isinstance(alpha_60, (int, float)) else (float(alpha_20) if isinstance(alpha_20, (int, float)) else 0.0)
        direction = _direction_from_score(comp_score, threshold=0.18)
        conf = round(min(0.88, max(0.48, 0.52 + abs(comp_score) * 0.36)), 3)
        rank_phrase = f" (ranked {peer_rank}" + (f", {pct_20:.0f}th percentile" if isinstance(pct_20, (int, float)) else "") + ")" if peer_rank else ""
        leader_phrase = f" Top rival in this group is {top_peer}." if top_peer and top_peer != ctx.symbol else ""
        signals = [
            f"Competitive Archetype: {archetype.replace('_', ' ').title()}",
            f"Peer Rank: {peer_rank or 'N/A'} ({peer_cnt} rivals)",
            f"Alpha vs Peers: {ref_alpha:+.1f}%",
            *ps["where_better"][:3],
        ]
        if top_peer:
            signals.append(f"Top Competitor: {top_peer}")

        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=(
                f"{ctx.canonical_name} stands as a {archetype.replace('_', ' ').lower()} among {peer_cnt} {sector} rivals"
                f"{rank_phrase}, with {ref_alpha:+.1f}% relative alpha.{leader_phrase}"
            ),
            direction=direction,
            confidence=conf,
            signals=signals[:7],
            risks=ps["where_lacks"][:4],
            supporting_data={
                **peer_data,
                **ps,
            },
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

        # Almgren-Chriss Self-Tuning Execution & Parameter Selector (auto-picks VWAP/TWAP, slices, stops & Kelly size)
        from app.services.quant.self_tuning_execution import (
            select_optimal_quant_parameters,
        )

        auto_exec = select_optimal_quant_parameters(
            closes=closes,
            volumes=volumes if len(volumes) == len(closes) else None,
            markov_consensus=consensus,
            carver_forecast=carver_f,
        )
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
            f"3-Model Regime: {consensus.replace('_', ' ')} · Hurst {auto_exec['hurst_exponent']:.2f} ({auto_exec['hurst_regime'].replace('_', ' ').title()})",
            f"Auto-Execution: {auto_exec['execution_algo']} ({auto_exec['slices']} slices) · VWAP {auto_exec['vwap_window_days']}d · Stop {auto_exec['stop_atr_multiplier']}x ATR · Kelly {auto_exec['kelly_position_size_pct']}%",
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
        exec_phrase = (
            f" Auto-selected execution: {auto_exec['execution_algo']} ({auto_exec['slices']} slices, "
            f"{auto_exec['vwap_window_days']}d VWAP, {auto_exec['stop_atr_multiplier']}x ATR stop, "
            f"{auto_exec['kelly_position_size_pct']}% Kelly size)."
        )
        summary = (
            f"{mk.get('plain_english_summary', '')}{pod_phrase}{exec_phrase}"
        ).strip()

        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=summary,
            direction=direction,
            confidence=conf,
            signals=signals[:6],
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
                "hurst_exponent": auto_exec["hurst_exponent"],
                "hurst_regime": auto_exec["hurst_regime"],
                "auto_execution_plan": auto_exec,
            },
        )

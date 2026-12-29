"""Deterministic Phase 10 Decision Engine.

Synthesizes structured specialist agent reports, quantitative market/signal
scores, and EvidenceGate outcomes into an explainable DecisionEngineOutput
without letting LLM prose override quantitative or evidence rules.
"""

from __future__ import annotations

from typing import Literal

from app.domain.schemas.agents import AgentReport, DecisionEngineOutput
from app.services.research.evidence_gate import EvidenceGateResult
from app.services.research.signal import SignalResult

_DIRECTION_TO_SIGN: dict[str, float] = {
    "BULLISH": 1.0,
    "BEARISH": -1.0,
    "NEUTRAL": 0.0,
    "UNAVAILABLE": 0.0,
}

# Balanced base weights across all 9 specialists (no single parameter > 16%, sum = 1.00).
# Dynamically re-weighted per regime and per-signal reliability inside DecisionEngine.evaluate().
_AGENT_WEIGHTS: dict[str, float] = {
    "FundamentalAnalysisAgent": 0.16,
    "TechnicalAnalysisAgent": 0.14,
    "QuantHedgeFundAgent": 0.13,
    "ForecastAgent": 0.11,
    "NewsAnalysisAgent": 0.10,
    "BacktestValidationAgent": 0.10,
    "ChartPatternAgent": 0.09,
    "CompetitorBenchmarkAgent": 0.09,
    "MacroAnalysisAgent": 0.08,
}

# Regime-conditional multipliers ensure parameters that lack predictive probability
# in the current market state receive LOWER weight, preventing single-factor bias.
_REGIME_MULTIPLIERS: dict[str, dict[str, float]] = {
    "TRENDING": {
        "QuantHedgeFundAgent": 1.30,
        "TechnicalAnalysisAgent": 1.25,
        "BacktestValidationAgent": 1.20,
        "CompetitorBenchmarkAgent": 1.15,
        "FundamentalAnalysisAgent": 1.00,
        "MacroAnalysisAgent": 0.95,
        "NewsAnalysisAgent": 0.90,
        "ForecastAgent": 0.85,
        "ChartPatternAgent": 0.72,
    },
    "RANGE": {
        "FundamentalAnalysisAgent": 1.30,
        "ChartPatternAgent": 1.25,
        "NewsAnalysisAgent": 1.20,
        "BacktestValidationAgent": 1.20,
        "CompetitorBenchmarkAgent": 1.10,
        "QuantHedgeFundAgent": 1.00,
        "ForecastAgent": 0.90,
        "MacroAnalysisAgent": 0.85,
        "TechnicalAnalysisAgent": 0.70,
    },
    "HIGH_VOL_CHOP": {
        "QuantHedgeFundAgent": 1.35,
        "FundamentalAnalysisAgent": 1.30,
        "MacroAnalysisAgent": 1.25,
        "CompetitorBenchmarkAgent": 1.05,
        "NewsAnalysisAgent": 1.00,
        "BacktestValidationAgent": 0.90,
        "TechnicalAnalysisAgent": 0.75,
        "ForecastAgent": 0.60,
        "ChartPatternAgent": 0.55,
    },
    "BALANCED": {k: 1.0 for k in _AGENT_WEIGHTS},
}


def _detect_weighting_regime(
    report_map: dict[str, AgentReport],
    market_snapshot: dict[str, object] | None,
) -> tuple[str, str]:
    """Infer the active weighting regime from Quant/Markov, ADX, and VIX signals."""
    quant_rep = report_map.get("QuantHedgeFundAgent")
    macro_rep = report_map.get("MacroAnalysisAgent")
    q_data = quant_rep.supporting_data if quant_rep else {}
    m_data = macro_rep.supporting_data if macro_rep else {}

    vix = m_data.get("vix")
    consensus = str(q_data.get("markov_consensus") or "")
    agree = float(q_data.get("agreement_score") or 0.67) if q_data else 0.67

    adx_val: float | None = None
    if market_snapshot:
        ind = market_snapshot.get("indicators")
        if isinstance(ind, dict):
            raw_adx = ind.get("ADX14") or ind.get("adx_14")
            if isinstance(raw_adx, (int, float)):
                adx_val = float(raw_adx)

    if (isinstance(vix, (int, float)) and float(vix) >= 24.0) or (q_data and agree < 0.5):
        return (
            "HIGH_VOL_CHOP",
            "High volatility or regime shift detected - higher weight given to Quant Risk, Fundamentals & Macro; lower weight to noisy chart patterns and short-term forecasts.",
        )
    if consensus in ("CONSENSUS_BULL", "CONSENSUS_BEAR") or (adx_val is not None and adx_val >= 25.0):
        return (
            "TRENDING",
            "Confirmed trend regime - higher weight given to Hedge Fund Quant, Technical Trend, Backtest Edge & Peer Strength; lower weight to short-term reversal noise.",
        )
    if consensus == "SIDEWAYS_OR_TRANSITION" or (adx_val is not None and adx_val < 18.0):
        return (
            "RANGE",
            "Range-bound market detected - higher weight given to Fundamentals, Chart Support/Resistance, News Catalysts & Mean-Reversion Backtest; lower weight to trend-chasing indicators.",
        )
    return (
        "BALANCED",
        "Balanced market conditions - weights evenly distributed across all 9 fundamental, technical, news, peer, backtest, and quant channels.",
    )


def _signed_agent_score(report: AgentReport) -> float:
    sign = _DIRECTION_TO_SIGN.get(report.direction, 0.0)
    return sign * float(report.confidence)


class DecisionEngine:
    """Combines multi-agent reports + quant signals into a deterministic recommendation."""

    def evaluate(
        self,
        *,
        specialist_reports: list[AgentReport],
        coordinator_report: AgentReport | None = None,
        advisory_risk_report: AgentReport | None = None,
        evidence_gate: EvidenceGateResult | None = None,
        market_snapshot: dict[str, object] | None = None,
        signal_result: SignalResult | None = None,
    ) -> DecisionEngineOutput:
        report_map = {r.agent: r for r in specialist_reports}
        market_ok = bool(market_snapshot and market_snapshot.get("price") is not None)
        market_rep = report_map.get("MarketDataAgent")
        if market_rep is not None and market_rep.direction == "UNAVAILABLE":
            market_ok = False

        regime_mode, regime_note = _detect_weighting_regime(report_map, market_snapshot)
        regime_mults = _REGIME_MULTIPLIERS.get(regime_mode, _REGIME_MULTIPLIERS["BALANCED"])

        component_scores: dict[str, float] = {}
        raw_weights: dict[str, float] = {}
        weighted_sum = 0.0
        total_weight = 0.0
        active_directional: list[tuple[str, str]] = []

        for agent_name, base_weight in _AGENT_WEIGHTS.items():
            report = report_map.get(agent_name)
            if report is None or report.direction == "UNAVAILABLE":
                component_scores[agent_name] = 0.0
                continue
            effective_weight = base_weight * regime_mults.get(agent_name, 1.0)
            sdata = report.supporting_data or {}

            # Probability & reliability dampening: weak/low-conviction signals get less weight!
            if agent_name == "ForecastAgent":
                if sdata.get("single_model_only") or "LOW agreement" in (report.summary or ""):
                    effective_weight *= 0.55
            elif agent_name == "NewsAnalysisAgent":
                src_b = int(sdata.get("source_breadth") or 0)
                ev_c = int(sdata.get("evidence_count") or 0)
                if src_b <= 1 or ev_c < 3:
                    effective_weight *= 0.55
            elif agent_name == "BacktestValidationAgent":
                best_m = sdata.get("best_metrics") or {}
                if isinstance(best_m, dict) and float(best_m.get("sharpe_ratio") or 0.0) < 0.0:
                    effective_weight *= 0.65
            elif agent_name == "CompetitorBenchmarkAgent":
                if "limited" in (report.summary or "").lower():
                    effective_weight *= 0.45

            # Low internal confidence dampening so uncertain guesses never hijack the verdict
            if float(report.confidence) < 0.45:
                effective_weight *= 0.60 + 0.40 * (float(report.confidence) / 0.45)

            signed = _signed_agent_score(report)
            component_scores[agent_name] = round(signed, 4)
            raw_weights[agent_name] = effective_weight
            weighted_sum += signed * effective_weight
            total_weight += effective_weight
            if report.direction in ("BULLISH", "BEARISH"):
                active_directional.append((agent_name, report.direction))

        applied_weights: dict[str, float] = {
            k: round(v / total_weight, 4) for k, v in raw_weights.items()
        } if total_weight > 0 else {}

        agent_score = (weighted_sum / total_weight) if total_weight > 0 else 0.0
        if signal_result is not None:
            # Blend quantitative signal_result (45%) with regime-weighted 9-channel committee (55%)
            blended_score = 0.45 * float(signal_result.score) + 0.55 * agent_score
            component_scores["quantitative_signal"] = round(float(signal_result.score), 4)
        else:
            blended_score = agent_score
        blended_score = max(-1.0, min(1.0, blended_score))

        bulls = [name for name, d in active_directional if d == "BULLISH"]
        bears = [name for name, d in active_directional if d == "BEARISH"]
        conflicts: list[str] = []
        if bulls and bears:
            conflicts.append(
                f"Directional conflict: bullish={','.join(bulls)} vs bearish={','.join(bears)}"
            )
        if coordinator_report is not None:
            for item in coordinator_report.limitations:
                if "conflict" in item.lower() and item not in conflicts:
                    conflicts.append(item)

        active_reports = [
            report_map[name]
            for name in _AGENT_WEIGHTS
            if name in report_map and report_map[name].direction != "UNAVAILABLE"
        ]
        avg_agent_conf = (
            sum(r.confidence for r in active_reports) / len(active_reports)
            if active_reports
            else 0.0
        )
        completeness = min(1.0, len(active_reports) / max(1, len(_AGENT_WEIGHTS) - 1))
        raw_conf = avg_agent_conf * (0.65 + 0.35 * completeness)
        if signal_result is not None:
            raw_conf = 0.55 * float(signal_result.confidence) + 0.45 * raw_conf

        confidence_cap_applied: str | None = None
        if not market_ok:
            raw_conf = 0.0
            confidence_cap_applied = "missing_market_quote"
        elif evidence_gate is None:
            raw_conf = min(raw_conf, 0.35)
            confidence_cap_applied = "missing_evidence_gate"
        elif not evidence_gate.passed:
            raw_conf = min(raw_conf, max(0.30, float(evidence_gate.score)))
            confidence_cap_applied = f"evidence_gate:{evidence_gate.status}"

        if conflicts and raw_conf > 0.65:
            raw_conf = 0.65
            confidence_cap_applied = confidence_cap_applied or "cross_agent_conflict"

        if advisory_risk_report is not None and len(advisory_risk_report.risks) >= 3:
            raw_conf = min(raw_conf, 0.60)
            confidence_cap_applied = confidence_cap_applied or "elevated_advisory_risks"

        confidence = round(max(0.0, min(1.0, raw_conf)), 4)

        action: Literal["BUY", "SELL", "HOLD", "NO-TRADE"]
        signal: Literal["BULLISH", "BEARISH", "NEUTRAL", "UNAVAILABLE"]

        if not market_ok:
            action = "NO-TRADE"
            signal = "UNAVAILABLE"
        elif (
            blended_score >= 0.24
            and confidence >= 0.40
            and not (bulls and len(bears) >= len(bulls))
        ):
            action = "BUY"
            signal = "BULLISH"
        elif (
            (blended_score <= -0.18 or (len(bears) >= 3 and len(bears) > len(bulls) and blended_score <= -0.14))
            and confidence >= 0.30
            and not (bears and len(bulls) >= len(bears))
        ):
            action = "SELL"
            signal = "BEARISH"
        else:
            action = "HOLD"
            if blended_score >= 0.12:
                signal = "BULLISH"
            elif blended_score <= -0.12:
                signal = "BEARISH"
            else:
                signal = "NEUTRAL"

        bull_labels = ", ".join(b.replace("Agent", "") for b in bulls) or "none"
        bear_labels = ", ".join(b.replace("Agent", "") for b in bears) or "none"
        if action == "BUY":
            buy_reason = f"BUY: {len(bulls)} agent(s) bullish ({bull_labels}) with positive composite score ({blended_score:+.2f})."
            sell_reason = "NOT SELL: Trend and consensus remain constructive unless key support breaks."
            hold_reason = "HOLD IF OWNED: Ride the uptrend with your trailing stop-loss active."
        elif action == "SELL":
            buy_reason = f"NOT BUY: {len(bears)} agent(s) bearish ({bear_labels}) with negative score ({blended_score:+.2f}); avoid new long entries."
            sell_reason = f"SELL / EXIT IF OWNED: Bearish trend confirmed across {bear_labels}; protect capital."
            hold_reason = "AVOID HOLDING BLINDLY: Only hold if you have a strict nearby stop-loss; risk is skewed downward."
        else:
            buy_reason = f"WAIT / NOT BUY YET: Signals are mixed ({len(bulls)} bullish vs {len(bears)} bearish, score {blended_score:+.2f}); wait for clear breakout."
            sell_reason = "TRIM ONLY ON WEAKNESS: Exit if price breaks below support or bearish consensus deepens."
            hold_reason = f"HOLD: Balanced or low-conviction setup ({bull_labels} vs {bear_labels}); wait for stronger confirmation."

        three_way = {
            "buy": buy_reason,
            "sell": sell_reason,
            "hold": hold_reason,
        }

        rationale = [
            f"Aggregated regime-weighted ({regime_mode}) score={blended_score:+.3f}, confidence={confidence:.3f}.",
            f"Active specialists={len(active_reports)}/{len(_AGENT_WEIGHTS)}, bullish={len(bulls)}, bearish={len(bears)}.",
            regime_note,
        ]
        if evidence_gate is not None:
            rationale.append(
                f"Evidence gate={evidence_gate.status} (passed={evidence_gate.passed}, score={evidence_gate.score:.2f})."
            )
        if confidence_cap_applied:
            rationale.append(f"Confidence cap applied: {confidence_cap_applied}.")

        return DecisionEngineOutput(
            action=action,
            signal=signal,
            score=round(blended_score, 4),
            confidence=confidence,
            confidence_cap_applied=confidence_cap_applied,
            component_scores=component_scores,
            applied_weights=applied_weights,
            regime_weighting_mode=regime_mode,
            regime_weighting_note=regime_note,
            rationale=rationale,
            conflicts=conflicts,
            three_way_reasoning=three_way,
        )

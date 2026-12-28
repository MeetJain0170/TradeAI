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

# Deterministic weights preserve market/fundamental priority over qualitative text.
_AGENT_WEIGHTS: dict[str, float] = {
    "TechnicalAnalysisAgent": 0.20,
    "ChartPatternAgent": 0.13,
    "FundamentalAnalysisAgent": 0.19,
    "ForecastAgent": 0.15,
    "NewsAnalysisAgent": 0.11,
    "MacroAnalysisAgent": 0.07,
    "BacktestValidationAgent": 0.07,
    "CompetitorBenchmarkAgent": 0.08,
}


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

        component_scores: dict[str, float] = {}
        weighted_sum = 0.0
        total_weight = 0.0
        active_directional: list[tuple[str, str]] = []

        for agent_name, weight in _AGENT_WEIGHTS.items():
            report = report_map.get(agent_name)
            if report is None or report.direction == "UNAVAILABLE":
                component_scores[agent_name] = 0.0
                continue
            effective_weight = weight
            if agent_name == "ForecastAgent" and report.supporting_data.get("single_model_only"):
                effective_weight *= 0.65
            signed = _signed_agent_score(report)
            component_scores[agent_name] = round(signed, 4)
            weighted_sum += signed * effective_weight
            total_weight += effective_weight
            if report.direction in ("BULLISH", "BEARISH"):
                active_directional.append((agent_name, report.direction))

        agent_score = (weighted_sum / total_weight) if total_weight > 0 else 0.0
        if signal_result is not None:
            # Blend quantitative signal_result (60%) with specialist score (40%)
            blended_score = 0.60 * float(signal_result.score) + 0.40 * agent_score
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
            f"Aggregated quantitative + multi-agent score={blended_score:+.3f}, confidence={confidence:.3f}.",
            f"Active specialists={len(active_reports)}/{len(_AGENT_WEIGHTS)}, bullish={len(bulls)}, bearish={len(bears)}.",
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
            rationale=rationale,
            conflicts=conflicts,
            three_way_reasoning=three_way,
        )

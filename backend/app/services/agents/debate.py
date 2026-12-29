"""Wave 3: Conditional Bull-vs-Bear Deliberative Debate (TradingAgents) & FinCon Verbal Critique."""

from __future__ import annotations

from typing import Any


def run_conditional_debate(
    specialist_reports: list[dict[str, Any]],
    decision_score: float,
) -> dict[str, Any]:
    """Trigger a structured Bull-vs-Bear rebuttal only when conviction is borderline or split.

    Avoids wasting latency on unanimous calls while resolving ambiguous signals.
    """
    bulls = [r for r in specialist_reports if str(r.get("direction", "")).upper() == "BULLISH"]
    bears = [r for r in specialist_reports if str(r.get("direction", "")).upper() == "BEARISH"]
    total = max(len(specialist_reports), 1)
    disagreement_ratio = min(len(bulls), len(bears)) / total
    borderline = abs(decision_score) <= 20.0 or disagreement_ratio >= 0.28

    if not borderline:
        return {
            "triggered": False,
            "reason": "High consensus - debate skipped to preserve low latency.",
            "disagreement_ratio": round(disagreement_ratio, 2),
            "bull_thesis": None,
            "bear_thesis": None,
            "adjudication": None,
        }

    bull_points = [
        f"{r.get('agent')}: {str(r.get('summary', ''))[:140]}"
        for r in sorted(bulls, key=lambda x: float(x.get("confidence", 0)), reverse=True)[:2]
    ]
    bear_points = [
        f"{r.get('agent')}: {str(r.get('summary', ''))[:140]}"
        for r in sorted(bears, key=lambda x: float(x.get("confidence", 0)), reverse=True)[:2]
    ]

    bull_conf = sum(float(r.get("confidence", 0.0)) for r in bulls)
    bear_conf = sum(float(r.get("confidence", 0.0)) for r in bears)

    if bull_conf > bear_conf * 1.15:
        verdict = "CAUTIOUS_BULL"
        adj = "Bullish evidence carries stronger confidence, but elevated disagreement warrants reduced position sizing."
    elif bear_conf > bull_conf * 1.15:
        verdict = "CAUTIOUS_BEAR"
        adj = "Bearish risk flags outweigh bullish catalysts; prefer standing aside or tightening protective stops."
    else:
        verdict = "HOLD_WAIT"
        adj = "Bull and Bear theses are deadlocked - Risk Manager recommends HOLD until price confirms direction."

    return {
        "triggered": True,
        "reason": f"Borderline score ({decision_score:+.1f}) or specialist split ({int(disagreement_ratio * 100)}%).",
        "disagreement_ratio": round(disagreement_ratio, 2),
        "bull_thesis": " | ".join(bull_points) if bull_points else "Limited bullish signals.",
        "bear_thesis": " | ".join(bear_points) if bear_points else "Limited bearish signals.",
        "verdict": verdict,
        "adjudication": adj,
    }


def generate_fincon_verbal_critique(trade_record: dict[str, Any]) -> dict[str, Any]:
    """Produce a FinCon-style conceptual verbal reinforcement lesson after a closed trade."""
    sym = str(trade_record.get("symbol", "UNKNOWN")).upper()
    ret = float(trade_record.get("return_pct", 0.0))
    regime = str(trade_record.get("regime", "UNKNOWN"))
    strategy = str(trade_record.get("strategy", "manual"))
    exit_reason = str(trade_record.get("exit_reason", "CLOSED"))

    if ret >= 0:
        lesson = (
            f"Reinforce {strategy} in {regime} for {sym}: trade returned {ret:+.2f}% "
            f"(exit: {exit_reason}). Maintain entry selectivity."
        )
        importance = 0.72
    else:
        lesson = (
            f"Caution on {strategy} in {regime} for {sym}: trade lost {ret:.2f}% "
            f"(exit: {exit_reason}). Require tighter regime confirmation or smaller conformal size."
        )
        importance = 0.88

    return {
        "symbol": sym,
        "tier": "long_term",
        "importance": importance,
        "lesson": lesson,
        "tags": [regime, strategy, exit_reason],
    }

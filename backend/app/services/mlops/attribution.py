"""Phase 4: Closed-Loop Trade Attribution & Per-Regime Agent Reliability Weighting."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def attribute_closed_trades(closed_trades: list[dict[str, Any]]) -> dict[str, Any]:
    """Analyze closed paper trades for outcome attribution and behavioral coaching."""
    if not closed_trades:
        return {
            "total_closed": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "avg_win_pct": 0.0,
            "avg_loss_pct": 0.0,
            "by_regime": {},
            "by_strategy": {},
            "insights": ["Execute and close paper trades to unlock personalized attribution insights."],
        }

    wins = [t for t in closed_trades if float(t.get("realized_pnl", t.get("return_pct", 0))) > 0]
    losses = [t for t in closed_trades if float(t.get("realized_pnl", t.get("return_pct", 0))) <= 0]

    win_vals = [float(t.get("return_pct", 0.0)) for t in wins]
    loss_vals = [abs(float(t.get("return_pct", 0.0))) for t in losses]
    avg_win = sum(win_vals) / len(win_vals) if win_vals else 0.0
    avg_loss = sum(loss_vals) / len(loss_vals) if loss_vals else 0.0
    gross_win = sum(win_vals)
    gross_loss = sum(loss_vals)
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    win_rate = round((len(wins) / len(closed_trades)) * 100.0, 1)

    by_regime: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "wins": 0, "sum_ret": 0.0})
    by_strategy: dict[str, dict[str, Any]] = defaultdict(lambda: {"trades": 0, "wins": 0, "sum_ret": 0.0})

    for t in closed_trades:
        ret = float(t.get("return_pct", 0.0))
        reg = str(t.get("regime") or "UNKNOWN")
        strat = str(t.get("strategy") or "manual")
        for bucket, key in ((by_regime, reg), (by_strategy, strat)):
            bucket[key]["trades"] += 1
            bucket[key]["sum_ret"] += ret
            if ret > 0:
                bucket[key]["wins"] += 1

    def _finalize(raw: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        out = {}
        for k, v in raw.items():
            n = v["trades"]
            out[k] = {
                "trades": n,
                "win_rate_pct": round((v["wins"] / n) * 100.0, 1) if n else 0.0,
                "avg_return_pct": round(v["sum_ret"] / n, 2) if n else 0.0,
            }
        return out

    reg_summary = _finalize(by_regime)
    strat_summary = _finalize(by_strategy)

    insights: list[str] = []
    if avg_win > 0 and avg_loss > 0 and avg_win < avg_loss * 0.9:
        insights.append(
            f"Average winner (+{avg_win:.1f}%) is smaller than average loser (-{avg_loss:.1f}%) - consider letting winners run toward Target 1."
        )
    elif avg_win > avg_loss * 1.4 and avg_loss > 0:
        insights.append(
            f"Strong payoff asymmetry: average winner (+{avg_win:.1f}%) is {avg_win / avg_loss:.1f}x your average loser."
        )
    if reg_summary:
        best_reg = max(reg_summary.items(), key=lambda kv: kv[1]["avg_return_pct"])
        insights.append(
            f"Strongest regime edge: {best_reg[0]} ({best_reg[1]['win_rate_pct']}% win rate, {best_reg[1]['avg_return_pct']:+.2f}% avg)."
        )
    if not insights:
        insights.append(f"Closed {len(closed_trades)} trades at {win_rate}% win rate (Profit Factor {pf}x).")

    return {
        "total_closed": len(closed_trades),
        "win_rate_pct": win_rate,
        "profit_factor": pf,
        "avg_win_pct": round(avg_win, 2),
        "avg_loss_pct": round(avg_loss, 2),
        "by_regime": reg_summary,
        "by_strategy": strat_summary,
        "insights": insights,
    }


def compute_agent_regime_weights(
    agent_outcomes: list[dict[str, Any]],
) -> dict[str, dict[str, float]]:
    """Compute bounded [0.6, 1.4] dynamic reliability weights per agent and regime."""
    counts: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for rec in agent_outcomes:
        agent = str(rec.get("agent") or "unknown")
        regime = str(rec.get("regime") or "ALL")
        correct = 1 if rec.get("correct") else 0
        counts[agent][regime].append(correct)

    weights: dict[str, dict[str, float]] = {}
    for agent, reg_map in counts.items():
        weights[agent] = {}
        for regime, arr in reg_map.items():
            # Bayesian shrinkage toward 0.50 prior with pseudo-count 6
            acc = (sum(arr) + 3.0) / (len(arr) + 6.0)
            w = max(0.60, min(1.40, 1.0 + (acc - 0.50) * 1.6))
            weights[agent][regime] = round(w, 3)
    return weights

"""Post-Trade Transaction Cost Analysis (TCA) Scorecard Engine."""

from __future__ import annotations

from typing import Any


def aggregate_tca_scorecard(orders: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute fleet-wide execution quality and money saved via TWAP/VWAP/Smart Limit slicing."""
    if not orders:
        return {
            "total_parent_orders": 0,
            "total_child_slices": 0,
            "total_notional_traded": 0.0,
            "avg_implementation_shortfall_bps": 0.0,
            "avg_dump_baseline_bps": 0.0,
            "avg_saved_bps": 0.0,
            "total_fees_paid": 0.0,
            "total_slippage_saved": 0.0,
            "by_algo": {},
        }

    total_notional = 0.0
    total_child_slices = 0
    weighted_is_bps = 0.0
    weighted_dump_bps = 0.0
    weighted_saved_bps = 0.0
    total_fees = 0.0
    total_saved_amt = 0.0

    buckets: dict[str, dict[str, float]] = {}

    for o in orders:
        notional = max(0.0, float(o.get("notional_value") or 0.0))
        is_bps = float(o.get("implementation_shortfall_bps") or 0.0)
        dump_bps = float(o.get("market_dump_baseline_bps") or 0.0)
        saved_bps = float(o.get("slippage_saved_bps") or 0.0)
        fees = float(o.get("statutory_fees_amount") or 0.0)
        saved_amt = float(o.get("slippage_saved_amount") or 0.0)
        algo = str(o.get("exec_algo") or o.get("algo") or "INSTANT").upper()
        n_slices = len(o.get("slices") or []) or int(o.get("slice_count") or 1)

        total_notional += notional
        total_child_slices += n_slices
        weighted_is_bps += is_bps * notional
        weighted_dump_bps += dump_bps * notional
        weighted_saved_bps += saved_bps * notional
        total_fees += fees
        total_saved_amt += saved_amt

        b = buckets.setdefault(
            algo,
            {"orders": 0.0, "notional": 0.0, "weighted_is": 0.0, "weighted_saved": 0.0, "saved_amt": 0.0},
        )
        b["orders"] += 1.0
        b["notional"] += notional
        b["weighted_is"] += is_bps * notional
        b["weighted_saved"] += saved_bps * notional
        b["saved_amt"] += saved_amt

    denom = max(total_notional, 1e-9)
    by_algo: dict[str, dict[str, Any]] = {}
    for k, b in buckets.items():
        d = max(b["notional"], 1e-9)
        by_algo[k] = {
            "orders": int(b["orders"]),
            "notional": round(b["notional"], 2),
            "avg_shortfall_bps": round(b["weighted_is"] / d, 2),
            "avg_saved_bps": round(b["weighted_saved"] / d, 2),
            "total_saved_amount": round(b["saved_amt"], 2),
        }

    return {
        "total_parent_orders": len(orders),
        "total_child_slices": total_child_slices,
        "total_notional_traded": round(total_notional, 2),
        "avg_implementation_shortfall_bps": round(weighted_is_bps / denom, 2),
        "avg_dump_baseline_bps": round(weighted_dump_bps / denom, 2),
        "avg_saved_bps": round(weighted_saved_bps / denom, 2),
        "total_fees_paid": round(total_fees, 2),
        "total_slippage_saved": round(total_saved_amt, 2),
        "by_algo": by_algo,
    }

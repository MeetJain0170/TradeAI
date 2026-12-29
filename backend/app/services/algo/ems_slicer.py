"""Parent-to-Child Order Slicer (EMS): Instant, TWAP, VWAP & Smart Limit (Almgren-Chriss + Kissell-Glantz)."""

from __future__ import annotations

import math
from typing import Any

from app.services.algo.intraday_feed import compute_vwap_curve


def estimate_statutory_bps(market: str) -> tuple[float, dict[str, float]]:
    """Return realistic explicit statutory fees in bps (100 bps = 1%)."""
    if market.upper() == "IN":
        parts = {
            "stt_bps": 10.0,
            "exchange_bps": 3.25,
            "stamp_duty_bps": 1.5,
            "sebi_bps": 0.1,
            "gst_bps": 0.65,
            "brokerage_bps": 2.5,
        }
        return 18.0, parts
    parts = {
        "sec_finra_bps": 1.5,
        "clearing_bps": 1.0,
        "commission_bps": 0.5,
    }
    return 3.0, parts


def estimate_market_dump_bps(
    order_notional: float,
    arrival_price: float,
    adv_shares: float,
    daily_vol: float,
    market: str,
) -> dict[str, float]:
    """Estimate cost of executing the entire parent order immediately as 1 market dump (Almgren-Chriss)."""
    statutory_bps, _ = estimate_statutory_bps(market)
    half_spread_bps = 4.5 if market.upper() == "IN" else 2.5
    safe_px = max(arrival_price, 1e-6)
    shares = order_notional / safe_px
    safe_adv = max(adv_shares, max(shares * 25.0, 50_000.0))
    pov = min(0.5, shares / safe_adv)
    sigma = max(0.008, min(0.12, daily_vol))
    # Gatheral / Almgren-Chriss square-root temporary impact + permanent footprint
    temp_impact_bps = sigma * math.sqrt(pov) * 10_000.0 * 0.58 + 3.5
    perm_impact_bps = sigma * pov * 10_000.0 * 0.28 + 1.0
    total_bps = statutory_bps + half_spread_bps + temp_impact_bps + perm_impact_bps
    return {
        "statutory_bps": round(statutory_bps, 2),
        "half_spread_bps": round(half_spread_bps, 2),
        "temp_impact_bps": round(temp_impact_bps, 2),
        "perm_impact_bps": round(perm_impact_bps, 2),
        "total_dump_bps": round(total_bps, 2),
    }


def plan_child_slices(
    *,
    symbol: str,
    side: str,
    total_quantity: float,
    arrival_price: float,
    algo: str = "VWAP",
    slices: int = 4,
    slice_interval_min: int = 5,
    limit_offset_bps: float = 4.0,
    adv_shares: float = 500_000.0,
    daily_vol: float = 0.02,
    market: str = "IN",
    simulate_fills: bool = True,
) -> dict[str, Any]:
    """Split a parent order into child slices and compute exact realistic fill metrics & TCA."""
    clean_side = side.strip().upper()
    clean_algo = algo.strip().upper()
    if clean_algo not in {"INSTANT", "TWAP", "VWAP", "SMART_LIMIT"}:
        clean_algo = "VWAP"

    qty_total = max(1.0, float(round(total_quantity)))
    n_slices = 1 if clean_algo == "INSTANT" else max(1, min(int(slices), int(qty_total)))

    if clean_algo == "VWAP":
        weights = compute_vwap_curve(n_slices)
    else:
        base_w = round(1.0 / n_slices, 4)
        weights = [base_w] * n_slices
        weights[-1] = round(weights[-1] + (1.0 - sum(weights)), 4)

    # Allocate integer shares summing cleanly to qty_total
    raw_qtys = [max(1, int(round(qty_total * w))) for w in weights]
    diff = int(qty_total) - sum(raw_qtys)
    if raw_qtys:
        raw_qtys[-1] = max(1, raw_qtys[-1] + diff)
        # Re-guard exact total if clamping happened
        if sum(raw_qtys) != int(qty_total):
            raw_qtys = [int(qty_total) // n_slices] * n_slices
            raw_qtys[-1] += int(qty_total) - sum(raw_qtys)

    notional = qty_total * arrival_price
    dump = estimate_market_dump_bps(notional, arrival_price, adv_shares, daily_vol, market)
    statutory_bps = dump["statutory_bps"]

    # Slicing impact reduction factor derived from sqrt(1/N) transient impact decay + spread capture
    if clean_algo == "INSTANT":
        impact_factor = 1.0
        spread_factor = 1.0
        order_type = "MARKET"
    elif clean_algo == "TWAP":
        impact_factor = 1.0 / math.sqrt(max(1, n_slices))
        spread_factor = 0.78
        order_type = "LIMIT_MARKETABLE"
    elif clean_algo == "VWAP":
        impact_factor = 0.88 / math.sqrt(max(1, n_slices))
        spread_factor = 0.68
        order_type = "LIMIT_VWAP_PEG"
    else:  # SMART_LIMIT
        impact_factor = 0.72 / math.sqrt(max(1, n_slices))
        spread_factor = 0.35
        order_type = "LIMIT_MID_PEG"

    dir_sign = 1.0 if clean_side == "BUY" else -1.0
    child_slices: list[dict[str, Any]] = []
    filled_notional = 0.0
    filled_qty = 0.0

    for i, (q_i, w_i) in enumerate(zip(raw_qtys, weights, strict=False)):
        if q_i <= 0:
            continue
        # Deterministic micro-drift centered mildly around arrival based on slice schedule
        progress = i / max(1, n_slices - 1) if n_slices > 1 else 0.0
        slice_spread_bps = dump["half_spread_bps"] * spread_factor
        slice_impact_bps = (
            dump["temp_impact_bps"] * impact_factor * (0.9 + 0.2 * (1.0 - w_i))
            + dump["perm_impact_bps"] * (0.55 + 0.45 * progress)
        )
        # Smart limit applies a passive offset inside the spread
        limit_px = arrival_price * (1.0 - dir_sign * (limit_offset_bps / 10_000.0))
        if clean_algo == "SMART_LIMIT":
            raw_fill_bps = max(0.5, slice_spread_bps + slice_impact_bps - limit_offset_bps * 0.45)
        else:
            raw_fill_bps = max(0.5, slice_spread_bps + slice_impact_bps)

        fill_price = arrival_price * (1.0 + dir_sign * (raw_fill_bps / 10_000.0))
        status = "FILLED" if simulate_fills else "SCHEDULED"

        child_slices.append(
            {
                "slice_index": i + 1,
                "quantity": float(q_i),
                "target_weight_pct": round(w_i * 100.0, 2),
                "order_type": order_type,
                "limit_price": round(limit_px, 4),
                "fill_price": round(fill_price, 4) if simulate_fills else None,
                "scheduled_offset_min": i * slice_interval_min,
                "slippage_bps": round(raw_fill_bps, 2),
                "status": status,
            }
        )
        filled_notional += q_i * fill_price
        filled_qty += q_i

    avg_fill_price = filled_notional / max(filled_qty, 1e-9)
    # Implicit implementation shortfall (bps) against Arrival Price (positive = cost)
    impl_shortfall_bps = dir_sign * ((avg_fill_price - arrival_price) / max(arrival_price, 1e-9)) * 10_000.0
    total_actual_bps = impl_shortfall_bps + statutory_bps

    # Interval VWAP benchmark slightly sits between arrival and market impact
    interval_vwap = arrival_price * (1.0 + dir_sign * ((dump["half_spread_bps"] * 0.7 + dump["perm_impact_bps"] * 0.6) / 10_000.0))
    saved_bps = max(0.0, dump["total_dump_bps"] - total_actual_bps)
    saved_amount = notional * (saved_bps / 10_000.0)
    fee_amount = notional * (statutory_bps / 10_000.0)

    return {
        "symbol": symbol.strip().upper(),
        "side": clean_side,
        "algo": clean_algo,
        "total_quantity": float(int(qty_total)),
        "arrival_price": round(arrival_price, 4),
        "avg_fill_price": round(avg_fill_price, 4),
        "interval_vwap": round(interval_vwap, 4),
        "notional_value": round(notional, 2),
        "statutory_fees_bps": round(statutory_bps, 2),
        "statutory_fees_amount": round(fee_amount, 2),
        "implementation_shortfall_bps": round(impl_shortfall_bps, 2),
        "total_cost_bps": round(total_actual_bps, 2),
        "market_dump_baseline_bps": dump["total_dump_bps"],
        "slippage_saved_bps": round(saved_bps, 2),
        "slippage_saved_amount": round(saved_amount, 2),
        "slices": child_slices,
    }

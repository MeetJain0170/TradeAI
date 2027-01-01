"""TradeAI V6 Phase 0: Capital Protection, Expected-Utility Gate, Adaptive Cooldown & Native FX Ledgers.

All functions in this module are pure, deterministic, O(1), and zero-LLM so they can safely
guard the live execution hot path without adding latency or unpredictable failures.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

# Conservative reference FX rate used when live FX feed is unavailable
DEFAULT_USD_INR_RATE = 84.50

_BASE_COOLDOWN_BY_INTERVAL: dict[str, int] = {
    "1m": 18,
    "5m": 10,
    "15m": 6,
    "1h": 4,
    "1d": 2,
}

_MAX_ORDERS_PER_DAY_BY_INTERVAL: dict[str, int] = {
    "1m": 8,
    "5m": 10,
    "15m": 12,
    "1h": 12,
    "1d": 10,
}

_ROUND_TRIP_FRICTION_BPS: dict[str, float] = {
    "IN": 48.0,  # ~18 bps statutory x2 + ~6 bps spread/impact x2
    "US": 14.0,  # ~3 bps regulatory/clearing x2 + ~4 bps spread/impact x2
}


def symbol_market(symbol: str) -> str:
    """Return 'IN' for NSE/BSE tickers and 'US' otherwise."""
    return "IN" if (symbol or "").strip().upper().endswith((".NS", ".BO")) else "US"


def symbol_currency(symbol: str) -> str:
    """Return native settlement currency for a ticker ('INR' or 'USD')."""
    return "INR" if symbol_market(symbol) == "IN" else "USD"


def max_daily_orders_for_interval(interval: str) -> int:
    """Return hard daily turnover cap tailored to bar timeframe."""
    return _MAX_ORDERS_PER_DAY_BY_INTERVAL.get((interval or "15m").lower(), 10)


def make_order_idempotency_key(
    bot_id: str,
    bar_ts: str,
    symbol: str,
    side: str,
) -> str:
    """Deterministic idempotency key preventing duplicate orders on tick retry."""
    raw = f"{bot_id}|{bar_ts}|{symbol.strip().upper()}|{side.strip().upper()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def compute_adaptive_cooldown_bars(
    interval: str,
    *,
    vol_ratio: float = 1.0,
    consecutive_losses: int = 0,
    regime_unstable: bool = False,
) -> int:
    """Compute adaptive per-symbol cooldown bars scaling with volatility, regime & loss streak."""
    base = _BASE_COOLDOWN_BY_INTERVAL.get((interval or "15m").lower(), 6)
    v_mult = max(0.75, min(2.25, float(vol_ratio) if math.isfinite(vol_ratio) else 1.0))
    r_mult = 1.45 if regime_unstable else 1.0
    loss_mult = 1.6 ** min(max(0, int(consecutive_losses)), 4)
    raw = int(round(base * v_mult * r_mult * loss_mult))
    return max(2, min(120, raw))


def evaluate_expected_utility_hurdle(
    *,
    market: str,
    interval: str,
    take_profit_pct: float,
    stop_loss_pct: float,
    daily_vol: float,
    win_prob: float = 0.50,
    estimation_se: float = 0.04,
    uncertainty_lambda: float = 1.0,
    custom_round_trip_bps: float | None = None,
) -> dict[str, Any]:
    """Dynamic expected-utility gate: E[U] = p*G - (1-p)*L - C_rt - lambda*SE > 0.

    Replaces naive fixed percentage cutoffs by adapting to actual instrument fees,
    payoff ratio, timeframe volatility, and probability estimation uncertainty.
    """
    m_key = "IN" if (market or "IN").upper() == "IN" else "US"
    rt_bps = (
        float(custom_round_trip_bps)
        if custom_round_trip_bps is not None and custom_round_trip_bps >= 0
        else _ROUND_TRIP_FRICTION_BPS[m_key]
    )
    rt_pct = rt_bps / 100.0

    # Timeframe realism scale: 1m bars carry much lower attainable edge than 15m/1h/1d
    tf_scale = {"1m": 0.42, "5m": 0.65, "15m": 0.85, "1h": 1.0, "1d": 1.0}.get(
        (interval or "15m").lower(), 0.85
    )
    vol_cap_pct = max(0.35, float(daily_vol) * 100.0 * (1.2 + tf_scale))
    eff_gain = min(max(0.1, float(take_profit_pct)), vol_cap_pct)
    eff_loss = max(0.1, float(stop_loss_pct))
    p = max(0.05, min(0.95, float(win_prob)))
    se = max(0.0, min(0.25, float(estimation_se)))

    # Break-even probability including exact round-trip friction
    break_even_p = (eff_loss + rt_pct) / max(eff_gain + eff_loss, 1e-6)
    expected_gross_pct = p * eff_gain - (1.0 - p) * eff_loss
    uncertainty_penalty_pct = uncertainty_lambda * se * (eff_gain + eff_loss) * 0.5
    expected_utility_pct = expected_gross_pct - rt_pct - uncertainty_penalty_pct

    # Minimum cost-coverage ratio check (never churn tiny moves under 2x friction)
    edge_over_cost_ratio = eff_gain / max(rt_pct, 0.01)
    high_friction_1m = (interval or "").lower() == "1m" and edge_over_cost_ratio < 3.0

    approved = expected_utility_pct > 0.0 and edge_over_cost_ratio >= 2.0 and not high_friction_1m
    if high_friction_1m:
        reason = (
            f"1m high-friction abstain: expected move {eff_gain:.2f}% vs {rt_pct:.2f}% round-trip cost "
            f"({edge_over_cost_ratio:.1f}x < 3.0x safety floor)."
        )
    elif edge_over_cost_ratio < 2.0:
        reason = (
            f"Target move {eff_gain:.2f}% fails to cover 2x round-trip friction ({rt_pct:.2f}%)."
        )
    elif expected_utility_pct <= 0.0:
        reason = (
            f"Negative expected utility ({expected_utility_pct:+.2f}% after {rt_pct:.2f}% friction "
            f"& uncertainty penalty; break-even p*={break_even_p:.2f} vs p={p:.2f})."
        )
    else:
        reason = (
            f"Positive expected utility ({expected_utility_pct:+.2f}%, "
            f"edge/cost {edge_over_cost_ratio:.1f}x, p*={break_even_p:.2f})."
        )

    return {
        "approved": approved,
        "expected_utility_pct": round(expected_utility_pct, 3),
        "expected_gross_pct": round(expected_gross_pct, 3),
        "round_trip_cost_pct": round(rt_pct, 3),
        "break_even_prob": round(break_even_p, 3),
        "edge_over_cost_ratio": round(edge_over_cost_ratio, 2),
        "reason": reason,
    }


def build_native_ledgers_summary(
    positions: dict[str, Any],
    *,
    cash_available: float,
    allocated_budget: float,
    usd_inr_rate: float = DEFAULT_USD_INR_RATE,
) -> dict[str, Any]:
    """Build native currency exposure view (INR vs USD) plus consolidated INR reporting."""
    inr_invested = 0.0
    usd_invested_native = 0.0
    inr_count = 0
    usd_count = 0

    for sym, pos in (positions or {}).items():
        if not isinstance(pos, dict):
            continue
        qty = float(pos.get("qty", 0.0))
        mark = float(pos.get("last_price", pos.get("entry_price", 0.0)))
        val = qty * mark
        if symbol_currency(sym) == "USD":
            usd_invested_native += val
            usd_count += 1
        else:
            inr_invested += val
            inr_count += 1

    usd_invested_inr = usd_invested_native * max(1.0, float(usd_inr_rate))
    total_invested_inr = inr_invested + usd_invested_inr
    consolidated_equity_inr = float(cash_available) + total_invested_inr
    has_mixed_fx = inr_count > 0 and usd_count > 0
    has_usd = usd_count > 0

    return {
        "fx_rate_usd_inr": round(float(usd_inr_rate), 2),
        "has_usd_holdings": has_usd,
        "has_mixed_currencies": has_mixed_fx,
        "INR": {
            "holdings_count": inr_count,
            "invested_native": round(inr_invested, 2),
        },
        "USD": {
            "holdings_count": usd_count,
            "invested_native": round(usd_invested_native, 2),
            "invested_inr_equiv": round(usd_invested_inr, 2),
        },
        "consolidated_invested_inr": round(total_invested_inr, 2),
        "consolidated_equity_inr": round(consolidated_equity_inr, 2),
        "base_budget_inr": round(float(allocated_budget), 2),
    }


def record_rejection_event(
    existing_log: list[dict[str, Any]] | None,
    *,
    code: str,
    symbol: str,
    reason: str,
    bar_ts: str = "",
    max_entries: int = 40,
) -> list[dict[str, Any]]:
    """Append a structured ABSTAIN / rejection record to a bounded rolling ledger."""
    items = list(existing_log or [])
    items.append(
        {
            "code": str(code).upper(),
            "symbol": str(symbol).upper(),
            "reason": str(reason)[:220],
            "bar_ts": str(bar_ts),
        }
    )
    return items[-max_entries:]


def summarize_rejection_counts(log: list[dict[str, Any]] | None) -> dict[str, int]:
    """Aggregate rejection counts by code for fast UI pills."""
    counts: dict[str, int] = {}
    for item in log or []:
        if not isinstance(item, dict):
            continue
        k = str(item.get("code") or "OTHER").upper()
        counts[k] = counts.get(k, 0) + 1
    return counts

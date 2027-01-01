"""Central Pre-Trade Risk Firewall, Cross-Bot Internal Netting & CUSUM Drift Monitor."""

from __future__ import annotations

import math
import time
from collections import deque
from typing import Any

# SEBI April 2026 Retail Algo Guard: strictly cap outbound dispatch below 10 orders/sec
_MAX_ORDERS_PER_SEC = 9
_ORDER_TIMESTAMPS: deque[float] = deque(maxlen=64)


def check_rate_guard() -> dict[str, Any]:
    """Fail-closed sliding 1-second order-rate guard (<10 OPS)."""
    now = time.monotonic()
    while _ORDER_TIMESTAMPS and (now - _ORDER_TIMESTAMPS[0]) > 1.0:
        _ORDER_TIMESTAMPS.popleft()
    current_ops = len(_ORDER_TIMESTAMPS)
    if current_ops >= _MAX_ORDERS_PER_SEC:
        return {"passed": False, "ops_1s": current_ops, "reason": "SEBI rate guard triggered (>=10 orders/sec ceiling)."}
    _ORDER_TIMESTAMPS.append(now)
    return {"passed": True, "ops_1s": current_ops + 1, "reason": None}


def evaluate_pre_trade_firewall(
    *,
    symbol: str,
    side: str,
    quantity: float,
    price: float,
    prev_close: float | None,
    bot_budget: float,
    bot_cash_available: float,
    bot_daily_pnl_pct: float,
    daily_max_loss_pct: float,
    existing_symbol_exposure: float,
    fleet_total_capital: float,
    max_single_stock_pct: float,
    enforce_rate_guard: bool = True,
    reduce_only: bool | None = None,
) -> dict[str, Any]:
    """Run all institutional pre-trade risk checks before creating parent/child orders.

    INVARIANT (Phase 0 Capital Protection): Risk-reducing SELL / REDUCE_ONLY exits
    ALWAYS bypass DAILY_MAX_LOSS and exposure caps so a bot can NEVER be trapped
    inside a losing position after a drawdown breach.
    """
    checks: list[dict[str, Any]] = []
    notional = max(0.0, float(quantity) * float(price))
    clean_side = side.strip().upper()
    is_reduce_only = (clean_side == "SELL") if reduce_only is None else bool(reduce_only)

    # 1. Price sanity & +-20% circuit band guard (skip band reject for emergency reduce-only exits)
    price_ok = math.isfinite(price) and price > 0
    band_reason = None
    if not price_ok:
        band_reason = "Price must be finite and positive."
    elif (not is_reduce_only) and prev_close is not None and prev_close > 0:
        dev = abs(price - prev_close) / prev_close
        if dev > 0.20:
            price_ok = False
            band_reason = f"Price deviates {dev * 100:.1f}% from previous close (exceeds 20% circuit band)."
    checks.append({"check": "PRICE_BAND_20PCT", "passed": price_ok, "detail": band_reason or "OK"})

    # 2. Bot daily max-loss circuit breaker (blocks NEW entries; ALWAYS allows REDUCE_ONLY exits!)
    daily_breached = bot_daily_pnl_pct <= -abs(daily_max_loss_pct)
    daily_ok = True if is_reduce_only else (not daily_breached)
    checks.append(
        {
            "check": "DAILY_MAX_LOSS",
            "passed": daily_ok,
            "detail": (
                "Risk-reducing exit allowed despite daily loss lock (never trap position)."
                if (is_reduce_only and daily_breached)
                else f"Daily P&L {bot_daily_pnl_pct:+.2f}% within -{daily_max_loss_pct:.1f}% limit."
                if daily_ok
                else f"Daily loss {bot_daily_pnl_pct:.2f}% breached -{daily_max_loss_pct:.1f}% limit (auto-pause new entries)."
            ),
        }
    )

    # 3. Wallet budget check (for BUY orders)
    if clean_side == "BUY":
        cash_ok = notional <= bot_cash_available + 1e-6
        checks.append(
            {
                "check": "BOT_WALLET_BUDGET",
                "passed": cash_ok,
                "detail": (
                    f"Order {notional:,.0f} fits wallet cash {bot_cash_available:,.0f}."
                    if cash_ok
                    else f"Insufficient bot wallet cash ({bot_cash_available:,.0f} available vs {notional:,.0f} needed)."
                ),
            }
        )
    else:
        checks.append({"check": "BOT_WALLET_BUDGET", "passed": True, "detail": "SELL reduces exposure."})

    # 4. Cross-bot single-stock exposure cap (BUY orders)
    cap_base = max(fleet_total_capital, bot_budget, 1.0)
    projected_pct = ((existing_symbol_exposure + (notional if clean_side == "BUY" else -notional)) / cap_base) * 100.0
    cap_ok = clean_side != "BUY" or projected_pct <= (max_single_stock_pct + 2.0)
    checks.append(
        {
            "check": "CROSS_BOT_EXPOSURE_CAP",
            "passed": cap_ok,
            "detail": (
                f"Projected {symbol} exposure {max(0.0, projected_pct):.1f}% <= {max_single_stock_pct:.0f}% cap."
                if cap_ok
                else f"Projected {symbol} exposure {projected_pct:.1f}% exceeds {max_single_stock_pct:.0f}% cap."
            ),
        }
    )

    # 5. SEBI <10 OPS rate guard
    if enforce_rate_guard and not is_reduce_only:
        rate_res = check_rate_guard()
        checks.append(
            {
                "check": "SEBI_RATE_GUARD_10OPS",
                "passed": bool(rate_res["passed"]),
                "detail": rate_res["reason"] or f"{rate_res['ops_1s']}/9 orders in last second.",
            }
        )

    approved = all(c["passed"] for c in checks)
    pause_reason = "PAUSED_RISK" if daily_breached else None
    return {
        "approved": approved,
        "reduce_only": is_reduce_only,
        "recommended_state": pause_reason,
        "checks": checks,
        "rejected_reasons": [c["detail"] for c in checks if not c["passed"]],
    }


def net_cross_bot_intents(intents: list[dict[str, Any]]) -> dict[str, Any]:
    """Internally cross opposing BUY/SELL intents on the same ticker to save double fees & slippage."""
    by_sym: dict[str, list[dict[str, Any]]] = {}
    for item in intents:
        sym = str(item["symbol"]).upper()
        by_sym.setdefault(sym, []).append(dict(item))

    net_orders: list[dict[str, Any]] = []
    crossed_events: list[dict[str, Any]] = []

    for sym, group in by_sym.items():
        buys = [g for g in group if str(g["side"]).upper() == "BUY"]
        sells = [g for g in group if str(g["side"]).upper() == "SELL"]
        if buys and sells:
            total_buy = sum(float(b["quantity"]) for b in buys)
            total_sell = sum(float(s["quantity"]) for s in sells)
            crossed_qty = min(total_buy, total_sell)
            if crossed_qty > 0:
                ref_px = float(buys[0].get("price") or sells[0].get("price") or 0.0)
                crossed_events.append(
                    {
                        "symbol": sym,
                        "crossed_quantity": round(crossed_qty, 2),
                        "reference_price": round(ref_px, 4),
                        "estimated_fee_saved": round(crossed_qty * ref_px * 0.0036, 2),
                        "bots_involved": list(
                            dict.fromkeys([str(x.get("bot_name", x.get("bot_id", ""))) for x in group])
                        ),
                    }
                )
            # Reduce opposing sides proportionally
            for side_list, orig_total in ((buys, total_buy), (sells, total_sell)):
                rem_to_cut = crossed_qty
                for idx, entry in enumerate(side_list):
                    q = float(entry["quantity"])
                    if idx == len(side_list) - 1:
                        cut = min(q, rem_to_cut)
                    else:
                        cut = min(q, round(crossed_qty * (q / max(orig_total, 1e-9))))
                    rem_to_cut -= cut
                    new_q = round(q - cut, 4)
                    if new_q > 0:
                        entry["quantity"] = new_q
                        net_orders.append(entry)
        else:
            net_orders.extend(group)

    return {"net_orders": net_orders, "crossed_events": crossed_events}


def compute_cusum_drift(
    live_trade_returns_pct: list[float],
    *,
    expected_mean_pct: float = 0.6,
    expected_std_pct: float = 3.5,
    slack_k: float = 0.35,
    breach_h: float = 4.0,
) -> dict[str, Any]:
    """One-sided negative CUSUM drift detector (Bailey & Lopez de Prado).

    Flags live strategy degradation when standardized live trade returns persistently
    underperform the backtest baseline.
    """
    if len(live_trade_returns_pct) < 3:
        return {
            "status": "WARMING_UP",
            "cusum_stat": 0.0,
            "threshold_h": breach_h,
            "trades_observed": len(live_trade_returns_pct),
            "note": "Need at least 3 closed live trades to measure drift.",
        }

    sigma = max(0.5, float(expected_std_pct))
    s_neg = 0.0
    for r in live_trade_returns_pct:
        z = (float(r) - float(expected_mean_pct)) / sigma
        s_neg = min(0.0, s_neg + (z + slack_k))

    abs_stat = round(abs(s_neg), 3)
    if abs_stat >= breach_h:
        status = "DRIFT_BREACH"
        note = f"Live edge fell significantly below backtest baseline (CUSUM {abs_stat:.2f} >= {breach_h:.1f}). Bot auto-paused."
    elif abs_stat >= breach_h * 0.6:
        status = "WATCH"
        note = f"Mild negative drift detected (CUSUM {abs_stat:.2f} / {breach_h:.1f}). Monitor execution closely."
    else:
        status = "HEALTHY"
        note = f"Live returns remain consistent with backtest baseline (CUSUM {abs_stat:.2f} / {breach_h:.1f})."

    return {
        "status": status,
        "cusum_stat": abs_stat,
        "threshold_h": breach_h,
        "trades_observed": len(live_trade_returns_pct),
        "note": note,
    }

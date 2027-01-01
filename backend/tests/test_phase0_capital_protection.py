"""Phase 0 Acceptance Tests: Capital Protection, REDUCE_ONLY Exits, Native FX, Cooldown & Churn Guard."""

from __future__ import annotations

from app.services.algo.risk_firewall import evaluate_pre_trade_firewall
from app.services.algo.safety import (
    build_native_ledgers_summary,
    compute_adaptive_cooldown_bars,
    evaluate_expected_utility_hurdle,
    make_order_idempotency_key,
    record_rejection_event,
    summarize_rejection_counts,
)


def test_trapped_position_regression_sell_always_allowed_on_daily_loss_breach() -> None:
    # BUY MUST be rejected at -3.33% daily loss (limit -3.0%)
    buy_res = evaluate_pre_trade_firewall(
        symbol="IVALUE.NS",
        side="BUY",
        quantity=10,
        price=100.0,
        prev_close=100.0,
        bot_budget=250_000.0,
        bot_cash_available=150_000.0,
        bot_daily_pnl_pct=-3.33,
        daily_max_loss_pct=3.0,
        existing_symbol_exposure=0.0,
        fleet_total_capital=500_000.0,
        max_single_stock_pct=25.0,
        enforce_rate_guard=False,
    )
    assert buy_res["approved"] is False
    assert buy_res["recommended_state"] == "PAUSED_RISK"

    # SELL (REDUCE_ONLY exit on SANSERA.NS) MUST be approved even when daily loss breached -3.0%!
    sell_res = evaluate_pre_trade_firewall(
        symbol="SANSERA.NS",
        side="SELL",
        quantity=28,
        price=5435.50,
        prev_close=5490.17,
        bot_budget=500_000.0,
        bot_cash_available=305_715.0,
        bot_daily_pnl_pct=-3.33,
        daily_max_loss_pct=3.0,
        existing_symbol_exposure=152_194.0,
        fleet_total_capital=500_000.0,
        max_single_stock_pct=25.0,
        enforce_rate_guard=False,
        reduce_only=True,
    )
    assert sell_res["approved"] is True
    assert sell_res["reduce_only"] is True
    assert sell_res["recommended_state"] == "PAUSED_RISK"


def test_native_currency_ledgers_separate_inr_and_usd() -> None:
    ledgers = build_native_ledgers_summary(
        {
            "SANSERA.NS": {"qty": 10, "entry_price": 1000.0, "last_price": 1000.0},
            "NATL": {"qty": 20, "entry_price": 50.0, "last_price": 50.0},
        },
        cash_available=100_000.0,
        allocated_budget=250_000.0,
        usd_inr_rate=84.50,
    )
    assert ledgers["has_mixed_currencies"] is True
    assert ledgers["INR"]["invested_native"] == 10_000.0
    assert ledgers["USD"]["invested_native"] == 1_000.0
    assert ledgers["USD"]["invested_inr_equiv"] == 84_500.0
    assert ledgers["consolidated_equity_inr"] == 194_500.0


def test_dynamic_expected_utility_blocks_1m_high_friction_churn() -> None:
    bad_1m = evaluate_expected_utility_hurdle(
        market="IN",
        interval="1m",
        take_profit_pct=0.8,
        stop_loss_pct=0.5,
        daily_vol=0.015,
        win_prob=0.52,
    )
    assert bad_1m["approved"] is False

    good_swing = evaluate_expected_utility_hurdle(
        market="IN",
        interval="1h",
        take_profit_pct=4.5,
        stop_loss_pct=1.8,
        daily_vol=0.025,
        win_prob=0.58,
    )
    assert good_swing["approved"] is True
    assert good_swing["expected_utility_pct"] > 0.0


def test_adaptive_cooldown_scales_with_loss_streak_and_idempotency_is_deterministic() -> None:
    cd0 = compute_adaptive_cooldown_bars("15m", vol_ratio=1.0, consecutive_losses=0)
    cd2 = compute_adaptive_cooldown_bars("15m", vol_ratio=1.5, consecutive_losses=2, regime_unstable=True)
    assert cd2 > cd0 * 2

    k1 = make_order_idempotency_key("bot-1", "2027-01-02T09:15:00", "SANSERA.NS", "BUY")
    k2 = make_order_idempotency_key("bot-1", "2027-01-02T09:15:00", "sansera.ns", "buy")
    k3 = make_order_idempotency_key("bot-1", "2027-01-02T09:30:00", "SANSERA.NS", "BUY")
    assert k1 == k2
    assert k1 != k3

    log = record_rejection_event([], code="NEGATIVE_EXPECTED_UTILITY", symbol="NATL", reason="1m high friction")
    log = record_rejection_event(log, code="NEGATIVE_EXPECTED_UTILITY", symbol="IBM", reason="1m high friction")
    assert summarize_rejection_counts(log) == {"NEGATIVE_EXPECTED_UTILITY": 2}

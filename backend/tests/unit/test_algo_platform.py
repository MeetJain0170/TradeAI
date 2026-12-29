"""Unit tests for the Institutional Algorithmic Trading Platform."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.services.algo.compiler import compile_prompt_to_ast
from app.services.algo.ems_slicer import plan_child_slices
from app.services.algo.intraday_feed import compute_vwap_curve
from app.services.algo.kernel import compute_indicators_frame, evaluate_entry_signal
from app.services.algo.risk_firewall import (
    compute_cusum_drift,
    evaluate_pre_trade_firewall,
    net_cross_bot_intents,
)
from app.services.algo.schema import PREBUILT_BOT_TEMPLATES, AlgoStrategyAST
from app.services.algo.tca import aggregate_tca_scorecard
from app.services.trading.broker_adapter import get_broker_adapter, list_broker_statuses


def test_prebuilt_templates_validate_and_explain_white_box() -> None:
    assert len(PREBUILT_BOT_TEMPLATES) >= 4
    for tpl in PREBUILT_BOT_TEMPLATES:
        ast = AlgoStrategyAST.model_validate(tpl["ast"])
        rules = ast.white_box_rules()
        assert len(rules) >= 5
        assert all("\u2014" not in r for r in rules)


def test_prompt_compiler_india_vwap_and_us_smart_limit() -> None:
    r_in = compile_prompt_to_ast(
        "Every 15m on NSE defense stocks, if RSI below 40 and uptrend, buy with 4-slice VWAP and 2.5% stop loss"
    )
    ast_in = AlgoStrategyAST.model_validate(r_in["ast"])
    assert ast_in.universe.market == "IN"
    assert "BEL.NS" in ast_in.universe.symbols
    assert ast_in.timeframe.interval == "15m"
    assert ast_in.execution.algo == "VWAP"
    assert ast_in.execution.slices == 4
    assert ast_in.exit_risk.stop_loss_pct == 2.5

    r_us = compile_prompt_to_ast("On NVDA and MSFT buy breakout with smart limit and 5% target")
    ast_us = AlgoStrategyAST.model_validate(r_us["ast"])
    assert ast_us.universe.market == "US"
    assert "NVDA" in ast_us.universe.symbols
    assert ast_us.execution.algo == "SMART_LIMIT"
    assert ast_us.exit_risk.take_profit_pct == 5.0


def test_vwap_curve_and_child_order_slicing_saves_slippage() -> None:
    w = compute_vwap_curve(5)
    assert len(w) == 5
    assert abs(sum(w) - 1.0) < 1e-3
    # U-curve: open & close outweigh midday
    assert w[0] > w[2] and w[-1] > w[2]

    instant = plan_child_slices(
        symbol="RELIANCE.NS", side="BUY", total_quantity=100, arrival_price=2800.0,
        algo="INSTANT", slices=1, adv_shares=500_000, daily_vol=0.02, market="IN",
    )
    vwap = plan_child_slices(
        symbol="RELIANCE.NS", side="BUY", total_quantity=100, arrival_price=2800.0,
        algo="VWAP", slices=5, adv_shares=500_000, daily_vol=0.02, market="IN",
    )
    assert sum(s["quantity"] for s in vwap["slices"]) == 100
    assert len(vwap["slices"]) == 5
    assert vwap["total_cost_bps"] < instant["total_cost_bps"]
    assert vwap["slippage_saved_bps"] > 0

    tca = aggregate_tca_scorecard([instant, vwap])
    assert tca["total_parent_orders"] == 2
    assert tca["total_child_slices"] == 6
    assert "VWAP" in tca["by_algo"]


def test_cross_bot_netting_and_pre_trade_firewall() -> None:
    netted = net_cross_bot_intents([
        {"bot_id": "1", "bot_name": "BotA", "symbol": "TCS.NS", "side": "BUY", "quantity": 10, "price": 4000.0},
        {"bot_id": "2", "bot_name": "BotB", "symbol": "TCS.NS", "side": "SELL", "quantity": 4, "price": 4000.0},
    ])
    assert len(netted["crossed_events"]) == 1
    assert netted["crossed_events"][0]["crossed_quantity"] == 4.0
    assert netted["net_orders"][0]["quantity"] == 6.0
    assert netted["net_orders"][0]["side"] == "BUY"

    # Daily loss breach must auto-pause
    fw_fail = evaluate_pre_trade_firewall(
        symbol="TCS.NS", side="BUY", quantity=5, price=4000.0, prev_close=4000.0,
        bot_budget=250_000.0, bot_cash_available=200_000.0, bot_daily_pnl_pct=-4.2,
        daily_max_loss_pct=3.0, existing_symbol_exposure=0.0, fleet_total_capital=250_000.0,
        max_single_stock_pct=30.0, enforce_rate_guard=False,
    )
    assert not fw_fail["approved"]
    assert fw_fail["recommended_state"] == "PAUSED_RISK"

    fw_ok = evaluate_pre_trade_firewall(
        symbol="TCS.NS", side="BUY", quantity=5, price=4000.0, prev_close=4000.0,
        bot_budget=250_000.0, bot_cash_available=200_000.0, bot_daily_pnl_pct=0.5,
        daily_max_loss_pct=3.0, existing_symbol_exposure=0.0, fleet_total_capital=250_000.0,
        max_single_stock_pct=30.0, enforce_rate_guard=False,
    )
    assert fw_ok["approved"]


def test_cusum_drift_detection() -> None:
    warm = compute_cusum_drift([0.5, -0.2])
    assert warm["status"] == "WARMING_UP"

    healthy = compute_cusum_drift([1.2, 0.8, 0.4, 1.5, 0.9], expected_mean_pct=0.5, expected_std_pct=2.0)
    assert healthy["status"] == "HEALTHY"

    breach = compute_cusum_drift([-4.5, -5.0, -3.8, -6.2, -4.1], expected_mean_pct=0.6, expected_std_pct=2.0)
    assert breach["status"] == "DRIFT_BREACH"


def test_broker_adapters_enforce_hitl_gate() -> None:
    statuses = list_broker_statuses()
    ids = {b["id"] for b in statuses}
    assert {"paper_desk", "zerodha_kite", "upstox_v2", "dhan_hq", "openalgo_bridge", "alpaca"} <= ids

    kite = get_broker_adapter("zerodha_kite")
    with pytest.raises(ValueError):
        kite.dispatch_hitl_order(
            symbol="BEL.NS", side="BUY", quantity=10, entry_price=300.0, human_confirmed=False
        )
    receipt = kite.dispatch_hitl_order(
        symbol="BEL.NS", side="BUY", quantity=10, entry_price=300.0, human_confirmed=True
    )
    assert receipt["status"] == "DISPATCHED_PAPER_SANDBOX"


def test_kernel_indicators_and_signal_eval() -> None:
    idx = pd.date_range("2026-01-01", periods=80, freq="D")
    closes = np.linspace(100.0, 145.0, 80) + np.sin(np.arange(80) * 0.4) * 2.5
    df = pd.DataFrame({
        "open": closes * 0.995,
        "high": closes * 1.01,
        "low": closes * 0.99,
        "close": closes,
        "volume": np.full(80, 500_000.0),
    }, index=idx)
    feat = compute_indicators_frame(df)
    assert {"sma20", "ema20", "rsi14", "macd", "atr14", "regime"} <= set(feat.columns)
    ast = AlgoStrategyAST.model_validate(PREBUILT_BOT_TEMPLATES[0]["ast"])
    sig = evaluate_entry_signal(ast, feat.iloc[-1])
    assert "enter" in sig and "regime" in sig

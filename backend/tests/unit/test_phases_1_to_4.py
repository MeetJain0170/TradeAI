"""Comprehensive unit & golden tests for Phases 1-4 and Phase 5 broker staging readiness."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.services.agents.llm_router import select_llm_route
from app.services.backtesting.meta_label import (
    TripleBarrierMetaLabeler,
    generate_triple_barrier_labels,
)
from app.services.backtesting.portfolio import round_trip_cost_bps, run_portfolio_backtest
from app.services.backtesting.regime import (
    classify_regime,
    dynamic_atr_multipliers,
    run_regime_routed_backtest,
)
from app.services.backtesting.walk_forward import (
    deflated_sharpe_ratio,
    monte_carlo_trade_bands,
    run_walk_forward_validation,
)
from app.services.market_data.nse_depth import compute_market_depth_signals
from app.services.mlops.attribution import (
    attribute_closed_trades,
    compute_agent_regime_weights,
)
from app.services.trading.broker_adapter import ZerodhaKiteAdapter


def _synthetic_ohlcv(n: int = 360, drift: float = 0.0005, vol: float = 0.015, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2024-01-01", periods=n)
    rets = rng.normal(drift, vol, size=n)
    close = 100.0 * np.cumprod(1.0 + rets)
    high = close * (1.0 + np.abs(rng.normal(0.008, 0.004, size=n)))
    low = close * (1.0 - np.abs(rng.normal(0.008, 0.004, size=n)))
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    volume = rng.integers(500_000, 2_500_000, size=n).astype(float)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume},
        index=dates,
    )


def test_phase1_regime_classifier_and_dynamic_atr() -> None:
    df = _synthetic_ohlcv(n=360, drift=0.0018, vol=0.012, seed=11)
    snap = classify_regime(df)
    assert snap.regime in {"TRENDING_UP", "TRENDING_DOWN", "RANGE", "HIGH_VOL_CHOP", "BREAKOUT_COIL"}
    assert 0.0 < snap.confidence <= 1.0
    assert snap.reward_risk_ratio > 1.0
    sl, tp = dynamic_atr_multipliers("TRENDING_UP", 1.1)
    assert tp > sl


def test_phase1_regime_routed_and_walk_forward() -> None:
    df = _synthetic_ohlcv(n=420, drift=0.0004, vol=0.018, seed=21)
    routed = run_regime_routed_backtest(df, cost_bps=25.0)
    assert routed["strategy"] == "regime_routed"
    assert "current_regime" in routed
    wf = run_walk_forward_validation(df, cost_bps=25.0)
    assert wf["folds_count"] >= 1
    assert 0.0 <= wf["deflated_sharpe_prob"] <= 1.0
    assert "return_p05_pct" in wf["monte_carlo"]
    assert deflated_sharpe_ratio(1.5, 252, 6) > deflated_sharpe_ratio(0.1, 252, 6)
    mc = monte_carlo_trade_bands([2.5, -1.2, 4.0, -0.8, 3.1], n_sims=200)
    assert mc["return_p95_pct"] >= mc["return_p05_pct"]


def test_phase2_portfolio_backtester_and_meta_labeler() -> None:
    assert round_trip_cost_bps("IN") > round_trip_cost_bps("US")
    price_map = {
        "RELIANCE.NS": _synthetic_ohlcv(320, drift=0.0006, vol=0.016, seed=1),
        "TCS.NS": _synthetic_ohlcv(320, drift=0.0004, vol=0.014, seed=2),
        "INFY.NS": _synthetic_ohlcv(320, drift=0.0005, vol=0.017, seed=3),
    }
    res = run_portfolio_backtest(price_map, market="IN", max_positions=3, max_corr=0.75)
    assert res["market"] == "IN"
    assert len(res["equity_curve"]) > 10
    assert "sortino" in res and "calmar" in res and "monte_carlo" in res

    df = price_map["RELIANCE.NS"]
    sigs = list(range(30, 290, 12))
    events = generate_triple_barrier_labels(df, sigs)
    assert len(events) >= 15
    ml = TripleBarrierMetaLabeler(threshold=0.55)
    eval_res = ml.fit_and_evaluate_purged(events, n_splits=4, embargo_bars=10)
    assert eval_res["status"] == "READY"
    assert 0.0 <= eval_res["brier_score"] <= 1.0


def test_phase3_two_tier_llm_router() -> None:
    fast = select_llm_route("TechnicalAnalysisAgent", default_model="qwen3:8b", fast_model="qwen3:4b")
    synth = select_llm_route("CoordinatorAgent", default_model="qwen3:8b", fast_model="qwen3:4b")
    assert fast.tier == "fast" and fast.model == "qwen3:4b"
    assert synth.tier == "synthesis" and synth.model == "qwen3:8b"


def test_phase4_attribution_agent_weights_and_nse_depth() -> None:
    attr = attribute_closed_trades(
        [
            {"return_pct": 6.2, "regime": "RANGE", "strategy": "mean_reversion"},
            {"return_pct": -2.1, "regime": "TRENDING_UP", "strategy": "breakout"},
            {"return_pct": 4.8, "regime": "RANGE", "strategy": "mean_reversion"},
        ]
    )
    assert attr["total_closed"] == 3
    assert attr["win_rate_pct"] == 66.7
    assert "RANGE" in attr["by_regime"]

    weights = compute_agent_regime_weights(
        [
            {"agent": "ChartPattern", "regime": "TRENDING_UP", "correct": True},
            {"agent": "ChartPattern", "regime": "TRENDING_UP", "correct": True},
            {"agent": "ChartPattern", "regime": "RANGE", "correct": False},
        ]
    )
    assert weights["ChartPattern"]["TRENDING_UP"] > weights["ChartPattern"]["RANGE"]

    depth = compute_market_depth_signals(_synthetic_ohlcv(260), "RELIANCE.NS")
    assert depth["available"] is True
    assert depth["market"] == "IN"
    assert depth["flow_bias"] in {"ACCUMULATION", "DISTRIBUTION", "NEUTRAL"}


def test_phase5_broker_staging_requires_hitl_confirmation() -> None:
    adapter = ZerodhaKiteAdapter()
    with pytest.raises(ValueError, match="Human-in-the-loop"):
        adapter.stage_bracket_order(
            symbol="RELIANCE.NS", side="BUY", quantity=10, entry_price=1300.0, human_confirmed=False
        )
    staged = adapter.stage_bracket_order(
        symbol="RELIANCE.NS",
        side="BUY",
        quantity=10,
        entry_price=1300.0,
        stop_loss=1250.0,
        target_price=1400.0,
        human_confirmed=True,
    )
    assert staged["order_type"] == "BRACKET_GTT"
    assert staged["symbol"] == "RELIANCE.NS"

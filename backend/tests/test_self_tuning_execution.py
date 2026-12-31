"""Unit tests for the Almgren-Chriss Self-Tuning Quant Execution Engine."""

from __future__ import annotations

import math

from app.services.quant.self_tuning_execution import select_optimal_quant_parameters


def test_high_vol_stock_auto_selects_multi_slice_vwap() -> None:
    # Alternating +-4% swings -> high realized volatility
    closes = [100.0 * (1.04 if i % 2 == 0 else 0.96) for i in range(80)]
    res = select_optimal_quant_parameters(closes=closes, volumes=[200_000.0] * 80)
    assert res["execution_algo"] == "VWAP"
    assert res["slices"] >= 5
    assert res["overrideable"] is True


def test_prompt_override_respects_user_twap_and_slices() -> None:
    closes = [100.0 * math.exp(0.001 * i) for i in range(80)]
    res = select_optimal_quant_parameters(
        closes=closes,
        volumes=[5_000_000.0] * 80,
        user_prompt="Use TWAP with 9 slices and conservative sizing",
    )
    assert res["execution_algo"] == "TWAP"
    assert res["slices"] == 9
    assert "algo=TWAP" in res["prompt_overrides_applied"]
    assert "slices=9" in res["prompt_overrides_applied"]


def test_bear_regime_caps_kelly_position_size() -> None:
    closes = [120.0 - 0.3 * i for i in range(80)]
    res = select_optimal_quant_parameters(
        closes=closes,
        markov_consensus="CONSENSUS_BEAR",
        carver_forecast=-12.0,
    )
    assert res["kelly_position_size_pct"] <= 3.0

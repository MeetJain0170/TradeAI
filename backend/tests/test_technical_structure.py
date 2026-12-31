"""Unit and regime verification tests for the 6-pillar institutional Technicals engine."""

from __future__ import annotations

import time
import numpy as np

from app.services.quant.technical_structure import analyze_technical_structure


def _make_uptrend(n: int = 200) -> tuple[list[float], list[float], list[float], list[float]]:
    rng = np.random.default_rng(42)
    t = np.arange(n, dtype=float)
    # Clean higher-highs / higher-lows wave + steady upward drift
    closes = 100.0 + 0.55 * t + 3.5 * np.sin(t / 4.0) + rng.normal(0, 0.2, n)
    highs = closes + 1.8
    lows = closes - 1.5
    volumes = np.full(n, 1_500_000.0)
    volumes[-10:] = 2_200_000.0  # accumulation
    return highs.tolist(), lows.tolist(), closes.tolist(), volumes.tolist()


def _make_downtrend_with_bounce(n: int = 200) -> tuple[list[float], list[float], list[float], list[float]]:
    t = np.arange(n, dtype=float)
    # Strong weekly Stage 4 downtrend followed by a short 12-bar counter-trend bounce
    closes = 260.0 - 0.70 * t + 2.5 * np.sin(t / 4.0)
    closes[-12:] = closes[-13] + np.linspace(0.5, 9.0, 12)
    highs = closes + 1.6
    lows = closes - 1.6
    volumes = np.full(n, 1_200_000.0)
    return highs.tolist(), lows.tolist(), closes.tolist(), volumes.tolist()


def test_stage2_uptrend_and_constance_brown_rsi() -> None:
    highs, lows, closes, volumes = _make_uptrend(200)
    res = analyze_technical_structure(
        price=closes[-1],
        highs=highs,
        lows=lows,
        closes=closes,
        volumes=volumes,
        indicators={"RSI14": 74.0},
    )
    assert res["weinstein_stage"] == "STAGE_2_MARKUP"
    assert res["composite_score"] > 0.30
    # Constance Brown: RSI 74 in Stage 2 bull trend must NOT be penalized as bearish
    assert res["pillar_scores"]["regime_momentum"] > 0.0
    assert res["invalidation_price"] < closes[-1]
    assert res["anchored_vwap_52w_low"] is not None
    assert len(res["pillar_scores"]) == 6


def test_mtf_conflict_gate_caps_counter_trend_bounce() -> None:
    highs, lows, closes, volumes = _make_downtrend_with_bounce(200)
    res = analyze_technical_structure(
        price=closes[-1],
        highs=highs,
        lows=lows,
        closes=closes,
        volumes=volumes,
    )
    assert res["weinstein_stage"] == "STAGE_4_MARKDOWN"
    # Composite must never be strongly bullish against Weekly Stage 4
    assert res["composite_score"] <= 0.15


def test_minervini_vcp_coil_detection() -> None:
    highs, lows, closes, volumes = _make_uptrend(160)
    # Create tight volatility contraction + drying volume in final 10 bars
    base = closes[-11]
    for i in range(-10, 0):
        closes[i] = base + 0.15 * (i + 10)
        highs[i] = closes[i] + 0.25
        lows[i] = closes[i] - 0.25
        volumes[i] = 600_000.0
    res = analyze_technical_structure(
        price=closes[-1],
        highs=highs,
        lows=lows,
        closes=closes,
        volumes=volumes,
    )
    assert res["vcp_coil"] is True


def test_latency_under_15ms() -> None:
    highs, lows, closes, volumes = _make_uptrend(260)
    t0 = time.perf_counter()
    analyze_technical_structure(
        price=closes[-1],
        highs=highs,
        lows=lows,
        closes=closes,
        volumes=volumes,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 15.0, f"Expected <15ms, got {elapsed_ms:.2f}ms"

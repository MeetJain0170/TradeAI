"""Synthetic geometry & context-gating tests for the Blockbuster Chartist Engine."""

from __future__ import annotations

import time
import numpy as np

from app.services.quant.chart_patterns import analyze_chart_patterns


def _bars_from_closes(closes: list[float], vol: float = 1_000_000.0) -> list[dict[str, float]]:
    bars = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i > 0 else c
        hi = max(o, c) * 1.006
        lo = min(o, c) * 0.994
        bars.append({"open": o, "high": hi, "low": lo, "close": c, "volume": vol})
    return bars


def test_double_bottom_w_pattern_and_measured_move() -> None:
    # Construct a clean W-shape: drop to 100 -> rally to 114 -> retest 100.5 -> breakout to 116
    seg1 = np.linspace(118, 100, 15)
    seg2 = np.linspace(100, 114, 15)
    seg3 = np.linspace(114, 100.5, 15)
    seg4 = np.linspace(100.5, 116, 12)
    closes = np.concatenate([seg1, seg2, seg3, seg4]).tolist()
    bars = _bars_from_closes(closes)
    bars[-1]["volume"] = 2_000_000.0  # breakout volume
    res = analyze_chart_patterns(price=closes[-1], bars=bars)
    names = [m["name"] for m in res["macro_patterns"]]
    assert "Double Bottom (W)" in names
    assert res["score"] > 0.25
    db = next(m for m in res["macro_patterns"] if m["name"] == "Double Bottom (W)")
    assert db["measured_move_target"] > db["trigger_price"]


def test_bull_flag_detection() -> None:
    base = np.full(15, 100.0)
    pole = np.linspace(100.0, 116.0, 10)  # +16% flagpole
    flag = np.linspace(115.5, 113.5, 9)   # tight orderly pullback
    closes = np.concatenate([base, pole, flag]).tolist()
    bars = _bars_from_closes(closes, vol=2_000_000.0)
    for i in range(-8, 0):
        bars[i]["volume"] = 1_100_000.0  # drying volume in flag
    res = analyze_chart_patterns(price=closes[-1], bars=bars)
    names = [m["name"] for m in res["macro_patterns"]]
    assert "Bull Flag" in names


def test_context_gated_hammer_ignored_without_pullback() -> None:
    # Flat/rising 20-bar tape -> Hammer in mid-air must NOT score positively
    closes = np.linspace(100.0, 106.0, 20).tolist()
    bars = _bars_from_closes(closes)
    bars[-1] = {"open": 106.0, "high": 106.2, "low": 103.5, "close": 106.1, "volume": 1_200_000.0}
    res = analyze_chart_patterns(price=106.1, bars=bars)
    assert any("Mid-Range" in p for p in res["candlestick_patterns"])
    assert res["score"] <= 0.05


def test_bear_trap_failed_breakdown() -> None:
    closes = [105.0] * 22 + [98.0, 106.5]
    bars = _bars_from_closes(closes)
    bars[-2]["low"] = 97.0
    bars[-1]["volume"] = 2_200_000.0
    res = analyze_chart_patterns(price=106.5, bars=bars)
    names = [m["name"] for m in res["macro_patterns"]]
    assert "Bear Trap (Failed Breakdown)" in names
    assert res["score"] > 0.30


def test_chart_patterns_latency_under_15ms() -> None:
    closes = (100 + np.cumsum(np.random.default_rng(7).normal(0.05, 1.0, 180))).tolist()
    bars = _bars_from_closes(closes)
    t0 = time.perf_counter()
    analyze_chart_patterns(price=closes[-1], bars=bars)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 15.0, f"Expected <15ms, got {elapsed_ms:.2f}ms"

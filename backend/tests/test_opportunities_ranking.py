"""Unit tests for the Institutional Cross-Sectional Opportunities Ranker."""

from __future__ import annotations

import time

from app.services.intelligence.institutional_ranker import (
    apply_institutional_cross_sectional_ranking,
)


def test_liquid_stage2_leader_outranks_illiquid_spike_and_downtrend() -> None:
    items = [
        {
            "symbol": "LEADER.NS",
            "market": "IN",
            "price": 1500.0,
            "avg_volume_30d": 500_000,  # 75 Cr MDVT (passes 2 Cr gate)
            "perf_3m": 22.0,
            "perf_6m": 38.0,
            "high_52w": 1540.0,
            "roe": 0.26,
            "pe": 24.0,
            "sma20": 1460.0,
            "sma50": 1400.0,
            "sma200": 1250.0,
            "adx": 28.0,
            "rsi": 60.0,
            "day_change_pct": 1.4,
        },
        {
            "symbol": "PENNYSPIKE.NS",
            "market": "IN",
            "price": 25.0,
            "avg_volume_30d": 50_000,  # 12.5L MDVT (fails 2 Cr institutional liquidity gate!)
            "perf_3m": 45.0,
            "perf_6m": 80.0,
            "high_52w": 25.0,
            "roe": 0.04,
            "pe": 95.0,
            "sma20": 21.0,
            "sma50": 18.0,
            "sma200": 15.0,
            "adx": 35.0,
            "rsi": 86.0,
            "day_change_pct": 18.0,  # vertical blow-off
        },
        {
            "symbol": "VALUETRAP.NS",
            "market": "IN",
            "price": 180.0,
            "avg_volume_30d": 400_000,
            "perf_3m": -15.0,
            "perf_6m": -28.0,
            "high_52w": 310.0,
            "roe": 0.05,
            "pe": 9.0,
            "sma20": 195.0,
            "sma50": 210.0,
            "sma200": 240.0,  # below 200-DMA!
            "adx": 24.0,
            "rsi": 35.0,
            "day_change_pct": -1.2,
        },
    ]
    ranked = apply_institutional_cross_sectional_ranking(items)
    assert ranked[0]["symbol"] == "LEADER.NS"
    assert ranked[0]["grade"] in ("A+", "A")
    assert ranked[0]["institutional_liquidity_ok"] is True
    penny = next(x for x in ranked if x["symbol"] == "PENNYSPIKE.NS")
    assert penny["institutional_liquidity_ok"] is False
    assert penny["conviction_score"] <= 68
    trap = next(x for x in ranked if x["symbol"] == "VALUETRAP.NS")
    assert trap["minervini_stage2_ok"] is False
    assert trap["conviction_score"] <= 68


def test_ranker_5000_stocks_under_150ms() -> None:
    items = [
        {
            "symbol": f"STK{i}.NS",
            "market": "IN",
            "price": 100.0 + (i % 500),
            "avg_volume_30d": 300_000,
            "perf_3m": (i % 40) - 10.0,
            "perf_6m": (i % 60) - 15.0,
            "high_52w": 650.0,
            "roe": 0.15,
            "pe": 20.0,
            "sma20": 95.0,
            "sma50": 90.0,
            "sma200": 80.0,
            "adx": 25.0,
            "rsi": 55.0,
            "day_change_pct": 0.8,
        }
        for i in range(5000)
    ]
    t0 = time.perf_counter()
    apply_institutional_cross_sectional_ranking(items)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 150.0, f"Expected <150ms for 5,000 stocks, got {elapsed_ms:.1f}ms"

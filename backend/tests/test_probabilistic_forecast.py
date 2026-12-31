"""Unit tests for the Institutional Probabilistic Forecast Engine."""

from __future__ import annotations

import time
import numpy as np

from app.services.quant.probabilistic_forecast import run_probabilistic_forecast


def _uptrend_closes(n: int = 200) -> list[float]:
    rng = np.random.default_rng(11)
    rets = rng.normal(0.0012, 0.012, n)
    return (100.0 * np.exp(np.cumsum(rets))).tolist()


def test_monotonic_quantile_cone_and_prob_up() -> None:
    closes = _uptrend_closes(200)
    res = run_probabilistic_forecast(price=closes[-1], closes=closes, horizon="medium")
    assert res["available"] is True
    q = res["quantiles"]
    assert q["p10_price"] < q["p25_price"] < q["p50_price"] < q["p75_price"] < q["p90_price"]
    assert 0.0 <= res["prob_up"] <= 1.0
    assert res["har_rv_annual_vol_pct"] > 0.0


def test_fundamental_anchor_tempers_overstretched_pe_on_long_horizon() -> None:
    closes = _uptrend_closes(200)
    res_cheap = run_probabilistic_forecast(
        price=closes[-1],
        closes=closes,
        horizon="long",
        fundamentals={"revenue_growth": 0.22, "pe": 14.0},
    )
    res_expensive = run_probabilistic_forecast(
        price=closes[-1],
        closes=closes,
        horizon="long",
        fundamentals={"revenue_growth": 0.02, "pe": 80.0},
    )
    assert res_cheap["expected_return_pct"] > res_expensive["expected_return_pct"]


def test_high_vix_widens_downside_p10_tail() -> None:
    closes = _uptrend_closes(200)
    calm = run_probabilistic_forecast(
        price=closes[-1], closes=closes, horizon="medium", macro_regime={"india_vix": 12.0}
    )
    stressed = run_probabilistic_forecast(
        price=closes[-1], closes=closes, horizon="medium", macro_regime={"india_vix": 28.0}
    )
    assert stressed["downside_tail_multiplier"] > calm["downside_tail_multiplier"]
    assert stressed["quantiles"]["p10_price"] < calm["quantiles"]["p10_price"]


def test_probabilistic_forecast_latency_under_20ms() -> None:
    closes = _uptrend_closes(250)
    t0 = time.perf_counter()
    run_probabilistic_forecast(price=closes[-1], closes=closes, horizon="medium")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 20.0, f"Expected <20ms, got {elapsed_ms:.2f}ms"

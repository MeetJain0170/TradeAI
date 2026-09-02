"""Unit tests for the Phase 5 feature pipeline."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pandas as pd
import pytest

from app.services.feature_engineering.calculator import calculate_features
from app.services.feature_engineering.options import calculate_pcr
from app.services.feature_engineering.pipeline import trim_to_period, warmup_period
from app.services.feature_engineering.schema import (
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
    feature_schema,
)


def make_bars(count: int = 240) -> list[SimpleNamespace]:
    start = datetime(2025, 1, 1, tzinfo=UTC)
    bars: list[SimpleNamespace] = []
    for i in range(count):
        close = 100.0 + i * 0.25 + (i % 7) * 0.15
        bars.append(
            SimpleNamespace(
                timestamp=start + timedelta(days=i),
                open=Decimal(str(close - 0.4)),
                high=Decimal(str(close + 1.0)),
                low=Decimal(str(close - 1.0)),
                close=Decimal(str(close)),
                volume=100_000 + i * 100,
            )
        )
    return bars


def test_phase5_feature_set_is_present() -> None:
    result = calculate_features(make_bars())
    assert len(result) == 240
    latest = result[-1]["indicators"]
    assert set(FEATURE_NAMES) <= set(latest)
    assert latest["SMA200"] is not None
    assert latest["ICHIMOKU_SPAN_B"] is not None
    assert latest["VP_POC"] is not None
    assert latest["ROLLING_VOLATILITY_20"] is not None


def test_short_history_returns_null_for_long_lookbacks() -> None:
    result = calculate_features(make_bars(30))
    latest = result[-1]["indicators"]
    assert latest["SMA20"] is not None
    assert latest["SMA200"] is None
    assert latest["ICHIMOKU_SPAN_B"] is None
    assert latest["VP_POC"] is None


def test_feature_values_are_finite_and_json_safe() -> None:
    result = calculate_features(make_bars())
    for bar in result:
        for value in bar["indicators"].values():
            if value is not None:
                assert pd.notna(value)
                assert float(value) == float(value)


def test_pcr_uses_open_interest_and_volume() -> None:
    options = [
        SimpleNamespace(option_type="call", open_interest=100, volume=20),
        SimpleNamespace(option_type="call", open_interest=300, volume=30),
        SimpleNamespace(option_type="put", open_interest=200, volume=40),
        SimpleNamespace(option_type="put", open_interest=100, volume=10),
    ]
    result = calculate_pcr(options)
    assert result["put_call_ratio_oi"] == pytest.approx(0.75)
    assert result["put_call_ratio_volume"] == pytest.approx(1.0)
    assert result["put_open_interest"] == 300
    assert result["call_open_interest"] == 400


def test_pcr_handles_missing_call_side() -> None:
    options = [SimpleNamespace(option_type="put", open_interest=100, volume=10)]
    result = calculate_pcr(options)
    assert result["put_call_ratio_oi"] is None
    assert result["put_call_ratio_volume"] is None


def test_warmup_periods_cover_long_features() -> None:
    assert warmup_period("1mo", "1d") == "1y"
    assert warmup_period("1mo", "1h") == "1y"
    assert warmup_period("1d", "5m") == "60d"


def test_trim_to_requested_period() -> None:
    bars = make_bars(100)
    trimmed = trim_to_period(bars, "1mo")
    assert len(trimmed) < len(bars)
    assert trimmed[-1].timestamp == bars[-1].timestamp


def test_feature_schema_is_versioned() -> None:
    schema = feature_schema()
    assert schema["version"] == FEATURE_SCHEMA_VERSION
    assert schema["bar_feature_count"] == len(FEATURE_NAMES)
    assert schema["count"] == len(schema["features"])
    assert schema["snapshot_feature_count"] == 2


def test_zero_volume_history_is_safe() -> None:
    bars = make_bars(120)
    for bar in bars:
        bar.volume = 0
    result = calculate_features(bars)
    assert len(result) == 120
    assert result[-1]["indicators"]["VP_POC"] is None
    assert result[-1]["indicators"]["VWAP"] is None


def test_feature_pipeline_trims_after_calculation() -> None:
    from app.services.feature_engineering.pipeline import FeaturePipeline

    bars = make_bars(240)
    pipeline = FeaturePipeline(period="1mo", interval="1d")
    result = pipeline.prepare(bars)
    assert len(result) < 240
    assert result[-1]["indicators"]["SMA200"] is not None

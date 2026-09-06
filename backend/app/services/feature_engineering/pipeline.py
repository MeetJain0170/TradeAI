"""Orchestration utilities for the Phase 5 feature pipeline."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from app.services.feature_engineering.calculator import calculate_features

# Conservative warm-up periods selected to make 200-period features usable.
WARMUP_PERIODS: dict[str, dict[str, str]] = {
    "1m": {
        "1d": "7d",
        "5d": "7d",
        "1mo": "7d",
        "3mo": "7d",
        "6mo": "7d",
        "1y": "7d",
        "5y": "7d",
        "max": "7d",
    },
    "5m": {
        "1d": "60d",
        "5d": "60d",
        "1mo": "60d",
        "3mo": "60d",
        "6mo": "60d",
        "1y": "60d",
        "5y": "60d",
        "max": "60d",
    },
    "15m": {
        "1d": "60d",
        "5d": "60d",
        "1mo": "60d",
        "3mo": "60d",
        "6mo": "60d",
        "1y": "60d",
        "5y": "60d",
        "max": "60d",
    },
    "1h": {
        "1d": "1y",
        "5d": "1y",
        "1mo": "1y",
        "3mo": "1y",
        "6mo": "1y",
        "1y": "2y",
        "5y": "2y",
        "max": "2y",
    },
    "1d": {
        "1d": "1y",
        "5d": "1y",
        "1mo": "1y",
        "3mo": "1y",
        "6mo": "2y",
        "1y": "3y",
        "5y": "7y",
        "max": "max",
    },
    "1wk": {
        "1d": "5y",
        "5d": "5y",
        "1mo": "5y",
        "3mo": "5y",
        "6mo": "5y",
        "1y": "7y",
        "5y": "10y",
        "max": "max",
    },
}

PERIOD_DAYS: dict[str, int] = {
    "1d": 1,
    "5d": 5,
    "1mo": 31,
    "3mo": 92,
    "6mo": 183,
    "1y": 365,
    "5y": 1825,
}


def warmup_period(period: str, interval: str) -> str:
    """Return the provider period required to calculate Phase 5 features."""
    return WARMUP_PERIODS.get(interval, WARMUP_PERIODS["1d"]).get(period, period)


def trim_to_period(bars: list[Any], period: str) -> list[Any]:
    """Trim warm-up bars back to the requested period using the newest timestamp."""
    if not bars or period == "max" or period not in PERIOD_DAYS:
        return bars

    end = max(bar.timestamp for bar in bars)
    cutoff = end - timedelta(days=PERIOD_DAYS[period])
    return [bar for bar in bars if bar.timestamp >= cutoff]


def calculate_warmup_features(bars: list[Any]) -> list[dict[str, Any]]:
    """Calculate features on the full warm-up dataset."""
    return calculate_features(bars)


class FeaturePipeline:
    """Canonical Phase 5 pipeline used by API and future ML dataset builders."""

    def __init__(self, period: str, interval: str) -> None:
        self.period = period
        self.interval = interval
        self.warmup_period = warmup_period(period, interval)

    def prepare(self, bars: list[Any]) -> list[dict[str, Any]]:
        """Calculate on warm-up history and return only requested bars."""
        calculated = calculate_warmup_features(bars)
        requested = trim_to_period(bars, self.period)
        timestamps = {bar.timestamp for bar in requested}
        return [item for item in calculated if item["timestamp"] in timestamps]

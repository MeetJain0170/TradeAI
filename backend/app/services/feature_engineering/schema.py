"""Stable feature definitions used by analytics and future ML pipelines."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

FEATURE_SCHEMA_VERSION = "1.0.0"


@dataclass(frozen=True, slots=True)
class FeatureDefinition:
    name: str
    category: str
    description: str
    lookback: int
    unit: str
    scope: str = "bar"


FEATURE_DEFINITIONS: tuple[FeatureDefinition, ...] = (
    FeatureDefinition("SMA20", "trend", "20-period simple moving average", 20, "price"),
    FeatureDefinition("SMA50", "trend", "50-period simple moving average", 50, "price"),
    FeatureDefinition(
        "SMA200", "trend", "200-period simple moving average", 200, "price"
    ),
    FeatureDefinition(
        "EMA9", "trend", "9-period exponential moving average", 9, "price"
    ),
    FeatureDefinition(
        "EMA20", "trend", "20-period exponential moving average", 20, "price"
    ),
    FeatureDefinition(
        "EMA50", "trend", "50-period exponential moving average", 50, "price"
    ),
    FeatureDefinition(
        "EMA200", "trend", "200-period exponential moving average", 200, "price"
    ),
    FeatureDefinition(
        "ICHIMOKU_CONVERSION", "trend", "Ichimoku conversion line", 9, "price"
    ),
    FeatureDefinition("ICHIMOKU_BASE", "trend", "Ichimoku base line", 26, "price"),
    FeatureDefinition(
        "ICHIMOKU_SPAN_A", "trend", "Ichimoku leading span A", 52, "price"
    ),
    FeatureDefinition(
        "ICHIMOKU_SPAN_B", "trend", "Ichimoku leading span B", 52, "price"
    ),
    FeatureDefinition(
        "SUPERTREND", "trend", "SuperTrend (10, 3.0x ATR) trailing trend line", 14, "price"
    ),
    FeatureDefinition(
        "SUPERTREND_DIR", "trend", "SuperTrend regime (+1 bullish / -1 bearish)", 14, "signal"
    ),
    FeatureDefinition(
        "DONCHIAN_UPPER", "volatility", "20-period Donchian upper breakout channel", 20, "price"
    ),
    FeatureDefinition(
        "DONCHIAN_MID", "volatility", "20-period Donchian midline", 20, "price"
    ),
    FeatureDefinition(
        "DONCHIAN_LOWER", "volatility", "20-period Donchian lower channel", 20, "price"
    ),
    FeatureDefinition(
        "KELTNER_UPPER", "volatility", "20-period Keltner upper channel (2.0x ATR)", 20, "price"
    ),
    FeatureDefinition(
        "KELTNER_LOWER", "volatility", "20-period Keltner lower channel (2.0x ATR)", 20, "price"
    ),
    FeatureDefinition(
        "RSI14", "momentum", "14-period relative strength index", 14, "index"
    ),
    FeatureDefinition("STOCH_K", "momentum", "Stochastic oscillator K", 14, "index"),
    FeatureDefinition("STOCH_D", "momentum", "Stochastic oscillator D", 14, "index"),
    FeatureDefinition("WILLIAMS_R", "momentum", "Williams percent R", 14, "percent"),
    FeatureDefinition("ROC", "momentum", "12-period rate of change", 13, "percent"),
    FeatureDefinition(
        "CCI20", "momentum", "20-period commodity channel index", 20, "index"
    ),
    FeatureDefinition("MACD", "momentum", "MACD line", 35, "price"),
    FeatureDefinition("MACD_SIGNAL", "momentum", "MACD signal line", 35, "price"),
    FeatureDefinition("MACD_HISTOGRAM", "momentum", "MACD histogram", 35, "price"),
    FeatureDefinition(
        "ATR14", "volatility", "14-period average true range", 14, "price"
    ),
    FeatureDefinition("BB_MIDDLE", "volatility", "Bollinger middle band", 20, "price"),
    FeatureDefinition("BB_UPPER", "volatility", "Bollinger upper band", 20, "price"),
    FeatureDefinition("BB_LOWER", "volatility", "Bollinger lower band", 20, "price"),
    FeatureDefinition("BB_WIDTH", "volatility", "Bollinger band width", 20, "percent"),
    FeatureDefinition(
        "BB_PERCENT", "volatility", "Bollinger percent position", 20, "ratio"
    ),
    FeatureDefinition(
        "ADX14", "trend_strength", "14-period average directional index", 14, "index"
    ),
    FeatureDefinition(
        "ADX_POSITIVE", "trend_strength", "positive directional index", 14, "index"
    ),
    FeatureDefinition(
        "ADX_NEGATIVE", "trend_strength", "negative directional index", 14, "index"
    ),
    FeatureDefinition("OBV", "volume", "on-balance volume", 1, "volume"),
    FeatureDefinition("MFI14", "volume", "14-period money flow index", 14, "index"),
    FeatureDefinition(
        "VWAP", "volume", "cumulative volume weighted average price", 1, "price"
    ),
    FeatureDefinition(
        "VOLUME_SMA20", "volume", "20-period average volume", 20, "volume"
    ),
    FeatureDefinition(
        "VP_POC",
        "volume_profile",
        "rolling volume-profile point of control",
        100,
        "price",
    ),
    FeatureDefinition(
        "VP_VAH",
        "volume_profile",
        "rolling volume-profile value area high",
        100,
        "price",
    ),
    FeatureDefinition(
        "VP_VAL",
        "volume_profile",
        "rolling volume-profile value area low",
        100,
        "price",
    ),
    FeatureDefinition(
        "VP_POSITION",
        "volume_profile",
        "close position relative to value area",
        100,
        "ratio",
    ),
    FeatureDefinition("RETURN_1", "returns", "one-period simple return", 1, "ratio"),
    FeatureDefinition("RETURN_5", "returns", "five-period simple return", 5, "ratio"),
    FeatureDefinition(
        "RETURN_20", "returns", "twenty-period simple return", 20, "ratio"
    ),
    FeatureDefinition("HIGH_LOW_RANGE", "price", "intrabar high-low range", 1, "price"),
    FeatureDefinition(
        "HIGH_LOW_RANGE_PCT",
        "price",
        "intrabar high-low range as percent of close",
        1,
        "percent",
    ),
    FeatureDefinition(
        "ATR_PERCENT", "volatility", "ATR as percent of close", 14, "percent"
    ),
    FeatureDefinition(
        "ROLLING_MEAN_20", "statistics", "20-period rolling close mean", 20, "price"
    ),
    FeatureDefinition(
        "ROLLING_STD_20",
        "statistics",
        "20-period rolling close standard deviation",
        20,
        "price",
    ),
    FeatureDefinition(
        "ROLLING_VOLATILITY_20",
        "statistics",
        "annualized 20-period return volatility",
        20,
        "ratio",
    ),
    FeatureDefinition(
        "Z_SCORE_20", "statistics", "20-period close z-score", 20, "index"
    ),
    FeatureDefinition(
        "PCR_OI", "options", "Put/call ratio by open interest", 1, "ratio", "snapshot"
    ),
    FeatureDefinition(
        "PCR_VOLUME", "options", "Put/call ratio by volume", 1, "ratio", "snapshot"
    ),
)

FEATURE_NAMES = tuple(item.name for item in FEATURE_DEFINITIONS if item.scope == "bar")
SNAPSHOT_FEATURE_NAMES = tuple(
    item.name for item in FEATURE_DEFINITIONS if item.scope == "snapshot"
)


def feature_schema() -> dict[str, Any]:
    return {
        "version": FEATURE_SCHEMA_VERSION,
        "count": len(FEATURE_DEFINITIONS),
        "bar_feature_count": len(FEATURE_NAMES),
        "snapshot_feature_count": len(SNAPSHOT_FEATURE_NAMES),
        "features": [
            {
                "name": item.name,
                "category": item.category,
                "description": item.description,
                "lookback": item.lookback,
                "unit": item.unit,
                "scope": item.scope,
                "availability": f"requires approximately {item.lookback} observations",
            }
            for item in FEATURE_DEFINITIONS
        ],
    }

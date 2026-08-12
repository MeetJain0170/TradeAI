"""TraderAI feature-engineering service."""

from __future__ import annotations

from typing import Any

import math

from app.services.feature_engineering.indicators import (
    build_dataframe,
    calculate_indicators,
)


def _clean_value(value: Any) -> Any:
    """Convert pandas/numpy NaN values into JSON-safe None."""

    if value is None:
        return None

    try:
        if math.isnan(float(value)):
            return None
    except (TypeError, ValueError):
        pass

    return float(value)


def calculate_features(
    bars: list[Any],
) -> list[dict[str, Any]]:
    """Calculate indicators for every OHLCV bar."""

    df = build_dataframe(bars)

    if df.empty:
        return []

    df = calculate_indicators(df)

    indicator_columns = [
        "SMA20",
        "SMA50",
        "SMA200",

        "EMA9",
        "EMA20",
        "EMA50",
        "EMA200",

        "RSI14",
        "STOCH_K",
        "STOCH_D",
        "WILLIAMS_R",
        "ROC",
        "CCI20",

        "MACD",
        "MACD_SIGNAL",
        "MACD_HISTOGRAM",

        "ATR14",

        "BB_MIDDLE",
        "BB_UPPER",
        "BB_LOWER",
        "BB_WIDTH",
        "BB_PERCENT",

        "ADX14",
        "ADX_POSITIVE",
        "ADX_NEGATIVE",

        "OBV",
        "MFI14",
        "VWAP",
        "VOLUME_SMA20",

        "RETURN_1",
        "RETURN_5",
        "RETURN_20",

        "HIGH_LOW_RANGE",
        "ATR_PERCENT",
    ]

    results = []

    for index, row in df.iterrows():
        indicators = {}

        for column in indicator_columns:
            indicators[column] = _clean_value(
                row.get(column)
            )

        results.append(
            {
                "timestamp": row["timestamp"],
                "close": float(row["close"]),
                "indicators": indicators,
            }
        )

    return results
"""Feature-pipeline facade for TradeAI."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from app.services.feature_engineering.indicators import (
    build_dataframe,
    calculate_indicators,
)
from app.services.feature_engineering.schema import (
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
)


def _clean_value(value: Any) -> Any:
    if value is None:
        return None
    try:
        numeric = float(value)
        if not math.isfinite(numeric):
            return None
        return numeric
    except (TypeError, ValueError):
        return value


def calculate_feature_dataframe(bars: list[Any]) -> pd.DataFrame:
    """Build and calculate the canonical Phase 5 feature DataFrame."""
    return calculate_indicators(build_dataframe(bars))


def calculate_features(bars: list[Any]) -> list[dict[str, Any]]:
    """Calculate the canonical feature set for every OHLCV bar."""
    df = calculate_feature_dataframe(bars)
    if df.empty:
        return []

    results: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        indicators = {name: _clean_value(row.get(name)) for name in FEATURE_NAMES}
        results.append(
            {
                "timestamp": row["timestamp"],
                "open": float(row["open"]),
                "high": float(row["high"]),
                "low": float(row["low"]),
                "close": float(row["close"]),
                "volume": int(row["volume"]),
                "indicators": indicators,
            }
        )
    return results


def feature_pipeline_info() -> dict[str, object]:
    return {
        "version": FEATURE_SCHEMA_VERSION,
        "feature_count": len(FEATURE_NAMES),
        "feature_names": list(FEATURE_NAMES),
    }

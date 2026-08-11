"""Schemas for technical-analysis features."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class IndicatorValues(BaseModel):
    """Technical indicator values for a single candle."""

    model_config = {
        "extra": "allow",
    }


class FeatureBar(BaseModel):
    """OHLCV timestamp with calculated indicators."""

    timestamp: datetime
    close: float
    indicators: dict[str, Any]


class FeaturesResponse(BaseModel):
    """Technical-analysis response."""

    symbol: str
    interval: str
    period: str
    count: int
    bars: list[FeatureBar] = Field(
        default_factory=list
    )
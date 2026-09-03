"""Pydantic schemas for technical-analysis features."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class IndicatorValues(BaseModel):
    model_config = {"extra": "allow"}


class FeatureBar(BaseModel):
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    indicators: dict[str, Any]


class PCRSummary(BaseModel):
    put_call_ratio_oi: float | None = None
    put_call_ratio_volume: float | None = None
    put_open_interest: int | None = None
    call_open_interest: int | None = None
    put_volume: int | None = None
    call_volume: int | None = None
    contracts: int = 0
    source: str | None = None
    provider_note: str | None = None
    available: bool = False
    max_pain: float | None = None
    expiry: str | None = None


class FeaturesResponse(BaseModel):
    symbol: str
    interval: str
    period: str
    count: int
    feature_schema_version: str = "1.0.0"
    warmup_period: str | None = None
    bars: list[FeatureBar] = Field(default_factory=list)
    options: PCRSummary | None = None


class FeatureDefinitionResponse(BaseModel):
    name: str
    category: str
    description: str
    lookback: int
    unit: str
    scope: str = "bar"


class FeatureSchemaResponse(BaseModel):
    version: str
    count: int
    bar_feature_count: int = 0
    snapshot_feature_count: int = 0
    features: list[FeatureDefinitionResponse]

"""Typed forecasting contracts for TradeAI's local forecasting layer."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ForecastHorizon = Literal["short", "medium", "long"]
ForecastStatus = Literal["AVAILABLE", "PARTIAL", "UNAVAILABLE"]


class ForecastResult(BaseModel):
    symbol: str
    horizon: ForecastHorizon
    model_name: str
    model_version: str | None = None
    status: ForecastStatus = "AVAILABLE"
    timestamps: list[datetime] = Field(default_factory=list)
    point_forecast: list[float] = Field(default_factory=list)
    lower_bound: list[float] = Field(default_factory=list)
    upper_bound: list[float] = Field(default_factory=list)
    expected_return: float | None = None
    direction: str = "NEUTRAL"
    confidence: float = Field(default=0.0, ge=0, le=1)
    latency_ms: float = Field(default=0.0, ge=0)
    context_points: int = Field(default=0, ge=0)
    error: str | None = None


class ForecastEnsemble(BaseModel):
    symbol: str
    horizon: ForecastHorizon
    status: ForecastStatus = "AVAILABLE"
    models: list[ForecastResult] = Field(default_factory=list)
    point_forecast: list[float] = Field(default_factory=list)
    lower_bound: list[float] = Field(default_factory=list)
    upper_bound: list[float] = Field(default_factory=list)
    expected_return: float | None = None
    direction: str = "NEUTRAL"
    confidence: float = Field(default=0.0, ge=0, le=1)
    ensemble_confidence: float = Field(default=0.0, ge=0, le=1)
    individual_confidences: dict[str, float] = Field(default_factory=dict)
    agreement: str = "UNAVAILABLE"
    consensus_status: str = "UNAVAILABLE"
    single_model_only: bool = False
    failed_models: list[str] = Field(default_factory=list)
    score: float = Field(default=0.0, ge=-1, le=1)
    latency_ms: float = Field(default=0.0, ge=0)
    model_count: int = Field(default=0, ge=0)
    available_model_count: int = Field(default=0, ge=0)


class ForecastResponse(BaseModel):
    symbol: str
    horizon: ForecastHorizon
    current_price: float | None = None
    ensemble: ForecastEnsemble
    generated_at: datetime
    data_quality: dict[str, str] = Field(default_factory=dict)

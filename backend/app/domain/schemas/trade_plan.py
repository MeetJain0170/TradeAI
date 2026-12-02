"""Typed schemas for beginner-friendly multi-horizon Trade Plans and calibrated confidence."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

TradeHorizon = Literal["intraday", "swing", "positional", "long_term"]
TradeAction = Literal["BUY", "SELL", "HOLD", "AVOID"]
ConfidenceBand = Literal["HIGH", "MEDIUM", "LOW", "UNMEASURED"]
EvidenceQualityBand = Literal["STRONG", "ADEQUATE", "WEAK"]


class ConfidenceExplanation(BaseModel):
    """Honest, historically calibrated confidence paired with separate evidence quality."""

    calibrated_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    band: ConfidenceBand = "UNMEASURED"
    sample_size: int = Field(default=0, ge=0)
    calibration_scope: str = "uncalibrated"
    evidence_quality: EvidenceQualityBand = "WEAK"
    evidence_cap_applied: str | None = None
    plain_english: str


class HorizonRecommendation(BaseModel):
    """Actionable deterministic trade plan for one time window."""

    horizon: TradeHorizon
    label: str
    holding_period: str
    action: TradeAction
    short_sell_only: bool = False
    if_you_own: str
    if_you_dont_own: str
    entry_zone: list[float] = Field(default_factory=list)
    stop_loss: float | None = None
    target_1: float | None = None
    target_2: float | None = None
    risk_reward_ratio: float | None = None
    max_position_pct: float = Field(default=0.0, ge=0.0, le=1.0)
    valid_until: str
    pricing_basis: str = ""
    downgrade_reason: str | None = None
    score: float = Field(default=0.0, ge=-1.0, le=1.0)
    confidence: ConfidenceExplanation
    simple_reasons: list[str] = Field(default_factory=list)
    what_changes_our_mind: list[str] = Field(default_factory=list)


class TradePlan(BaseModel):
    """Complete multi-horizon plan built solely by deterministic Decision + Risk rules."""

    symbol: str
    canonical_name: str
    current_price: float | None = None
    currency_symbol: str = "₹"
    evidence_quality: EvidenceQualityBand = "WEAK"
    evidence_summary: str = ""
    horizons: dict[TradeHorizon, HorizonRecommendation] = Field(default_factory=dict)
    disclaimer: str = "Educational research, not SEBI-registered investment advice."
    generated_at: datetime

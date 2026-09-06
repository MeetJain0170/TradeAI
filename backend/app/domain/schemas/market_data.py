"""Pydantic schemas for Market Data domain and API models."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class QuoteResponse(BaseModel):
    """Normalized real-time quote payload."""

    model_config = ConfigDict(from_attributes=True)

    symbol: str = Field(description="Canonical symbol (e.g., AAPL).")
    price: Decimal = Field(description="Current market price.")
    open: Decimal | None = Field(default=None, description="Day opening price.")
    high: Decimal | None = Field(default=None, description="Day high price.")
    low: Decimal | None = Field(default=None, description="Day low price.")
    prev_close: Decimal | None = Field(
        default=None, description="Previous close price."
    )
    volume: int | None = Field(default=None, description="Trading volume.")
    currency: str | None = Field(default=None, description="Currency.")
    exchange: str | None = Field(default=None, description="Exchange.")
    name: str | None = Field(default=None, description="Instrument name.")
    provider: str = Field(description="Data provider name (e.g. yahoo).")
    provider_symbol: str = Field(description="Provider-specific symbol code.")
    fetched_at: datetime = Field(description="Timestamp when quote was fetched.")


class OHLCVBar(BaseModel):
    """Single OHLCV historical candle."""

    model_config = ConfigDict(from_attributes=True)

    timestamp: datetime = Field(description="Candle timestamp (UTC).")
    open: Decimal = Field(description="Opening price.")
    high: Decimal = Field(description="High price.")
    low: Decimal = Field(description="Low price.")
    close: Decimal = Field(description="Closing price.")
    volume: int = Field(description="Volume.")
    interval: str = Field(description="Time interval (e.g., 1d, 1h).")
    provider: str = Field(description="Provider name.")
    provider_symbol: str = Field(description="Provider-specific symbol code.")


class HistoryResponse(BaseModel):
    """Historical OHLCV response container."""

    symbol: str = Field(description="Canonical symbol.")
    interval: str = Field(description="Candle interval.")
    period: str = Field(description="Requested period string.")
    count: int = Field(description="Number of bars returned.")
    bars: list[OHLCVBar] = Field(
        default_factory=list, description="List of OHLCV candles."
    )


class IndexItem(BaseModel):
    """Single market index status item."""

    symbol: str = Field(description="Index symbol (e.g., ^GSPC).")
    name: str = Field(description="Index display name.")
    price: Decimal = Field(description="Current index value.")
    change: Decimal | None = Field(default=None, description="Absolute change.")
    change_pct: Decimal | None = Field(default=None, description="Percentage change.")
    provider: str = Field(description="Provider name.")
    provider_symbol: str = Field(description="Provider-specific symbol code.")


class IndicesResponse(BaseModel):
    """Response payload for market indices."""

    indices: list[IndexItem] = Field(
        default_factory=list, description="List of market indices."
    )


class OptionItem(BaseModel):
    symbol: str
    expiry: date
    strike: Decimal
    option_type: str
    last_price: Decimal | None = None
    volume: int | None = None
    open_interest: int | None = None
    provider: str
    provider_symbol: str
    delta: float | None = None
    gamma: float | None = None
    theta: float | None = None
    vega: float | None = None
    iv: float | None = None
    pop: float | None = None
    bid_price: Decimal | None = None
    ask_price: Decimal | None = None
    previous_open_interest: int | None = None
    previous_close: Decimal | None = None
    lot_size: int | None = None


class FutureItem(BaseModel):
    symbol: str
    expiry: date
    last_price: Decimal | None = None
    previous_close: Decimal | None = None
    volume: int | None = None
    open_interest: int | None = None
    previous_open_interest: int | None = None
    oi_day_high: int | None = None
    oi_day_low: int | None = None
    lot_size: int | None = None
    tick_size: Decimal | None = None
    underlying_symbol: str
    provider: str
    provider_symbol: str


class FuturesResponse(BaseModel):
    symbol: str
    count: int
    provider_note: str | None = None
    futures: list[FutureItem] = Field(default_factory=list)


class OptionsResponse(BaseModel):
    symbol: str
    count: int
    expiry: str | None = None
    expiries: list[str] = Field(default_factory=list)
    provider_note: str | None = None
    options: list[OptionItem] = Field(default_factory=list)


class DerivativeLevel(BaseModel):
    strike: float
    open_interest: int | None = None
    open_interest_change: int | None = None
    open_interest_change_pct: float | None = None
    volume: int | None = None
    iv: float | None = None


class DerivativeActivity(BaseModel):
    strike: float
    option_type: str
    volume: int
    open_interest: int
    volume_oi_ratio: float
    open_interest_change: int | None = None
    open_interest_change_pct: float | None = None
    reason: str


class DerivativeDataQuality(BaseModel):
    status: str
    options_count: int = 0
    futures_count: int = 0
    missing_fields: list[str] = Field(default_factory=list)


class DerivativeAnalyticsResponse(BaseModel):
    symbol: str
    spot_price: float | None = None
    selected_expiry: str | None = None
    expiries: list[str] = Field(default_factory=list)
    call_open_interest: int | None = None
    put_open_interest: int | None = None
    call_volume: int | None = None
    put_volume: int | None = None
    pcr_oi: float | None = None
    pcr_volume: float | None = None
    max_pain: float | None = None
    highest_call_oi: DerivativeLevel | None = None
    highest_put_oi: DerivativeLevel | None = None
    highest_call_oi_change: DerivativeLevel | None = None
    highest_put_oi_change: DerivativeLevel | None = None
    highest_call_volume: DerivativeLevel | None = None
    highest_put_volume: DerivativeLevel | None = None
    support_strike: float | None = None
    resistance_strike: float | None = None
    unusual_activity: list[DerivativeActivity] = Field(default_factory=list)
    iv_regime: str | None = None
    futures: list[FutureItem] = Field(default_factory=list)
    options: list[OptionItem] = Field(default_factory=list)
    positioning: str | None = None
    call_positioning: str | None = None
    put_positioning: str | None = None
    market_bias: str | None = None
    confidence: int | None = None
    provider_note: str | None = None
    data_quality: DerivativeDataQuality = Field(
        default_factory=lambda: DerivativeDataQuality(status="unavailable")
    )

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass
class RawQuote:
    symbol: str
    price: Decimal
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    prev_close: Decimal | None
    volume: int | None
    currency: str | None
    exchange: str | None
    name: str | None
    provider: str
    provider_symbol: str
    fetched_at: datetime


@dataclass
class RawOHLCV:
    symbol: str
    timestamp: datetime
    interval: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    provider: str
    provider_symbol: str


@dataclass
class RawOption:
    symbol: str
    expiry: date
    strike: Decimal
    option_type: str
    last_price: Decimal | None
    volume: int | None
    open_interest: int | None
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


@dataclass
class RawFuture:
    symbol: str
    expiry: date
    last_price: Decimal | None
    previous_close: Decimal | None
    volume: int | None
    open_interest: int | None
    previous_open_interest: int | None
    oi_day_high: int | None
    oi_day_low: int | None
    lot_size: int | None
    tick_size: Decimal | None
    provider: str
    provider_symbol: str
    underlying_symbol: str


@dataclass
class RawIndex:
    symbol: str
    name: str
    price: Decimal
    change: Decimal | None
    change_pct: Decimal | None
    provider: str
    provider_symbol: str


@dataclass
class ProviderHealth:
    healthy: bool
    provider: str
    latency_ms: float
    checked_at: datetime
    error: str | None = None

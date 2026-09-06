"""Schemas for market symbol search."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SymbolSearchResult(BaseModel):
    """A single searchable market instrument."""

    symbol: str
    name: str
    exchange: str | None = None
    quote_type: str | None = None
    exchange_display: str | None = None


class SymbolSearchResponse(BaseModel):
    """Market symbol search response."""

    query: str
    count: int
    results: list[SymbolSearchResult] = Field(default_factory=list)

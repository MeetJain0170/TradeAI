from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.domain.schemas.rag import Evidence


class NewsArticle(BaseModel):
    id: str
    title: str
    content: str
    source: str
    source_url: str | None = None
    symbol: str | None = None
    company: str | None = None
    published_at: datetime | None = None
    retrieved_at: datetime
    language: str = "en"
    author: str | None = None
    document_type: str = "NEWS"
    sentiment_label: str | None = None
    sentiment_score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class FundamentalsSnapshot(BaseModel):
    symbol: str
    company: str | None = None
    market_cap: float | None = None
    revenue: float | None = None
    revenue_growth: float | None = None
    ebitda: float | None = None
    ebitda_margin: float | None = None
    net_profit: float | None = None
    eps: float | None = None
    pe: float | None = None
    pb: float | None = None
    roe: float | None = None
    roce: float | None = None
    debt: float | None = None
    debt_to_equity: float | None = None
    cash_flow: float | None = None
    dividend: float | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    source: str
    retrieved_at: datetime


class CorporateEvent(BaseModel):
    event_id: str
    symbol: str
    event_type: str
    event_date: datetime | None = None
    title: str
    source: str
    source_url: str | None = None
    importance: str = "normal"
    metadata: dict[str, Any] = Field(default_factory=dict)


class SentimentSummary(BaseModel):
    overall: str = "unavailable"
    positive: int = 0
    neutral: int = 0
    negative: int = 0
    average_score: float | None = None
    window: str = "available_articles"


class NewsRefreshRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)
    limit: int = Field(default=20, ge=1, le=50)


class ResearchRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)
    question: str = Field(min_length=3, max_length=2_000)
    top_k: int = Field(default=20, ge=1, le=50)
    top_n: int = Field(default=5, ge=1, le=20)
    refresh_news: bool = True


class MarketResearchSnapshot(BaseModel):
    price: float | None = None
    change_pct: float | None = None
    volume: int | None = None
    trend: str | None = None
    rsi: float | None = None
    macd: float | None = None
    ma20: float | None = None
    ma50: float | None = None
    volatility: str | None = None
    fno_bias: str | None = None
    pcr_oi: float | None = None
    max_pain: float | None = None


class TechnicalResearch(BaseModel):
    trend: str | None = None
    momentum: str | None = None
    volatility: str | None = None
    rsi: float | None = None
    macd: float | None = None
    moving_averages: dict[str, float | None] = Field(default_factory=dict)
    support: list[float] = Field(default_factory=list)
    resistance: list[float] = Field(default_factory=list)


class FundamentalResearch(BaseModel):
    valuation: str | None = None
    growth: str | None = None
    profitability: str | None = None
    financial_health: str | None = None


class ResearchAnalysis(BaseModel):
    symbol: str
    question: str
    summary: str
    market_view: dict[str, str | None] = Field(default_factory=dict)
    technical_analysis: TechnicalResearch = Field(default_factory=TechnicalResearch)
    fundamentals: FundamentalResearch = Field(default_factory=FundamentalResearch)
    news_sentiment: SentimentSummary = Field(default_factory=SentimentSummary)
    catalysts: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    upcoming_events: list[CorporateEvent] = Field(default_factory=list)
    overall_assessment: str = "unavailable"
    confidence: float | None = Field(default=None, ge=0, le=1)
    evidence: list[Evidence] = Field(default_factory=list)
    generated_at: datetime
    data_quality: dict[str, str] = Field(default_factory=dict)


class ResearchStatusResponse(BaseModel):
    ollama_available: bool
    qwen_model: str
    qdrant_available: bool
    news_providers: list[str]
    fundamentals_provider: str
    sentiment_provider: str

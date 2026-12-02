from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain.schemas.forecasting import ForecastEnsemble
from app.domain.schemas.rag import Citation, Evidence
from app.domain.schemas.trade_plan import TradePlan


class NewsArticle(BaseModel):
    id: str
    title: str
    content: str
    source: str
    source_url: str | None = None
    canonical_url: str | None = None
    discovery_url: str | None = None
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
    currency: str | None = None
    market_cap: float | None = None
    revenue: float | None = None
    revenue_growth: float | None = None
    ebitda: float | None = None
    ebitda_margin: float | None = None
    operating_profit: float | None = None
    operating_margin: float | None = None
    net_profit: float | None = None
    net_margin: float | None = None
    eps: float | None = None
    eps_growth: float | None = None
    pe: float | None = None
    pb: float | None = None
    ev_ebitda: float | None = None
    roe: float | None = None
    roa: float | None = None
    roce: float | None = None
    debt: float | None = None
    net_debt: float | None = None
    debt_to_equity: float | None = None
    interest_coverage: float | None = None
    cash_flow: float | None = None
    operating_cash_flow: float | None = None
    free_cash_flow: float | None = None
    dividend: float | None = None
    dividend_yield: float | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    sector: str | None = None
    industry: str | None = None
    business_summary: str | None = None
    is_financial_institution: bool = False

    # Banking / NBFC metrics. None means the provider did not expose the metric.
    nii: float | None = None
    nim: float | None = None
    gnpa: float | None = None
    nnpa: float | None = None
    provision_coverage: float | None = None
    capital_adequacy: float | None = None
    cet1: float | None = None
    credit_growth: float | None = None
    deposit_growth: float | None = None
    casa: float | None = None
    slippages: float | None = None
    cost_to_income: float | None = None
    provisions: float | None = None

    # Deterministic trend/observation payloads for the research layer.
    trends: dict[str, dict[str, Any]] = Field(default_factory=dict)
    observations: list[str] = Field(default_factory=list)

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
    confidence: float | None = Field(default=None, ge=0, le=1)
    sources: list[str] = Field(default_factory=list)


class NewsRefreshRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)
    limit: int = Field(default=20, ge=1, le=50)


# Default comprehensive analysis question - covers all standard stock analysis areas
COMPREHENSIVE_ANALYSIS_QUESTION = (
    "Provide a complete investment research analysis covering: "
    "1) Key Performance Indicators (KPIs) - revenue growth, profitability margins, ROE/ROCE, cash flows, debt levels, valuation metrics "
    "2) Promoter/management quality - holdings, track record, capital allocation, governance "
    "3) Current and future strategic plans - capacity expansion, new products, acquisitions, geographic expansion, capex pipeline "
    "4) White paper/strategy documents - long-term vision, competitive positioning, moat analysis "
    "5) Stock price action - trend, momentum, support/resistance, volume patterns, moving averages "
    "6) Technical analysis - RSI, MACD, trend strength, overbought/oversold conditions "
    "7) Fundamental analysis - earnings quality, balance sheet strength, cash generation, return metrics "
    "8) News and event summary - recent developments, corporate actions, sector tailwinds/headwinds "
    "9) Risk assessment - company-specific risks, sector risks, key monitorables "
    "10) Overall conviction level with confirmation/invalidation criteria"
)


class ResearchRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)
    question: str = Field(
        default=COMPREHENSIVE_ANALYSIS_QUESTION,
        min_length=3,
        max_length=2_000,
    )
    top_k: int = Field(default=20, ge=1, le=50)
    top_n: int = Field(default=5, ge=1, le=20)
    refresh_news: bool = True
    news_limit: int = Field(default=24, ge=5, le=100)
    horizon: str = Field(default="medium", pattern=r"^(short|medium|long)$")

    @field_validator("question", mode="before")
    @classmethod
    def default_blank_question(cls, value: Any) -> str:
        if value is None or (isinstance(value, str) and not value.strip()):
            return COMPREHENSIVE_ANALYSIS_QUESTION
        return str(value).strip()

    @model_validator(mode="after")
    def validate_result_limits(self) -> ResearchRequest:
        if self.top_n > self.top_k:
            raise ValueError("top_n must be less than or equal to top_k")
        return self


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
    sector: str | None = None
    industry: str | None = None
    business_summary: str | None = None
    is_financial_institution: bool = False
    metrics: dict[str, float | None] = Field(default_factory=dict)
    trends: dict[str, dict[str, Any]] = Field(default_factory=dict)
    observations: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    data_completeness: float = Field(default=0.0, ge=0, le=1)
    revenue_growth: float | None = None
    ebitda_margin: float | None = None
    roe: float | None = None
    roce: float | None = None
    debt_to_equity: float | None = None
    interest_coverage: float | None = None
    free_cash_flow: float | None = None
    cash_flow: float | None = None
    nim: float | None = None
    gnpa: float | None = None
    nnpa: float | None = None
    capital_adequacy: float | None = None
    credit_growth: float | None = None
    deposit_growth: float | None = None


class ResearchClaim(BaseModel):
    claim: str
    claim_type: str = "factual"
    evidence_ids: list[str] = Field(default_factory=list)
    importance: str = "normal"
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    direction: str | None = None
    attribution: str | None = None
    limitations: list[str] = Field(default_factory=list)


class DecisionContext(BaseModel):
    bullish_confirmation: list[str] = Field(default_factory=list)
    bearish_confirmation: list[str] = Field(default_factory=list)
    key_unknowns: list[str] = Field(default_factory=list)
    trade_readiness: str = "UNAVAILABLE"
    forecast_alignment: str = "UNAVAILABLE"
    entry_zone: list[float] = Field(default_factory=list)
    invalidation: float | None = None
    risk_reward: float | None = None


class SignalComponent(BaseModel):
    score: float = Field(ge=-1, le=1)
    weight: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)


class ResearchAnalysis(BaseModel):
    symbol: str
    research_status: str = "COMPLETE"
    question: str
    summary: str
    market_view: dict[str, str | None] = Field(default_factory=dict)
    technical_analysis: TechnicalResearch = Field(default_factory=TechnicalResearch)
    fundamentals: FundamentalResearch = Field(default_factory=FundamentalResearch)
    fundamental_detail: FundamentalsSnapshot | None = None
    news_intelligence: dict[str, Any] = Field(default_factory=dict)
    contradictions: dict[str, Any] = Field(default_factory=dict)
    research_timing: dict[str, float] = Field(default_factory=dict)
    news_sentiment: SentimentSummary = Field(default_factory=SentimentSummary)
    catalysts: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    upcoming_events: list[CorporateEvent] = Field(default_factory=list)
    event_groups: dict[str, list[CorporateEvent]] = Field(default_factory=dict)
    overall_assessment: str = "unavailable"
    signal: str = "UNAVAILABLE"
    signal_score: float | None = Field(default=None, ge=-1, le=1)
    confidence: float | None = Field(default=None, ge=0, le=1)
    signal_components: dict[str, SignalComponent] = Field(default_factory=dict)
    confidence_breakdown: dict[str, float] = Field(default_factory=dict)
    claims: list[ResearchClaim] = Field(default_factory=list)
    validation: dict[str, Any] = Field(default_factory=dict)
    decision_context: DecisionContext = Field(default_factory=DecisionContext)
    evidence: list[Evidence] = Field(default_factory=list)
    #: Headline/snippet items retained for transparency only. They never back a
    #: claim, a citation or a conclusion.
    context_evidence: list[Evidence] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    evidence_status: str = "NO_EVIDENCE"
    evidence_confidence: float = Field(default=0.0, ge=0, le=1)
    evidence_confidence_caps: list[str] = Field(default_factory=list)
    generated_at: datetime
    data_quality: dict[str, str] = Field(default_factory=dict)
    rag_diagnostics: dict[str, Any] = Field(default_factory=dict)
    forecast: ForecastEnsemble | None = None
    trade_readiness: str = "UNAVAILABLE"
    forecast_alignment: str = "UNAVAILABLE"
    trade_plan: TradePlan | None = None


class ResearchStatusResponse(BaseModel):
    ollama_available: bool
    qwen_model: str
    qdrant_available: bool
    news_providers: list[str]
    fundamentals_provider: str
    sentiment_provider: str

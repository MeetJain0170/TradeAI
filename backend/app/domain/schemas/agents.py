"""Typed domain schemas for TradeAI's Phase 9 Multi-Agent System and Decisions."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.domain.schemas.forecasting import ForecastHorizon
from app.domain.schemas.rag import Citation, Evidence
from app.domain.schemas.research import COMPREHENSIVE_ANALYSIS_QUESTION
from app.domain.schemas.trade_plan import TradePlan

AgentDirection = Literal["BULLISH", "BEARISH", "NEUTRAL", "UNAVAILABLE"]
AgentMode = Literal["DETERMINISTIC", "LLM_SYNTHESIZED", "FALLBACK"]


class AgentReport(BaseModel):
    """Structured output contract shared across all Phase 9 specialist agents."""

    agent: str
    role: str
    summary: str
    direction: AgentDirection = "NEUTRAL"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    signals: list[str] = Field(default_factory=list)
    supporting_data: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    mode: AgentMode = "DETERMINISTIC"
    latency_ms: float = 0.0
    prompt_version: str | None = None
    error: str | None = None


class RAGPipelineStage(BaseModel):
    """Single inspectable stage in the RAG pipeline (RAGFlow-style trace)."""

    stage: str
    status: Literal["DONE", "SKIPPED", "EMPTY", "FAILED"] = "DONE"
    count: int = 0
    detail: str = ""
    latency_ms: float = 0.0


class RAGPipelineTrace(BaseModel):
    """Step-by-step trace of how evidence was gathered, ranked, and gated."""

    stages: list[RAGPipelineStage] = Field(default_factory=list)
    providers_used: list[str] = Field(default_factory=list)
    ingested_to_qdrant: int = 0


class ConvictionPillar(BaseModel):
    """One pillar in the 5-pillar conviction alignment matrix."""

    pillar: str
    status: Literal["BULLISH", "BEARISH", "NEUTRAL", "WEAK"]
    aligned: bool
    detail: str


class ConvictionSummary(BaseModel):
    """Transparent multi-factor conviction grade (A+..C / NO-TRADE)."""

    score_0_100: int = Field(ge=0, le=100)
    grade: Literal["A+", "A", "B", "C", "NO-TRADE"]
    aligned_count: int = Field(ge=0, le=12)
    total_pillars: int = 9
    headline: str
    pillars: list[ConvictionPillar] = Field(default_factory=list)


class MultiAgentAnalyzeRequest(BaseModel):
    """Request payload for running the Phase 9 Multi-Agent + Decision workflow."""

    symbol: str = Field(min_length=1, max_length=32)
    question: str = Field(
        default=COMPREHENSIVE_ANALYSIS_QUESTION,
        min_length=3,
        max_length=2_000,
    )
    horizon: ForecastHorizon = "medium"
    use_llm: bool = True
    force_refresh: bool = False
    enabled_agents: list[str] | None = None
    portfolio_equity: float = Field(default=100_000.0, gt=0)
    existing_position_pct: float = Field(default=0.0, ge=0.0, le=1.0)

    @field_validator("question", mode="before")
    @classmethod
    def default_blank_question(cls, value: Any) -> str:
        if value is None or (isinstance(value, str) and not value.strip()):
            return COMPREHENSIVE_ANALYSIS_QUESTION
        return str(value).strip()


class DecisionEngineOutput(BaseModel):
    """Deterministic Phase 10 recommendation derived from quant + agent signals."""

    action: Literal["BUY", "SELL", "HOLD", "NO-TRADE"]
    signal: Literal["BULLISH", "BEARISH", "NEUTRAL", "UNAVAILABLE"]
    score: float = Field(ge=-1.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_cap_applied: str | None = None
    component_scores: dict[str, float] = Field(default_factory=dict)
    applied_weights: dict[str, float] = Field(default_factory=dict)
    regime_weighting_mode: str = "BALANCED"
    regime_weighting_note: str = ""
    rationale: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    three_way_reasoning: dict[str, str] = Field(default_factory=dict)


class RiskEngineOutput(BaseModel):
    """Deterministic Phase 11 Risk Engine validation (sole authority for trade approval)."""

    approved: bool
    decision_after_risk: Literal["BUY", "SELL", "HOLD", "NO-TRADE"]
    risk_score: float = Field(ge=0.0, le=1.0)
    recommended_position_pct: float = Field(ge=0.0, le=1.0)
    entry_price: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    risk_reward_ratio: float | None = None
    violated_rules: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ChartAnnotations(BaseModel):
    """Signal-driven chart overlays & levels produced by ChartPatternAgent."""

    recommended_indicators: list[str] = Field(default_factory=list)
    detected_patterns: list[str] = Field(default_factory=list)
    trend_verdict: str = "NEUTRAL"
    summary: str = ""
    support_levels: list[float] = Field(default_factory=list)
    resistance_levels: list[float] = Field(default_factory=list)
    entry_zone: list[float] = Field(default_factory=list)
    stop_loss: float | None = None
    target_1: float | None = None
    target_2: float | None = None


class MultiAgentAnalysisResponse(BaseModel):
    """Full response returned by ``POST /api/v1/agents/analyze``."""

    run_id: str
    symbol: str
    canonical_name: str
    horizon: ForecastHorizon
    question: str
    evidence_status: str
    evidence_confidence: float = Field(ge=0.0, le=1.0)
    agent_reports: list[AgentReport] = Field(default_factory=list)
    coordinator_report: AgentReport
    advisory_risk_report: AgentReport
    decision: DecisionEngineOutput
    risk_validation: RiskEngineOutput
    trade_plan: TradePlan | None = None
    chart_annotations: ChartAnnotations | None = None
    plain_english_summary: str | None = None
    company_overview: str | None = None
    ml_prediction: dict[str, Any] | None = None
    research_memory: dict[str, Any] | None = None
    debate_result: dict[str, Any] | None = None
    system_health: dict[str, Any] | None = None
    conviction: ConvictionSummary | None = None
    rag_trace: RAGPipelineTrace | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    timings_ms: dict[str, float] = Field(default_factory=dict)
    prompt_versions: dict[str, str] = Field(default_factory=dict)
    generated_at: datetime

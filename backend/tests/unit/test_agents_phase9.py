"""Unit tests for Phase 9 BaseAgent and concrete specialist/governance agents."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from app.domain.schemas.rag import Citation, CorpusOrigin, DocumentType, Evidence
from app.services.agents.base import AgentExecutionContext
from app.services.agents.specialists import (
    CoordinatorAgent,
    ForecastAgent,
    FundamentalAnalysisAgent,
    MacroAnalysisAgent,
    MarketDataAgent,
    NewsAnalysisAgent,
    PortfolioManagerAgent,
    ReflectionAgent,
    RiskManagerAgent,
    TechnicalAnalysisAgent,
)
from app.services.research.evidence_gate import EvidenceGateResult


def _sample_context(*, use_llm: bool = False, llm=None) -> AgentExecutionContext:
    ev = Evidence(
        document_id="d1",
        chunk_id="d1:0",
        title="Reliance Q3 EBITDA grows 12%",
        content="Reliance Industries reported consolidated Q3 EBITDA growth of 12% YoY.",
        source="Reuters",
        source_url="https://www.reuters.com/world/india/reliance-q3-2026",
        citation_id="cit-1",
        canonical_source="Reuters",
        canonical_url="https://www.reuters.com/world/india/reliance-q3-2026",
        symbol="RELIANCE.NS",
        document_type=DocumentType.NEWS,
        corpus_origin=CorpusOrigin.FRESH_NEWS,
        retrieval_score=0.9,
        rank=1,
        entity_relevance_score=0.95,
    )
    cit = Citation(
        citation_id="cit-1",
        document_id="d1",
        chunk_id="d1:0",
        title=ev.title,
        canonical_source="Reuters",
        canonical_url="https://www.reuters.com/world/india/reliance-q3-2026",
        document_type=DocumentType.NEWS,
        excerpt=ev.content,
    )
    return AgentExecutionContext(
        symbol="RELIANCE.NS",
        canonical_name="Reliance Industries Limited",
        region="IN",
        horizon="medium",
        question="Analyze Reliance Industries",
        market_snapshot={
            "price": 1390.0,
            "prev_close": 1380.0,
            "volume": 1_200_000,
            "ma20": 1370.0,
            "ma50": 1360.0,
            "ma200": 1340.0,
            "rsi": 58.0,
            "macd": 5.2,
            "support": [1350.0],
            "resistance": [1425.0],
        },
        fundamentals={"sector": "Energy", "industry": "Oil & Gas Refining", "revenue_growth": 0.11, "roe": 0.14},
        forecast={
            "horizon": "medium",
            "status": "AVAILABLE",
            "direction": "BULLISH",
            "expected_return": 0.03,
            "confidence": 0.62,
            "single_model_only": True,
            "consensus_status": "SINGLE_MODEL_ONLY",
            "available_model_count": 1,
            "model_count": 3,
        },
        evidence=[ev],
        citations=[cit],
        evidence_gate=EvidenceGateResult(
            status="SUFFICIENT_EVIDENCE",
            score=0.72,
            company_evidence_count=3,
            unique_sources=2,
            primary_sources=1,
            tier_1_sources=1,
            fresh_evidence=1,
            decision_relevance_average=0.85,
            reasons=(),
            warnings=(),
        ),
        use_llm=use_llm,
        llm=llm,
    )


@pytest.mark.asyncio
async def test_all_phase9_agents_produce_structured_reports_and_strip_fake_citations() -> None:
    ctx = _sample_context(use_llm=False)
    specialists = [
        MarketDataAgent(),
        TechnicalAnalysisAgent(),
        ForecastAgent(),
        PortfolioManagerAgent(),
        FundamentalAnalysisAgent(),
        NewsAnalysisAgent(),
        MacroAnalysisAgent(),
    ]
    reports = await asyncio.gather(*(agent.execute(ctx) for agent in specialists))
    assert len(reports) == 7
    assert reports[0].direction == "BULLISH"
    assert "Single Model Only" in reports[2].summary

    ctx.specialist_reports = list(reports)
    risk = await RiskManagerAgent().execute(ctx)
    coord = await CoordinatorAgent().execute(ctx)
    refl = await ReflectionAgent(
        decision_snapshot={"action": "BUY"},
        realized_outcome={"realized_return_pct": 2.4},
    ).execute(ctx)
    assert risk.supporting_data["advisory_only"] is True
    assert coord.direction == "BULLISH"
    assert "2.40%" in refl.summary

    class HallucinatingLLM:
        async def generate_json(self, system: str, prompt: str, schema=None):
            del system, prompt, schema
            return {
                "summary": "Grounded fundamental summary.",
                "direction": "BULLISH",
                "confidence": 0.9,
                "signals": ["Revenue +11%"],
                "evidence_ids": ["cit-1", "FAKE-CIT-999"],
                "risks": ["Margin volatility"],
                "limitations": [],
            }

    ctx_llm = _sample_context(use_llm=True, llm=HallucinatingLLM())
    ctx_llm.evidence_gate = EvidenceGateResult(
        status="INSUFFICIENT_EVIDENCE",
        score=0.25,
        company_evidence_count=1,
        unique_sources=1,
        primary_sources=0,
        tier_1_sources=0,
        fresh_evidence=1,
        decision_relevance_average=0.4,
        reasons=("insufficient",),
        warnings=(),
    )
    fund_report = await FundamentalAnalysisAgent().execute(ctx_llm)
    assert fund_report.mode == "LLM_SYNTHESIZED"
    assert fund_report.evidence_ids == ["cit-1"]
    assert fund_report.confidence <= 0.35
    assert datetime.now(UTC) is not None

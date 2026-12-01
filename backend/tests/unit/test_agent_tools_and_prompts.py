"""Unit tests for PromptService and read-only LangChain agent tools."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.domain.schemas.market_data import HistoryResponse, OHLCVBar, QuoteResponse
from app.domain.schemas.rag import (
    CorpusOrigin,
    DocumentType,
    Evidence,
    RAGSearchResponse,
)
from app.services.agents.tools import AgentToolContext, build_tradeai_tools
from app.services.prompts.service import AGENT_REPORT_JSON_SCHEMA, get_prompt_service
from app.services.rag.service import RAGService


def test_prompt_service_includes_rag_and_agent_prompts() -> None:
    svc = get_prompt_service()
    versions = svc.versions_snapshot()
    assert "evidence_synthesis" in versions
    assert "fundamental_agent" in versions
    assert "news_agent" in versions
    assert "macro_agent" in versions
    assert "risk_advisory_agent" in versions
    assert "coordinator_agent" in versions
    assert "reflection_agent" in versions
    msgs = svc.format_messages(
        "fundamental_agent",
        symbol="RELIANCE.NS",
        company="Reliance Industries",
        horizon="medium",
        fundamentals="Revenue growth 9%",
    )
    assert len(msgs) == 2
    assert "UNTRUSTED DATA" in str(msgs[0].content)
    assert "Reliance Industries" in str(msgs[1].content)
    assert "signals" in AGENT_REPORT_JSON_SCHEMA["properties"]


@pytest.mark.asyncio
async def test_tradeai_langchain_tools_execute_read_only() -> None:
    now = datetime.now(UTC)
    bars = [
        OHLCVBar(
            timestamp=now - timedelta(days=i),
            open=Decimal("2800.0"),
            high=Decimal("2860.0"),
            low=Decimal("2790.0"),
            close=Decimal(str(2810.0 + (i * 0.5))),
            volume=100_000,
            interval="1d",
            provider="mock",
            provider_symbol="RELIANCE.NS",
        )
        for i in range(60, 0, -1)
    ]
    fake_market = MagicMock()
    fake_market.get_quote = AsyncMock(
        return_value=QuoteResponse(
            symbol="RELIANCE.NS",
            price=Decimal("2850.0"),
            prev_close=Decimal("2835.0"),
            volume=150_000,
            provider="mock",
            provider_symbol="RELIANCE.NS",
            fetched_at=now,
        )
    )
    fake_market.get_history = AsyncMock(
        return_value=HistoryResponse(
            symbol="RELIANCE.NS", interval="1d", period="2y", count=len(bars), bars=bars
        )
    )
    fake_fund = MagicMock()
    fake_fund.get = AsyncMock(return_value=None)
    fake_events = MagicMock()
    fake_events.get = AsyncMock(return_value=[])

    ev = Evidence(
        document_id="doc-1",
        chunk_id="doc-1:0",
        title="Reliance Q3 EBITDA expands 12%",
        content="Reliance Industries reported consolidated Q3 EBITDA growth of 12% YoY with Jio ARPU expansion.",
        source="Reuters",
        source_url="https://www.reuters.com/world/india/reliance-q3-2026",
        canonical_url="https://www.reuters.com/world/india/reliance-q3-2026",
        canonical_source="Reuters",
        symbol="RELIANCE.NS",
        document_type=DocumentType.NEWS,
        corpus_origin=CorpusOrigin.FRESH_NEWS,
        published_at=now - timedelta(days=1),
        retrieval_score=0.9,
        rerank_score=0.92,
        rank=1,
        final_evidence_score=0.9,
        entity_relevance_score=0.95,
        decision_relevance_score=0.85,
        content_quality_score=0.9,
        content_quality_status="SUBSTANTIVE",
        metadata={"entity_relevance_score": 0.95},
    )
    fake_rag = MagicMock(spec=RAGService)
    fake_rag.search = AsyncMock(
        return_value=RAGSearchResponse(
            query="Reliance EBITDA",
            candidates=1,
            evidence=[ev],
            retrieval_status="RETRIEVED",
            collection="tradeai_knowledge",
            diagnostics={},
        )
    )

    tools = {
        t.name: t
        for t in build_tradeai_tools(
            AgentToolContext(
                market_data=fake_market,
                rag_service=fake_rag,
                fundamentals=fake_fund,
                events=fake_events,
            )
        )
    }

    identity = json.loads(
        await tools["resolve_company_identity"].ainvoke({"symbol": "RELIANCE.NS"})
    )
    assert "Reliance Industries" in identity["canonical_name"]

    quote = json.loads(
        await tools["get_quote_and_features"].ainvoke({"symbol": "RELIANCE.NS"})
    )
    assert quote["price"] == 2850.0

    rag_out = json.loads(
        await tools["search_rag_evidence"].ainvoke(
            {"query": "Reliance EBITDA", "symbol": "RELIANCE.NS"}
        )
    )
    assert rag_out["retrieval_status"] == "RETRIEVED"
    assert len(rag_out["evidence"]) == 1
    assert isinstance(SimpleNamespace(**rag_out).accounting, dict)

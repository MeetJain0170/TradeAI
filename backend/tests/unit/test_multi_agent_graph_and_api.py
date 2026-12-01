"""Unit tests for LangGraph MultiAgentGraphRunner and /api/v1/agents router."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from app.api.dependencies import (
    get_automation_or_active_user,
    get_db,
    get_market_data_service,
)
from app.domain.schemas.agents import MultiAgentAnalyzeRequest
from app.domain.schemas.rag import Citation, CorpusOrigin, DocumentType, Evidence
from app.main import app
from app.services.agents.base import AgentExecutionContext
from app.services.agents.graph import MultiAgentGraphRunner
from app.services.research.evidence_gate import EvidenceGateResult
from fastapi.testclient import TestClient


def _build_preloaded_context(*, evidence_passed: bool) -> AgentExecutionContext:
    ev = Evidence(
        document_id="doc-1",
        chunk_id="doc-1:0",
        title="Reliance Q3 Earnings Beat",
        content="Reliance Industries Q3 consolidated EBITDA increased 12% YoY.",
        source="Reuters",
        source_url="https://www.reuters.com/world/india/reliance-q3",
        citation_id="cit-1",
        canonical_source="Reuters",
        canonical_url="https://www.reuters.com/world/india/reliance-q3",
        symbol="RELIANCE.NS",
        document_type=DocumentType.NEWS,
        corpus_origin=CorpusOrigin.FRESH_NEWS,
        retrieval_score=0.92,
        rank=1,
        entity_relevance_score=0.96,
    )
    cit = Citation(
        citation_id="cit-1",
        document_id="doc-1",
        chunk_id="doc-1:0",
        title=ev.title,
        canonical_source="Reuters",
        canonical_url="https://www.reuters.com/world/india/reliance-q3",
        document_type=DocumentType.NEWS,
        excerpt=ev.content,
    )
    gate = EvidenceGateResult(
        status="SUFFICIENT_EVIDENCE" if evidence_passed else "INSUFFICIENT_EVIDENCE",
        score=0.82 if evidence_passed else 0.25,
        company_evidence_count=3 if evidence_passed else 1,
        unique_sources=2 if evidence_passed else 1,
        primary_sources=1 if evidence_passed else 0,
        tier_1_sources=1 if evidence_passed else 0,
        fresh_evidence=2 if evidence_passed else 0,
        decision_relevance_average=0.85 if evidence_passed else 0.35,
        reasons=() if evidence_passed else ("insufficient_evidence",),
    )
    return AgentExecutionContext(
        symbol="RELIANCE.NS",
        canonical_name="Reliance Industries Limited",
        region="IN",
        horizon="medium",
        question="Analyze Reliance Industries",
        market_snapshot={
            "price": 1390.0,
            "prev_close": 1375.0,
            "volume": 1_500_000,
            "ma20": 1370.0,
            "ma50": 1355.0,
            "ma200": 1330.0,
            "rsi": 58.0,
            "macd": 4.8,
            "atr14": 18.0,
            "support": [1350.0],
            "resistance": [1460.0],
        },
        fundamentals={"revenue_growth": 0.12, "roe": 0.14},
        forecast={
            "horizon": "medium",
            "status": "AVAILABLE",
            "direction": "BULLISH",
            "expected_return": 0.04,
            "confidence": 0.68,
            "single_model_only": False,
            "agreement": "MODERATE",
            "available_model_count": 2,
            "model_count": 3,
        },
        evidence=[ev],
        citations=[cit],
        evidence_gate=gate,
        use_llm=False,
    )


@pytest.mark.asyncio
async def test_langgraph_runner_produces_complete_decision_and_risk_gate() -> None:
    runner = MultiAgentGraphRunner()
    req = MultiAgentAnalyzeRequest(symbol="RELIANCE.NS", horizon="medium", use_llm=False)

    res_ok = await runner.run(req, preloaded_context=_build_preloaded_context(evidence_passed=True))
    assert len(res_ok.agent_reports) == 7
    assert res_ok.coordinator_report.agent == "CoordinatorAgent"
    assert res_ok.advisory_risk_report.agent == "RiskManagerAgent"
    assert res_ok.decision.action == "BUY"
    assert res_ok.risk_validation.approved is True
    assert res_ok.risk_validation.decision_after_risk == "BUY"
    assert set(res_ok.timings_ms.keys()) >= {
        "fetch_context",
        "run_specialists",
        "run_governance",
        "decision_and_risk",
        "total",
    }

    res_blocked = await runner.run(req, preloaded_context=_build_preloaded_context(evidence_passed=False))
    assert res_blocked.decision.confidence <= 0.35
    assert res_blocked.risk_validation.decision_after_risk in ("HOLD", "NO_TRADE")


def test_agents_router_analyze_and_runs_with_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_runner_resp_ctx = _build_preloaded_context(evidence_passed=True)
    orig_run = MultiAgentGraphRunner.run

    async def _fake_run(self, payload: MultiAgentAnalyzeRequest, **kwargs):  # type: ignore[no-untyped-def]
        del kwargs
        return await orig_run(self, payload, preloaded_context=fake_runner_resp_ctx)

    monkeypatch.setattr(MultiAgentGraphRunner, "run", _fake_run)

    fake_session = MagicMock()
    fake_session.add = MagicMock()
    fake_session.flush = AsyncMock()
    fake_session.commit = AsyncMock()
    fake_session.rollback = AsyncMock()

    class _FakeScalarResult:
        def scalars(self):  # type: ignore[no-untyped-def]
            return self

        def all(self):  # type: ignore[no-untyped-def]
            return []

    fake_session.execute = AsyncMock(return_value=_FakeScalarResult())

    async def _fake_user():  # type: ignore[no-untyped-def]
        return MagicMock(id=None, role="researcher")

    async def _fake_db():  # type: ignore[no-untyped-def]
        yield fake_session

    app.dependency_overrides[get_automation_or_active_user] = _fake_user
    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_market_data_service] = lambda: MagicMock()
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/agents/analyze",
            json={"symbol": "RELIANCE.NS", "horizon": "medium", "use_llm": False},
        )
        assert resp.status_code == 200
        envelope = resp.json()
        assert envelope["success"] is True
        body = envelope["data"]
        assert body["symbol"] == "RELIANCE.NS"
        assert body["decision"]["action"] == "BUY"
        assert body["risk_validation"]["approved"] is True
        assert fake_session.commit.await_count == 1

        runs_resp = client.get("/api/v1/agents/runs/RELIANCE.NS")
        assert runs_resp.status_code == 200
        runs_env = runs_resp.json()
        assert runs_env["success"] is True
        assert runs_env["data"] == []
    finally:
        app.dependency_overrides.clear()

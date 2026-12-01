"""Unit tests for Phase E fact-locked ExplainerAgent and async agent jobs."""

from __future__ import annotations

import time
from unittest.mock import MagicMock

import pytest
from app.api.dependencies import get_automation_or_active_user, get_market_data_service
from app.domain.schemas.agents import MultiAgentAnalyzeRequest
from app.main import app
from app.services.agents.explainer import (
    ExplainerAgent,
    deterministic_plain_english,
    validate_numbers_against_facts,
)
from app.services.agents.graph import MultiAgentGraphRunner
from app.services.decision.horizons import CalibrationLookup, build_trade_plan
from app.services.research.evidence_gate import EvidenceGateResult
from fastapi.testclient import TestClient

from tests.unit.test_multi_agent_graph_and_api import _build_preloaded_context


@pytest.mark.asyncio
async def test_explainer_rejects_fabricated_numbers_and_falls_back() -> None:
    gate = EvidenceGateResult(
        status="SUFFICIENT_EVIDENCE",
        score=0.80,
        company_evidence_count=3,
        unique_sources=2,
        primary_sources=1,
        tier_1_sources=1,
        fresh_evidence=2,
        decision_relevance_average=0.65,
    )
    plan = build_trade_plan(
        symbol="RELIANCE.NS",
        canonical_name="Reliance Industries Limited",
        current_price=1385.0,
        technical_score=0.55,
        fundamental_score=0.50,
        forecast_score=0.35,
        news_score=0.30,
        market_snapshot={"price": 1385.0, "atr14": 22.0, "ma50": 1310.0},
        evidence_gate=gate,
        calibrations={
            "positional": CalibrationLookup(
                hit_rate_pct=62.0, sample_size=148, scope="symbol_walk_forward"
            )
        },
        horizons=["positional"],
    )

    class _FabricatingLLM:
        async def generate_json(self, system: str, prompt: str, schema=None):  # type: ignore[no-untyped-def]
            del system, prompt, schema
            return {
                "explanation": "Reliance will surge to ₹9,999 with 98% certainty next week."
            }

    assert validate_numbers_against_facts("Price is 1385 and target is 1462.", {"price": 1385, "target": 1462})
    assert not validate_numbers_against_facts("Price will surge to 9999.", {"price": 1385})

    prose = await ExplainerAgent().explain(
        plan,
        primary_horizon="positional",
        use_llm=True,
        llm=_FabricatingLLM(),  # type: ignore[arg-type]
    )
    expected = deterministic_plain_english(plan, primary_horizon="positional")
    assert prose == expected
    assert "9,999" not in prose
    assert "Reliance Industries Limited" in prose


def test_async_agent_jobs_lifecycle_returns_trade_plan_and_summary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx = _build_preloaded_context(evidence_passed=True)
    orig_run = MultiAgentGraphRunner.run

    async def _fast_run(self, payload: MultiAgentAnalyzeRequest, **kwargs):  # type: ignore[no-untyped-def]
        del kwargs
        return await orig_run(self, payload, preloaded_context=ctx)

    monkeypatch.setattr(MultiAgentGraphRunner, "run", _fast_run)

    async def _fake_user():  # type: ignore[no-untyped-def]
        return MagicMock(id=None, role="researcher")

    app.dependency_overrides[get_automation_or_active_user] = _fake_user
    app.dependency_overrides[get_market_data_service] = lambda: MagicMock()
    try:
        client = TestClient(app)
        create = client.post(
            "/api/v1/agents/jobs",
            json={"symbol": "RELIANCE.NS", "horizon": "medium", "use_llm": False},
        )
        assert create.status_code == 200
        env = create.json()
        assert env["success"] is True
        job_id = env["data"]["job_id"]

        final_data = None
        for _ in range(25):
            poll = client.get(f"/api/v1/agents/jobs/{job_id}")
            assert poll.status_code == 200
            data = poll.json()["data"]
            if data["status"] == "COMPLETED":
                final_data = data
                break
            time.sleep(0.05)

        assert final_data is not None
        result = final_data["result"]
        assert result["trade_plan"] is not None
        assert set(result["trade_plan"]["horizons"].keys()) == {
            "intraday",
            "swing",
            "positional",
            "long_term",
        }
        assert result["plain_english_summary"]
    finally:
        app.dependency_overrides.clear()

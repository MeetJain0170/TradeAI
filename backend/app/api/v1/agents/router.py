"""Multi-agent orchestration & decision API endpoints."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from app.api.dependencies import (
    AutomationOrActiveUserDep,
    DbSession,
    MarketDataServiceDep,
)
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.agents import (
    MultiAgentAnalysisResponse,
    MultiAgentAnalyzeRequest,
)
from app.infrastructure.database.repositories.agent_repository import AgentRepository
from app.services.agents.graph import MultiAgentGraphRunner
from app.services.notifications import WebhookDispatcher

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agents", tags=["Agents & Decisions"])

# Bounded in-memory async job registry (eliminates HTTP read timeouts during long runs)
_AGENT_JOBS: dict[str, dict[str, Any]] = {}
_AGENT_JOB_TASKS: set[asyncio.Task[Any]] = set()


@router.post("/jobs", response_model=SuccessResponse[dict[str, Any]])
async def create_agent_job(
    payload: MultiAgentAnalyzeRequest,
    background_tasks: BackgroundTasks,
    user: AutomationOrActiveUserDep,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Start an asynchronous multi-agent analysis job and return its ``job_id`` immediately."""
    del user
    job_id = str(uuid.uuid4())
    _AGENT_JOBS[job_id] = {
        "job_id": job_id,
        "symbol": payload.symbol.strip().upper(),
        "status": "RUNNING",
        "stage": "fetching_market_and_evidence",
        "progress_pct": 15,
        "created_at": datetime.now(UTC).isoformat(),
        "result": None,
        "error": None,
    }
    # Keep registry bounded
    if len(_AGENT_JOBS) > 100:
        oldest = next(iter(_AGENT_JOBS))
        _AGENT_JOBS.pop(oldest, None)

    async def _run_job() -> None:
        try:
            _AGENT_JOBS[job_id]["stage"] = "running_specialists_and_decision"
            _AGENT_JOBS[job_id]["progress_pct"] = 45
            runner = MultiAgentGraphRunner(market_data=market_data)
            res = await runner.run(payload)
            _AGENT_JOBS[job_id]["stage"] = "completed"
            _AGENT_JOBS[job_id]["progress_pct"] = 100
            _AGENT_JOBS[job_id]["status"] = "COMPLETED"
            _AGENT_JOBS[job_id]["result"] = res.model_dump(mode="json")
        except Exception as exc:
            logger.warning("Async agent job %s failed: %s", job_id, exc)
            _AGENT_JOBS[job_id]["status"] = "FAILED"
            _AGENT_JOBS[job_id]["stage"] = "failed"
            _AGENT_JOBS[job_id]["error"] = str(exc)

    background_tasks.add_task(_run_job)
    return success_response(
        {
            "job_id": job_id,
            "status": "RUNNING",
            "stage": _AGENT_JOBS[job_id]["stage"],
            "progress_pct": _AGENT_JOBS[job_id]["progress_pct"],
        }
    )


@router.get("/jobs/{job_id}", response_model=SuccessResponse[dict[str, Any]])
async def get_agent_job(
    job_id: str,
    user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Poll status, stage progress, and final result of an async multi-agent job."""
    del user
    job = _AGENT_JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Agent job not found")
    return success_response(job)


@router.post("/run/{agent_name}", response_model=SuccessResponse[dict[str, Any]])
async def run_single_agent(
    agent_name: str,
    payload: MultiAgentAnalyzeRequest,
    user: AutomationOrActiveUserDep,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run one atomic specialist agent (designed for visual node-per-agent n8n workflows)."""
    del user
    runner = MultiAgentGraphRunner(market_data=market_data)
    try:
        res = await runner.run_single_agent(agent_name, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return success_response(res)


@router.post("/analyze", response_model=SuccessResponse[MultiAgentAnalysisResponse])
async def analyze_with_agents(
    payload: MultiAgentAnalyzeRequest,
    user: AutomationOrActiveUserDep,
    market_data: MarketDataServiceDep,
    session: DbSession,
) -> SuccessResponse[MultiAgentAnalysisResponse]:
    """Run Phases 9-11 LangGraph multi-agent research, DecisionEngine, and RiskEngine."""
    runner = MultiAgentGraphRunner(market_data=market_data)
    result = await runner.run(payload)

    try:
        repo = AgentRepository(session)
        await repo.save_analysis(result, user_id=getattr(user, "id", None))
        await session.commit()
    except Exception as exc:
        logger.warning("agent_run persistence failed for %s: %s", payload.symbol, exc)
        with contextlib.suppress(Exception):
            await session.rollback()

    with contextlib.suppress(Exception):
        dispatcher = WebhookDispatcher()
        event_name = (
            "agents.decision"
            if result.risk_validation.approved
            else "risk.vetoed"
        )
        await dispatcher.emit(
            event_name,
            {
                "run_id": result.run_id,
                "symbol": result.symbol,
                "horizon": result.horizon,
                "decision_action": result.decision.action,
                "decision_after_risk": result.risk_validation.decision_after_risk,
                "approved": result.risk_validation.approved,
                "violated_rules": result.risk_validation.violated_rules,
                "evidence_status": result.evidence_status,
                "confidence": result.decision.confidence,
            },
        )

    return success_response(result)


@router.get("/runs/{symbol}", response_model=SuccessResponse[list[dict[str, Any]]])
async def list_agent_runs(
    symbol: str,
    user: AutomationOrActiveUserDep,
    session: DbSession,
    limit: int = Query(default=10, ge=1, le=50),
) -> SuccessResponse[list[dict[str, Any]]]:
    """Return recent persisted multi-agent decision runs for a stock symbol."""
    del user
    repo = AgentRepository(session)
    try:
        rows = await repo.list_by_symbol(symbol, limit=limit)
    except Exception as exc:
        logger.warning("agent_runs query failed for %s: %s", symbol, exc)
        rows = []
    return success_response(rows)

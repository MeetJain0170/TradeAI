"""Multi-agent orchestration & decision API endpoints."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import StreamingResponse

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
from app.infrastructure.redis.scaling import DistributedJobStore
from app.services.agents.graph import MultiAgentGraphRunner
from app.services.notifications import WebhookDispatcher

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/agents", tags=["Agents & Decisions"])

# Redis-backed distributed job & cache store (graceful in-memory fallback when Redis is offline)
_DISTRIBUTED_STORE = DistributedJobStore(job_ttl_seconds=3600, cache_ttl_seconds=600)
_AGENT_JOBS: dict[str, dict[str, Any]] = {}
_AGENT_JOB_TASKS: set[asyncio.Task[Any]] = set()
# Per-symbol analysis cache (10-minute TTL unless force_refresh=True)
_ANALYSIS_CACHE_TTL_SECONDS = 600.0
_ANALYSIS_CACHE: dict[tuple[str, str, bool, tuple[str, ...]], tuple[float, dict[str, Any]]] = {}


def _cache_key_for(payload: MultiAgentAnalyzeRequest) -> tuple[str, str, bool, tuple[str, ...]]:
    enabled = tuple(sorted(a.strip().lower() for a in (payload.enabled_agents or []) if a.strip()))
    return (payload.symbol.strip().upper(), str(payload.horizon), bool(payload.use_llm), enabled)


def _get_cached_analysis(payload: MultiAgentAnalyzeRequest) -> dict[str, Any] | None:
    if payload.force_refresh:
        return None
    key_tuple = _cache_key_for(payload)
    redis_hit = _DISTRIBUTED_STORE.get_cache("|".join(map(str, key_tuple)))
    if redis_hit is not None:
        return redis_hit
    entry = _ANALYSIS_CACHE.get(key_tuple)
    if entry is None:
        return None
    ts, data = entry
    if (time.monotonic() - ts) > _ANALYSIS_CACHE_TTL_SECONDS:
        _ANALYSIS_CACHE.pop(key_tuple, None)
        return None
    return data


def _store_cached_analysis(payload: MultiAgentAnalyzeRequest, data: dict[str, Any]) -> None:
    key_tuple = _cache_key_for(payload)
    _DISTRIBUTED_STORE.set_cache("|".join(map(str, key_tuple)), data)
    if len(_ANALYSIS_CACHE) > 80:
        oldest = next(iter(_ANALYSIS_CACHE))
        _ANALYSIS_CACHE.pop(oldest, None)
    _ANALYSIS_CACHE[key_tuple] = (time.monotonic(), data)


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
    cached = _get_cached_analysis(payload)
    if cached is not None:
        _AGENT_JOBS[job_id] = {
            "job_id": job_id,
            "symbol": payload.symbol.strip().upper(),
            "status": "COMPLETED",
            "stage": "completed_from_cache",
            "progress_pct": 100,
            "created_at": datetime.now(UTC).isoformat(),
            "result": cached,
            "error": None,
        }
        return success_response(
            {
                "job_id": job_id,
                "status": "COMPLETED",
                "stage": "completed_from_cache",
                "progress_pct": 100,
                "cached": True,
            }
        )

    _AGENT_JOBS[job_id] = {
        "job_id": job_id,
        "symbol": payload.symbol.strip().upper(),
        "status": "RUNNING",
        "stage": "fetching_market_and_evidence",
        "progress_pct": 12,
        "created_at": datetime.now(UTC).isoformat(),
        "events": [],
        "result": None,
        "error": None,
    }
    # Keep registry bounded
    if len(_AGENT_JOBS) > 100:
        oldest = next(iter(_AGENT_JOBS))
        _AGENT_JOBS.pop(oldest, None)

    def _on_node_event(ev: dict[str, Any]) -> None:
        job_ref = _AGENT_JOBS.get(job_id)
        if job_ref is None:
            return
        evs = job_ref.setdefault("events", [])
        evs.append(ev)
        # Keep progress monotonic as real stages finish
        nid = str(ev.get("node_id") or "")
        st = str(ev.get("status") or "")
        if nid == "context_hub" and st == "done":
            job_ref["stage"] = "running_9_specialists_parallel"
            job_ref["progress_pct"] = max(int(job_ref["progress_pct"]), 35)
        elif ev.get("stage") == "specialists":
            done_specs = len(
                {
                    e.get("node_id")
                    for e in evs
                    if e.get("stage") == "specialists" and e.get("status") in {"done", "fallback", "error"}
                }
            )
            job_ref["progress_pct"] = max(int(job_ref["progress_pct"]), min(78, 35 + done_specs * 4))
            job_ref["stage"] = f"specialists_{done_specs}_of_9"

    async def _run_job() -> None:
        try:
            runner = MultiAgentGraphRunner(market_data=market_data)
            res = await runner.run(payload, on_event=_on_node_event)
            _AGENT_JOBS[job_id]["stage"] = "courtroom_and_judge"
            _AGENT_JOBS[job_id]["progress_pct"] = 90
            serialized = res.model_dump(mode="json")
            _store_cached_analysis(payload, serialized)
            # Record live prediction into PostgreSQL Ground-Truth Ledger (non-blocking best-effort)
            with contextlib.suppress(Exception):
                from app.infrastructure.database.session import get_session_factory
                from app.services.mlops.ledger import record_prediction_entry

                ml_p = res.ml_prediction or {}
                hz_map = {"short": "swing", "medium": "positional", "long": "long_term"}
                hz_rec = res.trade_plan.horizons.get(hz_map.get(str(res.horizon), "positional")) if res.trade_plan else None
                entry_px = (
                    float(res.risk_validation.entry_price)
                    if res.risk_validation.entry_price
                    else (float(hz_rec.entry_zone[0]) if hz_rec and hz_rec.entry_zone else None)
                )
                if entry_px and entry_px > 0:
                    async with get_session_factory()() as ledger_sess:
                        await record_prediction_entry(
                            ledger_sess,
                            symbol=res.symbol,
                            horizon=str(res.horizon),
                            model_version=str(ml_p.get("model_version") or "rule_fallback"),
                            challenger_version=ml_p.get("challenger_version"),
                            predicted_action=str(res.risk_validation.decision_after_risk),
                            predicted_win_prob=ml_p.get("calibrated_win_prob"),
                            challenger_win_prob=ml_p.get("challenger_win_prob"),
                            alpha_score=ml_p.get("alpha_score_0_100"),
                            entry_price=entry_px,
                            stop_loss=hz_rec.stop_loss if hz_rec else res.risk_validation.stop_loss,
                            target_1=hz_rec.target_1 if hz_rec else res.risk_validation.take_profit,
                            horizon_days=20 if str(res.horizon) != "short" else 10,
                            feature_snapshot=ml_p.get("feature_snapshot") or {},
                        )
                        await ledger_sess.commit()
            _AGENT_JOBS[job_id]["stage"] = "completed"
            _AGENT_JOBS[job_id]["progress_pct"] = 100
            _AGENT_JOBS[job_id]["status"] = "COMPLETED"
            _AGENT_JOBS[job_id]["result"] = serialized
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


@router.get("/jobs/{job_id}/stream")
async def stream_agent_job(
    job_id: str,
    user: AutomationOrActiveUserDep,
) -> StreamingResponse:
    """Phase 3: Server-Sent Events (SSE) stream of live stage updates and final analysis."""
    del user
    if job_id not in _AGENT_JOBS:
        raise HTTPException(status_code=404, detail="Agent job not found")

    async def _event_gen():
        last_sent = ""
        last_ev_idx = 0
        for _ in range(800):
            job = _AGENT_JOBS.get(job_id)
            if job is None:
                yield f"data: {json.dumps({'status': 'FAILED', 'error': 'Job expired'})}\n\n"
                return
            evs = job.get("events") or []
            new_events = evs[last_ev_idx:]
            last_ev_idx = len(evs)
            snap = {
                "job_id": job["job_id"],
                "status": job["status"],
                "stage": job["stage"],
                "progress_pct": job["progress_pct"],
                "error": job.get("error"),
                "events": new_events,
            }
            if job["status"] == "COMPLETED":
                snap["result"] = job["result"]
            payload = json.dumps(snap)
            if new_events or payload != last_sent:
                yield f"data: {payload}\n\n"
                last_sent = payload
            if job["status"] in {"COMPLETED", "FAILED"}:
                return
            await asyncio.sleep(0.18)

    return StreamingResponse(_event_gen(), media_type="text/event-stream")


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
    cached = _get_cached_analysis(payload)
    if cached is not None:
        return success_response(MultiAgentAnalysisResponse.model_validate(cached))

    runner = MultiAgentGraphRunner(market_data=market_data)
    result = await runner.run(payload)
    _store_cached_analysis(payload, result.model_dump(mode="json"))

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

"""Health check API router for v1 (shallow + deep observability probe)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, status
from sqlalchemy import text

from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.health import HealthResponse
from app.infrastructure.database.engine import get_engine
from app.infrastructure.redis.client import get_redis_client
from app.services.algo.scheduler import HEARTBEAT_REDIS_KEY
from config.settings import get_settings

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "",
    response_model=SuccessResponse[HealthResponse],
    status_code=status.HTTP_200_OK,
    summary="Shallow health check endpoint",
)
async def health_check_v1() -> SuccessResponse[HealthResponse]:
    """Fast liveness check wrapped in standardized SuccessResponse envelope."""
    return success_response(HealthResponse(status="ok"))


@router.get(
    "/deep",
    response_model=SuccessResponse[dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Deep readiness & 24/7 Algo Worker heartbeat check",
)
async def health_check_deep() -> SuccessResponse[dict[str, Any]]:
    """Verify PostgreSQL, Redis, LLM routing config, and Algo Worker heartbeat freshness."""
    settings = get_settings()
    checks: dict[str, Any] = {}
    overall = "ok"

    # 1. PostgreSQL check
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["postgres"] = {"status": "ok"}
    except Exception as exc:
        overall = "degraded"
        checks["postgres"] = {"status": "error", "detail": str(exc)[:180]}

    # 2. Redis + Algo Worker heartbeat check
    try:
        redis = get_redis_client()
        await redis.ping()
        checks["redis"] = {"status": "ok"}

        raw_hb = await redis.get(HEARTBEAT_REDIS_KEY)
        if raw_hb:
            hb_text = raw_hb.decode("utf-8") if isinstance(raw_hb, bytes) else str(raw_hb)
            hb_data = json.loads(hb_text)
            ts = datetime.fromisoformat(str(hb_data.get("ts")))
            age_sec = round((datetime.now(UTC) - ts).total_seconds(), 1)
            checks["algo_worker"] = {
                "status": "ok" if age_sec <= 300 else "stale",
                "heartbeat_age_sec": age_sec,
                **hb_data,
            }
        else:
            checks["algo_worker"] = {
                "status": "not_running",
                "detail": "Start algo-worker container or set ALGO_WORKER_ENABLED=true.",
            }
    except Exception as exc:
        overall = "degraded"
        checks["redis"] = {"status": "error", "detail": str(exc)[:180]}

    # 3. Active LLM routing visibility (never leaks API keys)
    cloud_chain: list[str] = []
    if settings.GROQ_API_KEY and settings.GROQ_API_KEY.get_secret_value().strip():
        cloud_chain.append(f"groq:{settings.GROQ_MODEL}")
    if settings.OPENROUTER_API_KEY and settings.OPENROUTER_API_KEY.get_secret_value().strip():
        cloud_chain.append(f"openrouter:{settings.OPENROUTER_MODEL}")
    if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.get_secret_value().strip():
        cloud_chain.append(f"gemini:{settings.GEMINI_MODEL}")

    checks["llm"] = {
        "mode": settings.LLM_PROVIDER,
        "cloud_chain": cloud_chain,
        "ollama_fallback": settings.OLLAMA_MODEL,
    }

    return success_response(
        {
            "status": overall,
            "environment": settings.APP_ENV.value,
            "timestamp": datetime.now(UTC).isoformat(),
            "checks": checks,
        }
    )

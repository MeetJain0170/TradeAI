"""MLOps Registry, Ground-Truth Prediction Ledger, PSI Drift & Retraining API Router."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies import AutomationOrActiveUserDep, DbSession
from app.api.envelope import SuccessResponse, success_response
from app.ml.lakehouse import lakehouse_summary
from app.ml.registry import get_quant_registry
from app.ml.train_models import train_quant_models
from app.services.mlops.ledger import (
    compute_and_store_drift,
    get_ledger_dashboard,
    grade_matured_predictions,
)

router = APIRouter(prefix="/mlops", tags=["MLOps & Model Lab"])


class RetrainRequest(BaseModel):
    role: str = Field(default="challenger", pattern="^(champion|challenger)$")
    refresh_lakehouse: bool = False
    max_per_market: int = Field(default=180, ge=20, le=500)
    num_leaves: int = Field(default=28, ge=8, le=64)
    n_estimators: int = Field(default=260, ge=50, le=600)


class PromoteRequest(BaseModel):
    version: str | None = None


@router.get("/overview", response_model=SuccessResponse[dict[str, Any]])
async def mlops_overview(
    _user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Return full Model Lab telemetry: Lakehouse status, Champion/Challenger metrics, Ledger & PSI drift."""
    registry = get_quant_registry().get_summary()
    lakehouse = await asyncio.to_thread(lakehouse_summary)
    ledger = await get_ledger_dashboard(session, limit=30)

    # Check if local fine-tuned QLoRA eval report exists
    lora_eval: dict[str, Any] | None = None
    try:
        import json
        from app.ml.lakehouse import DEFAULT_DATA_DIR

        eval_path = DEFAULT_DATA_DIR / "lora" / "eval_report.json"
        if eval_path.exists():
            lora_eval = json.loads(eval_path.read_text(encoding="utf-8"))
    except Exception:
        lora_eval = None

    return success_response(
        {
            "lakehouse": lakehouse,
            "registry": registry,
            "ledger": ledger,
            "lora_eval": lora_eval,
        }
    )


@router.post("/grade-outcomes", response_model=SuccessResponse[dict[str, Any]])
async def trigger_outcome_grading(
    _user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Grade all PENDING predictions in PostgreSQL against realized OHLCV Triple-Barrier outcomes."""
    res = await grade_matured_predictions(session, limit=60)
    drift = await compute_and_store_drift(session)
    await session.commit()
    return success_response({"grading": res, "drift": drift})


@router.post("/check-drift", response_model=SuccessResponse[dict[str, Any]])
async def trigger_drift_check(
    _user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Compute and persist a new PSI feature drift snapshot."""
    drift = await compute_and_store_drift(session)
    await session.commit()
    return success_response(drift)


@router.post("/retrain", response_model=SuccessResponse[dict[str, Any]])
async def trigger_retrain(
    payload: RetrainRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run purged walk-forward retraining for a new Challenger (or Champion) LightGBM model bundle."""
    try:
        metrics = await asyncio.to_thread(
            train_quant_models,
            role=payload.role,
            ensure_lakehouse=payload.refresh_lakehouse or not bool(lakehouse_summary().get("available")),
            max_per_market=payload.max_per_market,
            num_leaves=payload.num_leaves,
            n_estimators=payload.n_estimators,
        )
        get_quant_registry().reload_if_needed(force=True)
        return success_response(metrics)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Retraining failed: {exc}") from exc


@router.post("/promote", response_model=SuccessResponse[dict[str, Any]])
async def promote_model(
    payload: PromoteRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Promote a Challenger model version to live Champion serving."""
    try:
        summary = get_quant_registry().promote_challenger(payload.version)
        return success_response(summary)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

"""Persistent Paper Trading & Human-in-the-Loop (HITL) Trade Approval API."""

from __future__ import annotations

import contextlib
import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies import (
    AutomationOrActiveUserDep,
    DbSession,
    MarketDataServiceDep,
)
from app.api.envelope import SuccessResponse, success_response
from app.services.notifications import WebhookDispatcher
from app.services.trading.paper_broker import (
    SYSTEM_PAPER_USER_ID,
    PaperTradingService,
)

router = APIRouter(prefix="/trading", tags=["Paper Trading & HITL"])


def _resolve_user_id(user: Any) -> uuid.UUID:
    raw = getattr(user, "id", None)
    if isinstance(raw, uuid.UUID):
        return raw
    if isinstance(raw, str):
        with contextlib.suppress(ValueError):
            return uuid.UUID(raw)
    return SYSTEM_PAPER_USER_ID


class ProposalCreateRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    side: Literal["BUY", "SELL"]
    proposed_price: float = Field(gt=0)
    proposed_qty: float = Field(gt=0)
    stop_loss: float | None = None
    target_price: float | None = None
    conviction_grade: str | None = None
    rationale: str | None = None


class ProposalApproveRequest(BaseModel):
    approved_price: float | None = Field(default=None, gt=0)
    approved_qty: float | None = Field(default=None, gt=0)
    stop_loss: float | None = None
    target_price: float | None = None


class DirectPaperOrderRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    side: Literal["BUY", "SELL"]
    quantity: float = Field(gt=0)
    price: float = Field(gt=0)
    stop_loss: float | None = None
    target_price: float | None = None
    conviction_grade: str | None = None
    notes: str | None = None
    human_confirmed: bool = False


@router.get("/portfolio", response_model=SuccessResponse[dict[str, Any]])
async def get_paper_portfolio(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Return persistent paper account, live-marked positions, P&L, proposals, and orders."""
    svc = PaperTradingService(session)
    snapshot = await svc.get_portfolio_snapshot(
        user_id=_resolve_user_id(user),
        market_data=market_data,
    )
    await session.commit()
    return success_response(snapshot)


@router.post("/proposals", response_model=SuccessResponse[dict[str, Any]])
async def create_trade_proposal(
    payload: ProposalCreateRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Create a pending HITL trade proposal (from UI or n8n) awaiting human approval."""
    svc = PaperTradingService(session)
    try:
        prop = await svc.create_proposal(
            user_id=_resolve_user_id(user),
            symbol=payload.symbol,
            side=payload.side,
            proposed_price=payload.proposed_price,
            proposed_qty=payload.proposed_qty,
            stop_loss=payload.stop_loss,
            target_price=payload.target_price,
            conviction_grade=payload.conviction_grade,
            rationale=payload.rationale,
        )
        await session.commit()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    data = {
        "id": str(prop.id),
        "symbol": prop.symbol,
        "side": prop.side,
        "proposed_price": prop.proposed_price,
        "proposed_qty": prop.proposed_qty,
        "stop_loss": prop.stop_loss,
        "target_price": prop.target_price,
        "conviction_grade": prop.conviction_grade,
        "rationale": prop.rationale,
        "status": prop.status,
    }
    with contextlib.suppress(Exception):
        await WebhookDispatcher().emit("trading.proposal_created", data)
    return success_response(data)


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=SuccessResponse[dict[str, Any]],
)
async def approve_trade_proposal(
    proposal_id: uuid.UUID,
    payload: ProposalApproveRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Human confirms exact price & qty -> executes paper BUY/SELL and persists P&L."""
    svc = PaperTradingService(session)
    try:
        prop, order = await svc.approve_proposal(
            user_id=_resolve_user_id(user),
            proposal_id=proposal_id,
            approved_price=payload.approved_price,
            approved_qty=payload.approved_qty,
            stop_loss=payload.stop_loss,
            target_price=payload.target_price,
        )
        await session.commit()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    result = {
        "proposal_id": str(prop.id),
        "order_id": str(order.id),
        "symbol": order.symbol,
        "side": order.side,
        "quantity": order.quantity,
        "filled_price": order.filled_price,
        "total_value": order.total_value,
        "realized_pnl": order.realized_pnl,
        "status": order.status,
        "executed_at": order.executed_at.isoformat(),
    }
    with contextlib.suppress(Exception):
        await WebhookDispatcher().emit("trading.order_executed", result)
    return success_response(result)


@router.get("/reflection", response_model=SuccessResponse[dict[str, Any]])
async def get_personal_trade_reflection(
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Return personalized trade memory, win rate, profit factor, and coaching lessons."""
    svc = PaperTradingService(session)
    return success_response(await svc.get_trade_reflection(user_id=_resolve_user_id(user)))


@router.get("/risk-status", response_model=SuccessResponse[dict[str, Any]])
async def get_portfolio_risk_status(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Return exposure %, concentration alerts, daily loss guard, and broker status."""
    svc = PaperTradingService(session)
    data = await svc.get_risk_status(
        user_id=_resolve_user_id(user), market_data=market_data
    )
    await session.commit()
    return success_response(data)


@router.post("/kill-switch", response_model=SuccessResponse[dict[str, Any]])
async def trigger_emergency_kill_switch(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Emergency Kill Switch: cancel all pending HITL proposals and flatten open paper positions."""
    svc = PaperTradingService(session)
    res = await svc.trigger_kill_switch(
        user_id=_resolve_user_id(user), market_data=market_data
    )
    await session.commit()
    with contextlib.suppress(Exception):
        await WebhookDispatcher().emit("trading.kill_switch", res)
    return success_response(res)


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=SuccessResponse[dict[str, Any]],
)
async def reject_trade_proposal(
    proposal_id: uuid.UUID,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Human rejects a pending trade proposal."""
    svc = PaperTradingService(session)
    try:
        prop = await svc.reject_proposal(
            user_id=_resolve_user_id(user),
            proposal_id=proposal_id,
        )
        await session.commit()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success_response({"proposal_id": str(prop.id), "status": prop.status})


@router.post("/paper/execute", response_model=SuccessResponse[dict[str, Any]])
async def execute_human_confirmed_paper_order(
    payload: DirectPaperOrderRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Execute a human-confirmed Paper BUY or SELL order from the UI modal."""
    if not payload.human_confirmed:
        raise HTTPException(
            status_code=400,
            detail="Explicit human_confirmed=true is required before executing any order.",
        )
    svc = PaperTradingService(session)
    uid = _resolve_user_id(user)
    try:
        prop = await svc.create_proposal(
            user_id=uid,
            symbol=payload.symbol,
            side=payload.side,
            proposed_price=payload.price,
            proposed_qty=payload.quantity,
            stop_loss=payload.stop_loss,
            target_price=payload.target_price,
            conviction_grade=payload.conviction_grade,
            rationale=payload.notes,
        )
        _, order = await svc.approve_proposal(
            user_id=uid,
            proposal_id=prop.id,
            approved_price=payload.price,
            approved_qty=payload.quantity,
            stop_loss=payload.stop_loss,
            target_price=payload.target_price,
        )
        await session.commit()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    result = {
        "order_id": str(order.id),
        "proposal_id": str(prop.id),
        "symbol": order.symbol,
        "side": order.side,
        "quantity": order.quantity,
        "filled_price": order.filled_price,
        "total_value": order.total_value,
        "realized_pnl": order.realized_pnl,
        "status": order.status,
        "executed_at": order.executed_at.isoformat(),
    }
    with contextlib.suppress(Exception):
        await WebhookDispatcher().emit("trading.order_executed", result)
    return success_response(result)


@router.get("/reflection", response_model=SuccessResponse[dict[str, Any]])
async def get_personal_trade_reflection(
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Return personalized trade memory, win rate, profit factor, and coaching lessons."""
    svc = PaperTradingService(session)
    return success_response(await svc.get_trade_reflection(user_id=_resolve_user_id(user)))


@router.get("/risk-status", response_model=SuccessResponse[dict[str, Any]])
async def get_portfolio_risk_status(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Return exposure %, concentration alerts, daily loss guard, and broker status."""
    svc = PaperTradingService(session)
    data = await svc.get_risk_status(
        user_id=_resolve_user_id(user), market_data=market_data
    )
    await session.commit()
    return success_response(data)


@router.post("/kill-switch", response_model=SuccessResponse[dict[str, Any]])
async def trigger_emergency_kill_switch(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Emergency Kill Switch: cancel all pending HITL proposals and flatten open paper positions."""
    svc = PaperTradingService(session)
    res = await svc.trigger_kill_switch(
        user_id=_resolve_user_id(user), market_data=market_data
    )
    await session.commit()
    with contextlib.suppress(Exception):
        await WebhookDispatcher().emit("trading.kill_switch", res)
    return success_response(res)

"""Persistent Paper Trading & Human-in-the-Loop (HITL) Trade Approval API."""

from __future__ import annotations

import contextlib
import uuid
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.dependencies import (
    AutomationOrActiveUserDep,
    DbSession,
    MarketDataServiceDep,
)
from app.api.envelope import SuccessResponse, success_response
from app.services.notifications import WebhookDispatcher
from app.services.trading.baskets import (
    BASKET_PRESETS,
    execute_basket_rebalance,
    preview_basket_rebalance,
)
from app.services.trading.market_guards import (
    check_market_session,
    list_audit_events,
    record_audit_event,
    validate_price_band,
)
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
    strict_hours: bool = False


class BasketPreviewRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, description="Unbounded basket constituent symbols (supports 100-500+ direct-indexing baskets).")
    weights: list[float] | None = None
    capital_budget: float = Field(gt=0)
    strict_hours: bool = False


class BasketExecuteRequest(BaseModel):
    basket_name: str = Field(min_length=1, max_length=80)
    orders: list[dict[str, Any]]
    human_confirmed: bool = False
    strict_hours: bool = False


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


@router.get("/xray", response_model=SuccessResponse[dict[str, Any]])
async def get_portfolio_xray(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Compute Portfolio Risk & Concentration X-Ray (sector/currency exposure, HHI, and SL/Target proximity)."""
    import asyncio

    from app.services.decision.horizons import currency_symbol_for
    from app.services.intelligence.scanner import _load_universes_sync

    svc = PaperTradingService(session)
    snapshot = await svc.get_portfolio_snapshot(
        user_id=_resolve_user_id(user),
        market_data=market_data,
    )
    await session.commit()

    account = snapshot.get("account") or {}
    positions = list(snapshot.get("positions") or [])
    equity = float(account.get("equity") or 0.0)
    cash = float(account.get("cash_balance") or 0.0)
    invested_total = sum(max(0.0, float(p.get("market_value") or 0.0)) for p in positions)

    in_meta, us_meta = await asyncio.to_thread(_load_universes_sync)
    meta_map = {**in_meta, **us_meta}

    sector_totals: dict[str, float] = {}
    currency_totals: dict[str, float] = {}
    position_weights: list[dict[str, Any]] = []
    alerts: list[dict[str, str]] = []

    for pos in positions:
        sym = str(pos.get("symbol") or "").upper()
        mv = max(0.0, float(pos.get("market_value") or 0.0))
        cur = currency_symbol_for(sym)
        sector = (meta_map.get(sym) or {}).get("sector") or ("Indian Equities" if sym.endswith((".NS", ".BO")) else "Global Equities")
        sector_totals[sector] = sector_totals.get(sector, 0.0) + mv
        currency_totals[cur] = currency_totals.get(cur, 0.0) + mv

        w_invested = round((mv / invested_total) * 100.0, 1) if invested_total > 0 else 0.0
        w_equity = round((mv / equity) * 100.0, 1) if equity > 0 else 0.0
        position_weights.append({
            "symbol": sym,
            "sector": sector,
            "currency": cur,
            "market_value": round(mv, 2),
            "weight_invested_pct": w_invested,
            "weight_equity_pct": w_equity,
        })

        if invested_total > 0 and w_invested >= 30.0 and len(positions) >= 2:
            alerts.append({
                "severity": "HIGH",
                "symbol": sym,
                "title": f"High single-stock concentration ({w_invested:.1f}%)",
                "detail": f"{sym} accounts for {w_invested:.1f}% of your invested portfolio (recommended cap <= 25%).",
            })

        px = pos.get("current_price")
        sl = pos.get("stop_loss")
        tp = pos.get("target_price")
        if isinstance(px, (int, float)) and px > 0:
            if isinstance(sl, (int, float)) and sl > 0:
                dist_sl = ((px - sl) / px) * 100.0
                if px <= sl:
                    alerts.append({
                        "severity": "HIGH",
                        "symbol": sym,
                        "title": "Stop-Loss Breached",
                        "detail": f"{sym} ({cur}{px:,.2f}) is at/below your stop-loss ({cur}{sl:,.2f}) — review exit immediately.",
                    })
                elif dist_sl <= 3.5:
                    alerts.append({
                        "severity": "MEDIUM",
                        "symbol": sym,
                        "title": f"Near Stop-Loss ({dist_sl:.1f}% away)",
                        "detail": f"{sym} ({cur}{px:,.2f}) is approaching stop-loss ({cur}{sl:,.2f}).",
                    })
            if isinstance(tp, (int, float)) and tp > 0:
                dist_tp = ((tp - px) / px) * 100.0
                if px >= tp:
                    alerts.append({
                        "severity": "MEDIUM",
                        "symbol": sym,
                        "title": "Profit Target Reached",
                        "detail": f"{sym} ({cur}{px:,.2f}) reached target ({cur}{tp:,.2f}) — consider booking partial profits or trailing stop.",
                    })
                elif dist_tp <= 3.5:
                    alerts.append({
                        "severity": "INFO",
                        "symbol": sym,
                        "title": f"Approaching Target ({dist_tp:.1f}% away)",
                        "detail": f"{sym} ({cur}{px:,.2f}) is nearing your profit target ({cur}{tp:,.2f}).",
                    })

    def _largest_remainder_pcts(vals: list[float], total: float, decimals: int = 1) -> list[float]:
        """Ensure displayed allocation weights always sum to exactly 100.0%."""
        if not vals or total <= 0:
            return [0.0 for _ in vals]
        scale = 10**decimals
        target_units = 100 * scale
        exact = [(v / total) * target_units for v in vals]
        floors = [int(x) for x in exact]
        remainder = target_units - sum(floors)
        order = sorted(range(len(exact)), key=lambda i: exact[i] - floors[i], reverse=True)
        for i in order[: max(0, remainder)]:
            floors[i] += 1
        return [round(f / scale, decimals) for f in floors]

    sorted_sectors = sorted(sector_totals.items(), key=lambda kv: kv[1], reverse=True)
    sec_pcts = _largest_remainder_pcts([v for _, v in sorted_sectors], invested_total, decimals=1)
    sector_exposure = [
        {
            "sector": sec,
            "market_value": round(val, 2),
            "weight_pct": pct,
        }
        for (sec, val), pct in zip(sorted_sectors, sec_pcts, strict=False)
    ]

    sorted_currencies = sorted(currency_totals.items(), key=lambda kv: kv[1], reverse=True)
    cur_pcts_1d = _largest_remainder_pcts([v for _, v in sorted_currencies], invested_total, decimals=1)
    cur_pcts_int = _largest_remainder_pcts([v for _, v in sorted_currencies], invested_total, decimals=0)
    currency_exposure = [
        {
            "currency": cur,
            "market_value": round(val, 2),
            "weight_pct": pct_1d,
            "weight_pct_int": int(pct_int),
        }
        for (cur, val), pct_1d, pct_int in zip(sorted_currencies, cur_pcts_1d, cur_pcts_int, strict=False)
    ]

    for sec_row in sector_exposure:
        if sec_row["weight_pct"] >= 45.0 and len(positions) >= 2:
            alerts.append({
                "severity": "HIGH",
                "symbol": sec_row["sector"],
                "title": f"Sector Concentration: {sec_row['sector']} ({sec_row['weight_pct']}%)",
                "detail": f"{sec_row['weight_pct']}% of invested capital is in {sec_row['sector']} — diversify across uncorrelated sectors.",
            })

    cash_pct = round((cash / equity) * 100.0, 1) if equity > 0 else 100.0
    if positions and cash_pct < 10.0:
        alerts.append({
            "severity": "MEDIUM",
            "symbol": "CASH",
            "title": f"Low Cash Buffer ({cash_pct:.1f}%)",
            "detail": "Less than 10% cash reserve remaining for pullbacks or margin safety.",
        })

    # Compute Herfindahl-Hirschman diversification score (0-100)
    if not positions or invested_total <= 0:
        div_score = 100
    else:
        hhi = sum((p["weight_invested_pct"] / 100.0) ** 2 for p in position_weights)
        div_score = int(round(max(10.0, min(100.0, (1.0 - hhi) * 115.0 + min(15.0, len(sector_exposure) * 4.0)))))
    health_grade = "A" if div_score >= 80 else "B" if div_score >= 60 else "C" if div_score >= 40 else "D"

    return success_response(
        {
            "positions_count": len(positions),
            "invested_total": round(invested_total, 2),
            "cash_pct": cash_pct,
            "diversification_score": div_score,
            "health_grade": health_grade,
            "sector_exposure": sector_exposure,
            "currency_exposure": currency_exposure,
            "position_weights": sorted(position_weights, key=lambda x: x["weight_invested_pct"], reverse=True),
            "alerts": alerts,
        }
    )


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
    guard = check_market_session(payload.symbol, strict_hours=payload.strict_hours)
    if guard["blocked"]:
        await record_audit_event(
            session,
            user_id=uid,
            action="ORDER_BLOCKED_MARKET_CLOSED",
            resource_type="trade",
            resource_id=payload.symbol.upper(),
            details=guard,
        )
        await session.commit()
        raise HTTPException(status_code=400, detail=guard["warning"] or "Market closed (Strict Mode).")

    band = validate_price_band(payload.price)
    if not band["valid"]:
        raise HTTPException(status_code=400, detail=band["reason"])

    note_suffix = f" [{guard['session_status']}]"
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
            rationale=(payload.notes or "") + note_suffix,
        )
        _, order = await svc.approve_proposal(
            user_id=uid,
            proposal_id=prop.id,
            approved_price=payload.price,
            approved_qty=payload.quantity,
            stop_loss=payload.stop_loss,
            target_price=payload.target_price,
        )
        await record_audit_event(
            session,
            user_id=uid,
            action="PAPER_ORDER_EXECUTED",
            resource_type="trade",
            resource_id=order.symbol,
            details={
                "order_id": str(order.id),
                "side": order.side,
                "quantity": order.quantity,
                "filled_price": order.filled_price,
                "session_status": guard["session_status"],
            },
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
        "session_status": guard["session_status"],
        "market_warning": guard["warning"],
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
    uid = _resolve_user_id(user)
    res = await svc.trigger_kill_switch(
        user_id=uid, market_data=market_data
    )
    await record_audit_event(
        session,
        user_id=uid,
        action="EMERGENCY_KILL_SWITCH",
        resource_type="portfolio",
        resource_id=str(uid),
        details=res,
    )
    await session.commit()
    with contextlib.suppress(Exception):
        await WebhookDispatcher().emit("trading.kill_switch", res)
    return success_response(res)


@router.get("/market-guard/{symbol}", response_model=SuccessResponse[dict[str, Any]])
async def get_market_guard_status(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    strict_hours: bool = False,
) -> SuccessResponse[dict[str, Any]]:
    """Return real-time NSE/US exchange session status & strict guard check."""
    return success_response(check_market_session(symbol, strict_hours=strict_hours))


@router.get("/audit-trail", response_model=SuccessResponse[list[dict[str, Any]]])
async def get_audit_trail(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    limit: int = Query(default=100, ge=1, le=10_000),
) -> SuccessResponse[list[dict[str, Any]]]:
    """Return immutable event-sourced audit log with high-capacity export support (up to 10,000 events per page)."""
    events = await list_audit_events(session, user_id=_resolve_user_id(user), limit=max(1, limit))
    return success_response(events)


@router.get("/baskets/presets", response_model=SuccessResponse[list[dict[str, Any]]])
async def get_basket_presets(
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[list[dict[str, Any]]]:
    """Return curated thematic research baskets."""
    return success_response(list(BASKET_PRESETS.values()))


@router.post("/baskets/preview", response_model=SuccessResponse[dict[str, Any]])
async def preview_thematic_basket_rebalance(
    payload: BasketPreviewRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Compute target-state order diffs (target_shares - current_shares) for a thematic basket."""
    svc = PaperTradingService(session)
    try:
        res = await preview_basket_rebalance(
            paper_service=svc,
            user_id=_resolve_user_id(user),
            market_data=market_data,
            symbols=payload.symbols,
            weights=payload.weights,
            capital_budget=payload.capital_budget,
            strict_hours=payload.strict_hours,
        )
        await session.commit()
        return success_response(res)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/baskets/execute", response_model=SuccessResponse[dict[str, Any]])
async def execute_thematic_basket_rebalance(
    payload: BasketExecuteRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Execute confirmed target-state basket rebalance orders."""
    if not payload.human_confirmed:
        raise HTTPException(status_code=400, detail="Human confirmation required before executing basket rebalance.")
    svc = PaperTradingService(session)
    res = await execute_basket_rebalance(
        paper_service=svc,
        session=session,
        user_id=_resolve_user_id(user),
        orders=payload.orders,
        basket_name=payload.basket_name,
        strict_hours=payload.strict_hours,
    )
    await session.commit()
    return success_response(res)

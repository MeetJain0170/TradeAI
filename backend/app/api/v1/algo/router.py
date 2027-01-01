"""Institutional Algorithmic Trading API Router (Strategy Studio, Multi-Bot Loop, EMS Slicer, TCA & HITL Brokers)."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, select

from app.api.dependencies import AutomationOrActiveUserDep, DbSession, MarketDataServiceDep
from app.api.envelope import SuccessResponse, success_response
from app.infrastructure.database.models.algo_bot import AlgoBot, AlgoBrokerApproval
from app.services.algo.ai_pipeline import discover_vet_and_build_algo
from app.services.algo.compiler import compile_prompt_to_ast
from app.services.algo.intraday_feed import fetch_bars_sync, serialize_bars
from app.services.algo.kernel import run_ast_backtest_sync
from app.services.algo.live_runner import (
    _serialize_bot,
    compute_fleet_tca,
    dispatch_approval,
    ensure_algo_tables,
    load_orders_with_slices,
    run_fleet_tick,
)
from app.services.algo.schema import PREBUILT_BOT_TEMPLATES, AlgoStrategyAST
from app.services.trading.broker_adapter import list_broker_statuses
from app.services.trading.paper_broker import SYSTEM_PAPER_USER_ID

router = APIRouter(prefix="/algo", tags=["Algorithmic Trading Desk"])


def _resolve_user_id(user: Any) -> uuid.UUID:
    raw = getattr(user, "id", None)
    if isinstance(raw, uuid.UUID):
        return raw
    if isinstance(raw, str):
        with contextlib.suppress(ValueError):
            return uuid.UUID(raw)
    return SYSTEM_PAPER_USER_ID


class CompilePromptRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=600)
    default_symbols: list[str] | None = None
    default_market: str = "IN"


class DiscoverAndBuildRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=600)
    top_n: int = Field(default=5, ge=2, le=8)
    use_llm: bool = False
    default_market: str = "IN"
    horizon: str = "medium"


class AlgoBacktestRequest(BaseModel):
    ast: AlgoStrategyAST
    initial_capital: float = Field(default=250_000.0, gt=1000.0)


class CreateBotRequest(BaseModel):
    ast: AlgoStrategyAST
    allocated_budget: float = Field(default=250_000.0, gt=1000.0)
    broker_target: str = Field(default="paper_desk", max_length=32)
    auto_start: bool = True
    backtest_baseline: dict[str, Any] = Field(default_factory=dict)


class BotStatusRequest(BaseModel):
    status: Literal["RUNNING_PAPER", "PAUSED_MANUAL", "STOPPED"]
    reset_daily_pnl: bool = False


class UpdateBotSettingsRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=96)
    description: str | None = Field(default=None, max_length=320)
    allocated_budget: float | None = Field(default=None, gt=1000.0)
    broker_target: str | None = Field(default=None, max_length=32)
    interval: Literal["1m", "5m", "15m", "1h", "1d"] | None = None
    exec_algo: Literal["INSTANT", "TWAP", "VWAP", "SMART_LIMIT"] | None = None
    slices: int | None = Field(default=None, ge=1, le=20)
    stop_loss_pct: float | None = Field(default=None, ge=0.3, le=30.0)
    take_profit_pct: float | None = Field(default=None, ge=0.5, le=80.0)
    trailing_stop_pct: float | None = Field(default=None, ge=0.3, le=25.0)
    daily_max_loss_pct: float | None = Field(default=None, ge=0.5, le=15.0)
    max_positions: int | None = Field(default=None, ge=1, le=20)
    max_single_stock_pct: float | None = Field(default=None, ge=5.0, le=100.0)
    strategy_ast: AlgoStrategyAST | None = None
    reset_drift_baseline: bool = False


class FleetTickRequest(BaseModel):
    replay_bar: bool = False


class ApprovalActionRequest(BaseModel):
    human_confirmed: bool = False


@router.post("/bots/{bot_id}/flatten", response_model=SuccessResponse[dict[str, Any]])
async def emergency_flatten_bot(
    bot_id: str,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Phase 0 Emergency Flatten-All: REDUCE_ONLY liquidate all open holdings & pause bot."""
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    try:
        bid = uuid.UUID(bot_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid bot id.") from exc
    stmt = select(AlgoBot).where(AlgoBot.id == bid, AlgoBot.user_id == uid, AlgoBot.deleted_at.is_(None))
    bot = (await session.execute(stmt)).scalar_one_or_none()
    if bot is None:
        raise HTTPException(status_code=404, detail="Bot not found.")

    positions = dict(bot.positions_json or {})
    closed_symbols: list[str] = []
    realized_delta = 0.0
    for sym, pos in list(positions.items()):
        qty = float(pos.get("qty", 0.0))
        entry_px = float(pos.get("entry_price", 0.0))
        exit_px = float(pos.get("last_price", entry_px))
        if qty <= 0 or exit_px <= 0:
            continue
        fee_bps = 18.0 if sym.endswith((".NS", ".BO")) else 3.0
        notional = qty * exit_px
        fee_amt = notional * (fee_bps / 10_000.0)
        proceeds = notional - fee_amt
        pnl = proceeds - (qty * entry_px)
        bot.cash_available = round(float(bot.cash_available) + proceeds, 2)
        bot.realized_pnl = round(float(bot.realized_pnl) + pnl, 2)
        bot.daily_pnl = round(float(bot.daily_pnl) + pnl, 2)
        realized_delta += pnl
        closed_symbols.append(sym)
        positions.pop(sym, None)

    bot.positions_json = positions
    bot.status = "PAUSED_MANUAL"
    bot.last_message = (
        f"Emergency Flatten liquidated {len(closed_symbols)} position(s) ({', '.join(closed_symbols) or 'none'}) "
        f"and paused bot."
    )
    await session.commit()
    return success_response(
        {
            "bot": _serialize_bot(bot),
            "closed_symbols": closed_symbols,
            "realized_pnl_delta": round(realized_delta, 2),
        }
    )


@router.get("/templates", response_model=SuccessResponse[dict[str, Any]])
async def get_algo_templates() -> SuccessResponse[dict[str, Any]]:
    """Return prebuilt institutional bot templates & block metadata."""
    return success_response({"templates": PREBUILT_BOT_TEMPLATES})


@router.post("/compile", response_model=SuccessResponse[dict[str, Any]])
async def compile_strategy_prompt(
    payload: CompilePromptRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Compile plain-English strategy prompt into editable visual Strategy Block AST."""
    res = compile_prompt_to_ast(
        payload.prompt,
        default_symbols=payload.default_symbols,
        default_market=payload.default_market,
    )
    return success_response(res)


@router.post("/discover-and-build", response_model=SuccessResponse[dict[str, Any]])
async def discover_and_build_algo(
    payload: DiscoverAndBuildRequest,
    _user: AutomationOrActiveUserDep,
    market_data: MarketDataServiceDep,
) -> SuccessResponse[dict[str, Any]]:
    """Scan Opportunities -> Run 9 Specialist Agents on Top N -> Filter by Prompt -> Populate Algo Bot AST."""
    res = await discover_vet_and_build_algo(
        prompt=payload.prompt,
        market_data=market_data,
        top_n=payload.top_n,
        use_llm=payload.use_llm,
        default_market=payload.default_market,
        horizon=payload.horizon,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=422, detail=res.get("error", "AI screening failed."))
    return success_response(res)


@router.post("/backtest", response_model=SuccessResponse[dict[str, Any]])
async def backtest_algo_ast(
    payload: AlgoBacktestRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run Unified Event-Driven Kernel backtest (1:1 parity with Live Paper Loop)."""
    res = await asyncio.to_thread(
        run_ast_backtest_sync,
        payload.ast,
        initial_capital=payload.initial_capital,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=422, detail=res.get("error", "Backtest failed."))
    return success_response(res)


@router.get("/bots", response_model=SuccessResponse[dict[str, Any]])
async def list_algo_bots(
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    stmt = (
        select(AlgoBot)
        .where(AlgoBot.user_id == uid, AlgoBot.deleted_at.is_(None))
        .order_by(desc(AlgoBot.created_at))
    )
    rows = list((await session.execute(stmt)).scalars().all())
    bots = [_serialize_bot(b) for b in rows]
    total_alloc = sum(b["allocated_budget"] for b in bots)
    total_equity = sum(b["total_equity"] for b in bots)
    return success_response(
        {
            "bots": bots,
            "summary": {
                "total_bots": len(bots),
                "running_bots": sum(1 for b in bots if b["status"] == "RUNNING_PAPER"),
                "paused_bots": sum(1 for b in bots if b["status"].startswith("PAUSED")),
                "total_allocated": round(total_alloc, 2),
                "total_equity": round(total_equity, 2),
                "total_pnl": round(total_equity - total_alloc, 2),
            },
        }
    )


@router.post("/bots", response_model=SuccessResponse[dict[str, Any]])
async def create_algo_bot(
    payload: CreateBotRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    ast = payload.ast
    bot = AlgoBot(
        user_id=uid,
        name=ast.name,
        description=ast.description,
        market=ast.universe.market,
        interval=ast.timeframe.interval,
        status="RUNNING_PAPER" if payload.auto_start else "PAUSED_MANUAL",
        broker_target=payload.broker_target,
        allocated_budget=float(payload.allocated_budget),
        cash_available=float(payload.allocated_budget),
        strategy_ast=ast.model_dump(),
        positions_json={},
        closed_returns_json=[],
        backtest_baseline=payload.backtest_baseline or {},
        last_message="Deployed cleanly to Paper Loop." if payload.auto_start else "Saved as paused draft.",
    )
    session.add(bot)
    await session.flush()
    return success_response({"bot": _serialize_bot(bot)})


@router.post("/bots/{bot_id}/status", response_model=SuccessResponse[dict[str, Any]])
async def update_bot_status(
    bot_id: uuid.UUID,
    payload: BotStatusRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    stmt = select(AlgoBot).where(AlgoBot.id == bot_id, AlgoBot.user_id == uid, AlgoBot.deleted_at.is_(None))
    bot = (await session.execute(stmt)).scalar_one_or_none()
    if bot is None:
        raise HTTPException(status_code=404, detail="Algo bot not found.")
    bot.status = payload.status
    if payload.reset_daily_pnl:
        bot.daily_pnl = 0.0
        bot.drift_status = "WARMING_UP"
        bot.cusum_stat = 0.0
    bot.last_message = f"Status changed to {payload.status}."
    await session.flush()
    return success_response({"bot": _serialize_bot(bot)})


@router.patch("/bots/{bot_id}", response_model=SuccessResponse[dict[str, Any]])
async def update_bot_settings(
    bot_id: uuid.UUID,
    payload: UpdateBotSettingsRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Safely update an existing bot's budget, broker route, execution slicing, or risk limits."""
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    stmt = select(AlgoBot).where(AlgoBot.id == bot_id, AlgoBot.user_id == uid, AlgoBot.deleted_at.is_(None))
    bot = (await session.execute(stmt)).scalar_one_or_none()
    if bot is None:
        raise HTTPException(status_code=404, detail="Algo bot not found.")

    changed: list[str] = []
    ast = payload.strategy_ast if payload.strategy_ast is not None else AlgoStrategyAST.model_validate(bot.strategy_ast)

    if payload.name is not None and payload.name.strip():
        bot.name = payload.name.strip()
        ast.name = bot.name
        changed.append("name")
    if payload.description is not None:
        bot.description = payload.description.strip()
        ast.description = bot.description
    if payload.broker_target is not None:
        bot.broker_target = payload.broker_target.strip().lower()
        changed.append(f"route={bot.broker_target}")
    if payload.allocated_budget is not None:
        positions = bot.positions_json or {}
        invested = sum(
            float(p.get("qty", 0)) * float(p.get("last_price", p.get("entry_price", 0)))
            for p in positions.values()
        )
        new_budget = float(payload.allocated_budget)
        if new_budget + 1e-6 < invested:
            raise HTTPException(
                status_code=422,
                detail=f"Budget cannot be reduced below currently invested capital ({invested:,.0f}). Pause and close positions first.",
            )
        delta = new_budget - float(bot.allocated_budget)
        bot.allocated_budget = round(new_budget, 2)
        bot.cash_available = round(max(0.0, float(bot.cash_available) + delta), 2)
        changed.append(f"budget={new_budget:,.0f}")
    if payload.interval is not None:
        bot.interval = payload.interval
        ast.timeframe.interval = payload.interval
        changed.append(f"tf={payload.interval}")
    if payload.exec_algo is not None:
        ast.execution.algo = payload.exec_algo
        if payload.exec_algo == "INSTANT":
            ast.execution.slices = 1
        changed.append(f"algo={payload.exec_algo}")
    if payload.slices is not None and ast.execution.algo != "INSTANT":
        ast.execution.slices = int(payload.slices)
        changed.append(f"slices={payload.slices}")
    if payload.stop_loss_pct is not None:
        ast.exit_risk.stop_loss_pct = float(payload.stop_loss_pct)
        changed.append(f"SL={payload.stop_loss_pct}%")
    if payload.take_profit_pct is not None:
        ast.exit_risk.take_profit_pct = float(payload.take_profit_pct)
        changed.append(f"TP={payload.take_profit_pct}%")
    if payload.trailing_stop_pct is not None:
        ast.exit_risk.trailing_stop_pct = float(payload.trailing_stop_pct)
        changed.append(f"trail={payload.trailing_stop_pct}%")
    if payload.daily_max_loss_pct is not None:
        ast.exit_risk.daily_max_loss_pct = float(payload.daily_max_loss_pct)
        changed.append(f"daily_cap={payload.daily_max_loss_pct}%")
    if payload.max_positions is not None:
        ast.allocation.max_positions = int(payload.max_positions)
        changed.append(f"max_pos={payload.max_positions}")
    if payload.max_single_stock_pct is not None:
        ast.allocation.max_single_stock_pct = float(payload.max_single_stock_pct)
        changed.append(f"stock_cap={payload.max_single_stock_pct}%")

    bot.strategy_ast = ast.model_dump()
    if payload.reset_drift_baseline:
        bot.cusum_stat = 0.0
        bot.drift_status = "WARMING_UP"
        bot.daily_pnl = 0.0
        changed.append("drift_reset")

    summary = ", ".join(changed) if changed else "no changes"
    bot.last_message = f"Settings updated ({summary})."
    await session.flush()
    return success_response({"bot": _serialize_bot(bot)})


@router.delete("/bots/{bot_id}", response_model=SuccessResponse[dict[str, Any]])
async def delete_algo_bot(
    bot_id: uuid.UUID,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    stmt = select(AlgoBot).where(AlgoBot.id == bot_id, AlgoBot.user_id == uid, AlgoBot.deleted_at.is_(None))
    bot = (await session.execute(stmt)).scalar_one_or_none()
    if bot is None:
        raise HTTPException(status_code=404, detail="Algo bot not found.")
    bot.deleted_at = datetime.now(UTC)
    bot.status = "STOPPED"
    await session.flush()
    return success_response({"deleted": True, "id": str(bot_id)})


@router.post("/bots/tick", response_model=SuccessResponse[dict[str, Any]])
async def tick_algo_fleet(
    payload: FleetTickRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    uid = _resolve_user_id(user)
    res = await run_fleet_tick(session, user_id=uid, replay_bar=payload.replay_bar)
    return success_response(res)


@router.post("/emergency-stop", response_model=SuccessResponse[dict[str, Any]])
async def emergency_stop_fleet(
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    """Instant fleet kill-switch pausing every active bot and rejecting pending HITL orders."""
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    b_stmt = select(AlgoBot).where(AlgoBot.user_id == uid, AlgoBot.deleted_at.is_(None))
    bots = list((await session.execute(b_stmt)).scalars().all())
    paused_count = 0
    for b in bots:
        if b.status == "RUNNING_PAPER":
            b.status = "PAUSED_RISK"
            b.last_message = "Emergency Stop triggered by user."
            paused_count += 1

    a_stmt = select(AlgoBrokerApproval).where(
        AlgoBrokerApproval.user_id == uid,
        AlgoBrokerApproval.status == "PENDING_HITL_CONFIRMATION",
        AlgoBrokerApproval.deleted_at.is_(None),
    )
    approvals = list((await session.execute(a_stmt)).scalars().all())
    rejected_count = 0
    for ap in approvals:
        ap.status = "REJECTED"
        ap.decided_at = datetime.now(UTC)
        rejected_count += 1

    await session.flush()
    return success_response({"paused_bots": paused_count, "rejected_approvals": rejected_count})


@router.get("/orders", response_model=SuccessResponse[dict[str, Any]])
async def list_algo_orders(
    user: AutomationOrActiveUserDep,
    session: DbSession,
    limit: int = Query(default=40, ge=1, le=200),
) -> SuccessResponse[dict[str, Any]]:
    uid = _resolve_user_id(user)
    orders = await load_orders_with_slices(session, user_id=uid, limit=limit)
    return success_response({"orders": orders})


@router.get("/tca", response_model=SuccessResponse[dict[str, Any]])
async def get_algo_tca(
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    uid = _resolve_user_id(user)
    tca = await compute_fleet_tca(session, user_id=uid)
    return success_response(tca)


@router.get("/approvals", response_model=SuccessResponse[dict[str, Any]])
async def list_hitl_approvals(
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    stmt = (
        select(AlgoBrokerApproval)
        .where(AlgoBrokerApproval.user_id == uid, AlgoBrokerApproval.deleted_at.is_(None))
        .order_by(desc(AlgoBrokerApproval.created_at))
        .limit(50)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return success_response(
        {
            "approvals": [
                {
                    "id": str(r.id),
                    "bot_id": str(r.bot_id),
                    "bot_name": r.bot_name,
                    "broker_target": r.broker_target,
                    "algo_id_tag": r.algo_id_tag,
                    "symbol": r.symbol,
                    "side": r.side,
                    "quantity": r.quantity,
                    "reference_price": r.reference_price,
                    "stop_loss": r.stop_loss,
                    "target_price": r.target_price,
                    "exec_algo": r.exec_algo,
                    "slice_count": r.slice_count,
                    "rationale": r.rationale,
                    "white_box_checks": r.white_box_checks or [],
                    "status": r.status,
                    "dispatch_receipt": r.dispatch_receipt,
                    "created_at": r.created_at.isoformat(),
                    "decided_at": r.decided_at.isoformat() if r.decided_at else None,
                }
                for r in rows
            ]
        }
    )


@router.post("/approvals/{approval_id}/approve", response_model=SuccessResponse[dict[str, Any]])
async def approve_hitl_order(
    approval_id: uuid.UUID,
    payload: ApprovalActionRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    uid = _resolve_user_id(user)
    try:
        res = await dispatch_approval(
            session,
            user_id=uid,
            approval_id=approval_id,
            human_confirmed=payload.human_confirmed,
        )
        return success_response(res)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/approvals/{approval_id}/reject", response_model=SuccessResponse[dict[str, Any]])
async def reject_hitl_order(
    approval_id: uuid.UUID,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, Any]]:
    await ensure_algo_tables(session)
    uid = _resolve_user_id(user)
    stmt = select(AlgoBrokerApproval).where(
        AlgoBrokerApproval.id == approval_id,
        AlgoBrokerApproval.user_id == uid,
        AlgoBrokerApproval.deleted_at.is_(None),
    )
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Approval record not found.")
    row.status = "REJECTED"
    row.decided_at = datetime.now(UTC)
    await session.flush()
    return success_response({"id": str(row.id), "status": row.status})


@router.get("/brokers", response_model=SuccessResponse[dict[str, Any]])
async def get_broker_connectors(
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    return success_response({"brokers": list_broker_statuses()})


@router.get("/intraday/{symbol}", response_model=SuccessResponse[dict[str, Any]])
async def get_intraday_bars(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    interval: str = Query(default="15m"),
    limit: int = Query(default=120, ge=10, le=500),
) -> SuccessResponse[dict[str, Any]]:
    df = await asyncio.to_thread(fetch_bars_sync, symbol, interval)
    return success_response(
        {
            "symbol": symbol.strip().upper(),
            "interval": interval,
            "count": int(len(df)),
            "bars": serialize_bars(df, limit=limit),
        }
    )

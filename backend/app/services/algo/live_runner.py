"""Multi-Bot Live Paper Loop Runner, Cross-Bot Netting & HITL Staging Service."""

from __future__ import annotations

import asyncio
import math
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.models.algo_bot import (
    AlgoBot,
    AlgoBrokerApproval,
    AlgoChildSlice,
    AlgoParentOrder,
)
from app.services.algo.ems_slicer import plan_child_slices
from app.services.algo.intraday_feed import fetch_bars_batch_sync
from app.services.algo.kernel import compute_indicators_frame, evaluate_entry_signal
from app.services.algo.risk_firewall import (
    compute_cusum_drift,
    evaluate_pre_trade_firewall,
    net_cross_bot_intents,
)
from app.services.algo.safety import (
    build_native_ledgers_summary,
    compute_adaptive_cooldown_bars,
    evaluate_expected_utility_hurdle,
    make_order_idempotency_key,
    max_daily_orders_for_interval,
    record_rejection_event,
    summarize_rejection_counts,
    symbol_market,
)
from app.services.algo.schema import AlgoStrategyAST
from app.services.algo.tca import aggregate_tca_scorecard
from app.services.trading.broker_adapter import get_broker_adapter

_TABLES_ENSURED = False


async def ensure_algo_tables(session: AsyncSession) -> None:
    """Idempotently create algo_* tables if running against a fresh DB without running Alembic."""
    global _TABLES_ENSURED
    if _TABLES_ENSURED:
        return
    bind = session.get_bind()
    if bind is None:
        return
    tables = [
        AlgoBot.__table__,
        AlgoParentOrder.__table__,
        AlgoChildSlice.__table__,
        AlgoBrokerApproval.__table__,
    ]

    def _create(sync_conn: Any) -> None:
        for tbl in tables:
            tbl.create(bind=sync_conn, checkfirst=True)

    await (await session.connection()).run_sync(_create)
    _TABLES_ENSURED = True


def _serialize_bot(bot: AlgoBot) -> dict[str, Any]:
    positions = bot.positions_json or {}
    meta_map = (bot.backtest_baseline or {}).get("_phase0_safety") or {}
    rej_log = list(meta_map.get("rejection_ledger") or [])
    native_ledgers = build_native_ledgers_summary(
        positions,
        cash_available=float(bot.cash_available),
        allocated_budget=float(bot.allocated_budget),
    )
    invested = float(native_ledgers["consolidated_invested_inr"])
    total_equity = round(float(bot.cash_available) + invested, 2)
    pnl_total = round(total_equity - float(bot.allocated_budget), 2)
    pnl_pct = round((pnl_total / max(float(bot.allocated_budget), 1.0)) * 100.0, 2)
    return {
        "id": str(bot.id),
        "name": bot.name,
        "description": bot.description,
        "market": bot.market,
        "interval": bot.interval,
        "status": bot.status,
        "broker_target": bot.broker_target,
        "allocated_budget": round(float(bot.allocated_budget), 2),
        "cash_available": round(float(bot.cash_available), 2),
        "invested_value": round(invested, 2),
        "total_equity": total_equity,
        "realized_pnl": round(float(bot.realized_pnl), 2),
        "unrealized_pnl": round(pnl_total - float(bot.realized_pnl), 2),
        "total_pnl": pnl_total,
        "total_pnl_pct": pnl_pct,
        "daily_pnl": round(float(bot.daily_pnl), 2),
        "strategy_ast": bot.strategy_ast,
        "positions": positions,
        "native_ledgers": native_ledgers,
        "rejection_counts": summarize_rejection_counts(rej_log),
        "recent_rejections": rej_log[-8:],
        "orders_today": int(meta_map.get("orders_today", 0)),
        "max_orders_per_day": max_daily_orders_for_interval(bot.interval),
        "backtest_baseline": {k: v for k, v in (bot.backtest_baseline or {}).items() if k != "_phase0_safety"},
        "cusum_stat": round(float(bot.cusum_stat), 3),
        "drift_status": bot.drift_status,
        "bars_processed": int(bot.bars_processed),
        "total_trades": int(bot.total_trades),
        "last_bar_ts": bot.last_bar_ts,
        "last_message": bot.last_message,
        "last_tick_at": bot.last_tick_at.isoformat() if bot.last_tick_at else None,
        "created_at": bot.created_at.isoformat(),
    }


async def run_fleet_tick(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    replay_bar: bool = False,
) -> dict[str, Any]:
    """Execute one deterministic live (or replay) bar cycle across all active bots."""
    await ensure_algo_tables(session)
    stmt = (
        select(AlgoBot)
        .where(
            AlgoBot.user_id == user_id,
            AlgoBot.status == "RUNNING_PAPER",
            AlgoBot.deleted_at.is_(None),
        )
        .order_by(AlgoBot.created_at)
    )
    bots = list((await session.execute(stmt)).scalars().all())
    if not bots:
        return {"bots_ticked": 0, "orders_created": 0, "approvals_staged": 0, "crossed_events": [], "events": []}

    # Group symbols by interval to batch-fetch market bars once per timeframe
    syms_by_interval: dict[str, set[str]] = {}
    parsed_asts: dict[uuid.UUID, AlgoStrategyAST] = {}
    for bot in bots:
        ast = AlgoStrategyAST.model_validate(bot.strategy_ast)
        parsed_asts[bot.id] = ast
        syms_by_interval.setdefault(ast.timeframe.interval, set()).update(s.upper() for s in ast.universe.symbols)

    bars_by_interval: dict[str, dict[str, Any]] = {}
    for itv, sym_set in syms_by_interval.items():
        raw_map = await asyncio.to_thread(fetch_bars_batch_sync, list(sym_set), itv)
        bars_by_interval[itv] = {
            s: compute_indicators_frame(df)
            for s, df in raw_map.items()
            if len(df) >= 20
        }

    fleet_total_capital = sum(max(1.0, float(b.allocated_budget)) for b in bots)
    # Cross-bot current notional per symbol
    global_exposure: dict[str, float] = {}
    for b in bots:
        for s, p in (b.positions_json or {}).items():
            global_exposure[s] = global_exposure.get(s, 0.0) + float(p.get("qty", 0)) * float(p.get("last_price", p.get("entry_price", 0)))

    intents: list[dict[str, Any]] = []
    events: list[str] = []
    bot_by_id = {b.id: b for b in bots}

    for bot in bots:
        ast = parsed_asts[bot.id]
        frames = bars_by_interval.get(ast.timeframe.interval, {})
        if not frames:
            bot.last_message = "No live bars returned for timeframe."
            continue

        positions = dict(bot.positions_json or {})
        bot.bars_processed += 1
        bot.last_tick_at = datetime.now(UTC)
        bar_idx = -1 if not replay_bar else -(1 + (bot.bars_processed % 5))

        # 1. Update marks & check exits
        for sym in list(positions.keys()):
            df = frames.get(sym)
            if df is None or len(df) < abs(bar_idx) + 1:
                continue
            row = df.iloc[bar_idx]
            px = float(row["close"])
            hi = float(row["high"])
            pos = dict(positions[sym])
            pos["last_price"] = round(px, 4)
            pos["peak_price"] = max(float(pos.get("peak_price", px)), hi)
            pos["bars_held"] = int(pos.get("bars_held", 0)) + 1
            positions[sym] = pos

            entry_px = float(pos["entry_price"])
            sl_px = entry_px * (1.0 - ast.exit_risk.stop_loss_pct / 100.0)
            tp_px = entry_px * (1.0 + ast.exit_risk.take_profit_pct / 100.0)
            trail_px = (
                pos["peak_price"] * (1.0 - ast.exit_risk.trailing_stop_pct / 100.0)
                if ast.exit_risk.trailing_stop_pct
                else 0.0
            )
            exit_reason = None
            if px <= max(sl_px, trail_px):
                exit_reason = "TRAILING_STOP" if trail_px > sl_px else "STOP_LOSS"
            elif px >= tp_px:
                exit_reason = "TAKE_PROFIT"
            elif pos["bars_held"] >= ast.exit_risk.max_hold_bars:
                exit_reason = "TIME_STOP"

            if exit_reason:
                intents.append(
                    {
                        "bot_id": str(bot.id),
                        "bot_name": bot.name,
                        "symbol": sym,
                        "side": "SELL",
                        "quantity": float(pos["qty"]),
                        "price": px,
                        "prev_close": float(df.iloc[bar_idx - 1]["close"]) if len(df) >= abs(bar_idx) + 2 else px,
                        "adv_shares": float(row.get("adv20") or 300_000.0),
                        "daily_vol": float(row.get("daily_vol") or 0.02),
                        "reason": f"{exit_reason} triggered at {px:.2f}",
                    }
                )

        # 2. Check new entry signals (guarded by Phase 0: Turnover Cap + Adaptive Cooldown + Dynamic Expected-Utility Hurdle)
        base_copy = dict(bot.backtest_baseline or {})
        safety_meta = dict(base_copy.get("_phase0_safety") or {})
        today_str = datetime.now(UTC).strftime("%Y-%m-%d")
        if safety_meta.get("orders_day") != today_str:
            safety_meta["orders_day"] = today_str
            safety_meta["orders_today"] = 0
        cooldown_until: dict[str, int] = dict(safety_meta.get("cooldown_until_bar") or {})
        seen_idem: list[str] = list(safety_meta.get("recent_idempotency_keys") or [])
        rej_log: list[dict[str, Any]] = list(safety_meta.get("rejection_ledger") or [])
        daily_cap = max_daily_orders_for_interval(ast.timeframe.interval)
        orders_today = int(safety_meta.get("orders_today", 0))

        open_slots = ast.allocation.max_positions - len(positions)
        if open_slots > 0 and orders_today >= daily_cap:
            rej_log = record_rejection_event(
                rej_log,
                code="MAX_TURNOVER_REACHED",
                symbol=bot.name[:16],
                reason=f"Daily turnover cap reached ({orders_today}/{daily_cap} orders on {ast.timeframe.interval}).",
                bar_ts=str(bot.last_bar_ts or ""),
            )
        elif open_slots > 0:
            triggered: list[tuple[str, Any, dict[str, Any]]] = []
            for sym in ast.universe.symbols:
                s_up = sym.upper()
                if s_up in positions:
                    continue
                if int(cooldown_until.get(s_up, 0)) > int(bot.bars_processed):
                    rej_log = record_rejection_event(
                        rej_log,
                        code="ADAPTIVE_COOLDOWN_ACTIVE",
                        symbol=s_up,
                        reason=f"Cooldown active until bar #{cooldown_until[s_up]} (now #{bot.bars_processed}).",
                        bar_ts=str(bot.last_bar_ts or ""),
                    )
                    continue
                df = frames.get(s_up)
                if df is None or len(df) < abs(bar_idx) + 2:
                    continue
                row = df.iloc[bar_idx]
                sig = evaluate_entry_signal(ast, row)
                if sig["enter"] or (replay_bar and len(triggered) == 0 and len(positions) == 0):
                    # Phase 0 Dynamic Expected-Utility Hurdle (adapts to venue fees, vol & timeframe)
                    mkt_tag = symbol_market(s_up)
                    d_vol = float(row.get("daily_vol") or 0.02)
                    eu = evaluate_expected_utility_hurdle(
                        market=mkt_tag,
                        interval=ast.timeframe.interval,
                        take_profit_pct=ast.exit_risk.take_profit_pct,
                        stop_loss_pct=ast.exit_risk.stop_loss_pct,
                        daily_vol=d_vol,
                        win_prob=float(base_copy.get("win_rate_pct", 52.0)) / 100.0 if base_copy.get("win_rate_pct") else 0.52,
                    )
                    if not eu["approved"] and not replay_bar:
                        rej_log = record_rejection_event(
                            rej_log,
                            code="NEGATIVE_EXPECTED_UTILITY",
                            symbol=s_up,
                            reason=eu["reason"],
                            bar_ts=str(bot.last_bar_ts or ""),
                        )
                        continue
                    reason = sig["reason"] if sig["enter"] else f"Replay Bar Simulation ({sig['regime']})"
                    triggered.append((s_up, row, {"reason": f"{reason} | {eu['reason']}", "prev_close": float(df.iloc[bar_idx - 1]["close"])}))

            triggered = triggered[:open_slots]
            if triggered:
                per_slot_cash = min(float(bot.cash_available) * 0.92 / len(triggered), float(bot.allocated_budget) * (ast.allocation.max_single_stock_pct / 100.0))
                for s_up, row, meta in triggered:
                    idem_key = make_order_idempotency_key(str(bot.id), str(bot.last_bar_ts or ""), s_up, "BUY")
                    if idem_key in seen_idem and not replay_bar:
                        rej_log = record_rejection_event(
                            rej_log,
                            code="DUPLICATE_IDEMPOTENT_ORDER",
                            symbol=s_up,
                            reason="Duplicate BUY intent suppressed by idempotency key.",
                            bar_ts=str(bot.last_bar_ts or ""),
                        )
                        continue
                    px = float(row["close"])
                    qty = math.floor(per_slot_cash / max(px, 1e-6))
                    if qty >= 1:
                        intents.append(
                            {
                                "bot_id": str(bot.id),
                                "bot_name": bot.name,
                                "symbol": s_up,
                                "side": "BUY",
                                "quantity": float(qty),
                                "price": px,
                                "prev_close": float(meta["prev_close"]),
                                "adv_shares": float(row.get("adv20") or 300_000.0),
                                "daily_vol": float(row.get("daily_vol") or 0.02),
                                "reason": meta["reason"],
                                "idempotency_key": idem_key,
                            }
                        )

        safety_meta["cooldown_until_bar"] = cooldown_until
        safety_meta["recent_idempotency_keys"] = seen_idem[-120:]
        safety_meta["rejection_ledger"] = rej_log[-40:]
        base_copy["_phase0_safety"] = safety_meta
        bot.backtest_baseline = base_copy

        bot.positions_json = positions
        any_df = next(iter(frames.values()))
        last_idx = any_df.index[bar_idx]
        bot.last_bar_ts = last_idx.isoformat() if hasattr(last_idx, "isoformat") else str(last_idx)

    # 3. Cross-bot internal netting (saves double fees & slippage)
    netting = net_cross_bot_intents(intents)
    net_orders = netting["net_orders"]
    crossed_events = netting["crossed_events"]

    orders_created = 0
    approvals_staged = 0

    for intent in net_orders:
        b_uuid = uuid.UUID(str(intent["bot_id"]))
        bot = bot_by_id[b_uuid]
        ast = parsed_asts[b_uuid]
        sym = str(intent["symbol"]).upper()
        side = str(intent["side"]).upper()
        qty = float(intent["quantity"])
        px = float(intent["price"])

        daily_pnl_pct = (float(bot.daily_pnl) / max(float(bot.allocated_budget), 1.0)) * 100.0
        fw = evaluate_pre_trade_firewall(
            symbol=sym,
            side=side,
            quantity=qty,
            price=px,
            prev_close=intent.get("prev_close"),
            bot_budget=float(bot.allocated_budget),
            bot_cash_available=float(bot.cash_available),
            bot_daily_pnl_pct=daily_pnl_pct,
            daily_max_loss_pct=ast.exit_risk.daily_max_loss_pct,
            existing_symbol_exposure=global_exposure.get(sym, 0.0),
            fleet_total_capital=fleet_total_capital,
            max_single_stock_pct=max(ast.allocation.max_single_stock_pct, 40.0),
        )
        if not fw["approved"]:
            if fw["recommended_state"]:
                bot.status = fw["recommended_state"]
            bot.last_message = f"Risk Firewall blocked {side} {sym}: {'; '.join(fw['rejected_reasons'])}"
            events.append(bot.last_message)
            continue

        market_tag = "IN" if sym.endswith((".NS", ".BO")) else "US"
        ems = plan_child_slices(
            symbol=sym,
            side=side,
            total_quantity=qty,
            arrival_price=px,
            algo=ast.execution.algo,
            slices=ast.execution.slices,
            slice_interval_min=5,
            limit_offset_bps=ast.execution.limit_offset_bps,
            adv_shares=float(intent.get("adv_shares") or 300_000.0),
            daily_vol=float(intent.get("daily_vol") or 0.02),
            market=market_tag,
            simulate_fills=True,
        )

        # Persist Parent Order + Child Slices
        parent = AlgoParentOrder(
            user_id=user_id,
            bot_id=bot.id,
            bot_name=bot.name,
            symbol=sym,
            side=side,
            exec_algo=ems["algo"],
            broker_target=bot.broker_target,
            status="FILLED",
            total_quantity=ems["total_quantity"],
            filled_quantity=ems["total_quantity"],
            arrival_price=ems["arrival_price"],
            avg_fill_price=ems["avg_fill_price"],
            interval_vwap=ems["interval_vwap"],
            notional_value=ems["notional_value"],
            statutory_fees_bps=ems["statutory_fees_bps"],
            statutory_fees_amount=ems["statutory_fees_amount"],
            implementation_shortfall_bps=ems["implementation_shortfall_bps"],
            market_dump_baseline_bps=ems["market_dump_baseline_bps"],
            slippage_saved_bps=ems["slippage_saved_bps"],
            slippage_saved_amount=ems["slippage_saved_amount"],
            reason=intent.get("reason"),
            market=market_tag,
            executed_at=datetime.now(UTC),
        )
        session.add(parent)
        await session.flush()

        for sl in ems["slices"]:
            session.add(
                AlgoChildSlice(
                    parent_order_id=parent.id,
                    slice_index=sl["slice_index"],
                    quantity=sl["quantity"],
                    target_weight_pct=sl["target_weight_pct"],
                    order_type=sl["order_type"],
                    limit_price=sl["limit_price"],
                    fill_price=sl["fill_price"],
                    scheduled_offset_min=sl["scheduled_offset_min"],
                    slippage_bps=sl["slippage_bps"],
                    status=sl["status"],
                )
            )
        orders_created += 1

        # Update bot wallet, positions & CUSUM drift
        positions = dict(bot.positions_json or {})
        if side == "BUY":
            cost = ems["total_quantity"] * ems["avg_fill_price"] + ems["statutory_fees_amount"]
            bot.cash_available = round(max(0.0, float(bot.cash_available) - cost), 2)
            positions[sym] = {
                "qty": ems["total_quantity"],
                "entry_price": ems["avg_fill_price"],
                "last_price": ems["avg_fill_price"],
                "peak_price": ems["avg_fill_price"],
                "bars_held": 0,
            }
            global_exposure[sym] = global_exposure.get(sym, 0.0) + ems["notional_value"]
        else:
            existing = positions.pop(sym, None)
            if existing:
                proceeds = ems["total_quantity"] * ems["avg_fill_price"] - ems["statutory_fees_amount"]
                cost_basis = float(existing["qty"]) * float(existing["entry_price"])
                pnl = proceeds - cost_basis
                pnl_pct = (pnl / max(cost_basis, 1.0)) * 100.0
                bot.cash_available = round(float(bot.cash_available) + proceeds, 2)
                bot.realized_pnl = round(float(bot.realized_pnl) + pnl, 2)
                bot.daily_pnl = round(float(bot.daily_pnl) + pnl, 2)
                closed = list(bot.closed_returns_json or [])
                closed.append(round(pnl_pct, 3))
                bot.closed_returns_json = closed[-100:]
                base = bot.backtest_baseline or {}
                drift = compute_cusum_drift(
                    bot.closed_returns_json,
                    expected_mean_pct=float(base.get("avg_trade_pct", 0.6)),
                    expected_std_pct=float(base.get("std_trade_pct", 3.0)),
                )
                bot.cusum_stat = drift["cusum_stat"]
                bot.drift_status = drift["status"]
                if drift["status"] == "DRIFT_BREACH":
                    bot.status = "PAUSED_DRIFT"
                    bot.last_message = drift["note"]

        bot.positions_json = positions
        bot.total_trades += 1
        # Update Phase 0 adaptive cooldown, daily turnover counter & idempotency log
        b_copy = dict(bot.backtest_baseline or {})
        s_meta = dict(b_copy.get("_phase0_safety") or {})
        s_meta["orders_today"] = int(s_meta.get("orders_today", 0)) + 1
        if intent.get("idempotency_key"):
            seen_k = list(s_meta.get("recent_idempotency_keys") or [])
            seen_k.append(str(intent["idempotency_key"]))
            s_meta["recent_idempotency_keys"] = seen_k[-120:]
        if side == "SELL":
            c_losses = int(s_meta.get("consecutive_losses", 0))
            last_rets = list(bot.closed_returns_json or [])
            if last_rets and float(last_rets[-1]) < 0:
                c_losses += 1
            else:
                c_losses = 0
            s_meta["consecutive_losses"] = c_losses
            cd_bars = compute_adaptive_cooldown_bars(
                ast.timeframe.interval,
                vol_ratio=max(0.8, min(2.0, float(intent.get("daily_vol") or 0.02) / 0.02)),
                consecutive_losses=c_losses,
                regime_unstable=(bot.drift_status == "DRIFT_BREACH"),
            )
            cd_map = dict(s_meta.get("cooldown_until_bar") or {})
            cd_map[sym] = int(bot.bars_processed) + cd_bars
            s_meta["cooldown_until_bar"] = cd_map
        b_copy["_phase0_safety"] = s_meta
        bot.backtest_baseline = b_copy
        bot.last_message = (
            f"Filled {side} {int(ems['total_quantity'])} {sym} via {ems['algo']} "
            f"({len(ems['slices'])} slices, saved {ems['slippage_saved_bps']:.1f} bps)."
        )
        events.append(f"[{bot.name}] {bot.last_message}")

        # Stage HITL Broker Approval if bot targets an external broker
        if bot.broker_target != "paper_desk":
            sl_px = round(ems["avg_fill_price"] * (1.0 - ast.exit_risk.stop_loss_pct / 100.0), 2) if side == "BUY" else None
            tp_px = round(ems["avg_fill_price"] * (1.0 + ast.exit_risk.take_profit_pct / 100.0), 2) if side == "BUY" else None
            approval = AlgoBrokerApproval(
                user_id=user_id,
                bot_id=bot.id,
                bot_name=bot.name,
                broker_target=bot.broker_target,
                algo_id_tag=f"TRADEAI-WB-{str(bot.id)[:6].upper()}",
                symbol=sym,
                side=side,
                quantity=ems["total_quantity"],
                reference_price=ems["avg_fill_price"],
                stop_loss=sl_px,
                target_price=tp_px,
                exec_algo=ems["algo"],
                slice_count=len(ems["slices"]),
                rationale=intent.get("reason") or f"Triggered by {bot.name}",
                white_box_checks=fw["checks"],
                status="PENDING_HITL_CONFIRMATION",
            )
            session.add(approval)
            approvals_staged += 1

    await session.flush()
    return {
        "bots_ticked": len(bots),
        "orders_created": orders_created,
        "approvals_staged": approvals_staged,
        "crossed_events": crossed_events,
        "events": events,
    }


async def load_orders_with_slices(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    limit: int = 40,
) -> list[dict[str, Any]]:
    await ensure_algo_tables(session)
    p_stmt = (
        select(AlgoParentOrder)
        .where(AlgoParentOrder.user_id == user_id, AlgoParentOrder.deleted_at.is_(None))
        .order_by(desc(AlgoParentOrder.executed_at))
        .limit(limit)
    )
    parents = list((await session.execute(p_stmt)).scalars().all())
    if not parents:
        return []

    p_ids = [p.id for p in parents]
    s_stmt = (
        select(AlgoChildSlice)
        .where(AlgoChildSlice.parent_order_id.in_(p_ids))
        .order_by(AlgoChildSlice.slice_index)
    )
    all_slices = list((await session.execute(s_stmt)).scalars().all())
    slice_map: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for sl in all_slices:
        slice_map.setdefault(sl.parent_order_id, []).append(
            {
                "id": str(sl.id),
                "slice_index": sl.slice_index,
                "quantity": sl.quantity,
                "target_weight_pct": sl.target_weight_pct,
                "order_type": sl.order_type,
                "limit_price": sl.limit_price,
                "fill_price": sl.fill_price,
                "scheduled_offset_min": sl.scheduled_offset_min,
                "slippage_bps": sl.slippage_bps,
                "status": sl.status,
            }
        )

    out: list[dict[str, Any]] = []
    for p in parents:
        out.append(
            {
                "id": str(p.id),
                "bot_id": str(p.bot_id),
                "bot_name": p.bot_name,
                "symbol": p.symbol,
                "side": p.side,
                "exec_algo": p.exec_algo,
                "broker_target": p.broker_target,
                "status": p.status,
                "total_quantity": p.total_quantity,
                "filled_quantity": p.filled_quantity,
                "arrival_price": p.arrival_price,
                "avg_fill_price": p.avg_fill_price,
                "interval_vwap": p.interval_vwap,
                "notional_value": p.notional_value,
                "statutory_fees_bps": p.statutory_fees_bps,
                "statutory_fees_amount": p.statutory_fees_amount,
                "implementation_shortfall_bps": p.implementation_shortfall_bps,
                "market_dump_baseline_bps": p.market_dump_baseline_bps,
                "slippage_saved_bps": p.slippage_saved_bps,
                "slippage_saved_amount": p.slippage_saved_amount,
                "reason": p.reason,
                "market": p.market,
                "executed_at": p.executed_at.isoformat(),
                "slices": slice_map.get(p.id, []),
            }
        )
    return out


async def compute_fleet_tca(session: AsyncSession, *, user_id: uuid.UUID) -> dict[str, Any]:
    orders = await load_orders_with_slices(session, user_id=user_id, limit=200)
    return aggregate_tca_scorecard(orders)


async def dispatch_approval(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    approval_id: uuid.UUID,
    human_confirmed: bool,
) -> dict[str, Any]:
    await ensure_algo_tables(session)
    if not human_confirmed:
        raise ValueError("Explicit human confirmation is required before dispatching any broker order.")
    stmt = select(AlgoBrokerApproval).where(
        AlgoBrokerApproval.id == approval_id,
        AlgoBrokerApproval.user_id == user_id,
        AlgoBrokerApproval.deleted_at.is_(None),
    )
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:
        raise LookupError("Approval record not found.")
    if row.status != "PENDING_HITL_CONFIRMATION":
        raise ValueError(f"Approval already processed with status {row.status}.")

    adapter = get_broker_adapter(row.broker_target)
    receipt = await asyncio.to_thread(
        adapter.dispatch_hitl_order,
        symbol=row.symbol,
        side=row.side,
        quantity=int(row.quantity),
        entry_price=float(row.reference_price),
        stop_loss=row.stop_loss,
        target_price=row.target_price,
        exec_algo=row.exec_algo,
        algo_id=row.algo_id_tag,
        human_confirmed=True,
    )
    row.status = str(receipt.get("status", "DISPATCHED_PAPER_SANDBOX"))
    row.dispatch_receipt = receipt
    row.decided_at = datetime.now(UTC)
    await session.flush()
    return {
        "id": str(row.id),
        "status": row.status,
        "receipt": receipt,
    }

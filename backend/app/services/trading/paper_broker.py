"""Persistent PostgreSQL-backed Paper Trading & HITL Proposal Engine."""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.models.paper_trading import (
    PaperAccount,
    PaperOrder,
    PaperPosition,
    TradeProposal,
)
from app.services.market_data.service import MarketDataService

DEFAULT_STARTING_CASH = 1_000_000.0
SYSTEM_PAPER_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


def _currency_for(symbol: str) -> str:
    return "INR" if symbol.strip().upper().endswith((".NS", ".BO")) else "USD"


class PaperTradingService:
    """Manages persistent virtual cash, BUY/SELL fills, positions, and HITL proposals."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create_account(self, user_id: uuid.UUID) -> PaperAccount:
        stmt = select(PaperAccount).where(
            PaperAccount.user_id == user_id,
            PaperAccount.deleted_at.is_(None),
        )
        res = await self._session.execute(stmt)
        account = res.scalar_one_or_none()
        if account is not None:
            return account
        account = PaperAccount(
            user_id=user_id,
            starting_cash=DEFAULT_STARTING_CASH,
            cash_balance=DEFAULT_STARTING_CASH,
            realized_pnl=0.0,
            currency="INR",
        )
        self._session.add(account)
        await self._session.flush()
        return account

    async def create_proposal(
        self,
        *,
        user_id: uuid.UUID,
        symbol: str,
        side: str,
        proposed_price: float,
        proposed_qty: float,
        stop_loss: float | None = None,
        target_price: float | None = None,
        conviction_grade: str | None = None,
        rationale: str | None = None,
    ) -> TradeProposal:
        clean_side = side.strip().upper()
        if clean_side not in {"BUY", "SELL"}:
            raise ValueError("side must be BUY or SELL")
        if proposed_price <= 0 or proposed_qty <= 0:
            raise ValueError("proposed_price and proposed_qty must be positive")
        proposal = TradeProposal(
            user_id=user_id,
            symbol=symbol.strip().upper(),
            side=clean_side,
            proposed_price=round(float(proposed_price), 4),
            proposed_qty=round(float(proposed_qty), 4),
            stop_loss=round(float(stop_loss), 4) if stop_loss is not None else None,
            target_price=round(float(target_price), 4) if target_price is not None else None,
            conviction_grade=conviction_grade,
            rationale=rationale,
            status="PENDING_APPROVAL",
        )
        self._session.add(proposal)
        await self._session.flush()
        return proposal

    async def execute_paper_order(
        self,
        *,
        user_id: uuid.UUID,
        symbol: str,
        side: str,
        quantity: float,
        price: float,
        stop_loss: float | None = None,
        target_price: float | None = None,
        notes: str | None = None,
        proposal_id: uuid.UUID | None = None,
    ) -> PaperOrder:
        clean_sym = symbol.strip().upper()
        clean_side = side.strip().upper()
        qty = round(float(quantity), 4)
        px = round(float(price), 4)
        if clean_side not in {"BUY", "SELL"}:
            raise ValueError("side must be BUY or SELL")
        if qty <= 0 or px <= 0:
            raise ValueError("quantity and price must be positive")

        account = await self.get_or_create_account(user_id)
        total_val = round(qty * px, 2)
        currency = _currency_for(clean_sym)

        pos_stmt = select(PaperPosition).where(
            PaperPosition.user_id == user_id,
            PaperPosition.symbol == clean_sym,
            PaperPosition.deleted_at.is_(None),
        )
        pos_res = await self._session.execute(pos_stmt)
        pos = pos_res.scalar_one_or_none()

        realized_pnl: float | None = None

        if clean_side == "BUY":
            if account.cash_balance + 1e-6 < total_val:
                raise ValueError(
                    f"Insufficient paper cash: need {total_val:,.2f}, available {account.cash_balance:,.2f}"
                )
            account.cash_balance = round(account.cash_balance - total_val, 2)
            if pos is None or pos.quantity <= 0:
                if pos is None:
                    pos = PaperPosition(
                        user_id=user_id,
                        symbol=clean_sym,
                        quantity=qty,
                        avg_entry_price=px,
                        currency=currency,
                        stop_loss=stop_loss,
                        target_price=target_price,
                    )
                    self._session.add(pos)
                else:
                    pos.quantity = qty
                    pos.avg_entry_price = px
                    pos.stop_loss = stop_loss
                    pos.target_price = target_price
            else:
                new_qty = round(pos.quantity + qty, 4)
                pos.avg_entry_price = round(
                    ((pos.quantity * pos.avg_entry_price) + total_val) / new_qty, 4
                )
                pos.quantity = new_qty
                if stop_loss is not None:
                    pos.stop_loss = stop_loss
                if target_price is not None:
                    pos.target_price = target_price
        else:
            # SELL
            if pos is None or pos.quantity + 1e-6 < qty:
                held = pos.quantity if pos is not None else 0.0
                raise ValueError(
                    f"Insufficient shares of {clean_sym} to sell: requested {qty}, held {held}"
                )
            realized_pnl = round((px - pos.avg_entry_price) * qty, 2)
            account.cash_balance = round(account.cash_balance + total_val, 2)
            account.realized_pnl = round(account.realized_pnl + realized_pnl, 2)
            remaining = round(pos.quantity - qty, 4)
            if remaining <= 1e-6:
                pos.quantity = 0.0
                pos.deleted_at = datetime.now(UTC)
            else:
                pos.quantity = remaining

        order = PaperOrder(
            user_id=user_id,
            proposal_id=proposal_id,
            symbol=clean_sym,
            side=clean_side,
            quantity=qty,
            filled_price=px,
            total_value=total_val,
            realized_pnl=realized_pnl,
            stop_loss=stop_loss,
            target_price=target_price,
            currency=currency,
            status="FILLED",
            notes=notes,
            executed_at=datetime.now(UTC),
        )
        self._session.add(order)
        await self._session.flush()
        return order

    async def approve_proposal(
        self,
        *,
        user_id: uuid.UUID,
        proposal_id: uuid.UUID,
        approved_price: float | None = None,
        approved_qty: float | None = None,
        stop_loss: float | None = None,
        target_price: float | None = None,
    ) -> tuple[TradeProposal, PaperOrder]:
        stmt = select(TradeProposal).where(
            TradeProposal.id == proposal_id,
            TradeProposal.user_id == user_id,
            TradeProposal.deleted_at.is_(None),
        )
        res = await self._session.execute(stmt)
        proposal = res.scalar_one_or_none()
        if proposal is None:
            raise LookupError("Trade proposal not found")
        if proposal.status != "PENDING_APPROVAL":
            raise ValueError(f"Proposal already {proposal.status}")

        final_price = (
            float(approved_price)
            if approved_price is not None and approved_price > 0
            else float(proposal.proposed_price)
        )
        final_qty = (
            float(approved_qty)
            if approved_qty is not None and approved_qty > 0
            else float(proposal.proposed_qty)
        )
        final_sl = stop_loss if stop_loss is not None else proposal.stop_loss
        final_tp = target_price if target_price is not None else proposal.target_price

        order = await self.execute_paper_order(
            user_id=user_id,
            symbol=proposal.symbol,
            side=proposal.side,
            quantity=final_qty,
            price=final_price,
            stop_loss=final_sl,
            target_price=final_tp,
            notes=proposal.rationale,
            proposal_id=proposal.id,
        )
        proposal.status = "APPROVED"
        proposal.approved_price = final_price
        proposal.approved_qty = final_qty
        proposal.approved_at = datetime.now(UTC)
        await self._session.flush()
        return proposal, order

    async def reject_proposal(
        self, *, user_id: uuid.UUID, proposal_id: uuid.UUID
    ) -> TradeProposal:
        stmt = select(TradeProposal).where(
            TradeProposal.id == proposal_id,
            TradeProposal.user_id == user_id,
            TradeProposal.deleted_at.is_(None),
        )
        res = await self._session.execute(stmt)
        proposal = res.scalar_one_or_none()
        if proposal is None:
            raise LookupError("Trade proposal not found")
        if proposal.status != "PENDING_APPROVAL":
            raise ValueError(f"Proposal already {proposal.status}")
        proposal.status = "REJECTED"
        await self._session.flush()
        return proposal

    async def get_portfolio_snapshot(
        self,
        *,
        user_id: uuid.UUID,
        market_data: MarketDataService | None = None,
    ) -> dict[str, Any]:
        account = await self.get_or_create_account(user_id)

        pos_stmt = (
            select(PaperPosition)
            .where(
                PaperPosition.user_id == user_id,
                PaperPosition.deleted_at.is_(None),
                PaperPosition.quantity > 0,
            )
            .order_by(PaperPosition.symbol)
        )
        positions = list((await self._session.execute(pos_stmt)).scalars().all())

        prop_stmt = (
            select(TradeProposal)
            .where(
                TradeProposal.user_id == user_id,
                TradeProposal.status == "PENDING_APPROVAL",
                TradeProposal.deleted_at.is_(None),
            )
            .order_by(desc(TradeProposal.created_at))
            .limit(20)
        )
        proposals = list((await self._session.execute(prop_stmt)).scalars().all())

        ord_stmt = (
            select(PaperOrder)
            .where(
                PaperOrder.user_id == user_id,
                PaperOrder.deleted_at.is_(None),
            )
            .order_by(desc(PaperOrder.executed_at))
            .limit(50)
        )
        orders = list((await self._session.execute(ord_stmt)).scalars().all())

        # Mark open positions to live market price in parallel
        live_prices: dict[str, float] = {}
        if market_data is not None and positions:
            async def _fetch_px(sym: str) -> tuple[str, float | None]:
                with contextlib.suppress(Exception):
                    q = await asyncio.wait_for(market_data.get_quote(sym), timeout=5.0)
                    if q and getattr(q, "price", None) is not None:
                        return sym, float(q.price)
                return sym, None

            px_results = await asyncio.gather(*(_fetch_px(p.symbol) for p in positions))
            for sym, val in px_results:
                if val is not None and val > 0:
                    live_prices[sym] = val

        invested_value = 0.0
        market_value = 0.0
        position_rows: list[dict[str, Any]] = []
        for p in positions:
            cur_px = live_prices.get(p.symbol, p.avg_entry_price)
            cost = round(p.quantity * p.avg_entry_price, 2)
            mkt = round(p.quantity * cur_px, 2)
            upnl = round(mkt - cost, 2)
            upnl_pct = round((upnl / cost) * 100.0, 2) if cost > 0 else 0.0
            invested_value += cost
            market_value += mkt
            position_rows.append(
                {
                    "id": str(p.id),
                    "symbol": p.symbol,
                    "quantity": p.quantity,
                    "avg_entry_price": p.avg_entry_price,
                    "current_price": round(cur_px, 2),
                    "invested_value": cost,
                    "market_value": mkt,
                    "unrealized_pnl": upnl,
                    "unrealized_pnl_pct": upnl_pct,
                    "currency": p.currency,
                    "stop_loss": p.stop_loss,
                    "target_price": p.target_price,
                }
            )

        unrealized_pnl = round(market_value - invested_value, 2)
        total_pnl = round(account.realized_pnl + unrealized_pnl, 2)
        total_equity = round(account.cash_balance + market_value, 2)
        total_pnl_pct = (
            round((total_pnl / account.starting_cash) * 100.0, 2)
            if account.starting_cash > 0
            else 0.0
        )

        return {
            "account": {
                "starting_cash": account.starting_cash,
                "cash_balance": round(account.cash_balance, 2),
                "invested_value": round(invested_value, 2),
                "market_value": round(market_value, 2),
                "unrealized_pnl": unrealized_pnl,
                "realized_pnl": round(account.realized_pnl, 2),
                "total_pnl": total_pnl,
                "total_pnl_pct": total_pnl_pct,
                "total_equity": total_equity,
                "currency": account.currency,
            },
            "positions": position_rows,
            "pending_proposals": [
                {
                    "id": str(pr.id),
                    "symbol": pr.symbol,
                    "side": pr.side,
                    "proposed_price": pr.proposed_price,
                    "proposed_qty": pr.proposed_qty,
                    "stop_loss": pr.stop_loss,
                    "target_price": pr.target_price,
                    "conviction_grade": pr.conviction_grade,
                    "rationale": pr.rationale,
                    "status": pr.status,
                    "created_at": pr.created_at.isoformat(),
                }
                for pr in proposals
            ],
            "orders": [
                {
                    "id": str(o.id),
                    "symbol": o.symbol,
                    "side": o.side,
                    "quantity": o.quantity,
                    "filled_price": o.filled_price,
                    "total_value": o.total_value,
                    "realized_pnl": o.realized_pnl,
                    "stop_loss": o.stop_loss,
                    "target_price": o.target_price,
                    "currency": o.currency,
                    "status": o.status,
                    "notes": o.notes,
                    "executed_at": o.executed_at.isoformat(),
                }
                for o in orders
            ],
        }

    async def get_trade_reflection(self, *, user_id: uuid.UUID) -> dict[str, Any]:
        """Analyze persistent closed paper trades and generate coaching lessons."""
        stmt = (
            select(PaperOrder)
            .where(
                PaperOrder.user_id == user_id,
                PaperOrder.deleted_at.is_(None),
            )
            .order_by(desc(PaperOrder.executed_at))
            .limit(200)
        )
        orders = list((await self._session.execute(stmt)).scalars().all())
        closed = [o for o in orders if o.side == "SELL" and o.realized_pnl is not None]
        if not closed:
            return {
                "closed_trades": 0,
                "total_orders": len(orders),
                "win_rate_pct": 0.0,
                "profit_factor": 0.0,
                "avg_win": 0.0,
                "avg_loss": 0.0,
                "net_realized_pnl": 0.0,
                "best_symbol": None,
                "worst_symbol": None,
                "lessons": [
                    "Close your first paper position (BUY then SELL) to unlock personalized performance reflection and edge analytics."
                ],
            }

        wins = [float(o.realized_pnl or 0.0) for o in closed if (o.realized_pnl or 0.0) > 0]
        losses = [float(o.realized_pnl or 0.0) for o in closed if (o.realized_pnl or 0.0) <= 0]
        net = round(sum(float(o.realized_pnl or 0.0) for o in closed), 2)
        win_rate = round((len(wins) / len(closed)) * 100.0, 1)
        avg_win = round(sum(wins) / len(wins), 2) if wins else 0.0
        avg_loss = round(sum(losses) / len(losses), 2) if losses else 0.0
        gross_loss = abs(sum(losses))
        pf = round(sum(wins) / gross_loss, 2) if gross_loss > 0 else (2.5 if wins else 0.0)

        by_sym: dict[str, float] = {}
        for o in closed:
            by_sym[o.symbol] = round(by_sym.get(o.symbol, 0.0) + float(o.realized_pnl or 0.0), 2)
        best_sym = max(by_sym.items(), key=lambda kv: kv[1])
        worst_sym = min(by_sym.items(), key=lambda kv: kv[1])

        lessons: list[str] = []
        if win_rate >= 55 and pf >= 1.5:
            lessons.append(
                f"Strong edge ({win_rate}% win rate, {pf}x profit factor) - keep scaling Grade A setups consistently."
            )
        elif win_rate < 45:
            lessons.append(
                f"Win rate is {win_rate}% - restrict new entries to Grade A/A+ setups aligned with the 50-DMA."
            )
        if avg_loss < 0 and avg_win > 0 and abs(avg_loss) > avg_win:
            lessons.append(
                f"Average loss ({avg_loss:,.0f}) exceeds average win ({avg_win:,.0f}) - tighten stop-losses and let winners reach Target 1."
            )
        def _cur(sym: str) -> str:
            return "₹" if sym.upper().endswith((".NS", ".BO")) else "$"

        lessons.append(
            f"Top performer: {best_sym[0]} ({_cur(best_sym[0])}{best_sym[1]:+,.2f}). Weakest: {worst_sym[0]} ({_cur(worst_sym[0])}{worst_sym[1]:+,.2f})."
        )

        return {
            "closed_trades": len(closed),
            "total_orders": len(orders),
            "win_rate_pct": win_rate,
            "profit_factor": pf,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "net_realized_pnl": net,
            "best_symbol": {"symbol": best_sym[0], "pnl": best_sym[1]},
            "worst_symbol": {"symbol": worst_sym[0], "pnl": worst_sym[1]},
            "lessons": lessons[:3],
        }

    async def get_risk_status(
        self,
        *,
        user_id: uuid.UUID,
        market_data: MarketDataService | None = None,
    ) -> dict[str, Any]:
        """Compute live portfolio exposure, concentration, daily loss guard, and broker status."""
        from app.services.trading.broker_adapter import list_broker_statuses

        snap = await self.get_portfolio_snapshot(user_id=user_id, market_data=market_data)
        acct = snap["account"]
        positions = snap["positions"]
        equity = max(float(acct["total_equity"]), 1.0)
        exposure_pct = round((float(acct["market_value"]) / equity) * 100.0, 1)
        max_pos_pct = (
            round(max((float(p["market_value"]) / equity) * 100.0 for p in positions), 1)
            if positions
            else 0.0
        )
        daily_loss_limit = round(float(acct["starting_cash"]) * -0.03, 2)
        today_str = datetime.now(UTC).strftime("%Y-%m-%d")
        today_realized = round(
            sum(
                float(o["realized_pnl"] or 0.0)
                for o in snap["orders"]
                if str(o["executed_at"]).startswith(today_str)
            ),
            2,
        )
        breaker_tripped = today_realized <= daily_loss_limit

        alerts: list[str] = []
        if breaker_tripped:
            alerts.append("Daily max-loss circuit breaker (-3%) tripped - pause new entries.")
        if max_pos_pct > 25.0:
            alerts.append(f"Single-stock concentration high ({max_pos_pct}% of equity).")
        if exposure_pct > 85.0:
            alerts.append(f"High total market exposure ({exposure_pct}%).")

        return {
            "exposure_pct": exposure_pct,
            "max_single_position_pct": max_pos_pct,
            "daily_realized_pnl": today_realized,
            "daily_loss_limit": daily_loss_limit,
            "circuit_breaker_tripped": breaker_tripped,
            "alerts": alerts,
            "brokers": list_broker_statuses(),
        }

    async def trigger_kill_switch(
        self,
        *,
        user_id: uuid.UUID,
        market_data: MarketDataService | None = None,
    ) -> dict[str, Any]:
        """Emergency Kill Switch: reject all pending proposals and flatten all open paper positions."""
        prop_stmt = select(TradeProposal).where(
            TradeProposal.user_id == user_id,
            TradeProposal.status == "PENDING_APPROVAL",
            TradeProposal.deleted_at.is_(None),
        )
        pending = list((await self._session.execute(prop_stmt)).scalars().all())
        for pr in pending:
            pr.status = "REJECTED"

        snap = await self.get_portfolio_snapshot(user_id=user_id, market_data=market_data)
        closed_count = 0
        total_pnl = 0.0
        for pos in snap["positions"]:
            ord_obj = await self.execute_paper_order(
                user_id=user_id,
                symbol=str(pos["symbol"]),
                side="SELL",
                quantity=float(pos["quantity"]),
                price=float(pos["current_price"]),
                notes="Emergency Kill Switch flatten",
            )
            closed_count += 1
            total_pnl += float(ord_obj.realized_pnl or 0.0)

        await self._session.flush()
        return {
            "proposals_cancelled": len(pending),
            "positions_flattened": closed_count,
            "realized_pnl_booked": round(total_pnl, 2),
            "executed_at": datetime.now(UTC).isoformat(),
        }

"""Fail-Closed Market Calendar, Scrip Price-Band Guard & Event-Sourced Audit Logger (Pillar 4)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.models.audit_log import AuditLog


def check_market_session(symbol: str, *, strict_hours: bool = False) -> dict[str, Any]:
    """Check NSE/BSE (09:15–15:30 IST) or US (09:30–16:00 ET) market hours."""
    sym = symbol.strip().upper()
    is_in = sym.endswith((".NS", ".BO"))
    tz_name = "Asia/Kolkata" if is_in else "America/New_York"
    exchange = "NSE/BSE" if is_in else "NASDAQ/NYSE"
    now_local = datetime.now(ZoneInfo(tz_name))
    weekday = now_local.weekday()  # 0=Mon..4=Fri

    mins = now_local.hour * 60 + now_local.minute
    if is_in:
        is_open = weekday < 5 and (9 * 60 + 15) <= mins <= (15 * 60 + 30)
        hours_str = "09:15–15:30 IST"
    else:
        is_open = weekday < 5 and (9 * 60 + 30) <= mins <= (16 * 60)
        hours_str = "09:30–16:00 ET"

    status = "OPEN" if is_open else "AFTER_HOURS_SIMULATED"
    warning = (
        None
        if is_open
        else f"{exchange} is currently closed ({now_local.strftime('%a %H:%M')}; hours {hours_str}). Tagged as AFTER_HOURS_SIMULATED."
    )
    return {
        "symbol": sym,
        "exchange": exchange,
        "is_open": is_open,
        "session_status": status,
        "local_time": now_local.strftime("%Y-%m-%d %H:%M %Z"),
        "warning": warning,
        "blocked": bool(strict_hours and not is_open),
    }


def validate_price_band(price: float, prev_close: float | None = None) -> dict[str, Any]:
    """Verify order price is finite, positive, and within a ±20% circuit sanity band."""
    if not (price == price) or price <= 0:
        return {"valid": False, "reason": "Price must be positive and finite."}
    if prev_close is not None and prev_close > 0:
        chg = abs(price - prev_close) / prev_close
        if chg > 0.20:
            return {
                "valid": False,
                "reason": f"Order price ({price:.2f}) deviates {chg * 100:.1f}% from reference ({prev_close:.2f}), exceeding ±20% circuit guard.",
            }
    return {"valid": True, "reason": None}


async def record_audit_event(
    session: AsyncSession,
    *,
    user_id: uuid.UUID | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Append an immutable event-sourced audit record to `audit_logs`."""
    row = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        details={**(details or {}), "recorded_at": datetime.now(UTC).isoformat()},
    )
    session.add(row)


async def list_audit_events(
    session: AsyncSession,
    *,
    user_id: uuid.UUID | None,
    limit: int = 40,
) -> list[dict[str, Any]]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.deleted_at.is_(None))
        .order_by(desc(AuditLog.created_at))
        .limit(limit)
    )
    if user_id is not None:
        stmt = stmt.where((AuditLog.user_id == user_id) | (AuditLog.user_id.is_(None)))
    rows = list((await session.execute(stmt)).scalars().all())
    return [
        {
            "id": str(r.id),
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "details": r.details or {},
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]

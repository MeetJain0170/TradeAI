"""24/7 Autonomous Algo Bot Scheduler Daemon (Market-Hours Aware + Redis Lock + Heartbeat).

Run standalone as a dedicated container/process:
    python -m app.services.algo.scheduler

Or embed inside FastAPI lifespan by setting ``ALGO_WORKER_ENABLED=true``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import signal
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import distinct, select

from app.infrastructure.database.engine import dispose_engine
from app.infrastructure.database.models.algo_bot import AlgoBot
from app.infrastructure.database.session import get_session_factory
from app.infrastructure.logging.config import configure_logging
from app.infrastructure.logging.logger import get_logger
from app.infrastructure.redis.client import close_redis_client, get_redis_client
from app.services.algo.live_runner import ensure_algo_tables, run_fleet_tick
from config.settings import get_settings

logger = get_logger(__name__)

HEARTBEAT_REDIS_KEY = "algo_worker:last_heartbeat"
LOCK_REDIS_KEY = "algo_worker:tick_lock"

_IST = ZoneInfo("Asia/Kolkata")
_ET = ZoneInfo("America/New_York")


def is_market_open_now(*, force_24_7: bool = False) -> tuple[bool, str]:
    """Return whether India NSE or US equity markets are currently open."""
    if force_24_7:
        return True, "FORCE_24_7"

    now_utc = datetime.now(UTC)
    now_ist = now_utc.astimezone(_IST)
    now_et = now_utc.astimezone(_ET)

    in_open = (
        now_ist.weekday() < 5
        and (now_ist.hour, now_ist.minute) >= (9, 15)
        and (now_ist.hour, now_ist.minute) <= (15, 35)
    )
    us_open = (
        now_et.weekday() < 5
        and (now_et.hour, now_et.minute) >= (9, 30)
        and (now_et.hour, now_et.minute) <= (16, 5)
    )

    if in_open and us_open:
        return True, "IN+US"
    if in_open:
        return True, "IN_NSE"
    if us_open:
        return True, "US_EQUITIES"
    return False, "MARKETS_CLOSED"


async def _send_telegram_alert(text: str) -> None:
    settings = get_settings()
    token = settings.TELEGRAM_BOT_TOKEN.get_secret_value().strip() if settings.TELEGRAM_BOT_TOKEN else ""
    chat_id = (settings.TELEGRAM_CHAT_ID or "").strip()
    if not token or not chat_id:
        return
    with contextlib.suppress(Exception):
        async with httpx.AsyncClient(timeout=8.0) as client:
            await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text},
            )


async def _write_heartbeat(status_payload: dict[str, object]) -> None:
    with contextlib.suppress(Exception):
        redis = get_redis_client()
        await redis.set(
            HEARTBEAT_REDIS_KEY,
            json.dumps(status_payload),
            ex=600,
        )


async def run_scheduler_cycle() -> dict[str, object]:
    """Execute one distributed-locked scheduler cycle across all users with running bots."""
    settings = get_settings()
    now_iso = datetime.now(UTC).isoformat()
    market_open, market_label = is_market_open_now(force_24_7=settings.ALGO_FORCE_24_7)

    # Acquire distributed Redis lock so multiple replicas never double-execute orders
    lock_acquired = True
    try:
        redis = get_redis_client()
        lock_ttl = max(25, settings.ALGO_TICK_INTERVAL_SECONDS - 5)
        lock_acquired = bool(await redis.set(LOCK_REDIS_KEY, now_iso, nx=True, ex=lock_ttl))
    except Exception as exc:
        logger.warning(f"Algo scheduler Redis lock unavailable, continuing locally: {exc}")

    if not lock_acquired:
        return {"ts": now_iso, "status": "skipped_lock", "market": market_label}

    if not market_open:
        payload: dict[str, object] = {
            "ts": now_iso,
            "status": "idle_markets_closed",
            "market": market_label,
            "users_ticked": 0,
            "orders_created": 0,
            "approvals_staged": 0,
        }
        await _write_heartbeat(payload)
        return payload

    factory = get_session_factory()
    users_ticked = 0
    total_bots = 0
    total_orders = 0
    total_approvals = 0

    async with factory() as session:
        await ensure_algo_tables(session)
        stmt = select(distinct(AlgoBot.user_id)).where(
            AlgoBot.status == "RUNNING_PAPER",
            AlgoBot.deleted_at.is_(None),
        )
        user_ids = list((await session.execute(stmt)).scalars().all())
        for uid in user_ids:
            try:
                res = await run_fleet_tick(session, user_id=uid, replay_bar=False)
                await session.commit()
                users_ticked += 1
                total_bots += int(res.get("bots_ticked") or 0)
                total_orders += int(res.get("orders_created") or 0)
                total_approvals += int(res.get("approvals_staged") or 0)
            except Exception as exc:
                await session.rollback()
                logger.error(
                    "Algo scheduler tick failed for user",
                    extra={"user_id": str(uid), "error": str(exc)},
                )

    if total_approvals > 0:
        await _send_telegram_alert(
            f"TradeAI HITL Alert: {total_approvals} live broker order(s) staged for your 1-click approval in Algo Bots -> HITL Brokers."
        )

    payload = {
        "ts": now_iso,
        "status": "ok",
        "market": market_label,
        "users_ticked": users_ticked,
        "bots_ticked": total_bots,
        "orders_created": total_orders,
        "approvals_staged": total_approvals,
    }
    await _write_heartbeat(payload)
    logger.info("Algo scheduler cycle complete", extra=payload)
    return payload


async def run_forever(stop_event: asyncio.Event | None = None) -> None:
    """Continuous 24/7 loop ticking active Algo Bots until cancelled or signaled."""
    settings = get_settings()
    interval = max(15, int(settings.ALGO_TICK_INTERVAL_SECONDS))
    logger.info(
        "TradeAI 24/7 Algo Bot Scheduler started",
        extra={"interval_sec": interval, "force_24_7": settings.ALGO_FORCE_24_7},
    )
    while stop_event is None or not stop_event.is_set():
        try:
            await run_scheduler_cycle()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error(f"Algo scheduler cycle unexpected error: {exc}")
            await _write_heartbeat(
                {
                    "ts": datetime.now(UTC).isoformat(),
                    "status": "error",
                    "error": str(exc)[:240],
                }
            )
        if stop_event is not None:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
        else:
            await asyncio.sleep(interval)


async def _main() -> None:
    settings = get_settings()
    configure_logging(
        log_level=settings.effective_log_level,
        is_development=settings.is_development,
    )
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop_event.set)
    try:
        await run_forever(stop_event)
    finally:
        await close_redis_client()
        await dispose_engine()
        logger.info("TradeAI 24/7 Algo Bot Scheduler stopped cleanly")


if __name__ == "__main__":
    asyncio.run(_main())

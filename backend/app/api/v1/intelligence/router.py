"""Market Intelligence API router (Regime + Daily Opportunity Scanner)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.api.dependencies import AutomationOrActiveUserDep
from app.api.envelope import SuccessResponse, success_response
from app.services.intelligence.scanner import (
    check_watchlist_alerts,
    compare_symbols,
    get_market_regime,
    scan_custom_symbols,
    scan_opportunities,
)

router = APIRouter(prefix="/intelligence", tags=["Market Intelligence"])


@router.get("/regime", response_model=SuccessResponse[dict[str, Any]])
async def market_regime(
    _user: AutomationOrActiveUserDep,
    force: bool = Query(default=False),
) -> SuccessResponse[dict[str, Any]]:
    """Return live market regime (cached for session unless force=true)."""
    return success_response(await get_market_regime(force=force))


@router.get("/opportunities", response_model=SuccessResponse[dict[str, Any]])
async def daily_opportunities(
    _user: AutomationOrActiveUserDep,
    market: str = Query(default="ALL", pattern="^(IN|US|ALL)$"),
    force: bool = Query(default=False),
) -> SuccessResponse[dict[str, Any]]:
    """Scan NIFTY 500 & S&P 500 stocks (cached for session unless force=true)."""
    return success_response(await scan_opportunities(market=market, force=force))


@router.post("/scan-symbols", response_model=SuccessResponse[dict[str, Any]])
async def scan_watchlist_symbols(
    payload: dict[str, Any],
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Score a custom list of user watchlist symbols."""
    raw = payload.get("symbols") or []
    symbols = [str(s) for s in raw if s]
    return success_response(await scan_custom_symbols(symbols))


@router.post("/compare", response_model=SuccessResponse[dict[str, Any]])
async def compare_equities(
    payload: dict[str, Any],
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Compare 2-4 global stocks side-by-side across technicals, fundamentals, and valuation."""
    raw = payload.get("symbols") or []
    symbols = [str(s) for s in raw if s]
    return success_response(await compare_symbols(symbols))


@router.post("/alerts", response_model=SuccessResponse[dict[str, Any]])
async def watchlist_alerts(
    payload: dict[str, Any],
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run the Agentic Alert Sentinel across watched symbols with Red/Orange/Yellow severity tiers."""
    from app.services.intelligence.alert_sentinel import run_alert_sentinel_agent

    raw = payload.get("symbols") or []
    symbols = [str(s) for s in raw if s]
    force = bool(payload.get("force", False))
    return success_response(await run_alert_sentinel_agent(symbols, force=force))

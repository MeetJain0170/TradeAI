"""Market Intelligence API router (Regime + Daily Opportunity Scanner)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.api.dependencies import AutomationOrActiveUserDep
from app.api.envelope import SuccessResponse, success_response
from app.services.intelligence.scanner import get_market_regime, scan_opportunities

router = APIRouter(prefix="/intelligence", tags=["Market Intelligence"])


@router.get("/regime", response_model=SuccessResponse[dict[str, Any]])
async def market_regime(
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Return live market regime (VIX + NIFTY/S&P 500 200-DMA filter)."""
    return success_response(await get_market_regime())


@router.get("/opportunities", response_model=SuccessResponse[dict[str, Any]])
async def daily_opportunities(
    _user: AutomationOrActiveUserDep,
    market: str = Query(default="ALL", pattern="^(IN|US|ALL)$"),
) -> SuccessResponse[dict[str, Any]]:
    """Scan liquid NSE/US leaders and rank top setups by conviction & relative strength."""
    return success_response(await scan_opportunities(market=market))

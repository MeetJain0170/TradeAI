"""Market Intelligence API router (Regime + Daily Opportunity Scanner)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.api.dependencies import AutomationOrActiveUserDep
from app.api.envelope import SuccessResponse, success_response
from app.services.intelligence.scanner import (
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
    """Compare 2-10 global stocks side-by-side with Competitor Standing Agent verdicts."""
    raw = payload.get("symbols") or []
    symbols = [str(s) for s in raw if s]
    return success_response(await compare_symbols(symbols))


@router.get("/peers/{symbol}", response_model=SuccessResponse[dict[str, Any]])
async def get_competitor_peers(
    symbol: str,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Return top industry competitors for a stock (powers 1-click Compare with Competitors)."""
    from app.services.intelligence.sector_peers import get_sector_peers_telemetry
    from app.services.research.fundamentals import YahooFundamentalsProvider

    sym = symbol.strip().upper()
    reg = "IN" if sym.endswith((".NS", ".BO")) else "US"
    sector = "Equities"
    industry = ""
    try:
        fund = await YahooFundamentalsProvider().get(sym)
        if fund:
            sector = fund.sector or sector
            industry = fund.industry or ""
    except Exception:
        pass
    data = await get_sector_peers_telemetry(sym, reg, sector, industry)
    return success_response(data)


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

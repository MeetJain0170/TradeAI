"""Strategy Backtesting API router."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies import AutomationOrActiveUserDep
from app.api.envelope import SuccessResponse, success_response
from app.services.backtesting.engine import StrategyName, run_strategy_backtest

router = APIRouter(prefix="/backtesting", tags=["Strategy Backtesting"])


class BacktestRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    strategy: StrategyName = "trend_momentum"
    period: Literal["1y", "2y", "3y"] = "3y"
    initial_capital: float = Field(default=100_000.0, gt=0)
    brokerage_bps: float = Field(default=15.0, ge=0, le=200)
    slippage_bps: float = Field(default=10.0, ge=0, le=200)


@router.post("/run", response_model=SuccessResponse[dict[str, Any]])
async def run_backtest(
    payload: BacktestRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run historical strategy backtest with realistic brokerage & slippage."""
    try:
        result = await run_strategy_backtest(
            symbol=payload.symbol,
            strategy=payload.strategy,
            period=payload.period,
            initial_capital=payload.initial_capital,
            brokerage_bps=payload.brokerage_bps,
            slippage_bps=payload.slippage_bps,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(result)

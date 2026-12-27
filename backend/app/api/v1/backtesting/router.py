"""Strategy Backtesting API router."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.dependencies import AutomationOrActiveUserDep
from app.api.envelope import SuccessResponse, success_response
from app.services.backtesting.dsl import (
    StrategyDSL,
    compile_nl_strategy,
    run_dsl_lakehouse_backtest,
)
from app.services.backtesting.engine import StrategyName, run_strategy_backtest

router = APIRouter(prefix="/backtesting", tags=["Strategy Backtesting"])


class BacktestRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    strategy: StrategyName = "trend_momentum"
    period: str = Field(
        default="3y",
        description="Any historical duration (e.g. 6mo, 1y, 2y, 3y, 5y, 10y, 20y, max) — zero enum cap.",
    )
    initial_capital: float = Field(default=100_000.0, gt=0)
    brokerage_bps: float = Field(default=15.0, ge=0, le=300)
    slippage_bps: float = Field(default=10.0, ge=0, le=300)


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


class CompileNLRequest(BaseModel):
    prompt: str = Field(min_length=4, max_length=600)
    default_symbol: str | None = None
    use_llm: bool = True


@router.post("/compile-nl", response_model=SuccessResponse[dict[str, Any]])
async def compile_natural_language_strategy(
    payload: CompileNLRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Compile plain-English trading thesis into an inspectable, editable StrategyDSL."""
    res = await compile_nl_strategy(
        payload.prompt,
        default_symbol=payload.default_symbol,
        use_llm=payload.use_llm,
    )
    return success_response(res)


@router.post("/run-dsl", response_model=SuccessResponse[dict[str, Any]])
async def run_custom_dsl_backtest(
    payload: StrategyDSL,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run compiled StrategyDSL vectorized across the 1,004-stock DuckDB/Parquet Lakehouse."""
    try:
        result = await run_dsl_lakehouse_backtest(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(result)


class PortfolioBacktestRequest(BaseModel):
    symbols: list[str] = Field(min_length=2, description="Unbounded global portfolio symbols (supports 500+ tickers).")
    market: str = Field(default="GLOBAL", description="IN, US, UK, EU, JP, HK, CA, AU, or GLOBAL multi-currency.")
    period: str = Field(default="3y", description="Any historical horizon including '10y', '20y', or 'max'.")
    start_date: str | None = None
    end_date: str | None = None
    base_currency: str | None = None
    initial_capital: float = Field(default=1_000_000.0, gt=0)
    max_positions: int = Field(default=15, ge=1, le=1_000)
    max_corr: float = Field(default=0.75, ge=0.1, le=1.0)


@router.get("/regime/{symbol}", response_model=SuccessResponse[dict[str, Any]])
async def get_regime_and_walk_forward(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    period: str = "2y",
) -> SuccessResponse[dict[str, Any]]:
    """Classify current market regime, run regime-routed backtest & walk-forward OOS validation."""
    import asyncio
    import yfinance as yf
    from app.services.backtesting.regime import run_regime_routed_backtest
    from app.services.backtesting.walk_forward import run_walk_forward_validation

    sym = symbol.strip().upper()

    def _run() -> dict[str, Any]:
        df = yf.Ticker(sym).history(period=period, interval="1d", auto_adjust=True)
        if df is None or df.empty or len(df) < 80:
            raise ValueError(f"Insufficient price history for {sym}.")
        cost = 26.0 if sym.endswith((".NS", ".BO")) else 9.0
        routed = run_regime_routed_backtest(df, cost_bps=cost)
        wf = run_walk_forward_validation(df, cost_bps=cost)
        return {
            "symbol": sym,
            "period": period,
            "current_regime": routed["current_regime"],
            "routed_backtest": routed,
            "walk_forward": wf,
        }

    try:
        data = await asyncio.to_thread(_run)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data)


@router.post("/portfolio", response_model=SuccessResponse[dict[str, Any]])
async def run_portfolio_simulation(
    payload: PortfolioBacktestRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run a multi-stock regime-routed portfolio backtest with ATR sizing & correlation caps."""
    import asyncio
    import yfinance as yf
    from app.services.backtesting.portfolio import run_portfolio_backtest

    def _run() -> dict[str, Any]:
        from concurrent.futures import ThreadPoolExecutor

        clean_syms = [raw.strip().upper() for raw in payload.symbols if raw.strip()]

        def _fetch_one(s: str):
            try:
                tkr = yf.Ticker(s)
                if payload.start_date:
                    df = tkr.history(start=payload.start_date, end=payload.end_date, interval="1d", auto_adjust=True)
                else:
                    df = tkr.history(period=payload.period, interval="1d", auto_adjust=True)
                if df is not None and not df.empty and len(df) >= 80:
                    return s, df
            except Exception:
                return s, None
            return s, None

        price_map = {}
        with ThreadPoolExecutor(max_workers=min(16, max(1, len(clean_syms)))) as pool:
            for s, df in pool.map(_fetch_one, clean_syms):
                if df is not None:
                    price_map[s] = df
        return run_portfolio_backtest(
            price_map,
            market=payload.market,
            base_currency=payload.base_currency,
            initial_capital=payload.initial_capital,
            max_positions=payload.max_positions,
            max_corr=payload.max_corr,
        )

    try:
        data = await asyncio.to_thread(_run)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data)

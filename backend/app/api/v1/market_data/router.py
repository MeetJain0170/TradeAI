"""Market Data API v1 endpoints."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.dependencies import CurrentActiveUserDep, MarketDataServiceDep, RateLimiter
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.market_data import (
    HistoryResponse,
    IndicesResponse,
    OptionsResponse,
    QuoteResponse,
)
from app.domain.schemas.market_search import SymbolSearchResponse, SymbolSearchResult
from app.services.market_data.search import search_symbols
from app.services.market_data.security_master import SECURITY_MASTER

router = APIRouter(
    prefix="/market-data",
    tags=["Market Data"],
)


@router.get(
    "/indices",
    response_model=SuccessResponse[IndicesResponse],
)
async def get_indices(
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
) -> SuccessResponse[IndicesResponse]:
    """Retrieve status for major market indices.

    Includes:
    - S&P 500
    - Dow Jones
    - NASDAQ
    - NIFTY 50
    - SENSEX
    """
    indices_resp = await market_data_service.get_indices()

    return success_response(indices_resp)


@router.get(
    "/search",
    response_model=SuccessResponse[SymbolSearchResponse],
    dependencies=[Depends(RateLimiter(requests_per_window=60, window_seconds=60))],
)
async def search_market_symbols(
    q: str = Query(
        ...,
        min_length=1,
        max_length=120,
        description="Stock symbol, ISIN, CIK, or company name to search across global exchanges.",
    ),
    limit: int = Query(
        default=25,
        ge=1,
        le=250,
        description="Maximum number of results (supports up to 250 matches).",
    ),
    market: str | None = Query(
        default=None,
        description="Optional market filter (IN, US, UK, EU, JP, HK, SG, CA, AU).",
    ),
) -> SuccessResponse[SymbolSearchResponse]:
    """Search across Universal Security Master (NSE, BSE, SEC EDGAR, OpenFIGI) and Yahoo Finance."""

    results = await search_symbols(
        q,
        max_results=limit,
        market=market,
    )

    typed_results = [
        SymbolSearchResult(
            symbol=str(item.get("symbol", "")),
            name=str(item.get("name", "")),
            exchange=item.get("exchange"),
            quote_type=item.get("quote_type"),
            exchange_display=item.get("exchange_display"),
            isin=item.get("isin"),
            cik=item.get("cik"),
            currency=item.get("currency"),
            market=item.get("market"),
        )
        for item in results
    ]

    response = SymbolSearchResponse(
        query=q,
        count=len(typed_results),
        results=typed_results,
    )

    return success_response(response)


@router.get(
    "/history/{symbol}",
    response_model=SuccessResponse[HistoryResponse],
)
async def get_history(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
    period: str = Query(
        default="1mo",
        description=("Historical period: 1d, 5d, 1mo, 3mo, 6mo, 1y, 5y, max."),
    ),
    interval: str = Query(
        default="1d",
        description=("Candle interval: 1m, 5m, 15m, 1h, 1d, 1wk."),
    ),
) -> SuccessResponse[HistoryResponse]:
    """Retrieve historical OHLCV candles for a symbol."""

    history_resp = await market_data_service.get_history(
        symbol,
        period=period,
        interval=interval,
    )

    return success_response(history_resp)


@router.get(
    "/options/{symbol}",
    response_model=SuccessResponse[OptionsResponse],
)
async def get_options_chain(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
) -> SuccessResponse[OptionsResponse]:
    """Retrieve options chain contracts for a symbol."""

    options_resp = await market_data_service.get_options_chain(symbol)

    return success_response(options_resp)


@router.get(
    "/security-master/stats",
    response_model=SuccessResponse[dict[str, Any]],
    dependencies=[Depends(RateLimiter(requests_per_window=30, window_seconds=60))],
)
async def get_security_master_stats(
    _user: CurrentActiveUserDep,
    sync: bool = Query(default=False, description="Trigger background NSE/SEC master refresh (authenticated)."),
) -> SuccessResponse[dict[str, Any]]:
    """Return global Universal Security Master coverage, exchange profiles, and FX conversion matrix."""
    if sync:
        await SECURITY_MASTER.ensure_synced(max_age_sec=0.0)
    return success_response(SECURITY_MASTER.stats())


class BatchQuotesStreamRequest(BaseModel):
    symbols: list[str] = Field(min_length=1, description="Unbounded symbol list streamed as NDJSON.")


@router.post("/quotes/stream")
async def stream_batch_quotes(
    payload: BatchQuotesStreamRequest,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
) -> StreamingResponse:
    """Stream real-time quotes as NDJSON with zero upper cap on symbol count."""

    async def _gen():
        sem = asyncio.Semaphore(12)

        async def _fetch_one(sym: str) -> dict[str, Any]:
            clean_sym = sym.strip().upper()
            async with sem:
                try:
                    q = await market_data_service.get_quote(clean_sym)
                    return {"symbol": clean_sym, "ok": True, "quote": q.model_dump(mode="json")}
                except Exception as exc:
                    return {"symbol": clean_sym, "ok": False, "error": str(exc)}

        chunk_size = 24
        cleaned = [s for s in payload.symbols if s.strip()]
        for start in range(0, len(cleaned), chunk_size):
            batch = cleaned[start : start + chunk_size]
            tasks = [asyncio.create_task(_fetch_one(s)) for s in batch]
            for fut in asyncio.as_completed(tasks):
                item = await fut
                yield json.dumps(item) + "\n"

    return StreamingResponse(_gen(), media_type="application/x-ndjson")


@router.get(
    "/{symbol}",
    response_model=SuccessResponse[QuoteResponse],
)
async def get_quote(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
) -> SuccessResponse[QuoteResponse]:
    """Retrieve current real-time market quote for a symbol."""

    quote_resp = await market_data_service.get_quote(symbol)

    return success_response(quote_resp)

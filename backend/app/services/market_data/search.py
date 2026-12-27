"""Fast Yahoo Finance symbol search for TradeAI."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.services.market_data.security_master import (
    SECURITY_MASTER,
    infer_exchange_profile,
)

logger = logging.getLogger(__name__)

YAHOO_SEARCH_URL = "https://query1.finance.yahoo.com/v1/finance/search"


async def search_symbols(
    query: str,
    max_results: int = 25,
    market: str | None = None,
) -> list[dict[str, Any]]:
    """Federated global symbol search across Universal Security Master (NSE/SEC/ISIN/OpenFIGI) + Yahoo Finance."""

    query = query.strip()

    if not query:
        return []

    max_results = max(1, min(max_results, 250))

    # Non-blocking background hydration if security master is still on cold-start seeds
    if SECURITY_MASTER.stats()["total_indexed_securities"] < 1_000:
        try:
            await asyncio.wait_for(SECURITY_MASTER.ensure_synced(), timeout=2.2)
        except Exception:
            pass

    local_hits = SECURITY_MASTER.lookup_local(query, limit=max_results, market=market)
    results: list[dict[str, Any]] = []
    seen_symbols: set[str] = set()

    for rec in local_hits:
        seen_symbols.add(rec.symbol)
        results.append(
            {
                "symbol": rec.symbol,
                "name": rec.name,
                "exchange": rec.mic,
                "quote_type": rec.quote_type,
                "exchange_display": rec.exchange,
                "isin": rec.isin,
                "cik": rec.cik,
                "currency": rec.currency,
                "market": rec.market,
            }
        )

    # If query looks like an ISIN and wasn't locally cached, resolve via OpenFIGI
    if len(query) == 12 and query[:2].isalpha() and not results:
        figi_hits = await SECURITY_MASTER.resolve_openfigi(query)
        for rec in figi_hits:
            if rec.symbol not in seen_symbols:
                seen_symbols.add(rec.symbol)
                results.append(
                    {
                        "symbol": rec.symbol,
                        "name": rec.name,
                        "exchange": rec.mic,
                        "quote_type": rec.quote_type,
                        "exchange_display": rec.exchange,
                        "isin": rec.isin,
                        "figi": rec.figi,
                        "currency": rec.currency,
                        "market": rec.market,
                    }
                )

    params: dict[str, str | int | bool] = {
        "q": query,
        "quotesCount": min(max_results, 50),
        "newsCount": 0,
        "enableFuzzyQuery": True,
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(4.0)) as client:
            response = await client.get(
                YAHOO_SEARCH_URL,
                params=httpx.QueryParams(params),
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 "
                        "(Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 "
                        "(KHTML, like Gecko) "
                        "Chrome/144.0 Safari/537.36"
                    )
                },
            )
            response.raise_for_status()
            payload = response.json()

        quotes = payload.get("quotes") or []
        for quote in quotes:
            symbol = str(quote.get("symbol") or "").strip()
            if not symbol or symbol in seen_symbols:
                continue
            prof = infer_exchange_profile(symbol)
            if market and prof.market != market.strip().upper():
                continue
            seen_symbols.add(symbol)
            results.append(
                {
                    "symbol": symbol,
                    "name": (quote.get("longname") or quote.get("shortname") or symbol),
                    "exchange": quote.get("exchange") or prof.mic,
                    "quote_type": quote.get("quoteType") or "EQUITY",
                    "exchange_display": quote.get("exchDisp") or prof.exchange_display,
                    "currency": prof.currency,
                    "market": prof.market,
                }
            )
    except Exception:
        logger.debug("Yahoo Finance supplementary search skipped for query=%r", query)

    return results[:max_results]

"""Fast Yahoo Finance symbol search for TraderAI."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

YAHOO_SEARCH_URL = "https://query1.finance.yahoo.com/v1/finance/search"


async def search_symbols(
    query: str,
    max_results: int = 10,
) -> list[dict[str, Any]]:
    """Search Yahoo Finance for stocks and other market instruments."""

    query = query.strip()

    if not query:
        return []

    max_results = max(1, min(max_results, 25))

    params = {
        "q": query,
        "quotesCount": max_results,
        "newsCount": 0,
        "enableFuzzyQuery": "true",
    }

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(5.0)
        ) as client:
            response = await client.get(
                YAHOO_SEARCH_URL,
                params=params,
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

        results: list[dict[str, Any]] = []
        seen_symbols: set[str] = set()

        for quote in quotes:
            symbol = str(
                quote.get("symbol") or ""
            ).strip()

            if not symbol:
                continue

            if symbol in seen_symbols:
                continue

            seen_symbols.add(symbol)

            results.append(
                {
                    "symbol": symbol,
                    "name": (
                        quote.get("longname")
                        or quote.get("shortname")
                        or symbol
                    ),
                    "exchange": quote.get("exchange"),
                    "quote_type": quote.get("quoteType"),
                    "exchange_display": quote.get("exchDisp"),
                }
            )

        return results

    except httpx.HTTPError:
        logger.exception(
            "Yahoo Finance search request failed for query=%r",
            query,
        )
        return []

    except Exception:
        logger.exception(
            "Unexpected Yahoo Finance search error for query=%r",
            query,
        )
        return []
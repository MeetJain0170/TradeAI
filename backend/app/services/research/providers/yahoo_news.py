"""Symbol-specific Yahoo Finance news provider using yfinance.

Returns recent company-tagged news with real canonical publisher URLs and
summaries for both Indian (.NS/.BO) and US/global equities.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

import yfinance as yf

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider
from app.services.research.source_registry import (
    is_primary,
    region_for_symbol,
    source_quality,
    source_tier,
)


def _parse_pub_date(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        with suppress(OSError, OverflowError, ValueError):
            return datetime.fromtimestamp(float(raw), tz=UTC)
        return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        with suppress(ValueError):
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    return None


def _extract_item(
    raw: dict[str, Any],
    *,
    symbol: str,
    region: str,
) -> NewsArticle | None:
    # yfinance >= 0.2.50 nests fields under "content"; older versions are flat.
    body = raw.get("content") if isinstance(raw.get("content"), dict) else raw

    title = str(body.get("title") or "").strip()
    if not title:
        return None

    summary = str(
        body.get("summary") or body.get("description") or ""
    ).strip()

    # Resolve canonical publisher URL
    canonical_url: str | None = None
    for key in ("canonicalUrl", "clickThroughUrl"):
        node = body.get(key)
        if isinstance(node, dict) and node.get("url"):
            canonical_url = str(node["url"]).strip()
            break
    if not canonical_url:
        raw_link = body.get("link") or raw.get("link")
        if raw_link:
            canonical_url = str(raw_link).strip()

    provider_node = body.get("provider")
    if isinstance(provider_node, dict):
        source = str(provider_node.get("displayName") or "Yahoo Finance").strip()
    else:
        source = str(body.get("publisher") or "Yahoo Finance").strip()

    published_at = _parse_pub_date(
        body.get("pubDate")
        or body.get("displayTime")
        or body.get("providerPublishTime")
        or raw.get("providerPublishTime")
    )

    content = f"{title}. {summary}".strip() if summary else title
    if summary and title.lower() in summary.lower():
        content = summary

    url_key = canonical_url or ""
    digest = hashlib.sha256(f"yf|{symbol}|{title}|{url_key}".encode()).hexdigest()
    tier = source_tier(source, canonical_url, region)
    quality = source_quality(source, canonical_url, region)
    primary = is_primary(source, canonical_url, region)

    return NewsArticle(
        id=digest,
        title=title,
        content=content,
        source=source,
        source_url=canonical_url,
        canonical_url=canonical_url,
        discovery_url=None,
        symbol=symbol,
        published_at=published_at,
        retrieved_at=datetime.now(UTC),
        metadata={
            "provider": "yahoo_finance_news",
            "canonical_url": canonical_url,
            "canonical_url_resolved": bool(canonical_url),
            "source_quality": quality,
            "source_tier": tier,
            "source_primary": primary,
            "symbol_tagged": True,
            "title_match": True,
        },
    )


class YahooFinanceNewsProvider(NewsProvider):
    """Fetch symbol-tagged financial news directly from Yahoo Finance."""

    name = "yahoo_finance_news"

    def __init__(self, *, timeout_seconds: float = 8.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 12
    ) -> list[NewsArticle]:
        del company
        clean_sym = symbol.strip().upper()
        region = region_for_symbol(clean_sym)

        def _fetch_sync() -> list[dict[str, Any]]:
            ticker = yf.Ticker(clean_sym)
            items = ticker.news
            return list(items) if isinstance(items, list) else []

        try:
            raw_items = await asyncio.wait_for(
                asyncio.to_thread(_fetch_sync),
                timeout=self.timeout_seconds,
            )
        except Exception:
            return []

        articles: list[NewsArticle] = []
        seen: set[str] = set()
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            art = _extract_item(raw, symbol=clean_sym, region=region)
            if art is None or art.id in seen:
                continue
            seen.add(art.id)
            articles.append(art)
            if len(articles) >= limit:
                break
        return articles

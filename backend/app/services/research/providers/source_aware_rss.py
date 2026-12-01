"""Country-aware Google News RSS collector.

Google News is used as a discovery layer, while the registry controls which
domains receive priority. The provider does not claim that Google is an
authoritative source; it discovers articles from the requested publications.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import xml.etree.ElementTree as ET
from contextlib import suppress
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider
from app.services.research.source_registry import (
    is_primary,
    preferred_domains,
    region_for_symbol,
    source_quality,
    source_tier,
)


class SourceAwareRSSProvider(NewsProvider):
    name = "source_aware_google_news"

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 30
    ) -> list[NewsArticle]:
        region = region_for_symbol(symbol)
        base = company or symbol.replace(".NS", "").replace(".BO", "")
        domains = preferred_domains(region)
        # One broad query plus targeted source queries gives diversity without
        # exploding request volume.
        queries = [f'"{base}"']
        queries.extend(f'"{base}" site:{domain}' for domain in domains)
        per_query = max(2, min(8, limit // max(1, len(queries)) + 1))
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            responses = await asyncio.gather(
                *[self._fetch(client, query, per_query) for query in queries],
                return_exceptions=True,
            )
        articles: list[NewsArticle] = []
        for response in responses:
            if isinstance(response, list):
                articles.extend(response)
        # The generic query can discover more than the targeted queries. Cap
        # before downstream deduplication while retaining source diversity.
        return articles[: max(limit * 2, 30)]

    async def _fetch(
        self, client: httpx.AsyncClient, raw_query: str, limit: int
    ) -> list[NewsArticle]:
        query = quote(raw_query)
        url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            response = await client.get(url)
            response.raise_for_status()
            return await asyncio.to_thread(self._parse, response.text, raw_query, limit)
        except (httpx.HTTPError, ET.ParseError):
            return []

    @staticmethod
    def _parse(xml: str, query: str, limit: int) -> list[NewsArticle]:
        root = ET.fromstring(xml)
        now = datetime.now(UTC)
        articles: list[NewsArticle] = []
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip() or None
            description = re.sub(
                r"<[^>]+>", " ", item.findtext("description") or ""
            ).strip()
            if not title:
                continue
            pub = None
            raw_date = item.findtext("pubDate")
            if raw_date:
                with suppress(TypeError, ValueError):
                    pub = parsedate_to_datetime(raw_date).astimezone(UTC)
            source_el = item.find("source")
            source = (
                source_el.text if source_el is not None else None
            ) or "Google News RSS"
            publisher_url = (
                source_el.attrib.get("url") if source_el is not None else None
            )
            region = (
                "IN"
                if "IN:en" in query
                or (
                    "site:" in query
                    and any(domain in query for domain in preferred_domains("IN"))
                )
                else "GLOBAL"
            )
            # Google News links often point to a redirect URL. Use the publisher
            # URL/name for authority classification instead of treating Google as
            # the publisher.
            authority_url = publisher_url or link
            quality = source_quality(source, authority_url, region)
            raw = f"{title}|{link or ''}|{description}".encode()
            articles.append(
                NewsArticle(
                    id=hashlib.sha256(raw).hexdigest(),
                    title=title,
                    content=description or title,
                    source=source,
                    source_url=link,
                    canonical_url=None,
                    discovery_url=link,
                    symbol=None,
                    retrieved_at=now,
                    published_at=pub,
                    metadata={
                        "provider": "source_aware_google_news",
                        "query": query,
                        "source_quality": quality,
                        "source_tier": source_tier(source, authority_url),
                        "source_primary": is_primary(source, authority_url),
                        "publisher_url": publisher_url,
                        "discovery_url": link,
                        "canonical_url": None,
                    },
                )
            )
        return articles

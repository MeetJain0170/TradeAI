from __future__ import annotations

import asyncio
import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider


class RSSNewsProvider(NewsProvider):
    name = "google_news_rss"

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 20
    ) -> list[NewsArticle]:
        query = quote(f'"{company or symbol}"')
        url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                response = await client.get(url)
                response.raise_for_status()
            return await asyncio.to_thread(
                self._parse, response.text, symbol, company, limit
            )
        except (httpx.HTTPError, ET.ParseError):
            return []

    @staticmethod
    def _parse(
        xml: str, symbol: str, company: str | None, limit: int
    ) -> list[NewsArticle]:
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
            pub: datetime | None = None
            raw_date = item.findtext("pubDate")
            if raw_date:
                try:
                    pub = parsedate_to_datetime(raw_date).astimezone(UTC)
                except (TypeError, ValueError):
                    pub = None
            source_el = item.find("source")
            source = (
                source_el.text if source_el is not None else None
            ) or "Google News RSS"
            raw = f"{title}|{link or ''}|{description}".encode()
            article_id = hashlib.sha256(raw).hexdigest()
            articles.append(
                NewsArticle(
                    id=article_id,
                    title=title,
                    content=description or title,
                    source=source,
                    source_url=link,
                    canonical_url=None,
                    discovery_url=link,
                    symbol=symbol,
                    company=company,
                    published_at=pub,
                    retrieved_at=now,
                    metadata={
                        "provider": "google_news_rss",
                        "discovery_url": link,
                    },
                )
            )
        return articles

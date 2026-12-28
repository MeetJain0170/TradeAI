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
        is_india = symbol.strip().upper().endswith((".NS", ".BO"))
        geo_params = "hl=en-IN&gl=IN&ceid=IN:en" if is_india else "hl=en-US&gl=US&ceid=US:en"
        entity = (company or symbol).strip()
        recent_q = quote(f'"{entity}"')
        strategic_q = quote(
            f'"{entity}" (expansion OR acquisition OR capex OR "order book" OR contract OR capacity OR guidance OR results OR growth) when:1y'
        )
        urls = [
            f"https://news.google.com/rss/search?q={recent_q}&{geo_params}",
            f"https://news.google.com/rss/search?q={strategic_q}&{geo_params}",
        ]
        per_feed = max(10, limit)
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                responses = await asyncio.gather(
                    *(client.get(u) for u in urls),
                    return_exceptions=True,
                )
            merged: list[NewsArticle] = []
            seen_titles: set[str] = set()
            for idx, resp in enumerate(responses):
                if isinstance(resp, Exception) or resp.status_code >= 400:
                    continue
                parsed = await asyncio.to_thread(
                    self._parse, resp.text, symbol, company, per_feed
                )
                for art in parsed:
                    norm_t = re.sub(r"\W+", " ", art.title.lower()).strip()[:90]
                    if norm_t in seen_titles:
                        continue
                    seen_titles.add(norm_t)
                    if idx == 1:
                        art.metadata["horizon_query"] = "strategic_1y"
                    merged.append(art)
            return merged[: max(limit, 24)]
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

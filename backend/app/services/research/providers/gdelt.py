from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider


class GDELTProvider(NewsProvider):
    name = "gdelt"

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 20
    ) -> list[NewsArticle]:
        query = quote(company or symbol)
        url = (
            "https://api.gdeltproject.org/api/v2/doc/doc?"
            f"query={query}&mode=artlist&format=json&"
            f"maxrecords={min(limit, 250)}&sort=HybridRel"
        )
        try:
            async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
                response = await client.get(url)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError):
            return []
        now = datetime.now(UTC)
        results: list[NewsArticle] = []
        for row in payload.get("articles", [])[:limit]:
            title = str(row.get("title") or "").strip()
            url_value = str(row.get("url") or "").strip() or None
            if not title or not url_value:
                continue
            raw = f"{title}|{url_value}".encode()
            try:
                published = datetime.strptime(
                    str(row.get("seendate")), "%Y%m%dT%H%M%SZ"
                ).replace(tzinfo=UTC)
            except ValueError:
                published = None
            results.append(
                NewsArticle(
                    id=hashlib.sha256(raw).hexdigest(),
                    title=title,
                    content=str(row.get("snippet") or title),
                    source=str(row.get("domain") or "GDELT"),
                    source_url=url_value,
                    canonical_url=url_value,
                    symbol=symbol,
                    company=company,
                    published_at=published,
                    retrieved_at=now,
                    metadata={
                        "provider": "gdelt",
                        "language": row.get("language"),
                        "canonical_url": url_value,
                    },
                )
            )
        return results

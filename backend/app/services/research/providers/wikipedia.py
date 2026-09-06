from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider


class WikipediaProvider(NewsProvider):
    name = "wikipedia"

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 3
    ) -> list[NewsArticle]:
        query = company or symbol.replace(".NS", "")
        url = (
            "https://en.wikipedia.org/w/api.php?"
            "action=query&generator=search&"
            f"gsrsearch={quote(query)}&gsrlimit={min(limit, 5)}&"
            "prop=extracts|info&exintro=1&explaintext=1&"
            "inprop=url&format=json"
        )
        try:
            async with httpx.AsyncClient(
                timeout=10, headers={"User-Agent": "TradeAI/1.0"}
            ) as client:
                response = await client.get(url)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError):
            return []
        now = datetime.now(UTC)
        results: list[NewsArticle] = []
        for page in payload.get("query", {}).get("pages", {}).values():
            title = str(page.get("title") or "").strip()
            extract = str(page.get("extract") or "").strip()
            page_url = str(page.get("fullurl") or "").strip() or None
            if not title or not extract:
                continue
            results.append(
                NewsArticle(
                    id=hashlib.sha256(f"wiki|{title}".encode()).hexdigest(),
                    title=title,
                    content=extract,
                    source="Wikipedia",
                    source_url=page_url,
                    symbol=symbol,
                    company=company,
                    retrieved_at=now,
                    document_type="COMPANY_PROFILE",
                    metadata={"provider": "wikipedia"},
                )
            )
        return results

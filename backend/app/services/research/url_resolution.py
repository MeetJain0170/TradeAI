"""Bounded canonical publisher URL resolution for discovery results.

Discovery feeds commonly provide a Google News redirect rather than the
publisher's article URL. This module resolves only a small, deduplicated set of
such links, caches outcomes in-process, and never lets a failed resolution
block research.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import cast

import httpx

from app.domain.schemas.research import NewsArticle
from app.services.research.source_registry import canonical_url, is_discovery_url


@dataclass(slots=True)
class _CachedResolution:
    canonical_url: str | None
    expires_at: float


class CanonicalURLResolver:
    """Resolve article URLs without allowing discovery redirects to become citations."""

    _cache: dict[str, _CachedResolution] = {}
    _lock = asyncio.Lock()

    def __init__(
        self,
        *,
        timeout_seconds: float = 3.0,
        max_concurrency: int = 4,
        cache_ttl_seconds: int = 3_600,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_concurrency = max_concurrency
        self.cache_ttl_seconds = cache_ttl_seconds

    async def resolve_articles(
        self,
        articles: Iterable[NewsArticle],
        *,
        limit: int,
    ) -> list[NewsArticle]:
        """Resolve up to ``limit`` discovery links and preserve provenance."""

        materialised = list(articles)
        if limit <= 0:
            return materialised
        semaphore = asyncio.Semaphore(self.max_concurrency)
        candidates = [
            article
            for article in materialised
            if not article.canonical_url
            and article.source_url
            and is_discovery_url(article.source_url)
        ][:limit]
        if not candidates:
            return [self._normalise_direct(article) for article in materialised]

        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "TradeAI Research/1.0"},
        ) as client:
            resolved = await asyncio.gather(
                *(
                    self._resolve_one(
                        client, semaphore, article.source_url or ""
                    )
                    for article in candidates
                ),
                return_exceptions=True,
            )
        by_id = {
            article.id: value if isinstance(value, str) else None
            for article, value in zip(candidates, resolved, strict=True)
        }
        return [
            self._with_resolution(article, by_id.get(article.id))
            if article.id in by_id
            else self._normalise_direct(article)
            for article in materialised
        ]

    def _normalise_direct(self, article: NewsArticle) -> NewsArticle:
        resolved = canonical_url(
            source_url=article.source_url,
            supplied_canonical_url=article.canonical_url,
        )
        return self._with_resolution(article, resolved)

    @staticmethod
    def _with_resolution(
        article: NewsArticle,
        resolved: str | None,
    ) -> NewsArticle:
        discovery = article.discovery_url
        if article.source_url and is_discovery_url(article.source_url):
            discovery = discovery or article.source_url
        return article.model_copy(
            update={
                "canonical_url": resolved,
                "discovery_url": discovery,
                # Retain the legacy source_url as a publisher URL when
                # available; unresolvable discovery URLs stay visible only in
                # debug provenance and are rejected by citation validation.
                "source_url": resolved or article.source_url,
                "metadata": {
                    **article.metadata,
                    "canonical_url": resolved,
                    "discovery_url": discovery,
                    "canonical_url_resolved": bool(resolved),
                },
            }
        )

    async def _resolve_one(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        url: str,
    ) -> str | None:
        cached = await self._cached(url)
        if cached is not _CACHE_MISS:
            return cast(str | None, cached)
        async with semaphore:
            try:
                response = await client.get(url)
                response.raise_for_status()
                resolved = canonical_url(source_url=str(response.url))
            except httpx.HTTPError:
                resolved = None
        await self._store(url, resolved)
        return resolved

    async def _cached(self, url: str) -> str | None | object:
        async with self._lock:
            value = self._cache.get(url)
            if value is None or value.expires_at <= time.monotonic():
                self._cache.pop(url, None)
                return _CACHE_MISS
            return value.canonical_url

    async def _store(self, url: str, resolved: str | None) -> None:
        async with self._lock:
            self._cache[url] = _CachedResolution(
                canonical_url=resolved,
                expires_at=time.monotonic() + self.cache_ttl_seconds,
            )


_CACHE_MISS = object()

"""Bounded article-body acquisition and extraction for Phase 6 research.

Discovery feeds (Google News RSS, GDELT) only expose headlines and short
snippets. That makes every fresh document title-only by construction, which
starves the evidence gate of substantive text and drives decision relevance
toward zero.

This module fetches the actual publisher pages, extracts the main body
(trafilatura when available, with a dependency-free HTML fallback), and
replaces the headline-only content with real article text. All work is bounded:
a small candidate set, a concurrency cap, per-URL timeouts, an overall budget,
and an in-process TTL cache keyed by URL. A failed fetch is never fatal; the
article simply keeps its discovery content.
"""

from __future__ import annotations

import asyncio
import html as html_module
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import httpx

from app.domain.schemas.research import NewsArticle
from app.security.ssrf import is_safe_public_http_url
from app.services.research.evidence_quality import assess_content_quality
from app.services.research.source_registry import is_discovery_url

_EXTRACTOR: Any = None
try:  # pragma: no cover - the fallback below covers a missing dependency
    import trafilatura as _trafilatura_module

    _EXTRACTOR = _trafilatura_module
except Exception:  # pragma: no cover
    _EXTRACTOR = None


EXTRACTED = "EXTRACTED"
TOO_SHORT = "TOO_SHORT"
FETCH_FAILED = "FETCH_FAILED"
SKIPPED = "SKIPPED"

_SCRIPT_STYLE = re.compile(
    r"<(script|style|noscript|svg|template)\b[^>]*>.*?</\1>", re.I | re.S
)
_TAG = re.compile(r"<[^>]+>")
_WHITESPACE = re.compile(r"\s+")
_CONTAINERS = (
    re.compile(r"<article\b[^>]*>(.*?)</article>", re.I | re.S),
    re.compile(r"<main\b[^>]*>(.*?)</main>", re.I | re.S),
)
_PARAGRAPH = re.compile(r"<p\b[^>]*>(.*?)</p>", re.I | re.S)
_HTML_CONTENT_TYPES = ("text/html", "application/xhtml", "text/plain")



@dataclass(frozen=True, slots=True)
class ExtractedBody:
    """Result of extracting one publisher page."""

    text: str
    status: str
    method: str
    char_count: int
    boilerplate_ratio: float = 0.0
    substantive_text_ratio: float = 1.0


@dataclass(slots=True)
class _CacheEntry:
    body: ExtractedBody
    expires_at: float


def _strip_html(fragment: str) -> str:
    without_scripts = _SCRIPT_STYLE.sub(" ", fragment)
    text = _TAG.sub(" ", without_scripts)
    return _WHITESPACE.sub(" ", html_module.unescape(text)).strip()


def fallback_extract(html: str) -> str:
    """Dependency-free extraction used when trafilatura is unavailable/weak.

    Preference order: the ``<article>``/``<main>`` container, then the union of
    ``<p>`` elements, then the whole document with tags removed. This is
    deliberately conservative: it would rather return a noisy paragraph set
    than a headline.
    """

    for pattern in _CONTAINERS:
        match = pattern.search(html)
        if match:
            candidate = _strip_html(match.group(1))
            if candidate:
                return candidate
    paragraphs = _PARAGRAPH.findall(html)
    if paragraphs:
        joined = _strip_html(" ".join(paragraphs))
        if joined:
            return joined
    return _strip_html(html)


def trafilatura_extract(html: str, url: str) -> str | None:
    """Extract the main article text with trafilatura, when installed."""

    if _EXTRACTOR is None:
        return None
    try:
        result = _EXTRACTOR.extract(
            html,
            url=url,
            include_comments=False,
            include_tables=True,
            favor_precision=True,
        )
    except Exception:
        return None
    text = str(result).strip() if result else ""
    return text or None


def extract_body(html: str, url: str, *, min_chars: int) -> ExtractedBody:
    """Extract and boilerplate-clean the longest plausible article body."""
    from app.services.rag.langchain.ingestion import strip_boilerplate_text

    primary = trafilatura_extract(html, url)
    fallback = fallback_extract(html)
    best = max((primary or ""), fallback, key=len)
    method = "trafilatura" if best == primary else "fallback" if best else "none"
    cleaned, stats = strip_boilerplate_text(best)
    if len(cleaned) >= min_chars:
        return ExtractedBody(
            cleaned,
            EXTRACTED,
            method,
            len(cleaned),
            boilerplate_ratio=float(stats.get("boilerplate_ratio", 0.0)),
            substantive_text_ratio=float(stats.get("substantive_text_ratio", 1.0)),
        )
    if cleaned:
        return ExtractedBody(
            cleaned,
            TOO_SHORT,
            method,
            len(cleaned),
            boilerplate_ratio=float(stats.get("boilerplate_ratio", 0.0)),
            substantive_text_ratio=float(stats.get("substantive_text_ratio", 1.0)),
        )
    return ExtractedBody("", TOO_SHORT, "none", 0)


class ArticleContentFetcher:
    """Fetch and extract publisher article bodies with bounded concurrency."""

    _cache: dict[str, _CacheEntry] = {}
    _lock = asyncio.Lock()

    def __init__(
        self,
        *,
        enabled: bool = True,
        limit: int = 20,
        concurrency: int = 6,
        timeout_seconds: float = 8.0,
        total_budget_seconds: float = 20.0,
        min_chars: int = 320,
        max_bytes: int = 2_000_000,
        cache_ttl_seconds: int = 21_600,
        user_agent: str = "TradeAI Research/1.0 (+local research pipeline)",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.enabled = enabled
        self.limit = limit
        self.concurrency = concurrency
        self.timeout_seconds = timeout_seconds
        self.total_budget_seconds = total_budget_seconds
        self.min_chars = min_chars
        self.max_bytes = max_bytes
        self.cache_ttl_seconds = cache_ttl_seconds
        self.user_agent = user_agent
        self.transport = transport

    @classmethod
    def reset_cache(cls) -> None:
        """Clear the shared URL cache. Intended for tests."""

        cls._cache.clear()

    async def enrich(
        self,
        articles: Iterable[NewsArticle],
    ) -> tuple[list[NewsArticle], dict[str, Any]]:
        """Return articles with real bodies where extraction succeeded."""

        materialised = list(articles)
        summary: dict[str, Any] = {
            "enabled": self.enabled,
            "status": "DISABLED" if not self.enabled else "NOT_RUN",
            "candidates": 0,
            "extracted": 0,
            "failed": 0,
            "skipped": 0,
            "budget_exceeded": 0,
        }
        if not self.enabled or not materialised:
            return materialised, summary

        targets: list[tuple[int, str]] = []
        for index, article in enumerate(materialised):
            url = self._fetch_url(article)
            if url is None or not is_safe_public_http_url(url) or self._already_substantive(article):
                summary["skipped"] += 1
                continue
            targets.append((index, url))
        targets = targets[: self.limit]
        summary["candidates"] = len(targets)
        if not targets:
            summary["status"] = "NO_CANDIDATES"
            return materialised, summary

        updated = list(materialised)
        semaphore = asyncio.Semaphore(self.concurrency)
        deadline = time.monotonic() + self.total_budget_seconds
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": self.user_agent},
            transport=self.transport,
        ) as client:
            results = await asyncio.gather(
                *(
                    self._process(client, semaphore, url, deadline)
                    for _index, url in targets
                ),
                return_exceptions=True,
            )

        for (index, url), result in zip(targets, results, strict=True):
            if isinstance(result, BaseException):
                summary["failed"] += 1
                continue
            body = result
            if body.status == EXTRACTED:
                updated[index] = self._apply(materialised[index], url, body)
                summary["extracted"] += 1
            elif body.status == SKIPPED:
                summary["budget_exceeded"] += 1
            else:
                summary["failed"] += 1

        summary["status"] = "SUCCESS" if summary["extracted"] else "NO_EXTRACTION"
        return updated, summary

    async def _process(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        url: str,
        deadline: float,
    ) -> ExtractedBody:
        cached = await self._cached(url)
        if cached is not None:
            return cached

        if deadline - time.monotonic() <= 0:
            return ExtractedBody("", SKIPPED, "none", 0)

        async with semaphore:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return ExtractedBody("", SKIPPED, "none", 0)
            try:
                body = await asyncio.wait_for(
                    self._fetch_and_extract(client, url),
                    timeout=min(self.timeout_seconds, remaining),
                )
            except TimeoutError:
                body = ExtractedBody("", FETCH_FAILED, "none", 0)
            except Exception:
                body = ExtractedBody("", FETCH_FAILED, "none", 0)
        await self._store(url, body)
        return body

    async def _fetch_and_extract(
        self,
        client: httpx.AsyncClient,
        url: str,
    ) -> ExtractedBody:
        response = await client.get(url)
        response.raise_for_status()
        content_type = response.headers.get("content-type", "").lower()
        if content_type and not any(
            token in content_type for token in _HTML_CONTENT_TYPES
        ):
            return ExtractedBody("", SKIPPED, "none", 0)
        if len(response.content) > self.max_bytes:
            return ExtractedBody("", FETCH_FAILED, "none", 0)
        html = response.text
        return await asyncio.to_thread(
            extract_body, html, url, min_chars=self.min_chars
        )

    def _already_substantive(self, article: NewsArticle) -> bool:
        assessment = assess_content_quality(
            title=article.title,
            content=article.content,
            document_type=article.document_type or "NEWS",
            source=article.source,
            canonical_url=article.canonical_url,
            discovery_url=article.discovery_url,
        )
        return assessment.is_substantive

    @staticmethod
    def _fetch_url(article: NewsArticle) -> str | None:
        for candidate in (article.canonical_url, article.source_url):
            if candidate and not is_discovery_url(candidate):
                return candidate
        return None

    @staticmethod
    def _apply(article: NewsArticle, url: str, body: ExtractedBody) -> NewsArticle:
        return article.model_copy(
            update={
                "content": body.text,
                "canonical_url": article.canonical_url or url,
                "metadata": {
                    **article.metadata,
                    "extraction_status": body.status,
                    "extraction_method": body.method,
                    "extraction_char_count": body.char_count,
                    "extraction_url": url,
                    "boilerplate_ratio": body.boilerplate_ratio,
                    "substantive_text_ratio": body.substantive_text_ratio,
                },
            }
        )

    async def _cached(self, url: str) -> ExtractedBody | None:
        async with self._lock:
            entry = self._cache.get(url)
            if entry is None or entry.expires_at <= time.monotonic():
                self._cache.pop(url, None)
                return None
            return entry.body

    async def _store(self, url: str, body: ExtractedBody) -> None:
        async with self._lock:
            self._cache[url] = _CacheEntry(
                body=body,
                expires_at=time.monotonic() + self.cache_ttl_seconds,
            )

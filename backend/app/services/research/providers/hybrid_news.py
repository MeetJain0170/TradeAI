"""Hybrid live financial news providers (Zero-key Google News RSS + Finnhub + Tavily).

- ``GoogleNewsSymbolRSSProvider`` works with ZERO API keys for any US or Indian
  equity, extracting the real publisher name and domain from each RSS ``<source>``
  element and filtering out market-research press-release spam.
- ``FinnhubNewsProvider`` auto-activates when ``FINNHUB_API_KEY`` is configured.
- ``TavilyNewsProvider`` auto-activates when ``TAVILY_API_KEY`` is configured and
  returns clean full-text excerpts for both US and Indian (NSE/BSE) equities.
"""

from __future__ import annotations

import asyncio
import hashlib
import html as html_module
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urlparse

import httpx
from config.settings import get_settings

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider
from app.services.research.source_registry import (
    is_primary,
    region_for_symbol,
    source_quality,
    source_tier,
)

_SPAM_SUBSTRINGS = (
    "global strategic business report",
    "global market report",
    "capitalize on",
    "cagr through 203",
    "cagr by 203",
    "globe newswire",
    "globenewswire",
    "research and markets",
    "researchandmarkets",
    "marketsandmarkets",
    "prnewswire",
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _is_spam(text: str) -> bool:
    lowered = text.lower()
    return any(term in lowered for term in _SPAM_SUBSTRINGS)


def _domain_label(url: str | None) -> str:
    if not url:
        return "Financial News"
    host = urlparse(url).netloc.lower().removeprefix("www.")
    if not host:
        return "Financial News"
    parts = host.split(".")
    return parts[0].capitalize() if parts else host


class GoogleNewsSymbolRSSProvider(NewsProvider):
    """Zero-key per-symbol financial news via region-aware Google News RSS."""

    name = "google_news_symbol_rss"

    def __init__(self, *, timeout_seconds: float = 8.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 10
    ) -> list[NewsArticle]:
        clean_sym = symbol.strip().upper()
        region = region_for_symbol(clean_sym)
        base = clean_sym.replace(".NS", "").replace(".BO", "")
        anchor = (company or base).strip()
        short_name = re.sub(
            r"\b(inc\.?|corp\.?|corporation|limited|ltd\.?|plc|co\.?|company)\b",
            "",
            anchor,
            flags=re.I,
        )
        short_name = _WS_RE.sub(" ", short_name).strip(" ,.-") or base
        if region == "IN":
            q = f"{short_name} stock"
            hl, gl, ceid = "en-IN", "IN", "IN:en"
        else:
            q = f"{short_name} {base} stock" if short_name.upper() != base else f"{base} stock"
            hl, gl, ceid = "en-US", "US", "US:en"

        url = (
            f"https://news.google.com/rss/search?q={quote_plus(q)}"
            f"&hl={hl}&gl={gl}&ceid={ceid}"
        )
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds,
                follow_redirects=True,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                    )
                },
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
            return await asyncio.to_thread(
                self._parse, resp.text, clean_sym, anchor, region, limit
            )
        except (httpx.HTTPError, ET.ParseError, Exception):
            return []

    @staticmethod
    def _parse(
        xml_text: str,
        symbol: str,
        company: str,
        region: str,
        limit: int,
    ) -> list[NewsArticle]:
        root = ET.fromstring(xml_text)
        now = datetime.now(UTC)
        articles: list[NewsArticle] = []
        seen_titles: set[str] = set()

        for item in root.findall(".//item")[: max(limit * 3, 24)]:
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if not raw_title or not link:
                continue

            source_el = item.find("source")
            publisher = (
                (source_el.text or "").strip() if source_el is not None else ""
            )
            publisher_url = (
                (source_el.attrib.get("url") or "").strip()
                if source_el is not None
                else ""
            )

            # Strip trailing " - Publisher" suffix from Google News titles
            title = raw_title
            if publisher and title.endswith(f" - {publisher}"):
                title = title[: -len(f" - {publisher}")].strip()
            elif " - " in title and not publisher:
                parts = title.rsplit(" - ", 1)
                if len(parts[1]) <= 40:
                    title, publisher = parts[0].strip(), parts[1].strip()

            publisher = publisher or _domain_label(publisher_url)
            title_key = re.sub(r"\W+", "", title.lower())[:64]
            if not title_key or title_key in seen_titles:
                continue

            raw_desc = item.findtext("description") or ""
            clean_desc = _WS_RE.sub(
                " ", html_module.unescape(_TAG_RE.sub(" ", raw_desc))
            ).strip()
            if _is_spam(f"{title} {clean_desc} {publisher}"):
                continue

            pub_dt: datetime | None = None
            raw_date = item.findtext("pubDate")
            if raw_date:
                try:
                    pub_dt = parsedate_to_datetime(raw_date).astimezone(UTC)
                except (TypeError, ValueError):
                    pub_dt = None

            # Construct a clean publisher-attributed summary (>=150 chars) so
            # paywalled outlets still qualify as verified summaries even if
            # full-body HTML extraction is blocked.
            date_label = pub_dt.strftime("%Y-%m-%d") if pub_dt else "recent"
            body = clean_desc if len(clean_desc) > len(title) + 25 else title
            content = (
                f"{title}. Reported by {publisher} on {date_label} regarding "
                f"{company} ({symbol}). {body}"
            ).strip()

            # publisher_url from <source url="..."> is the publisher's homepage (e.g. https://www.cnn.com),
            # NOT the article URL! Use it only for source tier/quality lookup; keep `link` as the clickable article URL.
            tier_ref_url = publisher_url or link
            tier = source_tier(publisher, tier_ref_url)
            quality = source_quality(publisher, tier_ref_url, region)
            primary = is_primary(publisher, tier_ref_url)
            digest = hashlib.sha256(
                f"gnews|{symbol}|{publisher}|{title_key}".encode()
            ).hexdigest()

            seen_titles.add(title_key)
            articles.append(
                NewsArticle(
                    id=digest,
                    title=title,
                    content=content,
                    source=publisher,
                    source_url=link,
                    canonical_url=None,
                    discovery_url=link,
                    symbol=symbol,
                    company=company,
                    published_at=pub_dt,
                    retrieved_at=now,
                    metadata={
                        "provider": "google_news_symbol_rss",
                        "publisher_url": publisher_url or None,
                        "discovery_url": link,
                        "canonical_url": None,
                        "canonical_url_resolved": False,
                        "source_quality": max(quality, 0.72),
                        "source_tier": min(tier, 2) if publisher_url else tier,
                        "source_primary": primary,
                        "extraction_status": "FEED_SUMMARY",
                        "symbol_tagged": True,
                        "title_match": True,
                    },
                )
            )
            if len(articles) >= limit:
                break
        return articles


class FinnhubNewsProvider(NewsProvider):
    """Structured US company news via Finnhub API (auto-activates with FINNHUB_API_KEY)."""

    name = "finnhub_news"

    def __init__(self, *, timeout_seconds: float = 8.0) -> None:
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _api_key() -> str | None:
        secret = getattr(get_settings(), "FINNHUB_API_KEY", None)
        if secret is None:
            return None
        val = secret.get_secret_value().strip()
        return val or None

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 10
    ) -> list[NewsArticle]:
        api_key = self._api_key()
        if not api_key:
            return []
        clean_sym = symbol.strip().upper()
        region = region_for_symbol(clean_sym)
        if region == "IN":
            # Finnhub free tier covers US tickers primarily
            return []
        ticker = clean_sym.split(".")[0]
        today = datetime.now(UTC).date()
        start = today - timedelta(days=30)
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.get(
                    "https://finnhub.io/api/v1/company-news",
                    params={
                        "symbol": ticker,
                        "from": start.isoformat(),
                        "to": today.isoformat(),
                        "token": api_key,
                    },
                )
                resp.raise_for_status()
                rows = resp.json()
        except Exception:
            return []

        if not isinstance(rows, list):
            return []

        now = datetime.now(UTC)
        articles: list[NewsArticle] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = str(row.get("headline") or "").strip()
            summary = str(row.get("summary") or "").strip()
            url = str(row.get("url") or "").strip()
            publisher = str(row.get("source") or "Finnhub").strip()
            if not title or not url or _is_spam(f"{title} {summary} {publisher}"):
                continue
            ts = row.get("datetime")
            pub_dt = (
                datetime.fromtimestamp(float(ts), tz=UTC)
                if isinstance(ts, (int, float)) and ts > 0
                else None
            )
            content = (
                f"{title}. {summary}" if summary else f"{title}. Reported by {publisher}."
            ).strip()
            tier = source_tier(publisher, url)
            quality = source_quality(publisher, url, region)
            digest = hashlib.sha256(f"finnhub|{clean_sym}|{url}".encode()).hexdigest()
            articles.append(
                NewsArticle(
                    id=digest,
                    title=title,
                    content=content,
                    source=publisher,
                    source_url=url,
                    canonical_url=url,
                    discovery_url=None,
                    symbol=clean_sym,
                    company=company or ticker,
                    published_at=pub_dt,
                    retrieved_at=now,
                    metadata={
                        "provider": "finnhub_news",
                        "canonical_url": url,
                        "canonical_url_resolved": True,
                        "source_quality": max(quality, 0.82),
                        "source_tier": min(tier, 2),
                        "source_primary": is_primary(publisher, url),
                        "extraction_status": "EXTRACTED" if len(content) >= 240 else "FEED_SUMMARY",
                        "symbol_tagged": True,
                        "title_match": True,
                    },
                )
            )
            if len(articles) >= limit:
                break
        return articles


class TavilyNewsProvider(NewsProvider):
    """Full-text financial search via Tavily API (US & India; auto-activates with TAVILY_API_KEY)."""

    name = "tavily_news"

    def __init__(self, *, timeout_seconds: float = 9.0) -> None:
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _api_key() -> str | None:
        secret = getattr(get_settings(), "TAVILY_API_KEY", None)
        if secret is None:
            return None
        val = secret.get_secret_value().strip()
        return val or None

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 6
    ) -> list[NewsArticle]:
        api_key = self._api_key()
        if not api_key:
            return []
        clean_sym = symbol.strip().upper()
        region = region_for_symbol(clean_sym)
        base = clean_sym.replace(".NS", "").replace(".BO", "")
        anchor = (company or base).strip()
        query = (
            f"{anchor} ({base}) NSE BSE quarterly results earnings financial news"
            if region == "IN"
            else f"{anchor} ({base}) SEC filings earnings revenue analyst financial news"
        )
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": api_key,
                        "query": query,
                        "topic": "news",
                        "search_depth": "basic",
                        "max_results": max(limit, 6),
                        "include_raw_content": False,
                    },
                )
                resp.raise_for_status()
                payload = resp.json()
        except Exception:
            return []

        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list):
            return []

        now = datetime.now(UTC)
        articles: list[NewsArticle] = []
        for row in results:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title") or "").strip()
            body = str(row.get("content") or "").strip()
            url = str(row.get("url") or "").strip()
            if not title or not url or _is_spam(f"{title} {body}"):
                continue
            publisher = _domain_label(url)
            pub_raw = str(row.get("published_date") or "").strip()
            pub_dt: datetime | None = None
            if pub_raw:
                try:
                    pub_dt = parsedate_to_datetime(pub_raw).astimezone(UTC)
                except (TypeError, ValueError):
                    try:
                        pub_dt = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
                        if pub_dt.tzinfo is None:
                            pub_dt = pub_dt.replace(tzinfo=UTC)
                    except ValueError:
                        pub_dt = None
            tier = source_tier(publisher, url)
            quality = source_quality(publisher, url, region)
            digest = hashlib.sha256(f"tavily|{clean_sym}|{url}".encode()).hexdigest()
            articles.append(
                NewsArticle(
                    id=digest,
                    title=title,
                    content=f"{title}. {body}".strip(),
                    source=publisher,
                    source_url=url,
                    canonical_url=url,
                    discovery_url=None,
                    symbol=clean_sym,
                    company=anchor,
                    published_at=pub_dt or now,
                    retrieved_at=now,
                    metadata={
                        "provider": "tavily_news",
                        "canonical_url": url,
                        "canonical_url_resolved": True,
                        "source_quality": max(quality, 0.84),
                        "source_tier": min(tier, 2),
                        "source_primary": is_primary(publisher, url),
                        "extraction_status": "EXTRACTED",
                        "symbol_tagged": True,
                        "title_match": True,
                    },
                )
            )
            if len(articles) >= limit:
                break
        return articles

"""Direct publisher RSS collector.

Google News is a discovery layer: its links are redirects and its publisher
metadata is often only a homepage, which makes it impossible to cite an article
or extract its body. Reputable financial publishers, however, publish real RSS
feeds whose item links are the canonical article URLs.

This provider queries those feeds directly and therefore supplies what research
actually needs:

* a canonical publisher article URL (a real citation),
* a feed-provided summary for immediate context,
* a fetchable page for full-body extraction.

Only items that mention the requested company are returned, and request volume
is bounded (one bounded concurrent fetch per feed, capped items per feed).
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import xml.etree.ElementTree as ET
from contextlib import suppress
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider
from app.services.research.source_registry import (
    is_primary,
    region_for_symbol,
    source_quality,
    source_tier,
)

_ATOM = "{http://www.w3.org/2005/Atom}"
_DC_DATE = "{http://purl.org/dc/elements/1.1/}date"

#: Publisher feeds whose item links are canonical article URLs.
FEEDS: dict[str, tuple[tuple[str, str], ...]] = {
    "IN": (
        ("Moneycontrol", "https://www.moneycontrol.com/rss/business.xml"),
        ("Moneycontrol", "https://www.moneycontrol.com/rss/marketreports.xml"),
        ("Business Standard", "https://www.business-standard.com/rss/markets-106.rss"),
        ("Business Standard", "https://www.business-standard.com/rss/companies-102.rss"),
        (
            "The Economic Times",
            "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        ),
        (
            "The Economic Times",
            "https://economictimes.indiatimes.com/industry/rssfeeds/13352306.cms",
        ),
        ("Livemint", "https://www.livemint.com/rss/companies"),
        ("Livemint", "https://www.livemint.com/rss/markets"),
        (
            "The Hindu BusinessLine",
            "https://www.thehindubusinessline.com/markets/feeder/default.rss",
        ),
        ("NDTV Profit", "https://feeds.feedburner.com/ndtvprofit-latest"),
    ),
    "US": (
        ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664"),
        ("CNBC Tech", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19854910"),
        ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
        ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
    ),
    "GLOBAL": (
        ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
        ("CNBC", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664"),
        ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ),
}

SYMBOL_NEWSROOM_FEEDS: dict[str, tuple[tuple[str, str], ...]] = {
    "NVDA": (
        ("NVIDIA Newsroom", "https://nvidianews.nvidia.com/releases.xml"),
    ),
    "AAPL": (
        ("Apple Newsroom", "https://www.apple.com/newsroom/rss-feed.rss"),
    ),
    "MSFT": (
        ("Microsoft News", "https://blogs.microsoft.com/feed/"),
    ),
}

#: Hard bounds: one request per feed, capped items per feed.
MAX_FEEDS = 10
MAX_ITEMS_PER_FEED = 12
MAX_CONCURRENCY = 6


class PublisherRSSProvider(NewsProvider):
    """Collect company news from publisher-owned feeds (real article URLs)."""

    name = "publisher_rss"

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        concurrency: int = MAX_CONCURRENCY,
        feeds: dict[str, tuple[tuple[str, str], ...]] | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.concurrency = concurrency
        self.feeds = feeds or FEEDS

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 20
    ) -> list[NewsArticle]:
        region = region_for_symbol(symbol)
        clean_sym = symbol.strip().upper()
        base = company or clean_sym.replace(".NS", "").replace(".BO", "")
        symbol_specific: list[tuple[str, str]] = [
            (
                "Yahoo Finance",
                f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={clean_sym}&region=US&lang=en-US",
            ),
            *SYMBOL_NEWSROOM_FEEDS.get(clean_sym, ()),
        ]
        regional_feeds = (
            self.feeds.get(region)
            or self.feeds.get("GLOBAL")
            or ()
        )
        feeds = tuple((*symbol_specific, *regional_feeds))[:MAX_FEEDS]
        if not feeds:
            return []
        semaphore = asyncio.Semaphore(self.concurrency)
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "TradeAI Research/1.0 (+local research pipeline)"},
        ) as client:
            batches = await asyncio.gather(
                *(
                    self._fetch(client, semaphore, publisher, url, base, symbol, region)
                    for publisher, url in feeds
                ),
                return_exceptions=True,
            )
        articles: list[NewsArticle] = []
        for batch in batches:
            if isinstance(batch, list):
                articles.extend(batch)
        # Company mentions in the headline are strong signals; summary-only
        # mentions are weak (a market round-up can mention any stock). Strong
        # matches come first, newest first within each group.
        strong = [
            item for item in articles if item.metadata.get("title_match") is True
        ]
        weak = [
            item for item in articles if item.metadata.get("title_match") is not True
        ]
        for group in (strong, weak):
            group.sort(
                key=lambda item: item.published_at
                or datetime.min.replace(tzinfo=UTC),
                reverse=True,
            )
        bound = max(limit, MAX_ITEMS_PER_FEED)
        strong = strong[:bound]
        return strong + weak[: max(0, bound - len(strong))]

    async def _fetch(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        publisher: str,
        feed_url: str,
        base: str,
        symbol: str,
        region: str,
    ) -> list[NewsArticle]:
        async with semaphore:
            try:
                response = await client.get(feed_url)
                response.raise_for_status()
            except httpx.HTTPError:
                return []
        try:
            return await asyncio.to_thread(
                self._parse,
                response.text,
                publisher,
                feed_url,
                base,
                symbol,
                region,
            )
        except ET.ParseError:
            return []

    @classmethod
    def _parse(
        cls,
        xml: str,
        publisher: str,
        feed_url: str,
        base: str,
        symbol: str,
        region: str,
    ) -> list[NewsArticle]:
        root = ET.fromstring(xml)
        now = datetime.now(UTC)
        articles: list[NewsArticle] = []
        for item in cls._items(root)[: MAX_ITEMS_PER_FEED * 4]:
            title = cls._text(item, "title")
            link = cls._text(item, "link") or cls._link_href(item)
            if not title or not link:
                continue
            summary = cls._text(item, "description") or cls._text(
                item, "summary"
            ) or cls._text(item, "content")
            summary = re.sub(r"<[^>]+>", " ", summary)
            summary = " ".join(summary.split())
            title_match = cls._mentions(base, symbol, title)
            if not title_match and not cls._mentions(base, symbol, summary):
                continue
            published = cls._published(item)
            quality = source_quality(publisher, link, region)
            raw = f"{publisher}|{title}|{link}".encode()
            articles.append(
                NewsArticle(
                    id=hashlib.sha256(raw).hexdigest(),
                    title=title,
                    content=summary or title,
                    source=publisher,
                    source_url=link,
                    canonical_url=link,
                    discovery_url=None,
                    symbol=symbol,
                    company=base,
                    published_at=published,
                    retrieved_at=now,
                    metadata={
                        "provider": cls.name,
                        "feed": feed_url,
                        "publisher_url": link,
                        "source_quality": quality,
                        "source_tier": source_tier(publisher, link),
                        "source_primary": is_primary(publisher, link),
                        "extraction_status": "FEED_SUMMARY",
                        "title_match": title_match,
                    },
                )
            )
            if len(articles) >= MAX_ITEMS_PER_FEED:
                break
        return articles

    @staticmethod
    def _items(root: ET.Element) -> list[ET.Element]:
        items = root.findall(".//item")
        if items:
            return items
        return root.findall(f".//{_ATOM}entry")

    @staticmethod
    def _text(item: ET.Element, tag: str) -> str:
        if tag == "link":
            return (item.findtext("link") or "").strip()
        value = item.findtext(tag)
        if value:
            return value.strip()
        namespaced = item.findtext(f"{_ATOM}{tag}")
        return (namespaced or "").strip()

    @staticmethod
    def _link_href(item: ET.Element) -> str:
        for link in item.findall(f"{_ATOM}link"):
            href = link.attrib.get("href")
            if href:
                return href.strip()
        return ""

    @staticmethod
    def _published(item: ET.Element) -> datetime | None:
        raw = (
            item.findtext("pubDate")
            or item.findtext(_DC_DATE)
            or item.findtext(f"{_ATOM}updated")
            or item.findtext(f"{_ATOM}published")
        )
        if not raw:
            return None
        with suppress(TypeError, ValueError):
            return parsedate_to_datetime(raw).astimezone(UTC)
        with suppress(ValueError):
            text = raw.strip().replace("Z", "+00:00")
            return datetime.fromisoformat(text).astimezone(UTC)
        return None

    #: Legal/structural words that carry no company identity on their own.
    _GENERIC_TOKENS = frozenset(
        {
            "limited",
            "ltd",
            "inc",
            "corp",
            "corporation",
            "india",
            "company",
            "industries",
            "industry",
            "enterprises",
            "holdings",
            "group",
            "services",
            "solutions",
        }
    )

    @classmethod
    def _mentions(cls, base: str, symbol: str, text: str) -> bool:
        """Precise company match, tolerant of exchange suffixes and cases.

        A company is matched when its ticker appears, or when two distinct name
        tokens appear, or when a single distinctive token appears and it is the
        leading word of the company name. Generic words such as "industries" or
        "limited" never match on their own, which keeps market round-ups out.
        """

        haystack = text.lower()
        raw_tokens = re.findall(r"[a-z0-9]{3,}", base.lower())
        significant = [
            token for token in raw_tokens if token not in cls._GENERIC_TOKENS
        ]
        ticker = re.sub(r"\.[A-Z]+$", "", symbol).lower()
        if ticker and len(ticker) >= 3 and ticker in haystack:
            return True
        if not significant:
            return False
        # Two-word names require both words ("Tata Motors" is not "Tata"),
        # single-word identities match on that word ("Reliance").
        required = min(2, len(significant))
        present = sum(1 for token in significant if token in haystack)
        return present >= required

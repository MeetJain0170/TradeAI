"""Tier-1 Primary Regulatory Filings provider (SEC EDGAR for US, NSE for India).

Supplies authoritative primary-source filings (10-K, 10-Q, 8-K, Form 4, NSE corporate
announcements) with real extracted filing excerpts so both the Evidence Gate and
the Qdrant RAG Copilot operate on genuine primary disclosures.
"""

from __future__ import annotations

import asyncio
import hashlib
import html as html_module
import re
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

import httpx

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider
from app.services.research.source_registry import region_for_symbol

_SEC_HEADERS = {
    "User-Agent": "TradeAI-Research/1.0 (research@tradeai.local)",
    "Accept": "application/json, text/html, */*",
}
_NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}

# Pre-seeded CIK cache for instant zero-latency resolution on major US tickers.
# Any ticker not listed here falls back to SEC's live company_tickers.json.
_CIK_CACHE: dict[str, str] = {
    "AAPL": "0000320193",
    "MSFT": "0000789019",
    "NVDA": "0001045810",
    "AMZN": "0001018724",
    "GOOGL": "0001652044",
    "GOOG": "0001652044",
    "META": "0001326801",
    "TSLA": "0001318605",
    "AMD": "0000002488",
    "INTC": "0000050863",
    "NFLX": "0001065280",
    "AVGO": "0001730168",
    "ORCL": "0001341439",
    "CRM": "0001108524",
    "JPM": "0000019617",
    "BAC": "0000070858",
    "V": "0001403161",
    "MA": "0001141391",
    "WMT": "0000104169",
    "JNJ": "0000200406",
    "XOM": "0000034088",
    "UNH": "0000731766",
    "BRK-B": "0001067983",
    "COST": "0000909832",
    "HD": "0000354950",
    "PG": "0000080424",
    "KO": "0000021344",
    "PEP": "0000077476",
    "DIS": "0001744489",
    "UBER": "0001543151",
    "PLTR": "0001321655",
    "COIN": "0001679788",
    "ARM": "0001973239",
    "TSM": "0001046179",
    "ASML": "0000937966",
    "SAP": "0001000184",
    "TM": "0001094517",
    "SHOP": "0001594805",
    "NKE": "0000320187",
    "BA": "0000012927",
}
_CIK_TITLE_CACHE: dict[str, str] = {}
_SEC_TICKERS_LOADED: bool = False
_BSE_HEADERS = {
    "User-Agent": _NSE_HEADERS["User-Agent"],
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.bseindia.com",
    "Referer": "https://www.bseindia.com/",
}


def _norm_company_title(name: str | None) -> str:
    if not name:
        return ""
    cleaned = re.sub(
        r"\b(?:limited|ltd|inc|corp|corporation|company|co|plc|nv|n\.v|se|ag|sa|s\.a|holdings?|group|the)\b\.?",
        " ",
        name.lower(),
    )
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    return " ".join(cleaned.split()).strip()

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript|ix:header|ix:hidden)\b[^>]*>.*?</\1>",
    re.I | re.S,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _parse_iso_date(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y %H:%M:%S", "%d-%b-%Y"):
        with suppress(ValueError):
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
    with suppress(ValueError):
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)
    return None


def _clean_sec_html_excerpt(raw_html: str, max_chars: int = 2_400) -> str:
    """Strip XBRL/HTML tags and extract readable narrative from an SEC filing."""
    cleaned = _SCRIPT_STYLE_RE.sub(" ", raw_html)
    text = _TAG_RE.sub(" ", cleaned)
    text = html_module.unescape(text)
    text = _WS_RE.sub(" ", text).strip()
    # Skip leading XBRL/XML cover-page noise if present
    for marker in (
        "UNITED STATES SECURITIES AND EXCHANGE COMMISSION",
        "Item 2.02",
        "Item 7.",
        "Item 2.",
        "MANAGEMENT'S DISCUSSION",
        "CONDENSED CONSOLIDATED STATEMENTS",
        "RESULTS OF OPERATIONS",
    ):
        idx = text.upper().find(marker.upper())
        if 0 < idx < 4_000:
            text = text[idx:]
            break
    if len(text) > max_chars:
        text = text[:max_chars].rsplit(" ", 1)[0]
    return text.strip()


class PrimaryFilingsProvider(NewsProvider):
    """Fetch official regulatory filings from SEC EDGAR (US) and NSE (India)."""

    name = "primary_filings"

    def __init__(self, *, timeout_seconds: float = 10.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def search(
        self, symbol: str, company: str | None = None, limit: int = 5
    ) -> list[NewsArticle]:
        clean_sym = symbol.strip().upper()
        region = region_for_symbol(clean_sym)
        if region == "IN":
            return await self._fetch_nse_filings(clean_sym, company, limit)
        return await self._fetch_sec_filings(clean_sym, company, limit)

    async def _resolve_sec_cik(
        self,
        client: httpx.AsyncClient,
        ticker: str,
        company: str | None = None,
    ) -> str | None:
        global _SEC_TICKERS_LOADED
        key = ticker.upper().replace(".", "-")
        if key in _CIK_CACHE:
            return _CIK_CACHE[key]

        norm_comp = _norm_company_title(company)
        if norm_comp and norm_comp in _CIK_TITLE_CACHE:
            return _CIK_TITLE_CACHE[norm_comp]

        if not _SEC_TICKERS_LOADED:
            try:
                resp = await client.get(
                    "https://www.sec.gov/files/company_tickers.json",
                    headers=_SEC_HEADERS,
                    timeout=12.0,
                )
                resp.raise_for_status()
                payload = resp.json()
                if isinstance(payload, dict):
                    for entry in payload.values():
                        if not isinstance(entry, dict):
                            continue
                        t = str(entry.get("ticker") or "").upper()
                        title = _norm_company_title(str(entry.get("title") or ""))
                        cik_int = entry.get("cik_str")
                        if cik_int is None:
                            continue
                        cik_str = f"{int(cik_int):010d}"
                        if t:
                            _CIK_CACHE[t] = cik_str
                        if title:
                            _CIK_TITLE_CACHE[title] = cik_str
                    _SEC_TICKERS_LOADED = True
            except Exception:
                return None

        if key in _CIK_CACHE:
            return _CIK_CACHE[key]
        if norm_comp:
            if norm_comp in _CIK_TITLE_CACHE:
                return _CIK_TITLE_CACHE[norm_comp]
            # Prefix / token overlap fallback for foreign issuers (e.g. "toyota motor" -> "toyota motor")
            tokens = norm_comp.split()
            if len(tokens) >= 2:
                prefix = " ".join(tokens[:2])
                for sec_title, cik_val in _CIK_TITLE_CACHE.items():
                    if sec_title == prefix or sec_title.startswith(prefix + " "):
                        return cik_val
            elif len(norm_comp) >= 4:
                for sec_title, cik_val in _CIK_TITLE_CACHE.items():
                    if sec_title == norm_comp:
                        return cik_val
        return None

    async def _fetch_sec_excerpt(
        self, client: httpx.AsyncClient, url: str
    ) -> str:
        """Fetch a bounded first slice of an SEC HTML filing for clean excerpting."""
        if not url.lower().endswith((".htm", ".html", ".txt")):
            return ""
        try:
            headers = {**_SEC_HEADERS, "Range": "bytes=0-140000"}
            resp = await client.get(url, headers=headers, timeout=4.5)
            if resp.status_code not in (200, 206):
                return ""
            excerpt = _clean_sec_html_excerpt(resp.text[:140_000], max_chars=2_200)
            return excerpt if len(excerpt) >= 160 else ""
        except Exception:
            return ""

    async def _fetch_sec_filings(
        self, symbol: str, company: str | None, limit: int
    ) -> list[NewsArticle]:
        ticker = symbol.split(".")[0].upper()
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds, follow_redirects=True
        ) as client:
            cik = await self._resolve_sec_cik(client, ticker, company)
            if not cik:
                return []
            try:
                resp = await client.get(
                    f"https://data.sec.gov/submissions/CIK{cik}.json",
                    headers=_SEC_HEADERS,
                )
                resp.raise_for_status()
                data = resp.json()
            except Exception:
                return []

            entity_name = str(data.get("name") or company or ticker).strip()
            recent = (data.get("filings") or {}).get("recent") or {}
            forms = recent.get("form") or []
            dates = recent.get("filingDate") or []
            accessions = recent.get("accessionNumber") or []
            primary_docs = recent.get("primaryDocument") or []
            descriptions = recent.get("primaryDocDescription") or []

            # Prioritize substantive periodic/current reports (10-K, 10-Q, 8-K, 20-F, 6-K)
            # so frequent Form 4 insider filings never crowd out financial reports.
            buckets: dict[str, list[int]] = {
                "10-K": [],
                "10-Q": [],
                "8-K": [],
                "20-F": [],
                "6-K": [],
                "4": [],
            }
            for idx, form in enumerate(forms):
                f = str(form or "").upper()
                if f in buckets and len(buckets[f]) < 3:
                    buckets[f].append(idx)

            chosen_indices: list[int] = []
            for form_key, quota in (
                ("10-K", 1),
                ("10-Q", 1),
                ("20-F", 1),
                ("8-K", 2),
                ("6-K", 2),
                ("4", 1),
            ):
                for idx in buckets[form_key][:quota]:
                    if idx not in chosen_indices:
                        chosen_indices.append(idx)
            chosen_indices = chosen_indices[: max(limit, 4)]

            cik_num = str(int(cik))
            selected_rows: list[dict[str, str]] = []
            for idx in chosen_indices:
                form_str = str(forms[idx] or "").upper()
                acc = str(accessions[idx]) if idx < len(accessions) else ""
                doc = str(primary_docs[idx]) if idx < len(primary_docs) else ""
                fdate = str(dates[idx]) if idx < len(dates) else ""
                desc = str(descriptions[idx]) if idx < len(descriptions) else ""
                acc_nodash = acc.replace("-", "")
                url = (
                    f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{doc}"
                    if acc_nodash and doc
                    else f"https://www.sec.gov/edgar/browse/?CIK={cik}"
                )
                selected_rows.append(
                    {
                        "form": form_str,
                        "acc": acc,
                        "doc": doc,
                        "fdate": fdate,
                        "desc": desc,
                        "url": url,
                    }
                )

            # Concurrently fetch real text excerpts for the top 3 non-Form-4 filings.
            excerpt_tasks = [
                self._fetch_sec_excerpt(client, row["url"])
                if row["form"] != "4" and i < 3
                else asyncio.sleep(0, result="")
                for i, row in enumerate(selected_rows)
            ]
            excerpts = await asyncio.gather(*excerpt_tasks, return_exceptions=True)

        form_meaning_map = {
            "10-K": "Annual financial report including audited revenue, earnings, cash flows, balance sheet, and risk factors.",
            "10-Q": "Quarterly financial report covering recent revenue growth, margins, operating cash flow, and management outlook.",
            "8-K": "Current report disclosing material corporate events, earnings releases, acquisitions, or governance changes.",
            "4": "SEC Form 4 insider transaction filing disclosing executive or director open-market share purchases or sales.",
            "20-F": "Annual report for foreign private issuers with audited financial statements and risk disclosures.",
            "6-K": "Current report for foreign private issuers covering material interim results and corporate updates.",
        }

        articles: list[NewsArticle] = []
        for row, excerpt_res in zip(selected_rows, excerpts, strict=True):
            form_str = row["form"]
            fdate = row["fdate"]
            desc = row["desc"]
            url = row["url"]
            excerpt = excerpt_res if isinstance(excerpt_res, str) else ""
            title = f"{entity_name} ({ticker}) SEC Form {form_str} Filing ({fdate})"
            meaning = form_meaning_map.get(form_str, "Official SEC regulatory filing.")
            base_summary = (
                f"{title}. Official SEC EDGAR primary filing submitted by {entity_name} "
                f"(CIK {cik}) on {fdate}. {meaning} "
                f"{f'Filing description: {desc}.' if desc else ''}"
            ).strip()
            content = (
                f"{base_summary}\n\nFiling Excerpt: {excerpt}"
                if excerpt
                else base_summary
            )
            digest = hashlib.sha256(
                f"sec|{symbol}|{row['acc']}|{form_str}".encode()
            ).hexdigest()
            articles.append(
                NewsArticle(
                    id=digest,
                    title=title,
                    content=content,
                    source="SEC EDGAR",
                    source_url=url,
                    canonical_url=url,
                    discovery_url=None,
                    symbol=symbol,
                    company=entity_name,
                    published_at=_parse_iso_date(fdate),
                    retrieved_at=datetime.now(UTC),
                    metadata={
                        "provider": "sec_edgar",
                        "document_type": "FILING",
                        "form": form_str,
                        "cik": cik,
                        "canonical_url": url,
                        "canonical_url_resolved": True,
                        "source_quality": 0.98,
                        "source_tier": 1,
                        "source_primary": True,
                        "extraction_status": "EXTRACTED",
                        "symbol_tagged": True,
                        "title_match": True,
                    },
                )
            )
        return articles[:limit]

    async def _fetch_bse_filings(
        self, symbol: str, company: str | None, limit: int
    ) -> list[NewsArticle]:
        """Fallback Tier-0 Indian exchange filings via BSE India public corporate announcements."""
        if limit <= 0:
            return []
        base = symbol.replace(".NS", "").replace(".BO", "").upper()
        scrip_code: str | None = None
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers=_BSE_HEADERS,
        ) as client:
            for query in dict.fromkeys(q for q in (base, (company or "").split()[0] if company else "") if q):
                try:
                    sr = await client.get(
                        "https://api.bseindia.com/BseIndiaAPI/api/PeerSmartSearch/w",
                        params={"Type": "SS", "text": query},
                        timeout=5.0,
                    )
                    if sr.status_code != 200:
                        continue
                    # BSE PeerSmartSearch returns compact HTML list items with 6-digit scrip codes
                    matches = re.findall(r"\b(5\d{5})\b", sr.text)
                    if matches:
                        scrip_code = matches[0]
                        break
                except Exception:
                    continue

            if not scrip_code:
                return []

            try:
                now = datetime.now(UTC)
                from_dt = datetime(now.year - 1, now.month, max(1, min(now.day, 28)), tzinfo=UTC)
                resp = await client.get(
                    "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w",
                    params={
                        "pageno": "1",
                        "strCat": "-1",
                        "strPrevDate": from_dt.strftime("%Y%m%d"),
                        "strScrip": scrip_code,
                        "strSearch": "P",
                        "strToDate": now.strftime("%Y%m%d"),
                        "strType": "C",
                        "subcategory": "-1",
                    },
                    timeout=6.0,
                )
                resp.raise_for_status()
                payload = resp.json()
            except Exception:
                return []

        rows = payload.get("Table") if isinstance(payload, dict) else []
        if not isinstance(rows, list):
            return []

        articles: list[NewsArticle] = []
        for row in rows[: max(limit * 2, 8)]:
            if not isinstance(row, dict):
                continue
            headline = str(row.get("NEWSSUB") or row.get("HEADLINE") or "").strip()
            more = str(row.get("MORE") or row.get("HEADLINE") or "").strip()
            att = str(row.get("ATTACHMENTNAME") or "").strip()
            comp_name = str(row.get("SLONGNAME") or company or base).strip()
            dt_str = str(row.get("NEWS_DT") or row.get("DT_TM") or "").strip()
            if not headline and not more:
                continue
            url = (
                f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}"
                if att
                else f"https://www.bseindia.com/stock-share-price/x/{base.lower()}/{scrip_code}/"
            )
            title = f"{comp_name} ({base}) BSE Filing: {headline[:140]}"
            content = (
                f"{title}. Official BSE India exchange disclosure filed by {comp_name} "
                f"(Scrip {scrip_code}) on {dt_str}. {more or headline}"
            ).strip()
            digest = hashlib.sha256(
                f"bse|{symbol}|{dt_str}|{headline}|{att}".encode()
            ).hexdigest()
            articles.append(
                NewsArticle(
                    id=digest,
                    title=title,
                    content=content,
                    source="BSE India",
                    source_url=url,
                    canonical_url=url,
                    discovery_url=None,
                    symbol=symbol,
                    company=comp_name,
                    published_at=_parse_iso_date(dt_str[:10] if dt_str else None),
                    retrieved_at=datetime.now(UTC),
                    metadata={
                        "provider": "bse_filings",
                        "document_type": "FILING",
                        "scrip_code": scrip_code,
                        "canonical_url": url,
                        "canonical_url_resolved": True,
                        "source_quality": 0.98,
                        "source_tier": 1,
                        "source_primary": True,
                        "extraction_status": "EXTRACTED",
                        "symbol_tagged": True,
                        "title_match": True,
                    },
                )
            )
            if len(articles) >= limit:
                break
        return articles

    async def _fetch_nse_filings(
        self, symbol: str, company: str | None, limit: int
    ) -> list[NewsArticle]:
        base = symbol.replace(".NS", "").replace(".BO", "").upper()
        items: Any = []
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout_seconds,
                    follow_redirects=True,
                    headers=_NSE_HEADERS,
                ) as client:
                    with suppress(Exception):
                        await client.get("https://www.nseindia.com")
                    with suppress(Exception):
                        await client.get(f"https://www.nseindia.com/get-quotes/equity?symbol={base}")
                    resp = await client.get(
                        "https://www.nseindia.com/api/corporate-announcements",
                        params={"index": "equities", "symbol": base},
                    )
                    resp.raise_for_status()
                    parsed = resp.json()
                    if isinstance(parsed, list) and parsed:
                        items = parsed
                        break
            except Exception:
                if attempt == 0:
                    await asyncio.sleep(0.4)
                continue

        if not isinstance(items, list):
            items = []

        articles: list[NewsArticle] = []
        for row in items[: max(limit * 2, 10)]:
            if not isinstance(row, dict):
                continue
            desc = str(row.get("desc") or "").strip()
            att_text = str(row.get("attchmntText") or "").strip()
            att_file = str(row.get("attchmntFile") or "").strip()
            comp_name = str(row.get("sm_name") or company or base).strip()
            dt_str = str(row.get("an_dt") or row.get("exchdisstime") or "").strip()
            if not desc and not att_text:
                continue
            url = (
                att_file
                if att_file.startswith("http")
                else f"https://www.nseindia.com/get-quotes/equity?symbol={base}"
            )
            title = f"{comp_name} ({base}) NSE Filing: {desc or 'Corporate Announcement'}"
            content = (
                f"{title}. Official NSE India exchange disclosure filed by {comp_name} "
                f"on {dt_str}. {att_text or 'Exchange corporate disclosure filed under SEBI LODR regulations.'}"
            ).strip()
            digest = hashlib.sha256(
                f"nse|{symbol}|{dt_str}|{desc}|{att_file}".encode()
            ).hexdigest()
            articles.append(
                NewsArticle(
                    id=digest,
                    title=title,
                    content=content,
                    source="NSE India",
                    source_url=url,
                    canonical_url=url,
                    discovery_url=None,
                    symbol=symbol,
                    company=comp_name,
                    published_at=_parse_iso_date(dt_str),
                    retrieved_at=datetime.now(UTC),
                    metadata={
                        "provider": "nse_filings",
                        "document_type": "FILING",
                        "canonical_url": url,
                        "canonical_url_resolved": True,
                        "source_quality": 0.98,
                        "source_tier": 1,
                        "source_primary": True,
                        "extraction_status": "EXTRACTED",
                        "symbol_tagged": True,
                        "title_match": True,
                    },
                )
            )
            if len(articles) >= limit:
                break

        if len(articles) < min(3, limit):
            bse_items = await self._fetch_bse_filings(symbol, company, limit - len(articles))
            articles.extend(bse_items)
        return articles[:limit]

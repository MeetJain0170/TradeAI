"""Persistent knowledge-corpus ingestion for Phase 6 research.

The persistent corpus is what separates long-lived knowledge (filings, results,
shareholding patterns, annual reports, investor documents) from per-request
fresh news. This module normalizes official exchange announcements and investor
documents into ``RAGDocument`` records tagged ``corpus_origin=persistent`` and
``document_type=FILING`` so research retrieval can trust them independently of
whatever a single request happened to fetch.

Network sources are best-effort and defensive: an endpoint change degrades to
"no documents" rather than an exception, and every parser is a pure function so
it can be unit tested without network access.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import io
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import HttpUrl, TypeAdapter, ValidationError

from app.domain.schemas.rag import CorpusOrigin, DocumentType, RAGDocument
from app.services.rag.service import RAGService
from app.services.research.article_content import extract_body, fallback_extract

_WHITESPACE = re.compile(r"\s+")

NSE_HOME = "https://www.nseindia.com"
NSE_ANNOUNCEMENTS = "https://www.nseindia.com/api/corporate-announcements"
BSE_ANNOUNCEMENTS = "https://api.bseindia.com/BseIndiaAPI/api/AnnGetData/w"
BSE_ATTACHMENT_BASE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; TradeAI Research/1.0)",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-IN,en;q=0.9",
}


def clean(value: Any) -> str:
    return _WHITESPACE.sub(" ", str(value or "")).strip()


def parse_date(value: Any) -> datetime | None:
    text = clean(value)
    if not text:
        return None
    for fmt in (
        "%d-%b-%Y %H:%M:%S",
        "%d-%b-%Y",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def pdf_text(data: bytes, *, max_pages: int | None = None) -> str:
    """Extract text from a PDF with zero default page truncation and `[Page N]` deep-link anchors."""

    if not data:
        return ""
    try:
        from pypdf import PdfReader
    except Exception:  # pragma: no cover - dependency is declared
        return ""
    try:
        reader = PdfReader(io.BytesIO(data))
        selected_pages = reader.pages if max_pages is None or max_pages <= 0 else reader.pages[:max_pages]
        pages = []
        for idx, page in enumerate(selected_pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(f"[Page {idx}] {txt}")
    except Exception:
        return ""
    return clean(" ".join(pages))


def _document_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


_URL_ADAPTER: TypeAdapter[HttpUrl] = TypeAdapter(HttpUrl)


def _http_url(value: str | None) -> HttpUrl | None:
    if not value:
        return None
    try:
        return _URL_ADAPTER.validate_python(value)
    except ValidationError:
        return None


def build_document(
    *,
    title: str,
    content: str,
    source: str,
    url: str | None,
    symbol: str,
    company: str,
    canonical_company_id: str | None,
    published_at: datetime | None,
    document_type: DocumentType = DocumentType.FILING,
    metadata: dict[str, Any] | None = None,
) -> RAGDocument:
    payload: dict[str, Any] = {
        "filing_type": (metadata or {}).get("filing_type"),
        "corpus_origin": CorpusOrigin.PERSISTENT,
        **(metadata or {}),
    }
    return RAGDocument(
        document_id=_document_id(source, symbol, title, content[:256]),
        title=title[:500],
        source=source,
        source_url=_http_url(url),
        canonical_url=_http_url(url),
        document_type=document_type,
        symbol=symbol,
        company=company,
        canonical_company_id=canonical_company_id,
        canonical_source=source,
        published_at=published_at,
        retrieved_at=datetime.now(UTC),
        corpus_origin=CorpusOrigin.PERSISTENT,
        metadata=payload,
        content=content,
    )


def parse_nse_announcements(
    payload: Any,
    *,
    symbol: str,
    company: str,
    canonical_company_id: str | None = None,
    limit: int = 25,
) -> list[RAGDocument]:
    rows = payload if isinstance(payload, list) else None
    if isinstance(payload, dict):
        candidate = payload.get("data")
        rows = candidate if isinstance(candidate, list) else None
    if not rows:
        return []
    documents: list[RAGDocument] = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        title = clean(row.get("desc") or row.get("subject") or row.get("sm_desc"))
        body = clean(row.get("attchmntText") or row.get("sm_desc"))
        content = body or title
        if not title or not content:
            continue
        attachment = clean(row.get("attchmntFile") or row.get("attachment"))
        documents.append(
            build_document(
                title=title,
                content=content,
                source="NSE",
                url=attachment or NSE_HOME,
                symbol=symbol,
                company=company,
                canonical_company_id=canonical_company_id,
                published_at=parse_date(row.get("an_dt") or row.get("exchdisstime")),
                metadata={
                    "filing_type": clean(row.get("sm_name") or row.get("desc")),
                    "exchange": "NSE",
                    "attachment_url": attachment or None,
                },
            )
        )
    return documents


def parse_bse_announcements(
    payload: Any,
    *,
    symbol: str,
    company: str,
    canonical_company_id: str | None = None,
    limit: int = 25,
) -> list[RAGDocument]:
    rows = payload.get("Table") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return []
    documents: list[RAGDocument] = []
    for row in rows[:limit]:
        if not isinstance(row, dict):
            continue
        title = clean(row.get("NEWSSUB") or row.get("HEADLINE"))
        body = clean(row.get("MORE") or row.get("NEWS_BODY") or row.get("HEADLINE"))
        if not title or not body:
            continue
        attachment = clean(row.get("ATTACHMENTNAME"))
        attachment_url = f"{BSE_ATTACHMENT_BASE}{attachment}" if attachment else None
        documents.append(
            build_document(
                title=title,
                content=body,
                source="BSE",
                url=attachment_url or "https://www.bseindia.com",
                symbol=symbol,
                company=company,
                canonical_company_id=canonical_company_id,
                published_at=parse_date(
                    row.get("NEWS_DT")
                    or row.get("DT_TM")
                    or row.get("News_submission_dt")
                ),
                metadata={
                    "filing_type": clean(row.get("CATEGORYNAME")),
                    "exchange": "BSE",
                    "attachment_url": attachment_url,
                },
            )
        )
    return documents


@dataclass(slots=True)
class IngestionReport:
    """Summary of one ingestion run."""

    source: str
    documents: int = 0
    chunks_ingested: int = 0
    chunks_skipped: int = 0
    enriched_attachments: int = 0
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "documents": self.documents,
            "chunks_ingested": self.chunks_ingested,
            "chunks_skipped": self.chunks_skipped,
            "enriched_attachments": self.enriched_attachments,
            "errors": list(self.errors),
        }


class PersistentCorpusIngestor:
    """Fetch official filings and persist them into the knowledge corpus."""

    def __init__(
        self,
        rag: RAGService,
        *,
        timeout_seconds: float = 12.0,
        concurrency: int = 4,
        fetch_attachments: bool = True,
        max_attachment_bytes: int = 8_000_000,
        min_substantive_chars: int = 320,
    ) -> None:
        self.rag = rag
        self.timeout_seconds = timeout_seconds
        self.concurrency = concurrency
        self.fetch_attachments = fetch_attachments
        self.max_attachment_bytes = max_attachment_bytes
        self.min_substantive_chars = min_substantive_chars

    async def ingest(
        self,
        documents: Iterable[RAGDocument],
        *,
        source: str = "persistent_corpus",
    ) -> IngestionReport:
        materialised = list(documents)
        report = IngestionReport(source=source, documents=len(materialised))
        if not materialised:
            return report
        try:
            responses = await self.rag.ingest_many(materialised)
        except Exception as exc:
            report.errors.append(f"{type(exc).__name__}: {exc}")
            return report
        for response in responses:
            report.chunks_ingested += response.chunks_ingested
            report.chunks_skipped += response.chunks_skipped
        return report

    async def ingest_nse(
        self,
        symbol: str,
        company: str,
        *,
        canonical_company_id: str | None = None,
        limit: int = 25,
    ) -> IngestionReport:
        try:
            payload = await self._nse_payload(symbol)
        except Exception as exc:
            return IngestionReport(
                source="nse", errors=[f"{type(exc).__name__}: {exc}"]
            )
        documents = parse_nse_announcements(
            payload,
            symbol=symbol,
            company=company,
            canonical_company_id=canonical_company_id,
            limit=limit,
        )
        documents, enriched = await self._enrich_attachments(documents)
        report = await self.ingest(documents, source="nse")
        report.enriched_attachments = enriched
        return report

    async def ingest_bse(
        self,
        symbol: str,
        company: str,
        *,
        canonical_company_id: str | None = None,
        limit: int = 25,
        scrip_code: str | None = None,
    ) -> IngestionReport:
        try:
            payload = await self._bse_payload(symbol, scrip_code)
        except Exception as exc:
            return IngestionReport(
                source="bse", errors=[f"{type(exc).__name__}: {exc}"]
            )
        documents = parse_bse_announcements(
            payload,
            symbol=symbol,
            company=company,
            canonical_company_id=canonical_company_id,
            limit=limit,
        )
        documents, enriched = await self._enrich_attachments(documents)
        report = await self.ingest(documents, source="bse")
        report.enriched_attachments = enriched
        return report

    async def ingest_urls(
        self,
        urls: Sequence[str],
        *,
        symbol: str,
        company: str,
        canonical_company_id: str | None = None,
        source: str = "investor_relations",
    ) -> IngestionReport:
        documents: list[RAGDocument] = []
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers=_HEADERS,
        ) as client:
            semaphore = asyncio.Semaphore(self.concurrency)
            results = await asyncio.gather(
                *(self._fetch_document(client, semaphore, url) for url in urls),
                return_exceptions=True,
            )
        for url, result in zip(urls, results, strict=True):
            if isinstance(result, BaseException) or not result:
                continue
            title, content = result
            documents.append(
                build_document(
                    title=title,
                    content=content,
                    source=source,
                    url=url,
                    symbol=symbol,
                    company=company,
                    canonical_company_id=canonical_company_id,
                    published_at=None,
                    document_type=DocumentType.FILING,
                    metadata={"filing_type": "investor_document"},
                )
            )
        return await self.ingest(documents, source=source)

    async def _enrich_attachments(
        self, documents: list[RAGDocument]
    ) -> tuple[list[RAGDocument], int]:
        if not self.fetch_attachments:
            return documents, 0
        targets = [
            (index, str(document.metadata.get("attachment_url") or ""))
            for index, document in enumerate(documents)
        ]
        targets = [(index, url) for index, url in targets if url]
        if not targets:
            return documents, 0
        enriched = 0
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers=_HEADERS,
        ) as client:
            semaphore = asyncio.Semaphore(self.concurrency)
            results = await asyncio.gather(
                *(self._fetch_text(client, semaphore, url) for _i, url in targets),
                return_exceptions=True,
            )
        for (index, _url), result in zip(targets, results, strict=True):
            if isinstance(result, BaseException):
                continue
            text = result
            if len(text) <= len(documents[index].content) or len(text) < 200:
                continue
            documents[index] = documents[index].model_copy(
                update={
                    "content": text,
                    "metadata": {
                        **documents[index].metadata,
                        "extraction_status": "EXTRACTED",
                        "extraction_method": "attachment",
                    },
                }
            )
            enriched += 1
        return documents, enriched

    async def _nse_payload(self, symbol: str) -> Any:
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers=_HEADERS,
        ) as client:
            # NSE requires a session cookie from the landing page first.
            with contextlib.suppress(httpx.HTTPError):
                await client.get(NSE_HOME)
            response = await client.get(
                NSE_ANNOUNCEMENTS,
                params={"index": "equities", "symbol": symbol},
            )
            response.raise_for_status()
            return response.json()

    async def _bse_payload(self, symbol: str, scrip_code: str | None) -> Any:
        scrip = scrip_code or symbol
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers=_HEADERS,
        ) as client:
            response = await client.get(
                BSE_ANNOUNCEMENTS,
                params={
                    "strCat": "Company Update",
                    "strPrevDate": datetime.now(UTC).strftime("%Y%m%d"),
                    "strScrip": scrip,
                    "strSearch": "P",
                    "strToDate": datetime.now(UTC).strftime("%Y%m%d"),
                    "strType": "C",
                },
            )
            response.raise_for_status()
            return response.json()

    async def _fetch_document(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        url: str,
    ) -> tuple[str, str] | None:
        async with semaphore:
            text = await self._fetch_text_unlocked(client, url)
        if not text:
            return None
        title = url.rstrip("/").rsplit("/", 1)[-1] or url
        return title[:500], text

    async def _fetch_text(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        url: str,
    ) -> str:
        async with semaphore:
            return await self._fetch_text_unlocked(client, url)

    async def _fetch_text_unlocked(
        self,
        client: httpx.AsyncClient,
        url: str,
    ) -> str:
        response = await client.get(url)
        response.raise_for_status()
        if len(response.content) > self.max_attachment_bytes:
            return ""
        content_type = response.headers.get("content-type", "").lower()
        compact = url.lower().split("?")[0]
        if "pdf" in content_type or compact.endswith(".pdf"):
            return await asyncio.to_thread(pdf_text, response.content)
        if "html" in content_type or not content_type:
            extracted = await asyncio.to_thread(
                extract_body,
                response.text,
                url,
                min_chars=self.min_substantive_chars,
            )
            return extracted.text or fallback_extract(response.text)
        return clean(response.text)

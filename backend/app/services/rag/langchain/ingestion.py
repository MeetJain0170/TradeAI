"""LangChain document loaders, cleaners, splitters, and ingestion pipeline."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from typing import Any

from langchain_core.document_loaders import BaseLoader
from langchain_core.documents import BaseDocumentTransformer, Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.domain.schemas.rag import (
    CorpusOrigin,
    DocumentType,
    RAGDocument,
    RAGIngestResponse,
)
from app.services.rag.chunking import content_hash, document_id_for
from app.services.rag.service import RAGService
from app.services.research.entity import resolve_company
from app.services.research.source_registry import (
    canonical_source,
    is_primary,
    source_quality,
    source_tier,
)

_BOILERPLATE_LINE_PATTERNS = (
    re.compile(
        r"^(sign in|log in|subscribe|cookie|privacy policy|terms of use|"
        r"all rights reserved|advertisement|read more|related stories|"
        r"follow us on|download app|share this article|also read)[:\s].*$",
        re.IGNORECASE,
    ),
    re.compile(r"^(home|markets|news|portfolio|watchlist|menu)$", re.IGNORECASE),
)

_INLINE_PREFIX_BOILERPLATE = (
    re.compile(r"^Home(?:\s*/\s*[A-Za-z][A-Za-z &\-]{1,22}){1,4}\s+", re.IGNORECASE),
    re.compile(r"\bListen to This Article\b\s*", re.IGNORECASE),
    re.compile(r"\bLast Updated\s*:\s*[^|]{3,30}\|\s*\d{1,2}:\d{2}\s*(?:AM|PM)\s*IST\b\s*", re.IGNORECASE),
)

_INLINE_FOOTER_CUTOFFS = (
    re.compile(r"\bMore From This Section\b.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bTopics\s*:.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bBuzzing\s*:.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bCatch all the Business News\b.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bDownload The Mint News App\b.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bDon't miss the most important news\b.*$", re.IGNORECASE | re.DOTALL),
    re.compile(r"\bLog in to our website to save your bookmarks\b.*$", re.IGNORECASE | re.DOTALL),
)


def strip_boilerplate_text(text: str) -> tuple[str, dict[str, Any]]:
    """Remove common navigation, cookie, breadcrumb, and footer boilerplate."""
    raw = str(text or "").strip()
    if not raw:
        return "", {"raw_chars": 0, "clean_chars": 0, "boilerplate_ratio": 0.0}

    lines = [line.strip() for line in re.split(r"[\r\n]+", raw) if line.strip()]
    kept: list[str] = []
    removed_chars = 0
    seen_lines: set[str] = set()
    for line in lines:
        lowered = line.lower()
        if any(pattern.match(line) for pattern in _BOILERPLATE_LINE_PATTERNS):
            removed_chars += len(line)
            continue
        if len(line) < 40 and lowered in seen_lines:
            removed_chars += len(line)
            continue
        seen_lines.add(lowered)
        kept.append(line)

    cleaned = " ".join(" ".join(kept).split())
    for pattern in _INLINE_FOOTER_CUTOFFS:
        updated = pattern.sub("", cleaned).strip()
        if len(updated) >= 120:
            removed_chars += max(0, len(cleaned) - len(updated))
            cleaned = updated
    for pattern in _INLINE_PREFIX_BOILERPLATE:
        updated = pattern.sub(" ", cleaned).strip()
        if updated:
            removed_chars += max(0, len(cleaned) - len(updated))
            cleaned = " ".join(updated.split())

    if not cleaned:
        cleaned = " ".join(raw.split())
    raw_len = max(1, len(raw))
    boilerplate_ratio = max(0.0, min(1.0, removed_chars / raw_len))
    return cleaned, {
        "raw_chars": len(raw),
        "clean_chars": len(cleaned),
        "boilerplate_ratio": round(boilerplate_ratio, 4),
        "substantive_text_ratio": round(1.0 - boilerplate_ratio, 4),
    }


def rag_document_to_lc_document(doc: RAGDocument) -> Document:
    """Convert a ``RAGDocument`` into a metadata-rich LangChain ``Document``."""
    identity = resolve_company(doc.symbol or "", doc.company)
    url = str(doc.canonical_url or doc.source_url or "") or None
    doc_id = document_id_for(doc)
    metadata: dict[str, Any] = {
        **dict(doc.metadata or {}),
        "document_id": doc_id,
        "canonical_company_id": doc.canonical_company_id or identity.ticker,
        "symbol": doc.symbol or identity.ticker,
        "company_name": doc.company or identity.canonical_name,
        "entity_aliases": list(identity.aliases),
        "entity_anchors": list(identity.entity_anchors),
        "document_type": doc.document_type.value,
        "title": doc.title,
        "source": doc.source,
        "canonical_source": doc.canonical_source or canonical_source(doc.source, url),
        "source_url": str(doc.source_url) if doc.source_url else None,
        "original_source_url": str(doc.canonical_url) if doc.canonical_url else url,
        "discovery_url": str(doc.discovery_url) if doc.discovery_url else None,
        "source_tier": source_tier(doc.source, url),
        "source_quality": source_quality(doc.source, url, identity.region),
        "source_primary": is_primary(doc.source, url),
        "publisher": doc.canonical_source or doc.source,
        "author": doc.metadata.get("author"),
        "published_at": doc.published_at.isoformat() if doc.published_at else None,
        "retrieved_at": (
            doc.retrieved_at.isoformat()
            if doc.retrieved_at
            else datetime.now(UTC).isoformat()
        ),
        "event_type": doc.event_type,
        "event_cluster_id": doc.event_cluster_id,
        "content_hash": content_hash(doc.content),
        "region": identity.region,
        "country": identity.country,
        "exchange": identity.exchange,
        "corpus_origin": str(doc.corpus_origin or CorpusOrigin.PERSISTENT),
        "document_language": doc.language,
    }
    return Document(page_content=doc.content, metadata=metadata)


def lc_document_to_rag_document(doc: Document) -> RAGDocument:
    """Convert a LangChain ``Document`` back into a validated ``RAGDocument``."""
    meta = dict(doc.metadata or {})
    doc_type_raw = str(meta.get("document_type") or DocumentType.OTHER.value)
    valid_types = {item.value for item in DocumentType}
    document_type = (
        DocumentType(doc_type_raw)
        if doc_type_raw in valid_types
        else DocumentType.OTHER
    )
    return RAGDocument(
        document_id=meta.get("document_id"),
        title=str(meta.get("title") or meta.get("source") or "Untitled document")[:500],
        source=str(meta.get("source") or "Unknown source")[:200],
        source_url=meta.get("source_url"),
        canonical_url=meta.get("original_source_url") or meta.get("canonical_url"),
        discovery_url=meta.get("discovery_url"),
        document_type=document_type,
        symbol=meta.get("symbol"),
        company=meta.get("company_name") or meta.get("company"),
        published_at=meta.get("published_at"),
        retrieved_at=meta.get("retrieved_at"),
        event_type=meta.get("event_type"),
        language=str(meta.get("document_language") or meta.get("language") or "en"),
        canonical_company_id=meta.get("canonical_company_id"),
        canonical_source=meta.get("canonical_source"),
        corpus_origin=str(meta.get("corpus_origin") or CorpusOrigin.PERSISTENT),
        event_cluster_id=meta.get("event_cluster_id"),
        metadata=meta,
        content=doc.page_content,
    )


class TradeAIRecordLoader(BaseLoader):
    """LangChain ``BaseLoader`` normalizing raw TradeAI records into ``Document``s."""

    def __init__(self, records: Sequence[RAGDocument | dict[str, Any]]) -> None:
        self._records = list(records)

    def lazy_load(self) -> Iterator[Document]:
        for record in self._records:
            rag_doc = (
                record
                if isinstance(record, RAGDocument)
                else RAGDocument(**record)
            )
            yield rag_document_to_lc_document(rag_doc)


class BoilerplateCleanerTransformer(BaseDocumentTransformer):
    """LangChain ``BaseDocumentTransformer`` stripping web/navigation boilerplate."""

    def transform_documents(
        self,
        documents: Sequence[Document],
        **kwargs: Any,
    ) -> list[Document]:
        del kwargs
        cleaned_docs: list[Document] = []
        for doc in documents:
            cleaned_text, stats = strip_boilerplate_text(doc.page_content)
            metadata = {
                **doc.metadata,
                "extraction_method": doc.metadata.get("extraction_method")
                or "langchain_cleaner",
                "extraction_quality": stats["substantive_text_ratio"],
                "boilerplate_ratio": stats["boilerplate_ratio"],
                "content_hash": content_hash(cleaned_text),
            }
            cleaned_docs.append(
                Document(page_content=cleaned_text, metadata=metadata)
            )
        return cleaned_docs


class TradeAITextSplitter:
    """LangChain-backed text splitter preserving deterministic TradeAI chunk IDs."""

    def __init__(
        self,
        *,
        chunk_size_words: int = 350,
        chunk_overlap_words: int = 50,
    ) -> None:
        self.chunk_size_words = chunk_size_words
        self.chunk_overlap_words = chunk_overlap_words
        # Approximate ~6 chars per word so RecursiveCharacterTextSplitter respects
        # sentence boundaries while honoring the configured word budget.
        char_size = max(120, chunk_size_words * 6)
        char_overlap = max(0, min(char_size // 2, chunk_overlap_words * 6))
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=char_size,
            chunk_overlap=char_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
        )

    def split_documents(self, documents: Sequence[Document]) -> list[Document]:
        chunks: list[Document] = []
        for doc in documents:
            doc_id = str(
                doc.metadata.get("document_id")
                or hashlib.sha256(doc.page_content.encode("utf-8")).hexdigest()
            )
            parts = self._splitter.split_text(doc.page_content) or [doc.page_content]
            for index, text in enumerate(parts):
                chunk_id = hashlib.sha256(
                    f"{doc_id}:{index}:{text}".encode()
                ).hexdigest()
                chunks.append(
                    Document(
                        page_content=text,
                        metadata={
                            **doc.metadata,
                            "document_id": doc_id,
                            "chunk_index": index,
                            "chunk_id": chunk_id,
                        },
                    )
                )
        return chunks


class LangChainIngestionPipeline:
    """Coherent LangChain ingestion pipeline backed by ``RAGService`` + Qdrant."""

    def __init__(
        self,
        rag_service: RAGService,
        *,
        cleaner: BoilerplateCleanerTransformer | None = None,
    ) -> None:
        self.rag_service = rag_service
        self.cleaner = cleaner or BoilerplateCleanerTransformer()

    async def ingest_documents(
        self,
        documents: Sequence[RAGDocument | Document],
    ) -> list[RAGIngestResponse]:
        if not documents:
            return []
        lc_docs = [
            rag_document_to_lc_document(item)
            if isinstance(item, RAGDocument)
            else item
            for item in documents
        ]
        cleaned = self.cleaner.transform_documents(lc_docs)
        rag_docs = [lc_document_to_rag_document(doc) for doc in cleaned]
        return await self.rag_service.ingest_many(rag_docs)


__all__ = [
    "BoilerplateCleanerTransformer",
    "LangChainIngestionPipeline",
    "TradeAIRecordLoader",
    "TradeAITextSplitter",
    "lc_document_to_rag_document",
    "rag_document_to_lc_document",
    "strip_boilerplate_text",
]

"""Deterministic document chunking for TradeAI RAG."""

from __future__ import annotations

import hashlib

from app.domain.schemas.rag import DocumentChunk, RAGDocument
from app.services.research.entity import resolve_company
from app.services.research.source_registry import (
    is_primary,
    source_quality,
    source_tier,
)


def content_hash(text: str) -> str:
    """Return a stable SHA-256 hash for normalized text."""
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


def document_id_for(document: RAGDocument) -> str:
    """Generate a stable document identifier from source identity and content."""
    if document.document_id:
        return document.document_id
    identity = "|".join(
        [
            document.source,
            str(document.source_url or ""),
            document.symbol or "",
            document.title.strip(),
            content_hash(document.content),
        ]
    )
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def chunk_document(
    document: RAGDocument,
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> list[DocumentChunk]:
    """Split a document on word boundaries with deterministic chunk IDs."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    doc_id = document_id_for(document)
    words = document.content.split()
    identity = resolve_company(document.symbol or "", document.company)
    resolved_region = identity.region
    base_metadata = {
        **document.metadata,
        "canonical_company_id": (
            document.canonical_company_id or identity.ticker
        ),
        "canonical_company": identity.canonical_name,
        "entity_aliases": list(identity.aliases),
        "entity_anchors": list(identity.entity_anchors),
        "document_id": doc_id,
        "symbol": document.symbol,
        "company": document.company,
        "source": document.source,
        "canonical_source": document.canonical_source or document.source,
        "source_url": str(document.source_url) if document.source_url else None,
        "discovery_url": (
            str(document.discovery_url) if document.discovery_url else None
        ),
        "document_type": document.document_type.value,
        "published_at": (
            document.published_at.isoformat() if document.published_at else None
        ),
        "retrieved_at": (
            document.retrieved_at.isoformat() if document.retrieved_at else None
        ),
        "event_type": document.event_type,
        "event_cluster_id": document.event_cluster_id,
        "corpus_origin": document.corpus_origin,
        "language": document.language,
        "content_hash": content_hash(document.content),
        "region": resolved_region,
        "source_quality": source_quality(
            document.source,
            str(document.source_url) if document.source_url else None,
            resolved_region,
        ),
        "source_tier": source_tier(
            document.source,
            str(document.source_url) if document.source_url else None,
        ),
        "source_primary": is_primary(
            document.source,
            str(document.source_url) if document.source_url else None,
        ),
    }

    if len(words) <= chunk_size:
        chunks = [" ".join(words)]
    else:
        chunks = []
        step = chunk_size - chunk_overlap
        for start in range(0, len(words), step):
            chunk = " ".join(words[start : start + chunk_size]).strip()
            if chunk:
                chunks.append(chunk)
            if start + chunk_size >= len(words):
                break

    return [
        DocumentChunk(
            chunk_id=hashlib.sha256(
                f"{doc_id}:{index}:{chunk}".encode()
            ).hexdigest(),
            document_id=doc_id,
            title=document.title,
            chunk_index=index,
            content=chunk,
            metadata=base_metadata,
        )
        for index, chunk in enumerate(chunks)
    ]

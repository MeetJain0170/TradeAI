"""Typed schemas for the Phase 6 retrieval-augmented generation foundation."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator


class DocumentType(StrEnum):
    NEWS = "NEWS"
    FILING = "FILING"
    RESEARCH = "RESEARCH"
    COMPANY_PROFILE = "COMPANY_PROFILE"
    FUNDAMENTAL = "FUNDAMENTAL"
    EVENT = "EVENT"
    MARKET_CONTEXT = "MARKET_CONTEXT"
    OTHER = "OTHER"


class CorpusOrigin(StrEnum):
    """How a document entered the research system.

    ``persistent`` is the only origin queried as long-lived knowledge by
    default. The remaining origins are intentionally explicit so a request's
    fresh discovery data cannot silently become part of the knowledge corpus.
    """

    PERSISTENT = "persistent"
    FRESH_NEWS = "fresh_news"
    FRESH_FILING = "fresh_filing"
    FRESH_EVENT = "fresh_event"
    DISCOVERY = "discovery"
    RESEARCH_SNAPSHOT = "research_snapshot"


class RAGDocument(BaseModel):
    """Canonical document accepted by the RAG ingestion pipeline."""

    document_id: str | None = None
    title: str = Field(min_length=1, max_length=500)
    source: str = Field(min_length=1, max_length=200)
    # ``source_url`` is retained as a backwards-compatible alias for clients
    # which predate citation-first provenance. New writers should use
    # ``canonical_url`` and keep the discovery URL separate.
    source_url: HttpUrl | None = None
    canonical_url: HttpUrl | None = None
    document_type: DocumentType = DocumentType.OTHER
    symbol: str | None = Field(default=None, max_length=64)
    company: str | None = Field(default=None, max_length=300)
    published_at: datetime | None = None
    document_date: datetime | None = None
    event_date: datetime | None = None
    retrieved_at: datetime | None = None
    event_type: str | None = Field(default=None, max_length=100)
    language: str = Field(default="en", min_length=2, max_length=16)
    canonical_company_id: str | None = None
    canonical_source: str | None = None
    discovery_url: HttpUrl | None = None
    corpus_origin: str = Field(default=CorpusOrigin.PERSISTENT, max_length=64)
    event_cluster_id: str | None = Field(default=None, max_length=200)
    metadata: dict[str, Any] = Field(default_factory=dict)
    content: str = Field(min_length=1)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Document content must not be blank.")
        return value.strip()

    @model_validator(mode="after")
    def normalise_provenance_urls(self) -> RAGDocument:
        """Keep discovery and canonical publisher URLs distinguishable.

        A Google News link is a discovery URL, never an authoritative citation.
        For legacy callers, a non-discovery ``source_url`` remains a safe
        canonical URL fallback.
        """

        source_url = str(self.source_url) if self.source_url else None
        source_host = urlparse(source_url).netloc.lower() if source_url else ""
        is_discovery = source_host in {"news.google.com", "google.com"} or (
            source_host.endswith(".google.com") if source_host else False
        )
        if is_discovery and self.discovery_url is None and self.source_url:
            self.discovery_url = self.source_url
        if self.canonical_url is None and self.source_url and not is_discovery:
            self.canonical_url = self.source_url
        if self.source_url is None and self.canonical_url is not None:
            self.source_url = self.canonical_url
        return self


class DocumentChunk(BaseModel):
    """A deterministic, independently retrievable document chunk."""

    chunk_id: str
    document_id: str
    title: str
    chunk_index: int = Field(ge=0)
    content: str = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


class RAGIngestRequest(BaseModel):
    document: RAGDocument


class RAGIngestBatchRequest(BaseModel):
    documents: list[RAGDocument] = Field(min_length=1, max_length=500)


class RAGIngestResponse(BaseModel):
    document_id: str
    chunks_ingested: int
    embedding_dimension: int
    collection: str
    status: str = "SUCCESS"
    corpus_origin: str = "persistent"
    content_hash: str | None = None
    chunks_skipped: int = 0
    timings: dict[str, float] = Field(default_factory=dict)


class RAGSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2_000)
    symbol: str | None = Field(default=None, max_length=64)
    document_type: DocumentType | None = None
    source: str | None = Field(default=None, max_length=200)
    region: str | None = Field(default=None, max_length=8)
    source_tier: int | None = Field(default=None, ge=0, le=4)
    corpus_origin: str | None = Field(default=None, max_length=64)
    corpus_origins: list[str] | None = Field(default=None, max_length=8)
    intent: str | None = Field(default=None, max_length=64)
    top_k: int = Field(default=20, ge=1, le=100)
    top_n: int = Field(default=5, ge=1, le=50)
    score_threshold: float | None = Field(default=None, ge=-1, le=1)
    published_after: datetime | None = None
    published_before: datetime | None = None
    freshness_days: int | None = Field(default=None, ge=1, le=3650)
    horizon: str = Field(default="medium", pattern=r"^(short|medium|long)$")
    rerank: bool = True

    @model_validator(mode="after")
    def validate_ranking_window(self) -> RAGSearchRequest:
        if self.top_n > self.top_k:
            raise ValueError("top_n cannot exceed top_k.")
        if (
            self.published_after
            and self.published_before
            and self.published_after > self.published_before
        ):
            raise ValueError("published_after must be before published_before.")
        return self

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Query must not be blank.")
        return value.strip()


class Evidence(BaseModel):
    document_id: str
    chunk_id: str
    content: str
    title: str
    source: str
    source_url: str | None = None
    citation_id: str | None = None
    canonical_source: str | None = None
    canonical_url: str | None = None
    citation_status: str = "UNRESOLVED"
    citation_domain: str | None = None
    citation_type: str = "none"
    discovery_url: str | None = None
    document_type: DocumentType
    symbol: str | None = None
    published_at: datetime | None = None
    retrieved_at: datetime | None = None
    retrieval_score: float
    rerank_score: float | None = None
    rank: int
    final_evidence_score: float | None = None
    source_quality: float | None = None
    source_tier: int | None = None
    corroboration_count: int = 1
    source_primary: bool = False
    freshness_score: float | None = Field(default=None, ge=0, le=1)
    temporal_relevance_score: float | None = Field(default=None, ge=0, le=1)
    entity_relevance_score: float = Field(default=0.0, ge=0, le=1)
    decision_relevance_score: float = Field(default=0.0, ge=0, le=1)
    content_quality_score: float = Field(default=0.0, ge=0, le=1)
    content_quality_status: str = "UNKNOWN"
    raw_rerank_score: float | None = None
    content_hash: str | None = None
    corpus_origin: str = CorpusOrigin.PERSISTENT
    event_cluster_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class Citation(BaseModel):
    """Validated, user-presentable provenance for one evidence item."""

    citation_id: str
    document_id: str
    chunk_id: str
    title: str
    canonical_source: str
    canonical_url: str
    discovery_url: str | None = None
    published_at: datetime | None = None
    document_type: DocumentType
    source_tier: int | None = None
    primary: bool = False
    excerpt: str
    content_hash: str | None = None
    valid: bool = True
    validation_errors: list[str] = Field(default_factory=list)
    # VALID       -> resolved, non-discovery publisher document URL
    # SITE_ROOT   -> only the publisher homepage/section root is known
    # UNRESOLVED  -> no publisher URL could be resolved at all
    # INVALID     -> structurally unusable (missing fields, discovery URL)
    citation_status: str = "UNRESOLVED"
    citation_domain: str | None = None
    citation_type: str = "none"
    site_root: bool = False



class EvidencePack(BaseModel):
    """Serializable evidence contract shared by research and future agents."""

    company: str
    symbol: str
    horizon: str = "medium"
    evidence: list[Evidence] = Field(default_factory=list)
    source_diversity: int = Field(default=0, ge=0)
    primary_source_count: int = Field(default=0, ge=0)
    tier_1_source_count: int = Field(default=0, ge=0)
    persistent_evidence_count: int = Field(default=0, ge=0)
    fresh_evidence_count: int = Field(default=0, ge=0)
    citation_valid_count: int = Field(default=0, ge=0)
    citations: list[Citation] = Field(default_factory=list)
    #: Headline/snippet items kept for transparency. They are never evidence,
    #: never back a claim and never enter the citation set.
    context_only: list[Evidence] = Field(default_factory=list)
    decision_relevance_average: float = Field(default=0.0, ge=0, le=1)
    quality_score: float = Field(default=0.0, ge=0, le=1)
    #: Evidence-gate score after citation-derived caps are applied.
    confidence: float = Field(default=0.0, ge=0, le=1)
    confidence_caps: list[str] = Field(default_factory=list)
    substantive_count: int = Field(default=0, ge=0)
    context_only_count: int = Field(default=0, ge=0)
    event_cluster_count: int = Field(default=0, ge=0)
    selection_reasons: dict[str, int] = Field(default_factory=dict)
    citation_status_counts: dict[str, int] = Field(default_factory=dict)
    sufficiency_status: str = "FAIL"
    rejection_count: int = Field(default=0, ge=0)
    rejection_reasons: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)

class RAGSearchResponse(BaseModel):
    query: str
    candidates: int
    evidence: list[Evidence] = Field(default_factory=list)
    collection: str
    errors: list[str] = Field(default_factory=list)
    retrieval_status: str = "NOT_RUN"
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class RAGStatusResponse(BaseModel):
    collection: str
    qdrant_available: bool
    embedding_model: str
    embedding_available: bool
    reranker_model: str
    reranker_available: bool
    embedding_dimension: int | None = None
    collection_dimension: int | None = None
    vector_count: int = 0
    collection_exists: bool = False
    payload_indexes_healthy: bool = False
    missing_payload_indexes: list[str] = Field(default_factory=list)
    corpus_status: str = "UNKNOWN"
    retrieval_status: str = "NOT_RUN"
    diagnostics: dict[str, Any] = Field(default_factory=dict)


class RAGDocumentMetadataResponse(BaseModel):
    document_id: str
    title: str
    source: str
    canonical_source: str | None = None
    canonical_url: str | None = None
    discovery_url: str | None = None
    document_type: str
    symbol: str | None = None
    canonical_company_id: str | None = None
    corpus_origin: str
    region: str | None = None
    content_hash: str | None = None
    chunk_count: int = 0
    collection: str
    published_at: datetime | None = None
    retrieved_at: datetime | None = None


class RAGDocumentListResponse(BaseModel):
    total: int = 0
    limit: int = 50
    offset: int = 0
    documents: list[RAGDocumentMetadataResponse] = Field(default_factory=list)


class RAGQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2_000)
    symbol: str | None = Field(default=None, max_length=64)
    horizon: str = Field(default="medium", pattern=r"^(short|medium|long)$")
    top_k: int = Field(default=20, ge=1, le=50)
    top_n: int = Field(default=5, ge=1, le=20)
    freshness_days: int | None = Field(default=365, ge=1, le=3650)

    @model_validator(mode="after")
    def validate_limits(self) -> RAGQueryRequest:
        if self.top_n > self.top_k:
            raise ValueError("top_n cannot exceed top_k.")
        return self


class RAGQueryResponse(BaseModel):
    query: str
    symbol: str | None = None
    answer: str
    evidence_gate_status: str
    evidence: list[Evidence] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    diagnostics: dict[str, Any] = Field(default_factory=dict)

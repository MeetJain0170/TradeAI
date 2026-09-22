"""Typed schemas for the Phase 6 retrieval-augmented generation foundation."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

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


class RAGDocument(BaseModel):
    """Canonical document accepted by the RAG ingestion pipeline."""

    document_id: str | None = None
    title: str = Field(min_length=1, max_length=500)
    source: str = Field(min_length=1, max_length=200)
    source_url: HttpUrl | None = None
    document_type: DocumentType = DocumentType.OTHER
    symbol: str | None = Field(default=None, max_length=64)
    company: str | None = Field(default=None, max_length=300)
    published_at: datetime | None = None
    retrieved_at: datetime | None = None
    event_type: str | None = Field(default=None, max_length=100)
    language: str = Field(default="en", min_length=2, max_length=16)
    canonical_company_id: str | None = None
    canonical_source: str | None = None
    discovery_url: HttpUrl | None = None
    corpus_origin: str = Field(default="persistent", max_length=64)
    event_cluster_id: str | None = Field(default=None, max_length=200)
    metadata: dict[str, Any] = Field(default_factory=dict)
    content: str = Field(min_length=1)

    @field_validator("content")
    @classmethod
    def content_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Document content must not be blank.")
        return value.strip()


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


class RAGSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2_000)
    symbol: str | None = Field(default=None, max_length=64)
    document_type: DocumentType | None = None
    source: str | None = Field(default=None, max_length=200)
    region: str | None = Field(default=None, max_length=8)
    source_tier: int | None = Field(default=None, ge=1, le=3)
    top_k: int = Field(default=20, ge=1, le=100)
    top_n: int = Field(default=5, ge=1, le=50)
    score_threshold: float | None = Field(default=None, ge=-1, le=1)
    published_after: datetime | None = None
    published_before: datetime | None = None
    freshness_days: int | None = Field(default=None, ge=1, le=3650)
    horizon: str = Field(default="medium", pattern=r"^(short|medium|long)$")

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
    entity_relevance_score: float = Field(default=0.0, ge=0, le=1)
    decision_relevance_score: float = Field(default=0.0, ge=0, le=1)
    metadata: dict[str, Any] = Field(default_factory=dict)




class EvidencePack(BaseModel):
    """Serializable evidence contract shared by research and future agents."""

    company: str
    symbol: str
    horizon: str = "medium"
    evidence: list[Evidence] = Field(default_factory=list)
    source_diversity: int = Field(default=0, ge=0)
    primary_source_count: int = Field(default=0, ge=0)
    tier_1_source_count: int = Field(default=0, ge=0)
    fresh_evidence_count: int = Field(default=0, ge=0)
    decision_relevance_average: float = Field(default=0.0, ge=0, le=1)
    quality_score: float = Field(default=0.0, ge=0, le=1)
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

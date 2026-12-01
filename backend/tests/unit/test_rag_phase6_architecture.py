"""Architecture tests for the Phase 6 RAG upgrade."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from app.domain.schemas.rag import (
    CorpusOrigin,
    DocumentType,
    Evidence,
    RAGSearchRequest,
)
from app.domain.schemas.research import NewsArticle
from app.services.rag.chunking import content_hash
from app.services.rag.citations import attach_citations, validate_citation
from app.services.rag.service import RAGService
from app.services.research.entity import resolve_company
from app.services.research.evidence_gate import (
    evaluate_evidence,
)
from app.services.research.evidence_quality import (
    assess_content_quality,
    decision_relevance,
)
from app.services.research.orchestrator import ResearchOrchestrator


def make_evidence(
    *,
    title: str,
    content: str,
    source: str,
    entity: float = 0.95,
    tier: int = 2,
    primary: bool = False,
    decision: float = 0.7,
    content_hash_value: str | None = None,
    corpus_origin: str = CorpusOrigin.PERSISTENT,
    canonical_url: str | None = "https://www.reuters.com/article",
    discovery_url: str | None = None,
) -> Evidence:
    return Evidence(
        document_id=f"doc-{title}",
        chunk_id=f"chunk-{title}",
        content=content,
        title=title,
        source=source,
        canonical_source=source,
        canonical_url=canonical_url,
        discovery_url=discovery_url,
        document_type=DocumentType.NEWS,
        retrieval_score=0.8,
        rerank_score=0.7,
        rank=1,
        source_tier=tier,
        source_primary=primary,
        freshness_score=0.8,
        decision_relevance_score=decision,
        content_quality_score=0.8,
        content_quality_status="SUBSTANTIVE",
        content_hash=content_hash_value,
        corpus_origin=corpus_origin,
        metadata={
            "entity_relevance_score": entity,
            "decision_relevance_score": decision,
        },
    )


def test_content_quality_penalises_headline_only_documents() -> None:
    headline = assess_content_quality(
        title="Reliance Industries Substantial Acquisition of Shares",
        content="Reliance Industries Substantial Acquisition of Shares",
        document_type="NEWS",
    )
    full_article = assess_content_quality(
        title="Reliance Industries Q1 FY27 results",
        content=(
            "Reliance Industries Limited reported quarterly revenue growth of "
            "9 percent, expanded retail margins and stable Jio subscriber "
            "additions. Management guidance points to higher capital "
            "expenditure next quarter while free cash flow improved. The "
            "company also disclosed debt reduction, a higher dividend and "
            "continued investment across its energy, retail and digital "
            "businesses, which analysts said supports the medium-term outlook."
        ),
        document_type="FILING",
    )
    assert headline.status == "TITLE_ONLY"
    assert full_article.is_substantive
    assert full_article.score > headline.score


def test_low_content_quality_reduces_decision_relevance() -> None:
    strong = decision_relevance(
        title="Reliance earnings",
        content="Revenue, profit and guidance improved.",
        document_type="FILING",
        published_at=datetime.now(UTC),
        content_quality_score=0.95,
    )
    weak = decision_relevance(
        title="Reliance earnings",
        content="Revenue, profit and guidance improved.",
        document_type="FILING",
        published_at=datetime.now(UTC),
        content_quality_score=0.1,
    )
    assert strong > weak


def test_corpus_origin_filter_is_applied_to_search() -> None:
    query_filter = RAGService._build_filter(
        RAGSearchRequest(
            query="Reliance earnings",
            corpus_origins=[CorpusOrigin.PERSISTENT],
        )
    )
    assert query_filter is not None
    assert {
        "key": "corpus_origin",
        "match": {"any": [CorpusOrigin.PERSISTENT]},
    } in query_filter["must"]


def test_citations_reject_discovery_urls() -> None:
    discovery = make_evidence(
        title="Headline",
        content="Some content",
        source="Google News",
        canonical_url=None,
        discovery_url="https://news.google.com/rss/articles/x",
    )
    _, citations = attach_citations([discovery])
    assert citations[0].valid is False
    assert "missing_canonical_url" in citations[0].validation_errors

    publisher = make_evidence(
        title="Headline",
        content="Some content",
        source="Reuters",
    )
    cited, valid = attach_citations([publisher])
    assert valid[0].valid is True
    assert cited[0].citation_id == "[1]"


def test_validate_citation_flags_empty_fields() -> None:
    from app.domain.schemas.rag import Citation

    citation = validate_citation(
        Citation(
            citation_id="[1]",
            document_id="d",
            chunk_id="c",
            title="",
            canonical_source="",
            canonical_url="",
            document_type=DocumentType.NEWS,
            excerpt="",
        )
    )
    assert not citation.valid
    assert "missing_title" in citation.validation_errors


def test_evidence_gate_reports_partial_and_strong_states() -> None:
    partial = [
        make_evidence(
            title=f"T{i}",
            content="Reliance update",
            source=f"Source{i}",
            tier=1,
            primary=True,
            decision=0.05,
        )
        for i in range(3)
    ]
    result = evaluate_evidence(partial)
    assert result.status == "PARTIAL_EVIDENCE"
    assert not result.passed
    assert "low_decision_relevance" in result.reasons

    strong = [
        make_evidence(
            title=f"T{i}",
            content="Reliance update",
            source=f"Source{i}",
            primary=i < 2,
            tier=1 if i < 2 else 2,
        )
        for i in range(5)
    ]
    strong_result = evaluate_evidence(strong)
    assert strong_result.status == "STRONG_EVIDENCE"
    assert strong_result.passed


def test_gate_skips_content_quality_when_unknown() -> None:
    legacy = make_evidence(title="T", content="c", source="Reuters")
    legacy = legacy.model_copy(
        update={"content_quality_status": "UNKNOWN", "content_quality_score": 0.0}
    )
    result = evaluate_evidence([legacy])
    assert "low_content_quality" not in result.reasons


def test_fuse_prefers_persistent_and_deduplicates_by_content_hash() -> None:
    persistent = make_evidence(
        title="Persistent",
        content="same story",
        source="BSE",
        content_hash_value="hash-1",
        corpus_origin=CorpusOrigin.PERSISTENT,
    )
    fresh = make_evidence(
        title="Fresh mirror",
        content="same story",
        source="Google News",
        content_hash_value="hash-1",
        corpus_origin=CorpusOrigin.FRESH_NEWS,
    )
    fused = ResearchOrchestrator._fuse_evidence([persistent], [fresh], limit=5)
    assert len(fused) == 1
    assert fused[0].corpus_origin == CorpusOrigin.PERSISTENT


def test_build_fresh_evidence_marks_origin_and_quality() -> None:
    identity = resolve_company("RELIANCE.NS")
    article = NewsArticle(
        id="fresh-1",
        title="Reliance Industries quarterly results",
        content="Revenue and profit detail with guidance and Jio commentary.",
        source="Reuters",
        source_url="https://www.reuters.com/article",
        canonical_url="https://www.reuters.com/article",
        symbol="RELIANCE.NS",
        company="Reliance Industries Limited",
        retrieved_at=datetime.now(UTC),
        published_at=datetime.now(UTC),
        metadata={"event_cluster_id": "cluster-1", "corroboration_count": 2},
    )
    evidence = RAGService.build_fresh_evidence(
        articles=[article],
        identity=identity,
        query="Reliance Industries earnings",
        region="IN",
        horizon="medium",
    )
    assert evidence[0].corpus_origin == CorpusOrigin.FRESH_NEWS
    assert evidence[0].content_quality_status in {"SUBSTANTIVE", "SNIPPET_ONLY"}
    assert evidence[0].content_hash == content_hash(article.content)


class _FakeEmbedding:
    model_name = "fake"
    device = "cpu"
    dimension = 3

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]


class _FakeReranker:
    model_name = "fake"
    device = "cpu"

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [0.5 for _ in documents]


class _ExistingStore:
    collection = "test"

    def __init__(self, document_id: str, stored_hash: str) -> None:
        self.document_id = document_id
        self.stored_hash = stored_hash
        self.upserted: list[dict[str, Any]] = []

    async def scroll(
        self,
        *,
        query_filter: dict[str, Any] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": "existing",
                "payload": {
                    "document_id": self.document_id,
                    "content_hash": self.stored_hash,
                },
            }
        ]

    async def ensure_collection(self, dimension: int) -> None:
        return None

    async def upsert(self, points: list[dict[str, Any]]) -> None:
        self.upserted.extend(points)


@pytest.mark.asyncio
async def test_incremental_ingest_skips_unchanged_content() -> None:
    from app.domain.schemas.rag import RAGDocument

    content = "Reliance Industries Limited reported stable quarterly earnings."
    store = _ExistingStore("doc-1", content_hash(content))
    service = RAGService(
        vector_store=store,  # type: ignore[arg-type]
        embedding_provider=_FakeEmbedding(),  # type: ignore[arg-type]
        reranker_provider=_FakeReranker(),  # type: ignore[arg-type]
        chunk_size=100,
        chunk_overlap=10,
    )
    response = await service.ingest(
        RAGDocument(
            document_id="doc-1",
            title="Reliance earnings",
            source="Reuters",
            content=content,
        )
    )
    assert response.status == "SKIPPED"
    assert store.upserted == []

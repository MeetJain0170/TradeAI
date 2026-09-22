"""Runtime-oriented RAG service contract tests."""

from __future__ import annotations

from typing import Any

import pytest
from app.domain.schemas.rag import RAGSearchRequest
from app.services.rag.service import RAGService


class FakeEmbedding:
    model_name = "test-embedding"
    device = "cpu"
    dimension = 3

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1, 0.2, 0.3] for _ in texts]


class FakeReranker:
    model_name = "test-reranker"
    device = "cpu"

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [0.9 for _ in documents]


class FakeStore:
    collection = "test"

    def __init__(self, *, status: str = "READY") -> None:
        self.status = status

    async def validate(self, expected_dimension: int) -> dict[str, Any]:
        return {
            "status": self.status,
            "qdrant_reachable": True,
            "collection_exists": self.status != "COLLECTION_MISSING",
            "actual_dimension": expected_dimension,
            "expected_dimension": expected_dimension,
            "vector_count": 1,
            "missing_payload_indexes": [],
            "errors": [],
        }

    async def search(
        self,
        vector: list[float],
        *,
        limit: int,
        score_threshold: float | None = None,
        query_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": "chunk-1",
                "score": 0.92,
                "payload": {
                    "document_id": "doc-1",
                    "chunk_id": "chunk-1",
                    "title": "Reliance earnings",
                    "content": "Reliance Industries earnings revenue growth.",
                    "source": "Reuters",
                    "source_url": "https://www.reuters.com/example",
                    "document_type": "NEWS",
                    "symbol": "RELIANCE.NS",
                    "company": "Reliance Industries Limited",
                    "published_at": "2026-09-08T08:00:00+00:00",
                    "retrieved_at": "2026-09-08T08:01:00+00:00",
                    "region": "IN",
                    "source_quality": 0.96,
                    "source_tier": 2,
                    "source_primary": False,
                    "corroboration_count": 1,
                    "entity_relevance_score": 0.0,
                }
            }
        ]

    async def scroll(
        self,
        *,
        query_filter: dict[str, Any] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return []


@pytest.mark.asyncio
async def test_search_returns_evidence_and_diagnostics() -> None:
    service = RAGService(
        vector_store=FakeStore(),
        embedding_provider=FakeEmbedding(),
        reranker_provider=FakeReranker(),
        chunk_size=100,
        chunk_overlap=10,
    )

    result = await service.search(
        RAGSearchRequest(
            query="Reliance earnings revenue",
            symbol="RELIANCE.NS",
            top_k=10,
            top_n=1,
        )
    )

    assert result.retrieval_status == "SUCCESS"
    assert len(result.evidence) == 1
    assert result.diagnostics["candidate_count"] == 1
    assert result.evidence[0].source == "Reuters"


@pytest.mark.asyncio
async def test_search_fails_closed_on_dimension_mismatch() -> None:
    service = RAGService(
        vector_store=FakeStore(status="DIMENSION_MISMATCH"),
        embedding_provider=FakeEmbedding(),
        reranker_provider=FakeReranker(),
        chunk_size=100,
        chunk_overlap=10,
    )

    result = await service.search(
        RAGSearchRequest(query="Reliance earnings", symbol="RELIANCE.NS")
    )

    assert result.retrieval_status == "FAILED"
    assert result.diagnostics["status"] == "DIMENSION_MISMATCH"
    assert result.evidence == []

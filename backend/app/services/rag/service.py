"""Phase 6 RAG orchestration service."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from app.domain.schemas.rag import (
    Evidence,
    RAGDocument,
    RAGIngestResponse,
    RAGSearchRequest,
    RAGSearchResponse,
)
from app.services.rag.chunking import chunk_document, document_id_for
from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.vector_store.qdrant import QdrantVectorStore


class RAGService:
    """Coordinates chunking, embeddings, vector retrieval and reranking."""

    def __init__(
        self,
        *,
        vector_store: QdrantVectorStore,
        embedding_provider: BGEEmbeddingProvider,
        reranker_provider: BGERerankerProvider,
        chunk_size: int,
        chunk_overlap: int,
    ) -> None:
        self.vector_store = vector_store
        self.embedding_provider = embedding_provider
        self.reranker_provider = reranker_provider
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    async def ingest(self, document: RAGDocument) -> RAGIngestResponse:
        if document.retrieved_at is None:
            document = document.model_copy(
                update={"retrieved_at": datetime.now(timezone.utc)}
            )
        chunks = chunk_document(
            document,
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
        )
        vectors = await asyncio.to_thread(
            self.embedding_provider.embed,
            [chunk.content for chunk in chunks],
        )
        dimension = len(vectors[0]) if vectors else self.embedding_provider.dimension
        await self.vector_store.ensure_collection(dimension)
        points = [
            {
                "id": chunk.chunk_id,
                "vector": vector,
                "payload": {
                    "document_id": chunk.document_id,
                    "chunk_id": chunk.chunk_id,
                    "title": chunk.title,
                    "content": chunk.content,
                    **chunk.metadata,
                },
            }
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        await self.vector_store.upsert(points)
        return RAGIngestResponse(
            document_id=document_id_for(document),
            chunks_ingested=len(chunks),
            embedding_dimension=dimension,
            collection=self.vector_store.collection,
        )

    @staticmethod
    def _build_filter(request: RAGSearchRequest) -> dict[str, Any] | None:
        must: list[dict[str, Any]] = []
        if request.symbol:
            must.append({"key": "symbol", "match": {"value": request.symbol}})
        if request.source:
            must.append({"key": "source", "match": {"value": request.source}})
        if request.document_type:
            must.append(
                {
                    "key": "document_type",
                    "match": {"value": request.document_type.value},
                }
            )
        if request.published_after or request.published_before:
            range_filter: dict[str, str] = {}
            if request.published_after:
                range_filter["gte"] = request.published_after.isoformat()
            if request.published_before:
                range_filter["lte"] = request.published_before.isoformat()
            must.append({"key": "published_at", "range": range_filter})
        return {"must": must} if must else None

    @staticmethod
    def _evidence_from_payload(
        result: dict[str, Any],
        *,
        rank: int,
    ) -> Evidence:
        payload = result.get("payload") or {}
        document_type = payload.get("document_type", "OTHER")
        return Evidence(
            document_id=str(payload.get("document_id", "")),
            chunk_id=str(payload.get("chunk_id", result.get("id", ""))),
            content=str(payload.get("content", "")),
            title=str(payload.get("title", "")),
            source=str(payload.get("source", "")),
            source_url=payload.get("source_url"),
            document_type=document_type,
            symbol=payload.get("symbol"),
            published_at=payload.get("published_at"),
            retrieved_at=payload.get("retrieved_at"),
            retrieval_score=float(result.get("score", 0.0)),
            rank=rank,
            metadata=payload,
        )

    async def search(self, request: RAGSearchRequest) -> RAGSearchResponse:
        query_vector = await asyncio.to_thread(
            self.embedding_provider.embed,
            [request.query],
        )
        results = await self.vector_store.search(
            query_vector[0],
            limit=request.top_k,
            score_threshold=request.score_threshold,
            query_filter=self._build_filter(request),
        )
        if not results:
            return RAGSearchResponse(
                query=request.query,
                candidates=0,
                evidence=[],
                collection=self.vector_store.collection,
            )

        candidates = [
            self._evidence_from_payload(result, rank=index + 1)
            for index, result in enumerate(results)
        ]
        rerank_scores = await asyncio.to_thread(
            self.reranker_provider.rerank,
            request.query,
            [candidate.content for candidate in candidates],
        )
        ranked = sorted(
            zip(candidates, rerank_scores, strict=True),
            key=lambda item: item[1],
            reverse=True,
        )[: request.top_n]
        evidence = [
            candidate.model_copy(
                update={"rerank_score": score, "rank": index + 1}
            )
            for index, (candidate, score) in enumerate(ranked)
        ]
        return RAGSearchResponse(
            query=request.query,
            candidates=len(candidates),
            evidence=evidence,
            collection=self.vector_store.collection,
        )

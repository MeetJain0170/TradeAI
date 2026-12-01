"""LangChain retrievers wrapping TradeAI's semantic, lexical, and entity channels."""

from __future__ import annotations

import asyncio
from typing import Any

from langchain_core.callbacks import (
    AsyncCallbackManagerForRetrieverRun,
    CallbackManagerForRetrieverRun,
)
from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import ConfigDict, Field

from app.domain.schemas.rag import Evidence, RAGSearchRequest
from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.langchain.bge_embedding_wrapper import BGELangChainEmbeddings
from app.services.rag.langchain.bge_reranker_wrapper import BGEReranker
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.service import RAGService
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from app.services.research.entity import resolve_company


def evidence_to_document(item: Evidence, *, channel: str = "hybrid") -> Document:
    """Convert a domain ``Evidence`` item into a LangChain ``Document``."""
    metadata = {
        **dict(item.metadata or {}),
        "document_id": item.document_id,
        "chunk_id": item.chunk_id,
        "title": item.title,
        "source": item.source,
        "source_url": item.source_url,
        "canonical_source": item.canonical_source,
        "canonical_url": item.canonical_url,
        "discovery_url": item.discovery_url,
        "document_type": getattr(item.document_type, "value", item.document_type),
        "symbol": item.symbol,
        "published_at": item.published_at.isoformat() if item.published_at else None,
        "retrieved_at": item.retrieved_at.isoformat() if item.retrieved_at else None,
        "retrieval_score": item.retrieval_score,
        "rerank_score": item.rerank_score,
        "raw_rerank_score": item.raw_rerank_score,
        "final_evidence_score": item.final_evidence_score,
        "source_quality": item.source_quality,
        "source_tier": item.source_tier,
        "source_primary": item.source_primary,
        "corroboration_count": item.corroboration_count,
        "freshness_score": item.freshness_score,
        "entity_relevance_score": item.entity_relevance_score,
        "decision_relevance_score": item.decision_relevance_score,
        "content_quality_score": item.content_quality_score,
        "content_quality_status": item.content_quality_status,
        "content_hash": item.content_hash,
        "corpus_origin": item.corpus_origin,
        "event_cluster_id": item.event_cluster_id,
        "retrieval_channel": channel,
    }
    return Document(page_content=item.content, metadata=metadata)


class SemanticRetriever(BaseRetriever):
    """LangChain ``BaseRetriever`` executing dense BGE-M3 Qdrant search."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    qdrant_client: QdrantVectorStore = Field()
    embedding_provider: Any = Field()
    symbol: str | None = Field(default=None)
    region: str | None = Field(default=None)
    corpus_origin: str | None = Field(default="persistent")
    k: int = Field(default=20)
    score_threshold: float | None = Field(default=None)

    def _embed_query(self, query: str) -> list[float]:
        if hasattr(self.embedding_provider, "embed_query"):
            return list(self.embedding_provider.embed_query(query))
        return list(self.embedding_provider.embed([query])[0])

    async def _aget_relevant_documents(
        self,
        query: str,
        *,
        run_manager: AsyncCallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        symbol = kwargs.get("symbol", self.symbol)
        region = kwargs.get("region", self.region)
        query_filter = RAGService._build_filter(
            RAGSearchRequest(
                query=query,
                symbol=symbol,
                region=region,
                corpus_origin=self.corpus_origin,
                top_k=self.k,
                top_n=min(self.k, 10),
            )
        )
        vector = await asyncio.to_thread(self._embed_query, query)
        results = await self.qdrant_client.search(
            vector=vector,
            limit=self.k,
            score_threshold=self.score_threshold,
            query_filter=query_filter,
        )
        docs: list[Document] = []
        for point in results:
            payload = dict(point.get("payload") or {})
            docs.append(
                Document(
                    page_content=str(payload.get("content") or ""),
                    metadata={
                        **payload,
                        "id": point.get("id"),
                        "retrieval_score": float(point.get("score", 0.0) or 0.0),
                        "retrieval_channel": "semantic",
                    },
                )
            )
        return docs

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        return asyncio.run(
            self._aget_relevant_documents(
                query,
                run_manager=AsyncCallbackManagerForRetrieverRun.get_noop_manager(),
                **kwargs,
            )
        )


class EntityRetriever(BaseRetriever):
    """LangChain ``BaseRetriever`` querying Qdrant by canonical company ID."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    qdrant_client: QdrantVectorStore = Field()
    embedding_provider: Any = Field()
    symbol: str = Field()
    k: int = Field(default=20)
    score_threshold: float | None = Field(default=None)

    def _embed_query(self, query: str) -> list[float]:
        if hasattr(self.embedding_provider, "embed_query"):
            return list(self.embedding_provider.embed_query(query))
        return list(self.embedding_provider.embed([query])[0])

    async def _aget_relevant_documents(
        self,
        query: str,
        *,
        run_manager: AsyncCallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        symbol = str(kwargs.get("symbol") or self.symbol)
        if not symbol:
            return []
        identity = resolve_company(symbol)
        entity_filter = {
            "must": [
                {
                    "key": "canonical_company_id",
                    "match": {"value": identity.ticker},
                }
            ]
        }
        vector = await asyncio.to_thread(self._embed_query, query)
        results = await self.qdrant_client.search(
            vector=vector,
            limit=self.k,
            score_threshold=self.score_threshold,
            query_filter=entity_filter,
        )
        return [
            Document(
                page_content=str((point.get("payload") or {}).get("content") or ""),
                metadata={
                    **dict(point.get("payload") or {}),
                    "id": point.get("id"),
                    "retrieval_score": float(point.get("score", 0.0) or 0.0),
                    "retrieval_channel": "entity",
                },
            )
            for point in results
        ]

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        return asyncio.run(
            self._aget_relevant_documents(
                query,
                run_manager=AsyncCallbackManagerForRetrieverRun.get_noop_manager(),
                **kwargs,
            )
        )


class LexicalRetriever(BaseRetriever):
    """LangChain ``BaseRetriever`` performing bounded lexical overlap retrieval."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    qdrant_client: QdrantVectorStore = Field()
    symbol: str | None = Field(default=None)
    k: int = Field(default=20)
    scan_limit: int = Field(default=200)

    async def _aget_relevant_documents(
        self,
        query: str,
        *,
        run_manager: AsyncCallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        symbol = kwargs.get("symbol", self.symbol)
        query_filter: dict[str, Any] | None = None
        if symbol:
            identity = resolve_company(str(symbol))
            query_filter = {
                "must": [
                    {
                        "key": "canonical_company_id",
                        "match": {"value": identity.ticker},
                    }
                ]
            }
        points = await self.qdrant_client.scroll(
            query_filter=query_filter,
            limit=self.scan_limit,
        )
        scored: list[tuple[float, dict[str, Any]]] = []
        for point in points:
            payload = dict(point.get("payload") or {})
            overlap = RAGService._lexical_overlap(
                query,
                f"{payload.get('title', '')} {payload.get('content', '')}",
            )
            if overlap > 0:
                scored.append((overlap, point))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            Document(
                page_content=str((point.get("payload") or {}).get("content") or ""),
                metadata={
                    **dict(point.get("payload") or {}),
                    "id": point.get("id"),
                    "retrieval_score": float(overlap),
                    "retrieval_channel": "lexical",
                },
            )
            for overlap, point in scored[: self.k]
        ]

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        return asyncio.run(
            self._aget_relevant_documents(
                query,
                run_manager=AsyncCallbackManagerForRetrieverRun.get_noop_manager(),
                **kwargs,
            )
        )


class TradeAIHybridRetriever(BaseRetriever):
    """LangChain ``BaseRetriever`` delegating to the production ``RAGService``."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    rag_service: RAGService = Field()
    symbol: str | None = Field(default=None)
    region: str | None = Field(default=None)
    corpus_origins: list[str] | None = Field(default=None)
    k: int = Field(default=20)
    top_n: int = Field(default=8)
    score_threshold: float | None = Field(default=None)
    rerank: bool = Field(default=True)
    freshness_days: int | None = Field(default=365)
    horizon: str = Field(default="medium")
    last_diagnostics: dict[str, Any] = Field(default_factory=dict)

    async def asearch_evidence(
        self,
        requests: list[RAGSearchRequest],
    ) -> list[Any]:
        """Batch-retrieve via the underlying ``RAGService`` without duplication."""
        return await self.rag_service.search_many(requests)

    async def _aget_relevant_documents(
        self,
        query: str,
        *,
        run_manager: AsyncCallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        request = RAGSearchRequest(
            query=query,
            symbol=kwargs.get("symbol", self.symbol),
            region=kwargs.get("region", self.region),
            corpus_origins=kwargs.get("corpus_origins", self.corpus_origins),
            top_k=int(kwargs.get("k", self.k)),
            top_n=int(kwargs.get("top_n", self.top_n)),
            score_threshold=kwargs.get("score_threshold", self.score_threshold),
            rerank=bool(kwargs.get("rerank", self.rerank)),
            freshness_days=kwargs.get("freshness_days", self.freshness_days),
            horizon=str(kwargs.get("horizon", self.horizon)),
        )
        response = await self.rag_service.search(request)
        self.last_diagnostics = dict(response.diagnostics)
        return [evidence_to_document(item, channel="hybrid") for item in response.evidence]

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: CallbackManagerForRetrieverRun,
        **kwargs: Any,
    ) -> list[Document]:
        del run_manager
        return asyncio.run(
            self._aget_relevant_documents(
                query,
                run_manager=AsyncCallbackManagerForRetrieverRun.get_noop_manager(),
                **kwargs,
            )
        )


def create_tradeai_hybrid_retriever(
    qdrant_client: QdrantVectorStore,
    embedding_provider: BGEEmbeddingProvider | BGELangChainEmbeddings,
    reranker_provider: BGERerankerProvider | BGEReranker,
    k: int = 20,
    top_n: int = 8,
    score_threshold: float | None = None,
    rerank: bool = True,
    freshness_days: int = 365,
    horizon: str = "medium",
    *,
    rag_service: RAGService | None = None,
    chunk_size: int = 350,
    chunk_overlap: int = 50,
) -> TradeAIHybridRetriever:
    """Factory wiring a ``TradeAIHybridRetriever`` to the shared ``RAGService``."""
    raw_emb = (
        embedding_provider.provider
        if isinstance(embedding_provider, BGELangChainEmbeddings)
        else embedding_provider
    )
    raw_rerank = (
        reranker_provider.provider
        if isinstance(reranker_provider, BGEReranker)
        else reranker_provider
    )
    service = rag_service or RAGService(
        vector_store=qdrant_client,
        embedding_provider=raw_emb,
        reranker_provider=raw_rerank,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return TradeAIHybridRetriever(
        rag_service=service,
        k=k,
        top_n=top_n,
        score_threshold=score_threshold,
        rerank=rerank,
        freshness_days=freshness_days,
        horizon=horizon,
    )


__all__ = [
    "EntityRetriever",
    "LexicalRetriever",
    "SemanticRetriever",
    "TradeAIHybridRetriever",
    "create_tradeai_hybrid_retriever",
    "evidence_to_document",
]

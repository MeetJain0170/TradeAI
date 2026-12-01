"""LangChain VectorStore adapter over TradeAI's async Qdrant REST client."""

from __future__ import annotations

import asyncio
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import VectorStore

from app.services.rag.vector_store.qdrant import QdrantVectorStore


class QdrantLangChainVectorStore(VectorStore):
    """LangChain ``VectorStore`` wrapper preserving ``QdrantVectorStore``."""

    def __init__(
        self,
        client: QdrantVectorStore,
        embedding: Embeddings,
        text_field: str = "content",
    ) -> None:
        self._client = client
        self._embedding = embedding
        self._text_field = text_field

    @property
    def embeddings(self) -> Embeddings:
        return self._embedding

    def _to_document(self, result: dict[str, Any]) -> tuple[Document, float]:
        payload = dict(result.get("payload") or {})
        page_content = str(
            payload.get(self._text_field)
            or payload.get("content")
            or payload.get("page_content")
            or ""
        )
        metadata = {k: v for k, v in payload.items() if k != self._text_field}
        score = float(result.get("score", 0.0) or 0.0)
        metadata["score"] = score
        metadata["retrieval_score"] = score
        if "id" in result:
            metadata["id"] = result["id"]
        return Document(page_content=page_content, metadata=metadata), score

    async def asimilarity_search_with_score(
        self,
        query: str,
        k: int = 4,
        filter: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> list[tuple[Document, float]]:
        query_embedding = await asyncio.to_thread(self._embedding.embed_query, query)
        results = await self._client.search(
            vector=query_embedding,
            limit=k,
            score_threshold=kwargs.get("score_threshold"),
            query_filter=filter,
        )
        return [self._to_document(result) for result in results]

    async def asimilarity_search(
        self,
        query: str,
        k: int = 4,
        filter: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> list[Document]:
        pairs = await self.asimilarity_search_with_score(
            query, k=k, filter=filter, **kwargs
        )
        return [doc for doc, _score in pairs]

    def similarity_search_with_score(
        self,
        query: str,
        k: int = 4,
        filter: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> list[tuple[Document, float]]:
        return asyncio.run(
            self.asimilarity_search_with_score(query, k=k, filter=filter, **kwargs)
        )

    def similarity_search(
        self,
        query: str,
        k: int = 4,
        filter: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> list[Document]:
        return asyncio.run(
            self.asimilarity_search(query, k=k, filter=filter, **kwargs)
        )

    @classmethod
    def from_texts(
        cls,
        texts: list[str],
        embedding: Embeddings,
        metadatas: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> QdrantLangChainVectorStore:
        raise NotImplementedError(
            "Use LangChainIngestionPipeline / RAGService.ingest_many for writes."
        )


def create_qdrant_langchain_vector_store(
    qdrant_client: QdrantVectorStore,
    embedding: Embeddings,
    text_field: str = "content",
) -> QdrantLangChainVectorStore:
    """Create a ``QdrantLangChainVectorStore`` wrapping ``qdrant_client``."""
    return QdrantLangChainVectorStore(
        client=qdrant_client,
        embedding=embedding,
        text_field=text_field,
    )

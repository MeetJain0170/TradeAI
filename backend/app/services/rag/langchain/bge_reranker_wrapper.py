"""LangChain Runnable wrapper for TradeAI's BGE cross-encoder reranker."""

from __future__ import annotations

import asyncio
from typing import Any

from langchain_core.documents import Document
from langchain_core.runnables import Runnable, RunnableConfig

from app.services.rag.reranking.bge import BGERerankerProvider


class BGEReranker(Runnable[dict[str, Any], list[Document]]):
    """LangChain ``Runnable`` adapter backed by an injected ``BGERerankerProvider``."""

    def __init__(self, provider: BGERerankerProvider | None = None) -> None:
        self._provider = provider
        if provider is not None:
            self.model_name = provider.model_name
            self.device = provider.device
        else:
            self.model_name = "BAAI/bge-reranker-v2-m3"
            self.device = "cpu"

    @property
    def provider(self) -> BGERerankerProvider:
        if self._provider is None:
            from config.settings import get_settings

            settings = get_settings()
            self._provider = BGERerankerProvider(
                model_name=settings.RAG_RERANKER_MODEL,
                device=settings.RAG_RERANKER_DEVICE,
                batch_size=settings.RAG_RERANKER_BATCH_SIZE,
                max_length=settings.RAG_RERANKER_MAX_LENGTH,
                document_chars=settings.RAG_RERANK_DOCUMENT_CHARS,
                cache_size=4_096,
            )
            self.model_name = self._provider.model_name
            self.device = self._provider.device
        return self._provider

    def invoke(
        self,
        input: dict[str, Any],
        config: RunnableConfig | None = None,
        **kwargs: Any,
    ) -> list[Document]:
        """Rerank LangChain ``Document`` objects and store ``rerank_score`` metadata."""
        del config, kwargs
        query = str(input.get("query") or "")
        documents: list[Document] = list(input.get("documents") or [])
        if not query or not documents:
            return documents

        scores = self.provider.rerank(query, [doc.page_content for doc in documents])
        scored: list[tuple[Document, float]] = []
        for doc, score in zip(documents, scores, strict=False):
            updated = Document(
                page_content=doc.page_content,
                metadata={
                    **doc.metadata,
                    "rerank_score": float(score),
                    "raw_rerank_score": float(score),
                },
            )
            scored.append((updated, float(score)))
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return [doc for doc, _score in scored]

    async def ainvoke(
        self,
        input: dict[str, Any],
        config: RunnableConfig | None = None,
        **kwargs: Any,
    ) -> list[Document]:
        del kwargs
        return await asyncio.to_thread(self.invoke, input, config)


def create_bge_langchain_reranker(
    provider: BGERerankerProvider | None = None,
) -> BGEReranker:
    """Create a ``BGEReranker`` adapter reusing ``provider`` if given."""
    return BGEReranker(provider=provider)

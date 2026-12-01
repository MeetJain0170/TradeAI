"""LangChain Embeddings wrapper for TradeAI's process-scoped BGE-M3 provider."""

from __future__ import annotations

import asyncio

from langchain_core.embeddings import Embeddings

from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider


class BGELangChainEmbeddings(Embeddings):
    """LangChain ``Embeddings`` adapter backed by an injected ``BGEEmbeddingProvider``."""

    def __init__(self, provider: BGEEmbeddingProvider | None = None) -> None:
        self._provider = provider
        if provider is not None:
            self.model_name = provider.model_name
            self.device = provider.device
        else:
            self.model_name = "BAAI/bge-m3"
            self.device = "cpu"

    @property
    def provider(self) -> BGEEmbeddingProvider:
        if self._provider is None:
            from config.settings import get_settings

            settings = get_settings()
            self._provider = BGEEmbeddingProvider(
                model_name=settings.RAG_EMBEDDING_MODEL,
                device=settings.RAG_EMBEDDING_DEVICE,
                batch_size=settings.RAG_EMBEDDING_BATCH_SIZE,
                cache_size=settings.RAG_EMBEDDING_CACHE_SIZE,
            )
            self.model_name = self._provider.model_name
            self.device = self._provider.device
        return self._provider

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of documents via the shared BGE-M3 runtime."""
        return self.provider.embed(texts)

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string via the shared BGE-M3 runtime."""
        embeddings = self.provider.embed([text])
        return embeddings[0] if embeddings else []

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        return await asyncio.to_thread(self.embed_documents, texts)

    async def aembed_query(self, text: str) -> list[float]:
        return await asyncio.to_thread(self.embed_query, text)


def create_bge_langchain_embeddings(
    provider: BGEEmbeddingProvider | None = None,
) -> BGELangChainEmbeddings:
    """Create a ``BGELangChainEmbeddings`` adapter reusing ``provider`` if given."""
    return BGELangChainEmbeddings(provider=provider)

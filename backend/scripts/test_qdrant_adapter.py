"""Smoke test for the TradeAI Qdrant adapter."""

from __future__ import annotations

import asyncio

from app.services.rag.vector_store.qdrant import QdrantVectorStore
from config.settings import get_settings


async def main() -> None:
    settings = get_settings()

    store = QdrantVectorStore(
        base_url=settings.VECTOR_DB_URL,
        collection=settings.RAG_COLLECTION,
        timeout=settings.VECTOR_DB_TIMEOUT,
    )

    await store.ensure_collection(1024)

    await store.upsert(
        [
            {
                "id": (
                    "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                    "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
                ),
                "vector": [0.0] * 1024,
                "payload": {
                    "document_id": "adapter-test",
                    "chunk_id": "sha256-adapter-test",
                    "symbol": "RELIANCE.NS",
                    "source": "adapter-test",
                    "document_type": "RESEARCH",
                    "content": "TradeAI Qdrant adapter test",
                },
            }
        ]
    )

    print("ADAPTER UPSERT: OK")


if __name__ == "__main__":
    asyncio.run(main())
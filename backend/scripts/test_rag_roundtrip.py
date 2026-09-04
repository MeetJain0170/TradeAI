"""End-to-end local RAG smoke test."""

from __future__ import annotations

import asyncio

from app.services.rag.embeddings import BGEEmbeddingProvider
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from config.settings import get_settings


async def main() -> None:
    settings = get_settings()

    embedding_provider = BGEEmbeddingProvider(
        settings.RAG_EMBEDDING_MODEL,
        settings.RAG_EMBEDDING_DEVICE,
        settings.RAG_EMBEDDING_BATCH_SIZE,
    )

    vector_store = QdrantVectorStore(
        base_url=settings.VECTOR_DB_URL,
        collection=settings.RAG_COLLECTION,
        timeout=settings.VECTOR_DB_TIMEOUT,
    )

    text = "TradeAI RAG retrieval round trip test."

    vector = embedding_provider.embed([text])[0]

    await vector_store.upsert(
        [
            {
                "id": (
                    "bbbbbbbbbbbbbbbb"
                    "bbbbbbbbbbbbbbbb"
                    "bbbbbbbbbbbbbbbb"
                    "bbbbbbbbbbbbbbbb"
                ),
                "vector": vector,
                "payload": {
                    "document_id": "roundtrip-test",
                    "chunk_id": "roundtrip-chunk",
                    "symbol": "RELIANCE.NS",
                    "source": "roundtrip-test",
                    "document_type": "RESEARCH",
                    "content": text,
                },
            }
        ]
    )

    results = await vector_store.search(
        vector,
        limit=5,
    )

    print(f"RESULT COUNT: {len(results)}")

    for result in results:
        print(
            "RESULT:",
            {
                "id": result.get("id"),
                "score": result.get("score"),
                "payload": result.get("payload"),
            },
        )


if __name__ == "__main__":
    asyncio.run(main())
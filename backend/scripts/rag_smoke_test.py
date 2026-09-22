"""End-to-end local RAG smoke test.

Run from backend after Qdrant is healthy:

    uv run python scripts/rag_smoke_test.py

This uses a dedicated smoke-test collection so it does not mutate the
production TradeAI knowledge collection.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from app.domain.schemas.rag import DocumentType, RAGDocument, RAGSearchRequest
from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.service import RAGService
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from config.settings import get_settings


async def main() -> None:
    settings = get_settings()
    store = QdrantVectorStore(
        settings.VECTOR_DB_URL,
        f"{settings.RAG_COLLECTION}_smoke",
        settings.RAG_QDRANT_TIMEOUT_SECONDS,
    )
    service = RAGService(
        vector_store=store,
        embedding_provider=BGEEmbeddingProvider(
            settings.RAG_EMBEDDING_MODEL,
            settings.RAG_EMBEDDING_DEVICE,
            settings.RAG_EMBEDDING_BATCH_SIZE,
        ),
        reranker_provider=BGERerankerProvider(
            settings.RAG_RERANKER_MODEL,
            settings.RAG_RERANKER_DEVICE,
            settings.RAG_RERANKER_BATCH_SIZE,
        ),
        chunk_size=settings.RAG_CHUNK_SIZE,
        chunk_overlap=settings.RAG_CHUNK_OVERLAP,
    )

    try:
        document = RAGDocument(
            document_id="tradeai-rag-smoke-reliance-v1",
            title="Reliance Industries earnings smoke test",
            source="Reuters",
            source_url="https://www.reuters.com/",
            document_type=DocumentType.NEWS,
            symbol="RELIANCE.NS",
            company="Reliance Industries Limited",
            corpus_origin="smoke_test",
            content=(
                "Reliance Industries Limited reported its latest earnings. "
                "Revenue growth, profitability, Jio operations and Reliance "
                "Retail performance are being evaluated by investors."
            ),
        )
        ingested = await service.ingest(document)
        result = await service.search(
            RAGSearchRequest(
                query="Reliance Industries earnings revenue growth",
                symbol="RELIANCE.NS",
                top_k=10,
                top_n=3,
            )
        )
        diagnostics = await service.diagnostics()

        print("RAG SMOKE TEST")
        print(f"Ingest: {ingested.status} ({ingested.chunks_ingested} chunks)")
        print(f"Search: {result.retrieval_status}")
        print(f"Candidates: {result.candidates}")
        print(f"Evidence: {len(result.evidence)}")
        print(f"Diagnostics: {diagnostics['status']}")
        if result.evidence:
            print(f"Top source: {result.evidence[0].source}")
            print(f"Top title: {result.evidence[0].title}")
            print("PASS")
            return

        raise RuntimeError(
            f"RAG search returned no evidence. Diagnostics: {result.diagnostics}"
        )
    finally:
        await store.close()


if __name__ == "__main__":
    asyncio.run(main())

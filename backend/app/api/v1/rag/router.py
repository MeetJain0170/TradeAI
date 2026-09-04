"""Phase 6 RAG API endpoints."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from app.api.dependencies import CurrentActiveUserDep
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.rag import (
    RAGIngestRequest,
    RAGIngestResponse,
    RAGSearchRequest,
    RAGSearchResponse,
    RAGStatusResponse,
)
from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.service import RAGService
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from config.settings import get_settings

router = APIRouter(prefix="/rag", tags=["RAG"])


def get_rag_service() -> RAGService:
    settings = get_settings()
    vector_store = QdrantVectorStore(
        settings.VECTOR_DB_URL,
        settings.RAG_COLLECTION,
        settings.RAG_QDRANT_TIMEOUT_SECONDS,
    )
    return RAGService(
        vector_store=vector_store,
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


@router.post("/ingest", response_model=SuccessResponse[RAGIngestResponse])
async def ingest_document(
    request: RAGIngestRequest,
    _user: CurrentActiveUserDep,
) -> SuccessResponse[RAGIngestResponse]:
    result = await get_rag_service().ingest(request.document)
    return success_response(result)


@router.post("/search", response_model=SuccessResponse[RAGSearchResponse])
async def search_knowledge(
    request: RAGSearchRequest,
    _user: CurrentActiveUserDep,
) -> SuccessResponse[RAGSearchResponse]:
    result = await get_rag_service().search(request)
    return success_response(result)


@router.get("/status", response_model=SuccessResponse[RAGStatusResponse])
async def rag_status(
    _user: CurrentActiveUserDep,
) -> SuccessResponse[RAGStatusResponse]:
    """Report RAG infrastructure/model configuration without loading large models."""
    import importlib.util

    settings = get_settings()
    vector_store = QdrantVectorStore(
        settings.VECTOR_DB_URL,
        settings.RAG_COLLECTION,
        settings.RAG_QDRANT_TIMEOUT_SECONDS,
    )
    qdrant_available = await vector_store.health()
    model_runtime_available = (
        importlib.util.find_spec("sentence_transformers") is not None
    )

    return success_response(
        RAGStatusResponse(
            collection=settings.RAG_COLLECTION,
            qdrant_available=qdrant_available,
            embedding_model=settings.RAG_EMBEDDING_MODEL,
            embedding_available=model_runtime_available,
            reranker_model=settings.RAG_RERANKER_MODEL,
            reranker_available=model_runtime_available,
            embedding_dimension=None,
        )
    )

"""RAG API endpoints and infrastructure diagnostics."""

from __future__ import annotations

from config.settings import get_settings
from fastapi import APIRouter

from app.api.dependencies import CurrentActiveUserDep
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.rag import (
    RAGIngestBatchRequest,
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

router = APIRouter(prefix="/rag", tags=["RAG"])


def get_rag_service() -> RAGService:
    settings = get_settings()
    return RAGService(
        vector_store=QdrantVectorStore(
            settings.VECTOR_DB_URL,
            settings.RAG_COLLECTION,
            settings.RAG_QDRANT_TIMEOUT_SECONDS,
        ),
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


async def _close(service: RAGService) -> None:
    await service.vector_store.close()


@router.post("/ingest", response_model=SuccessResponse[RAGIngestResponse])
async def ingest_document(
    request: RAGIngestRequest,
    _user: CurrentActiveUserDep,
) -> SuccessResponse[RAGIngestResponse]:
    service = get_rag_service()
    try:
        result = await service.ingest(request.document)
        return success_response(result)
    finally:
        await _close(service)


@router.post(
    "/ingest/batch",
    response_model=SuccessResponse[list[RAGIngestResponse]],
)
async def ingest_documents(
    request: RAGIngestBatchRequest,
    _user: CurrentActiveUserDep,
) -> SuccessResponse[list[RAGIngestResponse]]:
    service = get_rag_service()
    try:
        result = await service.ingest_many(request.documents)
        return success_response(result)
    finally:
        await _close(service)


@router.post("/search", response_model=SuccessResponse[RAGSearchResponse])
async def search_knowledge(
    request: RAGSearchRequest,
    _user: CurrentActiveUserDep,
) -> SuccessResponse[RAGSearchResponse]:
    service = get_rag_service()
    try:
        result = await service.search(request)
        return success_response(result)
    finally:
        await _close(service)


@router.get("/status", response_model=SuccessResponse[RAGStatusResponse])
async def rag_status(
    _user: CurrentActiveUserDep,
) -> SuccessResponse[RAGStatusResponse]:
    service = get_rag_service()
    settings = get_settings()
    try:
        diagnostics = await service.diagnostics()
        qdrant = diagnostics.get("qdrant", {})
        embedding = diagnostics.get("embedding", {})
        reranker = diagnostics.get("reranker", {})
        missing = list(qdrant.get("missing_payload_indexes", []))
        return success_response(
            RAGStatusResponse(
                collection=settings.RAG_COLLECTION,
                qdrant_available=bool(qdrant.get("qdrant_reachable", False)),
                embedding_model=settings.RAG_EMBEDDING_MODEL,
                embedding_available=embedding.get("status") == "READY",
                reranker_model=settings.RAG_RERANKER_MODEL,
                reranker_available=reranker.get("status") == "READY",
                embedding_dimension=embedding.get("dimension"),
                collection_dimension=qdrant.get("actual_dimension"),
                vector_count=int(qdrant.get("vector_count", 0)),
                collection_exists=bool(qdrant.get("collection_exists", False)),
                payload_indexes_healthy=not missing,
                missing_payload_indexes=missing,
                corpus_status=str(qdrant.get("status", "UNKNOWN")),
                retrieval_status=(
                    "READY"
                    if diagnostics.get("status") in {"READY", "EMPTY_CORPUS"}
                    else "FAILED"
                ),
                diagnostics=diagnostics,
            )
        )
    finally:
        await _close(service)


@router.get("/diagnostics", response_model=SuccessResponse[dict[str, object]])
async def rag_diagnostics(
    _user: CurrentActiveUserDep,
) -> SuccessResponse[dict[str, object]]:
    """Run the full local RAG infrastructure diagnostic."""
    service = get_rag_service()
    try:
        return success_response(await service.diagnostics())
    finally:
        await _close(service)

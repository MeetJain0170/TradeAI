"""Research Intelligence API endpoints."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from app.api.dependencies import CurrentActiveUserDep, MarketDataServiceDep
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.research import NewsRefreshRequest, ResearchAnalysis, ResearchRequest, ResearchStatusResponse
from app.services.llm.ollama import OllamaQwenProvider
from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.service import RAGService
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from app.services.research.dedup import deduplicate
from app.services.research.orchestrator import ResearchOrchestrator
from app.services.research.providers import GDELTProvider, RSSNewsProvider, WikipediaProvider
from app.services.market_data.service import MarketDataService
from config.settings import get_settings

router = APIRouter(prefix="/research", tags=["Research Intelligence"])


def build_orchestrator(market_data: MarketDataService) -> ResearchOrchestrator:
    settings = get_settings()
    vector_store = QdrantVectorStore(settings.VECTOR_DB_URL, settings.RAG_COLLECTION, settings.RAG_QDRANT_TIMEOUT_SECONDS)
    rag = RAGService(
        vector_store=vector_store,
        embedding_provider=BGEEmbeddingProvider(settings.RAG_EMBEDDING_MODEL, settings.RAG_EMBEDDING_DEVICE, settings.RAG_EMBEDDING_BATCH_SIZE),
        reranker_provider=BGERerankerProvider(settings.RAG_RERANKER_MODEL, settings.RAG_RERANKER_DEVICE, settings.RAG_RERANKER_BATCH_SIZE),
        chunk_size=settings.RAG_CHUNK_SIZE,
        chunk_overlap=settings.RAG_CHUNK_OVERLAP,
    )
    llm = OllamaQwenProvider(settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL, settings.OLLAMA_TIMEOUT_SECONDS, settings.OLLAMA_TEMPERATURE, settings.OLLAMA_CONTEXT_LENGTH)
    return ResearchOrchestrator(market_data, rag, llm, [RSSNewsProvider(), GDELTProvider(), WikipediaProvider()])


@router.post("/analyze", response_model=SuccessResponse[ResearchAnalysis])
async def analyze_research(request: ResearchRequest, _user: CurrentActiveUserDep, market_data: MarketDataServiceDep) -> SuccessResponse[ResearchAnalysis]:
    result = await build_orchestrator(market_data).analyze(request)
    return success_response(result)


@router.post("/news", response_model=SuccessResponse[list])
async def refresh_news(request: NewsRefreshRequest, _user: CurrentActiveUserDep) -> SuccessResponse[list]:
    symbol = request.symbol.strip().upper()
    providers = [RSSNewsProvider(), GDELTProvider(), WikipediaProvider()]
    batches = await asyncio.gather(
        *[provider.search(symbol, symbol.replace(".NS", ""), request.limit) for provider in providers],
        return_exceptions=True,
    )
    articles = [item for batch in batches if isinstance(batch, list) for item in batch]
    return success_response(deduplicate(articles))


@router.get("/status", response_model=SuccessResponse[ResearchStatusResponse])
async def research_status(_user: CurrentActiveUserDep) -> SuccessResponse[ResearchStatusResponse]:
    settings = get_settings()
    qdrant = QdrantVectorStore(settings.VECTOR_DB_URL, settings.RAG_COLLECTION, settings.RAG_QDRANT_TIMEOUT_SECONDS)
    llm = OllamaQwenProvider(settings.OLLAMA_BASE_URL, settings.OLLAMA_MODEL, settings.OLLAMA_TIMEOUT_SECONDS, settings.OLLAMA_TEMPERATURE, settings.OLLAMA_CONTEXT_LENGTH)
    return success_response(ResearchStatusResponse(
        ollama_available=await llm.health(),
        qwen_model=settings.OLLAMA_MODEL,
        qdrant_available=await qdrant.health(),
        news_providers=[RSSNewsProvider.name, GDELTProvider.name, WikipediaProvider.name],
        fundamentals_provider="yahoo_finance",
        sentiment_provider="lexicon_v1",
    ))

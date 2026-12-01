"""Process-scoped Phase 6 RAG runtime.

The embedding model, reranker model and Qdrant HTTP client are expensive to
construct. They are created once per backend process and reused by every
research request. Only the models are class-level cached inside their providers;
without this module the surrounding services (and HTTP connection pool) would
still be rebuilt per request.
"""

from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING, Any

from config.settings import get_settings

from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.service import RAGService
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from app.services.research.evidence_gate import EvidenceGatePolicy

if TYPE_CHECKING:
    from app.services.forecasting.service import ForecastingService
    from app.services.llm.ollama import OllamaQwenProvider
    from app.services.market_data.service import MarketDataService
    from app.services.research.orchestrator import ResearchOrchestrator


_lock = Lock()
_rag_service: RAGService | None = None
_llm_provider: OllamaQwenProvider | None = None
_forecasting_service: ForecastingService | None = None
_news_providers: list[Any] | None = None


def get_rag_service() -> RAGService:
    """Return the shared RAG service, constructing it only on first use."""

    global _rag_service
    if _rag_service is not None:
        return _rag_service
    with _lock:
        if _rag_service is None:
            settings = get_settings()
            _rag_service = RAGService(
                vector_store=QdrantVectorStore(
                    settings.VECTOR_DB_URL,
                    settings.RAG_COLLECTION,
                    settings.RAG_QDRANT_TIMEOUT_SECONDS,
                ),
                embedding_provider=BGEEmbeddingProvider(
                    settings.RAG_EMBEDDING_MODEL,
                    settings.RAG_EMBEDDING_DEVICE,
                    settings.RAG_EMBEDDING_BATCH_SIZE,
                    cache_size=settings.RAG_EMBEDDING_CACHE_SIZE,
                ),
                reranker_provider=BGERerankerProvider(
                    settings.RAG_RERANKER_MODEL,
                    settings.RAG_RERANKER_DEVICE,
                    settings.RAG_RERANKER_BATCH_SIZE,
                    max_length=settings.RAG_RERANKER_MAX_LENGTH,
                    document_chars=settings.RAG_RERANK_DOCUMENT_CHARS,
                ),
                chunk_size=settings.RAG_CHUNK_SIZE,
                chunk_overlap=settings.RAG_CHUNK_OVERLAP,
            )
        return _rag_service


def get_llm_provider() -> OllamaQwenProvider:
    """Return the shared local Qwen provider."""

    global _llm_provider
    if _llm_provider is not None:
        return _llm_provider
    with _lock:
        if _llm_provider is None:
            from app.services.llm.ollama import OllamaQwenProvider

            settings = get_settings()
            _llm_provider = OllamaQwenProvider(
                settings.OLLAMA_BASE_URL,
                settings.OLLAMA_MODEL,
                settings.OLLAMA_TIMEOUT_SECONDS,
                settings.OLLAMA_TEMPERATURE,
                settings.OLLAMA_CONTEXT_LENGTH,
                prompt_budget_tokens=settings.RAG_LLM_CONTEXT_BUDGET_TOKENS,
                output_reserve_tokens=settings.RAG_LLM_OUTPUT_RESERVE_TOKENS,
                max_num_ctx=settings.RAG_LLM_MAX_NUM_CTX,
            )
        return _llm_provider


def build_gate_policy() -> EvidenceGatePolicy:
    """Build the evidence-gate policy from configuration."""

    settings = get_settings()
    return EvidenceGatePolicy(
        entity_threshold=settings.RAG_MIN_ENTITY_RELEVANCE,
        min_company_evidence=settings.RAG_MIN_COMPANY_EVIDENCE,
        min_unique_sources=settings.RAG_MIN_SOURCE_DIVERSITY,
        min_primary_sources=settings.RAG_MIN_PRIMARY_SOURCES,
        min_decision_relevance=settings.RAG_MIN_DECISION_RELEVANCE,
        min_content_quality=settings.RAG_MIN_CONTENT_QUALITY,
    )


def _shared_forecasting() -> ForecastingService:
    global _forecasting_service
    if _forecasting_service is not None:
        return _forecasting_service
    with _lock:
        if _forecasting_service is None:
            from app.services.forecasting.service import ForecastingService

            _forecasting_service = ForecastingService()
        return _forecasting_service


def _shared_news_providers() -> list[Any]:
    global _news_providers
    if _news_providers is not None:
        return _news_providers
    with _lock:
        if _news_providers is None:
            from app.services.research.providers import (
                GDELTProvider,
                PrimaryFilingsProvider,
                PublisherRSSProvider,
                WikipediaProvider,
                YahooFinanceNewsProvider,
            )
            from app.services.research.providers.source_aware_rss import (
                SourceAwareRSSProvider,
            )

            _news_providers = [
                # Tier-1 primary filings + symbol-specific Yahoo news + publisher RSS first:
                # their links are canonical URLs with real summaries/bodies.
                PrimaryFilingsProvider(),
                YahooFinanceNewsProvider(),
                PublisherRSSProvider(),
                SourceAwareRSSProvider(),
                GDELTProvider(),
                WikipediaProvider(),
            ]
        return _news_providers


def get_orchestrator(market_data: MarketDataService) -> ResearchOrchestrator:
    """Build an orchestrator around the shared, session-free RAG runtime.

    The market data service is request-scoped because it wraps a database
    session, so the orchestrator itself is intentionally *not* cached. Only the
    expensive and session-free pieces (models, vector client, LLM provider,
    forecasting engine, news providers) are shared across requests.
    """

    from app.services.rag.langchain.synthesis import create_synthesis_chain
    from app.services.research.orchestrator import ResearchOrchestrator

    settings = get_settings()
    llm_provider = get_llm_provider()
    return ResearchOrchestrator(
        market_data,
        get_rag_service(),
        llm_provider,
        _shared_news_providers(),
        forecasting=_shared_forecasting(),
        gate_policy=build_gate_policy(),
        persist_fresh_news=settings.RAG_PERSIST_FRESH_NEWS,
        url_resolution_enabled=settings.RAG_URL_RESOLUTION_ENABLED,
        url_resolution_limit=settings.RAG_URL_RESOLUTION_LIMIT,
        url_resolution_timeout=settings.RAG_URL_RESOLUTION_TIMEOUT_SECONDS,
        article_fetch_enabled=settings.RAG_ARTICLE_FETCH_ENABLED,
        article_fetch_limit=settings.RAG_ARTICLE_FETCH_LIMIT,
        article_fetch_concurrency=settings.RAG_ARTICLE_FETCH_CONCURRENCY,
        article_fetch_timeout=settings.RAG_ARTICLE_FETCH_TIMEOUT_SECONDS,
        article_fetch_min_chars=settings.RAG_ARTICLE_FETCH_MIN_CHARS,
        article_fetch_budget=settings.RAG_ARTICLE_FETCH_TOTAL_BUDGET_SECONDS,
        max_document_age_days=settings.RAG_MAX_DOCUMENT_AGE_DAYS,
        final_k=settings.RAG_FINAL_K,
        retrieval_candidate_limit=settings.RAG_RETRIEVAL_CANDIDATE_LIMIT,
        context_budget_tokens=settings.RAG_LLM_CONTEXT_BUDGET_TOKENS,
        prompt_excerpt_chars=settings.RAG_PROMPT_EXCERPT_CHARS,
        prompt_min_evidence_items=settings.RAG_PROMPT_MIN_EVIDENCE_ITEMS,
        synthesis_chain=create_synthesis_chain(llm=llm_provider),
    )


def reset_rag_runtime() -> None:
    """Clear process state. Intended for tests only."""

    global _rag_service, _llm_provider, _forecasting_service, _news_providers
    with _lock:
        _rag_service = None
        _llm_provider = None
        _forecasting_service = None
        _news_providers = None

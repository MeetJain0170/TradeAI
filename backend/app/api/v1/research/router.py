"""Research Intelligence API endpoints."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from config.settings import get_settings
from fastapi import APIRouter

from app.api.dependencies import (
    AutomationOrActiveUserDep,
    CurrentActiveUserDep,
    DbSession,
    MarketDataServiceDep,
)
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.forecasting import ForecastHorizon, ForecastResponse
from app.domain.schemas.research import (
    NewsArticle,
    NewsRefreshRequest,
    ResearchAnalysis,
    ResearchRequest,
    ResearchStatusResponse,
)
from app.infrastructure.database.repositories.rag_repository import (
    RetrievalLogRepository,
)
from app.services.forecasting.service import ForecastingService
from app.services.rag.runtime import (
    get_llm_provider,
    get_orchestrator,
    get_rag_service,
)
from app.services.research.dedup import deduplicate
from app.services.research.providers import (
    GDELTProvider,
    PublisherRSSProvider,
    WikipediaProvider,
)
from app.services.research.providers.source_aware_rss import SourceAwareRSSProvider

router = APIRouter(prefix="/research", tags=["Research Intelligence"])
forecasting_service = ForecastingService()
_logger = logging.getLogger(__name__)


build_orchestrator = get_orchestrator


@router.post("/analyze", response_model=SuccessResponse[ResearchAnalysis])
async def analyze_research(
    request: ResearchRequest,
    user: AutomationOrActiveUserDep,
    market_data: MarketDataServiceDep,
    session: DbSession,
) -> SuccessResponse[ResearchAnalysis]:
    # The orchestrator and its RAG/LLM runtime are process-scoped, so models and
    # HTTP clients are constructed once and reused across requests.
    orchestrator = get_orchestrator(market_data)
    result = await orchestrator.analyze(request)
    try:
        settings = get_settings()
        diag = result.rag_diagnostics or {}
        timings = diag.get("timings_ms") or {}
        entity = (result.validation or {}).get("entity_resolution") or {}
        repo = RetrievalLogRepository(session)
        await repo.log_retrieval(
            {
                "user_id": user.id,
                "query": request.question[:2_000],
                "symbol": result.symbol,
                "resolved_company": entity.get("canonical_name"),
                "collection": settings.RAG_COLLECTION,
                "retrieval_status": str(diag.get("retrieval_status", "UNKNOWN")),
                "evidence_gate_status": result.evidence_status,
                "candidate_count": int(diag.get("candidate_count", 0)),
                "accepted_count": int(diag.get("accepted_count", 0)),
                "rejected_count": int(diag.get("rejected_count", 0)),
                "rejection_reasons": diag.get("rejection_reasons"),
                "stages": diag.get("graph") or timings,
                "latency_ms": float(timings.get("research_total_ms", 0.0)),
                "embedding_model": settings.RAG_EMBEDDING_MODEL,
                "reranker_model": settings.RAG_RERANKER_MODEL,
                "llm_model": settings.OLLAMA_MODEL,
            }
        )
    except Exception as exc:
        if hasattr(session, "rollback"):
            await session.rollback()
        _logger.warning("Failed to persist research retrieval log: %s", exc)
    return success_response(result)




@router.get("/forecast/{symbol}", response_model=SuccessResponse[ForecastResponse])
async def forecast_stock(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data: MarketDataServiceDep,
    horizon: ForecastHorizon = "medium",
) -> SuccessResponse[ForecastResponse]:
    """Return a normalized local forecast without changing the research API."""
    clean_symbol = symbol.strip().upper()
    history = await market_data.get_history(clean_symbol, period="2y", interval="1d")
    values = [float(bar.close) for bar in history.bars]
    timestamps = [bar.timestamp for bar in history.bars]
    current = values[-1] if values else None
    result = await forecasting_service.forecast(
        clean_symbol,
        values,
        timestamps,
        horizon,
        current_price=current,
    )
    return success_response(result)


@router.get("/{symbol}/trade-plan")
async def get_symbol_trade_plan(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    market_data: MarketDataServiceDep,
    horizons: str = "intraday,swing,positional,long_term",
) -> SuccessResponse[dict[str, Any]]:
    """Fast deterministic multi-horizon Trade Plan endpoint (no LLM wait)."""
    from app.domain.schemas.trade_plan import TradeHorizon
    from app.services.calibration import compute_walk_forward_calibration
    from app.services.decision.horizons import build_trade_plan
    from app.services.feature_engineering.pipeline import FeaturePipeline
    from app.services.research.entity import resolve_company
    from app.services.research.fundamentals import YahooFundamentalsProvider
    from app.services.research.signal import fundamental_score, technical_score

    clean = symbol.strip().upper()
    identity = resolve_company(clean)
    allowed_hz: set[str] = {"intraday", "swing", "positional", "long_term"}
    req_hz: list[TradeHorizon] = [
        h.strip().lower()  # type: ignore[misc]
        for h in horizons.split(",")
        if h.strip().lower() in allowed_hz
    ] or ["intraday", "swing", "positional", "long_term"]

    quote_res, hist_res, fund_res = await asyncio.gather(
        market_data.get_quote(clean),
        market_data.get_history(clean, period="3y", interval="1d"),
        YahooFundamentalsProvider().get(clean),
        return_exceptions=True,
    )

    closes: list[float] = []
    indicators: dict[str, Any] = {}
    price: float | None = None
    if not isinstance(quote_res, BaseException) and getattr(quote_res, "price", None) is not None:
        price = float(quote_res.price)
    if not isinstance(hist_res, BaseException) and getattr(hist_res, "bars", None):
        bars = hist_res.bars
        closes = [float(b.close) for b in bars]
        if price is None and closes:
            price = closes[-1]
        calculated = FeaturePipeline(period="1mo", interval="1d").prepare(bars)
        latest = calculated[-1] if calculated else {}
        indicators = dict(latest.get("indicators") or {})

    fund_obj = None if isinstance(fund_res, BaseException) else fund_res
    tech_s, _ = technical_score(indicators, price)
    fund_s, _ = fundamental_score(fund_obj) if fund_obj is not None else (0.0, 0.0)
    calibrations, _ = compute_walk_forward_calibration(closes)

    plan = build_trade_plan(
        symbol=clean,
        canonical_name=identity.canonical_name,
        current_price=price,
        technical_score=tech_s,
        fundamental_score=fund_s,
        forecast_score=0.0,
        news_score=0.0,
        market_snapshot={"price": price, "indicators": indicators},
        fundamentals=fund_obj.model_dump() if fund_obj is not None else {},
        evidence_gate=None,
        calibrations=calibrations,
        horizons=req_hz,
    )
    return success_response(plan.model_dump(mode="json"))


@router.post("/news", response_model=SuccessResponse[list[NewsArticle]])
async def refresh_news(
    request: NewsRefreshRequest, _user: CurrentActiveUserDep
) -> SuccessResponse[list[NewsArticle]]:
    symbol = request.symbol.strip().upper()
    providers = [
        PublisherRSSProvider(),
        SourceAwareRSSProvider(),
        GDELTProvider(),
        WikipediaProvider(),
    ]
    batches = await asyncio.gather(
        *[
            provider.search(symbol, symbol.replace(".NS", ""), request.limit)
            for provider in providers
        ],
        return_exceptions=True,
    )
    articles = [item for batch in batches if isinstance(batch, list) for item in batch]
    return success_response(deduplicate(articles))


@router.get("/status", response_model=SuccessResponse[ResearchStatusResponse])
async def research_status(
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[ResearchStatusResponse]:
    settings = get_settings()
    runtime = get_rag_service()
    llm = get_llm_provider()
    return success_response(
        ResearchStatusResponse(
            ollama_available=await llm.health(),
            qwen_model=settings.OLLAMA_MODEL,
            qdrant_available=await runtime.vector_store.health(),
            news_providers=[
                PublisherRSSProvider.name,
                SourceAwareRSSProvider.name,
                GDELTProvider.name,
                WikipediaProvider.name,
            ],
            fundamentals_provider="yahoo_finance",
            sentiment_provider="finance_event_lexicon_v2",
        )
    )

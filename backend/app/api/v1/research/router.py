"""Research Intelligence API endpoints."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from typing import Any

from config.settings import get_settings
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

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


_TRADE_PLAN_CACHE_TTL = 300.0  # 5-minute TTL for deterministic Command Center trade plans
_TRADE_PLAN_CACHE: dict[tuple[str, tuple[str, ...]], tuple[float, dict[str, Any]]] = {}


@router.get("/{symbol}/trade-plan")
async def get_symbol_trade_plan(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    market_data: MarketDataServiceDep,
    horizons: str = "intraday,swing,positional,long_term",
    force: bool = False,
) -> SuccessResponse[dict[str, Any]]:
    """Fast deterministic multi-horizon Trade Plan endpoint (no LLM wait)."""
    import time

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

    cache_key = (clean, tuple(sorted(req_hz)))
    now = time.monotonic()
    if not force:
        cached = _TRADE_PLAN_CACHE.get(cache_key)
        if cached is not None and (now - cached[0]) < _TRADE_PLAN_CACHE_TTL:
            return success_response(cached[1])

    async def _load_market_seq() -> tuple[Any, Any]:
        # Execute DB-backed MarketDataService calls sequentially so they never share
        # one SQLAlchemy AsyncSession concurrently (which raises InvalidRequestError).
        q_res: Any = None
        h_res: Any = None
        try:
            q_res = await market_data.get_quote(clean)
        except Exception as exc:
            q_res = exc
        try:
            h_res = await market_data.get_history(clean, period="3y", interval="1d")
        except Exception as exc:
            h_res = exc
        return q_res, h_res

    (quote_res, hist_res), fund_res = await asyncio.gather(
        _load_market_seq(),
        YahooFundamentalsProvider().get(clean),
        return_exceptions=False,
    )

    closes: list[float] = []
    indicators: dict[str, Any] = {}
    price: float | None = None
    if not isinstance(quote_res, BaseException) and getattr(quote_res, "price", None) is not None:
        price = float(quote_res.price)
    bars = (
        list(hist_res.bars)
        if not isinstance(hist_res, BaseException) and getattr(hist_res, "bars", None)
        else []
    )
    if len(bars) < 20:
        # Direct Yahoo Finance fallback so Command Center never renders blank levels
        try:
            from external.yahoo_finance.client import YahooFinanceClient

            from app.domain.schemas.market_data import OHLCVBar

            raw_bars = await asyncio.to_thread(
                YahooFinanceClient().fetch_history, clean, "2y", "1d"
            )
            if raw_bars:
                bars = [
                    OHLCVBar(
                        timestamp=rb["timestamp"],
                        open=rb["open"],
                        high=rb["high"],
                        low=rb["low"],
                        close=rb["close"],
                        volume=rb["volume"],
                        interval="1d",
                        provider="yahoo",
                        provider_symbol=clean,
                    )
                    for rb in raw_bars
                ]
        except Exception:
            pass
    if bars:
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
    payload = plan.model_dump(mode="json")
    _TRADE_PLAN_CACHE[cache_key] = (time.monotonic(), payload)
    if len(_TRADE_PLAN_CACHE) > 256:
        oldest = min(_TRADE_PLAN_CACHE, key=lambda k: _TRADE_PLAN_CACHE[k][0])
        _TRADE_PLAN_CACHE.pop(oldest, None)
    return success_response(payload)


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


@router.get("/{symbol}/quick-brief", response_model=SuccessResponse[dict[str, Any]])
async def get_quick_brief(
    symbol: str,
    user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Fast 1-2s company overview (2-3 lines) + latest live news headlines on stock select."""
    del user
    import re

    import yfinance as yf  # type: ignore[import-untyped]

    from app.services.research.providers import GoogleNewsSymbolRSSProvider

    sym = symbol.strip().upper()

    def _fetch_info() -> tuple[str, str, str]:
        try:
            info = yf.Ticker(sym).info or {}
        except Exception:
            info = {}
        name = str(info.get("shortName") or info.get("longName") or sym)
        sector = str(info.get("sector") or "Equities")
        raw_desc = str(info.get("longBusinessSummary") or "").strip()
        if raw_desc:
            sentences = re.split(r"(?<=[.!?])\s+", raw_desc)
            overview = " ".join(sentences[:3]).strip()
        else:
            overview = f"{name} ({sym}) is a publicly traded company in the {sector} sector."
        return name, sector, overview

    try:
        name, sector, overview = await asyncio.wait_for(
            asyncio.to_thread(_fetch_info), timeout=3.0
        )
    except Exception:
        name, sector, overview = sym, "Equities", f"{sym} is a publicly traded equity."
    clean_name = re.sub(
        r"\b(limited|ltd\.?|inc\.?|incorporated|corp\.?|corporation|plc|co\.?|holdings?)\b",
        "",
        name,
        flags=re.IGNORECASE,
    )
    search_name = " ".join(clean_name.split()).strip(" ,.-") or sym

    news_items: list[dict[str, Any]] = []
    try:
        from app.services.research.article_content import ArticleContentFetcher

        articles = await asyncio.wait_for(
            GoogleNewsSymbolRSSProvider().search(sym, search_name, 8),
            timeout=2.5,
        )
        with contextlib.suppress(Exception):
            articles, _ = await ArticleContentFetcher(
                limit=8,
                concurrency=8,
                timeout_seconds=2.0,
                total_budget_seconds=2.5,
            ).enrich(articles[:8])
        for art in articles[:8]:
            news_items.append(
                {
                    "title": art.title,
                    "source": art.source,
                    "url": art.source_url,
                    "published_at": art.published_at.isoformat() if art.published_at else None,
                    "snippet": " ".join((art.content or "").split())[:500],
                }
            )
    except Exception:
        news_items = []

    return success_response(
        {
            "symbol": sym,
            "company_name": name,
            "sector": sector,
            "overview": overview,
            "news": news_items,
        }
    )


@router.get("/{symbol}/news-stream")
async def stream_symbol_news(
    symbol: str,
    user: AutomationOrActiveUserDep,
) -> StreamingResponse:
    """Stream live news articles one-by-one over SSE as soon as each article is retrieved & enriched."""
    del user
    import re

    from app.services.research.article_content import ArticleContentFetcher
    from app.services.research.providers import GoogleNewsSymbolRSSProvider

    sym = symbol.strip().upper()
    clean_sym = re.sub(r"\.(NS|BO)$", "", sym, flags=re.IGNORECASE)

    from collections.abc import AsyncIterator

    async def _gen() -> AsyncIterator[str]:
        try:
            articles = await asyncio.wait_for(
                GoogleNewsSymbolRSSProvider().search(sym, clean_sym, 10),
                timeout=3.5,
            )
        except Exception:
            articles = []

        fetcher = ArticleContentFetcher(
            limit=1,
            concurrency=2,
            timeout_seconds=1.8,
            total_budget_seconds=2.0,
        )
        for art in articles[:10]:
            enriched = art
            with contextlib.suppress(Exception):
                res_list, _ = await fetcher.enrich([art])
                if res_list:
                    enriched = res_list[0]
            payload = {
                "title": enriched.title,
                "source": enriched.source,
                "url": enriched.source_url,
                "published_at": enriched.published_at.isoformat() if enriched.published_at else None,
                "snippet": " ".join((enriched.content or "").split())[:500],
            }
            yield f"data: {json.dumps(payload)}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(_gen(), media_type="text/event-stream")

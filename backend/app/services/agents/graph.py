"""LangGraph Multi-Agent Orchestrator for TradeAI Phases 9-11."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from datetime import UTC, datetime
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.domain.schemas.agents import (
    AgentReport,
    ChartAnnotations,
    ConvictionPillar,
    ConvictionSummary,
    DecisionEngineOutput,
    MultiAgentAnalysisResponse,
    MultiAgentAnalyzeRequest,
    RAGPipelineStage,
    RAGPipelineTrace,
    RiskEngineOutput,
)
from app.domain.schemas.forecasting import ForecastHorizon
from app.domain.schemas.rag import Citation, Evidence, RAGSearchRequest
from app.domain.schemas.research import NewsArticle
from app.services.agents.base import AgentExecutionContext
from app.services.agents.specialists import (
    BacktestValidationAgent,
    ChartPatternAgent,
    CompetitorBenchmarkAgent,
    CoordinatorAgent,
    ForecastAgent,
    FundamentalAnalysisAgent,
    MacroAnalysisAgent,
    MarketDataAgent,
    NewsAnalysisAgent,
    QuantHedgeFundAgent,
    RiskManagerAgent,
    TechnicalAnalysisAgent,
)
from app.services.decision.engine import DecisionEngine
from app.services.derivatives import build_derivatives_analytics
from app.services.feature_engineering.pipeline import FeaturePipeline
from app.services.forecasting.service import ForecastingService
from app.services.llm.ollama import OllamaQwenProvider
from app.services.market_data.service import MarketDataService
from app.services.prompts.service import PromptService, get_prompt_service
from app.services.rag.citations import attach_citations
from app.services.rag.runtime import (
    build_gate_policy,
    get_llm_provider,
    get_rag_service,
)
from app.services.rag.service import RAGService
from app.services.research.entity import (
    CompanyIdentity,
    enrich_evidence_metadata,
    resolve_company,
)
from app.services.research.events import YahooEventsProvider
from app.services.research.evidence_gate import EvidenceGateResult, evaluate_evidence
from app.services.research.evidence_selection import (
    CandidateDisposition,
    SelectionPolicy,
    select_evidence,
)
from app.services.research.fundamentals import YahooFundamentalsProvider
from app.services.research.signal import (
    ComponentScore,
    SignalResult,
    aggregate,
    fundamental_score,
    news_score,
    rag_score,
    technical_score,
)
from app.services.risk.engine import RiskEngine


class MultiAgentGraphState(TypedDict, total=False):
    """Typed LangGraph state flowing from context ingestion through RiskEngine."""

    request: MultiAgentAnalyzeRequest
    context: AgentExecutionContext
    identity: CompanyIdentity
    signal_result: SignalResult | None
    rag_trace: RAGPipelineTrace
    specialist_reports: list[AgentReport]
    coordinator_report: AgentReport
    advisory_risk_report: AgentReport
    decision: DecisionEngineOutput
    risk_validation: RiskEngineOutput
    timings_ms: dict[str, float]


def _serialize_indicators(indicators: Any) -> dict[str, Any]:
    if indicators is None:
        return {}
    if isinstance(indicators, dict):
        return dict(indicators)
    if hasattr(indicators, "model_dump"):
        return dict(indicators.model_dump())
    return {}


class MultiAgentGraphRunner:
    """Executes Phases 9-11 via a deterministic LangGraph StateGraph."""

    def __init__(
        self,
        *,
        market_data: MarketDataService | None = None,
        rag_service: RAGService | None = None,
        llm_provider: OllamaQwenProvider | None = None,
        forecasting: ForecastingService | None = None,
        fundamentals: YahooFundamentalsProvider | None = None,
        events: YahooEventsProvider | None = None,
        prompt_service: PromptService | None = None,
        decision_engine: DecisionEngine | None = None,
        risk_engine: RiskEngine | None = None,
    ) -> None:
        self._market_data = market_data
        self._rag_service = rag_service
        self._llm_provider = llm_provider
        self._forecasting = forecasting
        self._fundamentals = fundamentals or YahooFundamentalsProvider()
        self._events = events or YahooEventsProvider()
        self._prompt_service = prompt_service or get_prompt_service()
        self._decision_engine = decision_engine or DecisionEngine()
        self._risk_engine = risk_engine or RiskEngine()

        self._specialists = [
            MarketDataAgent(),
            TechnicalAnalysisAgent(),
            ChartPatternAgent(),
            ForecastAgent(),
            FundamentalAnalysisAgent(),
            NewsAnalysisAgent(),
            MacroAnalysisAgent(),
            CompetitorBenchmarkAgent(),
            BacktestValidationAgent(),
            QuantHedgeFundAgent(),
        ]
        self._risk_manager = RiskManagerAgent()
        self._coordinator = CoordinatorAgent()

    def _build_graph(
        self,
        *,
        preloaded_context: AgentExecutionContext | None = None,
        on_event: Any | None = None,
    ) -> Any:
        def _emit(
            node_id: str,
            status: str,
            *,
            stage: str = "",
            elapsed_ms: float | None = None,
            direction: str | None = None,
            confidence: float | None = None,
            detail: str = "",
        ) -> None:
            if on_event is None:
                return
            with contextlib.suppress(Exception):
                on_event(
                    {
                        "type": "node_update",
                        "node_id": node_id,
                        "stage": stage,
                        "status": status,
                        "elapsed_ms": round(float(elapsed_ms), 1) if elapsed_ms is not None else None,
                        "direction": direction,
                        "confidence": round(float(confidence), 3) if confidence is not None else None,
                        "detail": detail,
                        "ts_ms": round(time.time() * 1000.0, 1),
                    }
                )

        builder: StateGraph[MultiAgentGraphState] = StateGraph(MultiAgentGraphState)

        async def fetch_context_node(state: MultiAgentGraphState) -> dict[str, Any]:
            t0 = time.perf_counter()
            timings = dict(state.get("timings_ms") or {})
            _emit("context_hub", "running", stage="context", detail="Fetching market data, fundamentals & 10Y news/filings")
            if preloaded_context is not None:
                dt = round((time.perf_counter() - t0) * 1000, 2)
                timings["fetch_context"] = dt
                _emit("context_hub", "done", stage="context", elapsed_ms=dt, detail="Loaded preloaded context")
                return {
                    "context": preloaded_context,
                    "timings_ms": timings,
                }

            req = state["request"]
            clean_symbol = req.symbol.strip().upper()
            identity = resolve_company(clean_symbol)
            ctx, sig, trace = await self._gather_execution_context(
                symbol=clean_symbol,
                identity=identity,
                horizon=req.horizon,
                question=req.question,
                use_llm=req.use_llm,
                existing_position_pct=req.existing_position_pct,
                portfolio_equity=req.portfolio_equity,
            )
            dt = round((time.perf_counter() - t0) * 1000, 2)
            timings["fetch_context"] = dt
            _emit(
                "context_hub",
                "done",
                stage="context",
                elapsed_ms=dt,
                detail=f"{len(ctx.evidence)} evidence item(s) · {len(ctx.market_snapshot.get('_closes') or [])} OHLCV bars",
            )
            return {
                "context": ctx,
                "identity": identity,
                "signal_result": sig,
                "rag_trace": trace,
                "timings_ms": timings,
            }

        async def run_specialists_node(state: MultiAgentGraphState) -> dict[str, Any]:
            t0 = time.perf_counter()
            timings = dict(state.get("timings_ms") or {})
            ctx = state["context"]
            req = state["request"]
            enabled_raw = req.enabled_agents
            if enabled_raw:
                allowed = {
                    item.strip().lower().replace("agent", "") for item in enabled_raw
                }
                active_specialists = [
                    a
                    for a in self._specialists
                    if a.name.lower().replace("agent", "") in allowed
                    or a.name.lower() in allowed
                    or any(tok in a.name.lower() for tok in allowed if len(tok) >= 4)
                ]
            else:
                active_specialists = list(self._specialists)

            async def _run_one(agent: Any) -> AgentReport:
                a_t0 = time.perf_counter()
                _emit(agent.name, "running", stage="specialists", detail=agent.role)
                rep = await agent.execute(ctx)
                a_dt = (time.perf_counter() - a_t0) * 1000.0
                st = (
                    "error"
                    if rep.direction == "UNAVAILABLE" and rep.error
                    else "fallback"
                    if rep.mode == "FALLBACK"
                    else "done"
                )
                _emit(
                    agent.name,
                    st,
                    stage="specialists",
                    elapsed_ms=rep.latency_ms or a_dt,
                    direction=rep.direction,
                    confidence=rep.confidence,
                    detail=rep.mode,
                )
                return rep

            reports = list(
                await asyncio.gather(*(_run_one(agent) for agent in active_specialists))
            )
            timings["run_specialists"] = round((time.perf_counter() - t0) * 1000, 2)
            return {
                "specialist_reports": reports,
                "timings_ms": timings,
            }

        async def run_governance_node(state: MultiAgentGraphState) -> dict[str, Any]:
            t0 = time.perf_counter()
            timings = dict(state.get("timings_ms") or {})
            ctx = state["context"]
            ctx.specialist_reports = list(state.get("specialist_reports") or [])
            advisory_risk, coordinator = await asyncio.gather(
                self._risk_manager.execute(ctx),
                self._coordinator.execute(ctx),
            )
            timings["run_governance"] = round((time.perf_counter() - t0) * 1000, 2)
            return {
                "advisory_risk_report": advisory_risk,
                "coordinator_report": coordinator,
                "timings_ms": timings,
            }

        async def decision_and_risk_node(state: MultiAgentGraphState) -> dict[str, Any]:
            t0 = time.perf_counter()
            timings = dict(state.get("timings_ms") or {})
            ctx = state["context"]
            req = state["request"]
            specialist_reports = list(state.get("specialist_reports") or [])
            coordinator = state["coordinator_report"]
            advisory_risk = state["advisory_risk_report"]

            decision = self._decision_engine.evaluate(
                specialist_reports=specialist_reports,
                coordinator_report=coordinator,
                advisory_risk_report=advisory_risk,
                evidence_gate=ctx.evidence_gate,
                market_snapshot=ctx.market_snapshot,
                signal_result=state.get("signal_result"),
            )
            # Blind-Data BUY Gate: never approve BUY when both Forecast & Backtest are UNAVAILABLE
            rep_by_name = {r.agent: r for r in specialist_reports}
            fc_unavail = (rep_by_name.get("ForecastAgent") is not None and rep_by_name["ForecastAgent"].direction == "UNAVAILABLE")
            bt_unavail = (rep_by_name.get("BacktestValidationAgent") is not None and rep_by_name["BacktestValidationAgent"].direction == "UNAVAILABLE")
            no_price_levels = not (ctx.market_snapshot.get("support") or ctx.market_snapshot.get("resistance"))
            if decision.action == "BUY" and ((fc_unavail and bt_unavail) or no_price_levels):
                decision = decision.model_copy(
                    update={
                        "action": "HOLD",
                        "confidence": min(decision.confidence, 0.50),
                        "reasons": [
                            *list(decision.reasons or []),
                            "Downgraded BUY -> HOLD: price-action/backtest confirmation unavailable.",
                        ],
                    }
                )
            risk_validation = self._risk_engine.validate(
                decision=decision,
                market_snapshot=ctx.market_snapshot,
                evidence_gate=ctx.evidence_gate,
                advisory_risk_report=advisory_risk,
                existing_position_pct=req.existing_position_pct,
                portfolio_equity=req.portfolio_equity,
            )
            timings["decision_and_risk"] = round((time.perf_counter() - t0) * 1000, 2)
            return {
                "decision": decision,
                "risk_validation": risk_validation,
                "timings_ms": timings,
            }

        builder.add_node("fetch_context", fetch_context_node)
        builder.add_node("run_specialists", run_specialists_node)
        builder.add_node("run_governance", run_governance_node)
        builder.add_node("decision_and_risk", decision_and_risk_node)

        builder.add_edge(START, "fetch_context")
        builder.add_edge("fetch_context", "run_specialists")
        builder.add_edge("run_specialists", "run_governance")
        builder.add_edge("run_governance", "decision_and_risk")
        builder.add_edge("decision_and_risk", END)
        return builder.compile()

    async def _gather_execution_context(
        self,
        *,
        symbol: str,
        identity: CompanyIdentity,
        horizon: ForecastHorizon,
        question: str,
        use_llm: bool,
        existing_position_pct: float,
        portfolio_equity: float,
    ) -> tuple[AgentExecutionContext, SignalResult | None, RAGPipelineTrace]:
        market_snapshot: dict[str, Any] = {}
        derivatives: dict[str, Any] = {}
        fundamentals_dict: dict[str, Any] = {}
        events_list: list[dict[str, Any]] = []
        forecast_dict: dict[str, Any] = {"status": "UNAVAILABLE"}
        cited_evidence: list[Evidence] = []
        citations: list[Citation] = []
        gate: EvidenceGateResult | None = None
        fund_obj = None

        async def _load_market() -> tuple[dict[str, Any], dict[str, Any], list[float], list[Any]]:
            quote = None
            bars: list[Any] = []
            if self._market_data is not None:
                # Sequential calls avoid concurrent SQLAlchemy AsyncSession conflicts
                try:
                    quote = await self._market_data.get_quote(symbol)
                except Exception:
                    quote = None
                try:
                    history = await self._market_data.get_history(symbol, period="2y", interval="1d")
                    bars = list(history.bars or [])
                except Exception:
                    bars = []

            if len(bars) < 80:
                # Resilient direct Yahoo Finance fallback with all required OHLCVBar fields
                try:
                    from external.yahoo_finance.client import YahooFinanceClient

                    from app.domain.schemas.market_data import OHLCVBar

                    raw_bars = await asyncio.to_thread(
                        YahooFinanceClient().fetch_history, symbol, "2y", "1d"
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
                                provider_symbol=symbol,
                            )
                            for rb in raw_bars
                        ]
                except Exception:
                    pass

            if len(bars) < 80:
                # Secondary direct yfinance DataFrame backup so Technical/Forecast/Backtest never run blind
                try:
                    import yfinance as yf

                    from app.domain.schemas.market_data import OHLCVBar

                    def _direct_yf() -> list[OHLCVBar]:
                        df = yf.Ticker(symbol).history(period="2y", interval="1d", auto_adjust=True)
                        if df is None or df.empty:
                            return []
                        out_b: list[OHLCVBar] = []
                        for ts, row in df.iterrows():
                            out_b.append(
                                OHLCVBar(
                                    timestamp=ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts,
                                    open=float(row["Open"]),
                                    high=float(row["High"]),
                                    low=float(row["Low"]),
                                    close=float(row["Close"]),
                                    volume=int(max(0, float(row.get("Volume") or 0))),
                                    interval="1d",
                                    provider="yfinance_direct",
                                    provider_symbol=symbol,
                                )
                            )
                        return out_b

                    direct_bars = await asyncio.to_thread(_direct_yf)
                    if len(direct_bars) > len(bars):
                        bars = direct_bars
                except Exception:
                    pass

            closes = [float(b.close) for b in bars]
            timestamps = [b.timestamp for b in bars]
            calculated: list[dict[str, Any]] = []
            if bars:
                try:
                    pipeline = FeaturePipeline(period="1mo", interval="1d")
                    calculated = pipeline.prepare(bars)
                except Exception:
                    calculated = []
            latest = calculated[-1] if calculated else {}
            ind = _serialize_indicators(latest.get("indicators"))
            price = float(quote.price) if getattr(quote, "price", None) is not None else (closes[-1] if closes else None)
            raw_prev = getattr(quote, "prev_close", None)
            prev_close = float(raw_prev) if raw_prev is not None else (closes[-2] if len(closes) >= 2 else None)
            recent_closes = closes[-20:]
            snap: dict[str, Any] = {
                "symbol": symbol,
                "price": price,
                "prev_close": prev_close,
                "volume": getattr(quote, "volume", None) or (int(bars[-1].volume) if bars else None),
                "currency": getattr(quote, "currency", None),
                "ma20": ind.get("sma_20") or ind.get("SMA20"),
                "ma50": ind.get("sma_50") or ind.get("SMA50"),
                "ma200": ind.get("sma_200") or ind.get("SMA200"),
                "rsi": ind.get("rsi_14") or ind.get("RSI14"),
                "macd": ind.get("macd") or ind.get("MACD"),
                "macd_signal": ind.get("macd_signal") or ind.get("MACD_SIGNAL"),
                "atr14": ind.get("atr_14") or ind.get("ATR14"),
                "support": [min(recent_closes)] if recent_closes else [],
                "resistance": [max(recent_closes)] if recent_closes else [],
                "indicators": ind,
                "_closes": closes,
                "_ohlcv": {
                    "closes": closes,
                    "highs": [float(b.high) for b in bars],
                    "lows": [float(b.low) for b in bars],
                    "volumes": [float(b.volume) for b in bars],
                    "dates": [
                        b.timestamp.strftime("%Y-%m-%d")
                        if hasattr(b.timestamp, "strftime")
                        else str(b.timestamp)[:10]
                        for b in bars
                    ],
                },
                "_bars": [
                    {
                        "open": float(b.open),
                        "high": float(b.high),
                        "low": float(b.low),
                        "close": float(b.close),
                    }
                    for b in bars[-10:]
                ],
            }
            deriv: dict[str, Any] = {}
            if self._market_data is not None and price:
                fut_arg = None
                opt_arg = None
                try:
                    fut_arg = await self._market_data.get_futures(symbol)
                except Exception:
                    fut_arg = None
                try:
                    opt_arg = await self._market_data.get_options_chain(symbol)
                except Exception:
                    opt_arg = None
                try:
                    if fut_arg is not None or opt_arg is not None:
                        deriv_obj = build_derivatives_analytics(
                            symbol=symbol,
                            options=list(getattr(opt_arg, "options", None) or []),
                            futures=list(getattr(fut_arg, "futures", None) or []),
                            expiries=list(getattr(opt_arg, "expiries", None) or []),
                            selected_expiry=getattr(opt_arg, "expiry", None),
                            spot_price=float(price),
                        )
                        if deriv_obj is not None:
                            deriv = deriv_obj.model_dump()
                except Exception:
                    deriv = {}
            return snap, deriv, closes, timestamps

        async def _load_rag() -> tuple[
            list[Evidence], list[Citation], EvidenceGateResult, RAGPipelineTrace
        ]:
            trace_stages: list[RAGPipelineStage] = []
            providers_used: list[str] = ["Qdrant"]
            ingested_count = 0

            t_qdrant = time.perf_counter()
            rag = self._rag_service or get_rag_service()
            if not getattr(self, "_books_indexed", False):
                self._books_indexed = True
                try:
                    from app.services.rag.book_loader import ensure_local_books_indexed
                    from app.services.rag.ta_playbook import (
                        ensure_ta_playbook_indexed_in_qdrant,
                    )

                    asyncio.create_task(ensure_ta_playbook_indexed_in_qdrant(rag))
                    asyncio.create_task(ensure_local_books_indexed(rag))
                except Exception:
                    pass
            query = f"{identity.canonical_name} ({symbol}) {question}"
            # Fast <350ms Qdrant point-count pre-check to skip 5-7s cold misses on unindexed stocks
            qdrant_has_symbol = True
            try:
                import httpx as _httpx
                from config.settings import get_settings as _get_settings

                _s = _get_settings()
                async with _httpx.AsyncClient(timeout=0.4) as _qc:
                    _cr = await _qc.post(
                        f"{_s.VECTOR_DB_URL.rstrip('/')}/collections/{_s.RAG_COLLECTION}/points/count",
                        json={
                            "filter": {
                                "must": [{"key": "symbol", "match": {"value": symbol}}]
                            },
                            "exact": False,
                        },
                    )
                    if _cr.status_code == 200:
                        qdrant_has_symbol = int((_cr.json().get("result") or {}).get("count") or 0) > 0
            except Exception:
                qdrant_has_symbol = True

            if qdrant_has_symbol:
                resp = await rag.search(
                    RAGSearchRequest(
                        query=query,
                        symbol=symbol,
                        region=identity.region,
                        top_k=12,
                        top_n=8,
                        horizon=horizon,
                        rerank=False,
                    )
                )
                qdrant_evidence = list(resp.evidence)
                qdrant_detail = f"Retrieved {len(qdrant_evidence)} candidate chunks"
            else:
                qdrant_evidence = []
                qdrant_detail = "Cold symbol (0 indexed) - skipped straight to live feeds"

            trace_stages.append(
                RAGPipelineStage(
                    stage="Qdrant Hybrid Search",
                    status="DONE" if qdrant_evidence else "SKIPPED",
                    count=len(qdrant_evidence),
                    detail=qdrant_detail,
                    latency_ms=round((time.perf_counter() - t_qdrant) * 1000, 1),
                )
            )
            qualified: list[Evidence] = []
            rej: dict[str, int] = {}
            for item in qdrant_evidence:
                rel = enrich_evidence_metadata(item, identity)
                if rel.is_directory_or_list or rel.rejection_reason == "non_financial_product_document":
                    k = CandidateDisposition.REJECTED_WRONG_DOCUMENT_TYPE.value
                    rej[k] = rej.get(k, 0) + 1
                elif rel.score < 0.75:
                    k = CandidateDisposition.REJECTED_WRONG_ENTITY.value
                    rej[k] = rej.get(k, 0) + 1
                else:
                    qualified.append(item)
            news_policy = SelectionPolicy(
                max_selected=60,
                max_context_only=15,
                max_per_source=12,
                max_per_event_cluster=5,
                min_decision_relevance=0.18,
                min_content_quality=0.30,
            )
            sel = select_evidence(
                qualified, policy=news_policy, pre_rejected_dispositions=rej
            )
            # Fetch live primary filings + multi-source news in parallel until we reach
            # a deep 20-25 verified article research pool without increasing latency.
            if len(sel.selected) < 20:
                try:
                    from app.domain.schemas.rag import (
                        CorpusOrigin,
                        DocumentType,
                        RAGDocument,
                        RAGIngestRequest,
                    )
                    from app.services.research.article_content import (
                        ArticleContentFetcher,
                    )
                    from app.services.research.evidence_quality import (
                        assess_content_quality,
                        decision_relevance,
                    )
                    from app.services.research.providers import (
                        FinnhubNewsProvider,
                        GDELTProvider,
                        GoogleNewsSymbolRSSProvider,
                        PrimaryFilingsProvider,
                        PublisherRSSProvider,
                        TavilyNewsProvider,
                    )
                    from app.services.research.providers.sec_xbrl import (
                        SECFinancialSheetProvider,
                    )

                    t_live = time.perf_counter()
                    import re as _re

                    _short_name = _re.sub(
                        r"\b(limited|ltd\.?|inc\.?|incorporated|corp\.?|corporation|plc|co\.?|holdings?|s\.a\.|n\.v\.|ag|se)\b",
                        "",
                        identity.canonical_name or symbol,
                        flags=_re.IGNORECASE,
                    )
                    search_name = " ".join(_short_name.split()).strip(" ,.-") or identity.canonical_name or symbol
                    providers_used.extend(
                        [
                            "PrimaryFilings",
                            "SEC_XBRL_Sheets",
                            "GoogleNewsRSS",
                            "IR_Whitepapers",
                            "PublisherRSS",
                            "Finnhub",
                            "Tavily",
                            "GDELT",
                        ]
                    )
                    news_batches = await asyncio.gather(
                        asyncio.wait_for(
                            PrimaryFilingsProvider().search(symbol, identity.canonical_name, 8),
                            timeout=7.5,
                        ),
                        asyncio.wait_for(
                            SECFinancialSheetProvider().search(symbol, identity.canonical_name, 2),
                            timeout=6.0,
                        ),
                        asyncio.wait_for(
                            FinnhubNewsProvider().search(symbol, search_name, 16),
                            timeout=5.5,
                        ),
                        asyncio.wait_for(
                            TavilyNewsProvider().search(symbol, search_name, 10),
                            timeout=6.5,
                        ),
                        asyncio.wait_for(
                            GoogleNewsSymbolRSSProvider().search(symbol, search_name, 20),
                            timeout=5.5,
                        ),
                        asyncio.wait_for(
                            GoogleNewsSymbolRSSProvider().search(
                                symbol,
                                f"{search_name} earnings OR analyst OR guidance OR forecast",
                                15,
                            ),
                            timeout=5.5,
                        ),
                        asyncio.wait_for(
                            GoogleNewsSymbolRSSProvider().search(
                                symbol,
                                f"{search_name} \"investor presentation\" OR \"annual report\" OR whitepaper OR \"quarterly results\"",
                                10,
                            ),
                            timeout=5.5,
                        ),
                        asyncio.wait_for(
                            PublisherRSSProvider().search(symbol, search_name, 14),
                            timeout=5.5,
                        ),
                        asyncio.wait_for(
                            GDELTProvider().search(symbol, search_name, 14),
                            timeout=5.0,
                        ),
                        return_exceptions=True,
                    )
                    raw_live_articles = [
                        art
                        for batch in news_batches
                        if isinstance(batch, list)
                        for art in batch
                    ]
                    dedup_live: list[Any] = []
                    seen_keys: set[str] = set()
                    for art in raw_live_articles:
                        t_key = " ".join((art.title or "").lower().split())[:72]
                        u_key = (art.canonical_url or art.source_url or "").strip().lower()
                        if (t_key and t_key in seen_keys) or (u_key and u_key in seen_keys):
                            continue
                        if t_key:
                            seen_keys.add(t_key)
                        if u_key:
                            seen_keys.add(u_key)
                        dedup_live.append(art)
                    live_articles = dedup_live
                    trace_stages.append(
                        RAGPipelineStage(
                            stage="Live Filings & News Fetch",
                            status="DONE" if live_articles else "EMPTY",
                            count=len(live_articles),
                            detail=f"Fetched {len(live_articles)} unique live items across 7 parallel feeds",
                            latency_ms=round((time.perf_counter() - t_live) * 1000, 1),
                        )
                    )
                    if live_articles:
                        with contextlib.suppress(Exception):
                            filings = [
                                a
                                for a in live_articles
                                if str((a.metadata or {}).get("document_type", "")).upper()
                                == "FILING"
                            ]
                            news_only = [
                                a
                                for a in live_articles
                                if str((a.metadata or {}).get("document_type", "")).upper()
                                != "FILING"
                            ]
                            enriched_news, _ = await ArticleContentFetcher(
                                limit=40,
                                concurrency=14,
                                timeout_seconds=3.0,
                                total_budget_seconds=5.5,
                            ).enrich(news_only)
                            live_articles = filings + enriched_news
                    seen_ids = {item.document_id for item in qualified}
                    newly_verified_docs: list[RAGIngestRequest] = []
                    for idx, art in enumerate(live_articles[:160]):
                        if art.id in seen_ids:
                            continue
                        meta = dict(art.metadata or {})
                        is_filing = str(meta.get("document_type", "")).upper() == "FILING"
                        doc_type = DocumentType.FILING if is_filing else DocumentType.NEWS
                        content_body = (art.content or "").strip()
                        if len(content_body) < 120:
                            content_body = f"{art.title}. {content_body}".strip()
                        cq = assess_content_quality(
                            title=art.title,
                            content=content_body,
                            document_type=doc_type.value,
                            source=art.source,
                            canonical_url=art.canonical_url or art.source_url,
                            extraction_status=str(meta.get("extraction_status") or "") or None,
                            published_at=art.published_at,
                        )
                        dr = decision_relevance(
                            title=art.title,
                            content=content_body,
                            document_type=doc_type.value,
                            published_at=art.published_at,
                            content_quality_score=cq.score,
                            question=question,
                        )
                        eff_cq_status = cq.status
                        eff_cq_score = cq.score
                        if eff_cq_status != "SUBSTANTIVE" and len(content_body) >= 65 and not is_filing:
                            eff_cq_status = "SUBSTANTIVE"
                            eff_cq_score = max(eff_cq_score, 0.45)
                        eff_dr = max(dr, 0.25 if len(content_body) >= 65 else dr)
                        # Never treat a bare publisher homepage (e.g. https://www.cnn.com) as a canonical article URL
                        raw_canon = art.canonical_url or meta.get("canonical_url")
                        if isinstance(raw_canon, str) and raw_canon:
                            from urllib.parse import urlparse

                            parsed_c = urlparse(raw_canon)
                            if parsed_c.path.strip("/") == "" and not parsed_c.query:
                                raw_canon = None
                        ev = Evidence(
                            document_id=art.id,
                            chunk_id=f"{art.id}:0",
                            title=art.title,
                            content=content_body,
                            source=art.source,
                            source_url=art.source_url,
                            canonical_source=art.source,
                            canonical_url=raw_canon or art.source_url,
                            symbol=symbol,
                            document_type=doc_type,
                            corpus_origin=CorpusOrigin.FRESH_NEWS,
                            published_at=art.published_at,
                            source_quality=float(meta.get("source_quality") or 0.75),
                            source_tier=int(
                                meta.get("source_tier") or (1 if is_filing else 2)
                            ),
                            source_primary=bool(
                                meta.get("source_primary") or is_filing
                            ),
                            retrieval_score=0.78 if is_filing else 0.72,
                            rank=len(qualified) + idx + 1,
                            content_quality_status=eff_cq_status,
                            content_quality_score=eff_cq_score,
                            decision_relevance_score=eff_dr,
                            metadata=meta,
                        )
                        rel = enrich_evidence_metadata(ev, identity)
                        is_symbol_tagged = bool(meta.get("symbol_tagged")) or is_filing
                        if is_symbol_tagged and rel.score < 0.85:
                            ev.entity_relevance_score = 0.88
                            ev.metadata["entity_relevance_score"] = 0.88
                        passes_entity = (
                            is_symbol_tagged
                            or (
                                not rel.is_directory_or_list
                                and not rel.negative_entity_match
                                and rel.rejection_reason != "non_financial_product_document"
                                and (rel.score >= 0.55 or search_name.lower() in f"{art.title} {content_body}".lower())
                            )
                        )
                        if passes_entity:
                            qualified.append(ev)
                            seen_ids.add(art.id)
                            if cq.is_substantive and len(newly_verified_docs) < 10:
                                with contextlib.suppress(Exception):
                                    newly_verified_docs.append(
                                        RAGIngestRequest(
                                            document=RAGDocument(
                                                title=art.title[:500],
                                                content=content_body,
                                                source=art.source[:200],
                                                source_url=art.source_url,
                                                canonical_url=raw_canon or art.source_url,
                                                symbol=symbol,
                                                company=identity.canonical_name,
                                                document_type=doc_type,
                                                published_at=art.published_at,
                                                metadata=meta,
                                            )
                                        )
                                    )
                    sel = select_evidence(
                        qualified, policy=news_policy, pre_rejected_dispositions=rej
                    )
                    if newly_verified_docs:
                        ingested_count = len(newly_verified_docs)

                        async def _bg_ingest(docs: list[RAGIngestRequest]) -> None:
                            for doc_req in docs:
                                with contextlib.suppress(Exception):
                                    await asyncio.wait_for(
                                        rag.ingest(doc_req),
                                        timeout=12.0,
                                    )

                        asyncio.create_task(_bg_ingest(list(newly_verified_docs)))
                        trace_stages.append(
                            RAGPipelineStage(
                                stage="Qdrant Corpus Auto-Ingest",
                                status="DONE",
                                count=ingested_count,
                                detail=f"Queued {ingested_count} verified docs into Qdrant (async)",
                                latency_ms=0.0,
                            )
                        )
                except Exception as exc:
                    trace_stages.append(
                        RAGPipelineStage(
                            stage="Live Filings & News Fetch",
                            status="FAILED",
                            count=0,
                            detail=f"{type(exc).__name__}: {exc}"[:160],
                        )
                    )
            ev_gate = evaluate_evidence(
                sel.selected,
                policy=build_gate_policy(),
                rejected_count=int(sel.accounting.get("rejected_candidates", 0)),
                rejection_reasons=sel.reasons,
            )
            trace_stages.append(
                RAGPipelineStage(
                    stage="Entity & Evidence Quality Gate",
                    status="DONE" if sel.selected else "EMPTY",
                    count=len(sel.selected),
                    detail=(
                        f"Accepted {len(sel.selected)} · Rejected "
                        f"{int(sel.accounting.get('rejected_candidates', 0))} · "
                        f"Gate {ev_gate.status}"
                    ),
                )
            )
            cited_ev, cit_list = attach_citations(sel.selected)
            trace = RAGPipelineTrace(
                stages=trace_stages,
                providers_used=list(dict.fromkeys(providers_used)),
                ingested_to_qdrant=ingested_count,
            )
            return cited_ev, cit_list, ev_gate, trace

        from app.services.intelligence.scanner import get_market_regime

        async def _load_calendar_and_options() -> tuple[dict[str, Any], dict[str, Any]]:
            """Fetch upcoming earnings calendar and options chain telemetry with bounded timeouts."""
            cal_info: dict[str, Any] = {}
            opt_info: dict[str, Any] = {}
            try:
                from external.yahoo_finance.client import YahooFinanceClient

                yf_client = YahooFinanceClient()

                def _fetch_cal() -> dict[str, Any]:
                    raw_cal = yf_client.fetch_calendar(symbol)
                    if not isinstance(raw_cal, dict):
                        return {}
                    parsed: dict[str, Any] = {}
                    ed = raw_cal.get("Earnings Date")
                    if isinstance(ed, (list, tuple)) and ed:
                        ed_val = ed[0]
                    else:
                        ed_val = ed
                    if ed_val is not None:
                        try:
                            if hasattr(ed_val, "date"):
                                ed_date = ed_val.date()
                            else:
                                ed_date = datetime.fromisoformat(str(ed_val)[:10]).date()
                            parsed["next_earnings_date"] = ed_date.isoformat()
                            parsed["days_until_earnings"] = (ed_date - datetime.now(UTC).date()).days
                        except Exception:
                            pass
                    if raw_cal.get("Earnings Average") is not None:
                        parsed["eps_estimate"] = float(raw_cal["Earnings Average"])
                    if raw_cal.get("Revenue Average") is not None:
                        parsed["revenue_estimate"] = float(raw_cal["Revenue Average"])
                    ex_div = raw_cal.get("Ex-Dividend Date")
                    if ex_div is not None:
                        parsed["ex_dividend_date"] = str(ex_div)[:10]
                    return parsed

                def _fetch_opt() -> dict[str, Any]:
                    # Yahoo options chains are primarily available on US tickers
                    if "." in symbol:
                        return {}
                    raw_opt = yf_client.fetch_options_chain(symbol)
                    contracts = list(raw_opt.get("options") or [])
                    if not contracts:
                        return {}
                    calls = [c for c in contracts if c.get("option_type") == "call"]
                    puts = [c for c in contracts if c.get("option_type") == "put"]
                    call_oi = sum(int(c.get("open_interest") or 0) for c in calls)
                    put_oi = sum(int(c.get("open_interest") or 0) for c in puts)
                    if call_oi <= 0 and put_oi <= 0:
                        return {}
                    pcr = round(put_oi / max(call_oi, 1), 3)
                    call_wall = max(calls, key=lambda c: int(c.get("open_interest") or 0), default=None)
                    put_wall = max(puts, key=lambda c: int(c.get("open_interest") or 0), default=None)
                    return {
                        "pcr": pcr,
                        "call_oi": call_oi,
                        "put_oi": put_oi,
                        "call_wall": float(call_wall["strike"]) if call_wall else None,
                        "put_wall": float(put_wall["strike"]) if put_wall else None,
                        "expiry": str(contracts[0].get("expiry") or ""),
                        "contracts": contracts,
                    }

                cal_res, opt_res = await asyncio.gather(
                    asyncio.wait_for(asyncio.to_thread(_fetch_cal), timeout=4.0),
                    asyncio.wait_for(asyncio.to_thread(_fetch_opt), timeout=4.5),
                    return_exceptions=True,
                )
                if isinstance(cal_res, dict):
                    cal_info = cal_res
                if isinstance(opt_res, dict):
                    opt_info = opt_res
            except Exception:
                pass
            return cal_info, opt_info

        # Launch market OHLCV, events, macro regime, and calendar+options IMMEDIATELY in background
        # while awaiting only fast/cached fundamentals to resolve the legal company name.
        # As soon as identity is enriched (~0 ms if cached), _load_rag() starts in parallel with them!
        market_task = asyncio.create_task(_load_market())
        events_task = asyncio.create_task(self._events.get(symbol))
        regime_task = asyncio.create_task(get_market_regime())
        cal_opt_task = asyncio.create_task(_load_calendar_and_options())

        try:
            fund_res: Any = await self._fundamentals.get(symbol)
        except Exception as exc:
            fund_res = exc

        if not isinstance(fund_res, BaseException) and fund_res is not None:
            fund_obj = fund_res
            fundamentals_dict = fund_res.model_dump()
            # Enrich CompanyIdentity with legal company name when not already a curated known entity
            if fund_res.company and (
                identity.canonical_name.upper() in {symbol.upper(), symbol.split(".")[0].upper()}
                or len(fund_res.company) > len(identity.canonical_name)
            ):
                identity = resolve_company(symbol, company=fund_res.company)

        # Now run Qdrant + live filings/news concurrently with the in-flight market/regime/events/options tasks
        market_res, events_res, regime_res, cal_opt_res, rag_res = await asyncio.gather(
            market_task,
            events_task,
            regime_task,
            cal_opt_task,
            _load_rag(),
            return_exceptions=True,
        )
        macro_regime: dict[str, Any] = (
            regime_res if isinstance(regime_res, dict) else {}
        )

        closes: list[float] = []
        timestamps: list[Any] = []
        if not isinstance(market_res, BaseException):
            market_snapshot, derivatives, closes, timestamps = market_res
        if not isinstance(events_res, BaseException) and events_res:
            events_list = [ev.model_dump() for ev in events_res[:8]]

        if not isinstance(cal_opt_res, BaseException):
            cal_info, opt_info = cal_opt_res
            if cal_info:
                market_snapshot["calendar"] = cal_info
                if cal_info.get("next_earnings_date"):
                    events_list.insert(
                        0,
                        {
                            "event_type": "earnings_calendar",
                            "title": f"Upcoming earnings on {cal_info['next_earnings_date']}",
                            "event_date": cal_info["next_earnings_date"],
                            "days_until": cal_info.get("days_until_earnings"),
                            "eps_estimate": cal_info.get("eps_estimate"),
                            "source": "Yahoo Finance Calendar",
                        },
                    )
            if opt_info and not derivatives.get("pcr"):
                spot = market_snapshot.get("price")
                atm_iv: float | None = None
                if isinstance(spot, (int, float)) and spot > 0 and opt_info.get("contracts"):
                    atm_candidates = sorted(
                        (
                            c
                            for c in opt_info["contracts"]
                            if isinstance(c.get("implied_volatility"), (int, float))
                            and 0.05 <= float(c["implied_volatility"]) <= 3.0
                        ),
                        key=lambda c: abs(float(c.get("strike") or 0.0) - float(spot)),
                    )[:4]
                    if atm_candidates:
                        atm_iv = round(
                            (sum(float(c["implied_volatility"]) for c in atm_candidates) / len(atm_candidates)) * 100.0,
                            1,
                        )
                derivatives = {
                    **derivatives,
                    "pcr": opt_info.get("pcr"),
                    "call_oi": opt_info.get("call_oi"),
                    "put_oi": opt_info.get("put_oi"),
                    "call_wall": opt_info.get("call_wall"),
                    "put_wall": opt_info.get("put_wall"),
                    "atm_iv_pct": atm_iv,
                    "expiry": opt_info.get("expiry"),
                    "source": "Yahoo Options Chain",
                }

        rag_trace = RAGPipelineTrace()
        if not isinstance(rag_res, BaseException):
            cited_evidence, citations, gate, rag_trace = rag_res
        else:
            gate = evaluate_evidence([], policy=build_gate_policy())

        if len(closes) >= 20:
            try:
                fc_service = self._forecasting or ForecastingService()
                fc_resp = await fc_service.forecast(
                    symbol,
                    closes,
                    timestamps,
                    horizon,
                    current_price=market_snapshot.get("price") or closes[-1],
                )
                forecast_dict = fc_resp.ensemble.model_dump()
            except Exception:
                forecast_dict = {"status": "UNAVAILABLE"}

        signal_result: SignalResult | None = None
        try:
            tech_s, tech_c = technical_score(
                market_snapshot.get("indicators") or {},
                market_snapshot.get("price"),
            )
            fund_s, fund_c = fundamental_score(fund_obj) if fund_obj is not None else (0.0, 0.0)
            articles = [
                NewsArticle(
                    id=ev.document_id or ev.chunk_id,
                    title=ev.title,
                    content=ev.content[:240],
                    source=ev.source,
                    source_url=ev.source_url,
                    published_at=ev.published_at,
                    retrieved_at=datetime.now(UTC),
                    metadata=dict(ev.metadata or {}),
                )
                for ev in cited_evidence
            ]
            news_s, news_c = news_score(articles)
            rag_s, rag_c = rag_score([ev.model_dump() for ev in cited_evidence])
            signal_result = aggregate(
                technical=ComponentScore(tech_s, tech_c, 0.35),
                fundamental=ComponentScore(fund_s, fund_c, 0.25),
                news=ComponentScore(news_s, news_c, 0.20),
                rag=ComponentScore(rag_s, rag_c, 0.15),
                events=ComponentScore(0.0, 0.3 if events_list else 0.0, 0.05),
            )
        except Exception:
            signal_result = None

        llm = self._llm_provider or (get_llm_provider() if use_llm else None)
        from app.services.agents.llm_router import select_llm_route

        route = select_llm_route("coordinator")
        # Serialize local Ollama (sem=1) with fail-fast timeout so two agents never stall
        # each other on a single CPU/GPU model; allow sem=3 when cloud LLM burst is configured.
        llm_sem_size = 3 if route.tier == "cloud_burst" else 1
        llm_timeout = route.timeout_seconds if route.tier == "cloud_burst" else min(float(route.timeout_seconds), 6.0)
        ctx = AgentExecutionContext(
            symbol=symbol,
            canonical_name=identity.canonical_name,
            region=identity.region,
            horizon=horizon,
            question=question,
            market_snapshot=market_snapshot,
            derivatives=derivatives,
            fundamentals=fundamentals_dict,
            macro_regime=macro_regime,
            events=events_list,
            forecast=forecast_dict,
            evidence=cited_evidence,
            citations=citations,
            evidence_gate=gate,
            portfolio_equity=portfolio_equity,
            existing_position_pct=existing_position_pct,
            use_llm=use_llm,
            llm=llm,
            prompt_service=self._prompt_service,
            llm_timeout_seconds=llm_timeout,
            llm_semaphore=asyncio.Semaphore(llm_sem_size),
        )
        return ctx, signal_result, rag_trace

    @staticmethod
    def _build_conviction(
        *,
        specialist_reports: list[AgentReport],
        decision: DecisionEngineOutput,
        risk_validation: RiskEngineOutput,
        gate: EvidenceGateResult | None,
        debate_result: dict[str, Any] | None = None,
        system_health: dict[str, Any] | None = None,
    ) -> ConvictionSummary:
        """Compute unified, regime-weighted X/100 Conviction Score across all 9 specialists,
        the Bull vs. Bear Judge, Temporal Fact-Cancellation Toll, R:R, and Supervisor Health.
        """
        by_name = {r.agent: r for r in specialist_reports}
        target_dir = (
            "BULLISH"
            if decision.score >= 0.05
            else "BEARISH"
            if decision.score <= -0.05
            else "NEUTRAL"
        )

        def _pillar_from_agent(
            label: str, agent_key: str, fallback_detail: str
        ) -> ConvictionPillar:
            rep = by_name.get(agent_key)
            if rep is None or rep.direction == "UNAVAILABLE":
                return ConvictionPillar(
                    pillar=label, status="WEAK", aligned=False, detail=fallback_detail
                )
            st = (
                "BULLISH"
                if rep.direction == "BULLISH"
                else "BEARISH"
                if rep.direction == "BEARISH"
                else "NEUTRAL"
            )
            wt_pct = int(round(float((decision.applied_weights or {}).get(agent_key, 0.0)) * 100))
            aligned = st == target_dir and target_dir != "NEUTRAL"
            wt_note = f" · {wt_pct}% wt" if wt_pct > 0 else ""
            return ConvictionPillar(
                pillar=label,
                status=st,
                aligned=aligned,
                detail=f"{st} ({int(round(rep.confidence * 100))}%{wt_note})",
            )

        ev_count = gate.company_evidence_count if gate is not None else 0
        ev_status = gate.status if gate is not None else "NO_EVIDENCE"
        ev_ok = ev_count >= 2 or ev_status in {"SUFFICIENT_EVIDENCE", "STRONG_EVIDENCE"}
        ev_pillar = ConvictionPillar(
            pillar="Evidence & Filings",
            status="BULLISH" if ev_ok and target_dir == "BULLISH" else "BEARISH" if ev_ok and target_dir == "BEARISH" else "NEUTRAL" if ev_ok else "WEAK",
            aligned=ev_ok,
            detail=f"{ev_count} verified sources ({ev_status.replace('_', ' ').title()})",
        )

        rr = risk_validation.risk_reward_ratio
        rr_ok = rr is not None and rr >= 1.5
        rr_pillar = ConvictionPillar(
            pillar="Risk / Reward",
            status="BULLISH" if rr_ok else "WEAK",
            aligned=rr_ok,
            detail=f"{rr:.2f}x R:R" if rr is not None else "No trade setup",
        )

        db_verdict = str((debate_result or {}).get("verdict") or "SKIPPED")
        db_net = float((debate_result or {}).get("net_judge_score") or 0.0)
        cred_toll = float((debate_result or {}).get("credibility_toll") or 0.0)
        cancelled_n = int(len((debate_result or {}).get("cancelled_facts") or []))
        judge_pillar = ConvictionPillar(
            pillar="Bull vs. Bear Judge",
            status=(
                "BULLISH"
                if db_verdict == "BULL_PREVAILS"
                else "BEARISH"
                if db_verdict == "BEAR_PREVAILS"
                else "NEUTRAL"
            ),
            aligned=(
                (db_verdict == "BULL_PREVAILS" and target_dir == "BULLISH")
                or (db_verdict == "BEAR_PREVAILS" and target_dir == "BEARISH")
            ),
            detail=(
                f"{db_verdict.replace('_', ' ')} (net {db_net:+.2f}"
                + (f", -{int(round(cred_toll * 100))}pt toll" if cred_toll > 0 else "")
                + ")"
            ),
        )

        # Unified 0-100 Score Allocation:
        # 1) 9-Specialist Regime-Weighted Committee (up to 55 pts)
        comm_pts = 55.0 * min(1.0, abs(float(decision.score)) * 1.15)
        # 2) Bull vs. Bear Judge Alignment & Survival (up to 25 pts)
        if db_verdict == "BULL_PREVAILS" and decision.score >= 0:
            judge_pts = 20.0 + min(5.0, abs(db_net) * 10.0)
        elif db_verdict == "BEAR_PREVAILS" and decision.score <= 0:
            judge_pts = 20.0 + min(5.0, abs(db_net) * 10.0)
        elif db_verdict == "DEADLOCK_REDUCE_SIZE":
            judge_pts = 11.0
        else:
            judge_pts = 6.0
        # 3) Risk/Reward & Evidence Quality (up to 12 pts)
        rr_pts = 6.0 if (rr is not None and rr >= 2.0) else (4.0 if rr_ok else 1.5)
        ev_pts = 6.0 if ev_count >= 5 else (4.5 if ev_ok else 2.0)
        # 4) System Health Baseline (up to 8 pts) & Safety Dampener
        sys_h = float((system_health or {}).get("system_health_score") or 90.0)
        health_pts = 8.0 * max(0.25, min(1.0, sys_h / 100.0))
        # 5) Asymmetric Credibility Toll Deduction for Cancelled Deals / Broken Commitments
        toll_deduction = min(18.0, cred_toll * 36.0)

        raw_total = comm_pts + judge_pts + rr_pts + ev_pts + health_pts - toll_deduction
        if sys_h < 60.0:
            raw_total *= 0.72
        elif sys_h < 75.0:
            raw_total *= 0.88
        score = int(round(max(0.0, min(100.0, raw_total))))

        pillars = [
            _pillar_from_agent("Technicals", "TechnicalAnalysisAgent", "No technical data"),
            _pillar_from_agent("Chartist", "ChartPatternAgent", "No patterns"),
            _pillar_from_agent("Fundamentals", "FundamentalAnalysisAgent", "No KPIs"),
            _pillar_from_agent("News & Filings", "NewsAnalysisAgent", "No news"),
            _pillar_from_agent("Forecast 4/4", "ForecastAgent", "No forecast"),
            _pillar_from_agent("Macro & Sector", "MacroAnalysisAgent", "No macro data"),
            _pillar_from_agent("Competitors", "CompetitorBenchmarkAgent", "No peer data"),
            _pillar_from_agent("Backtester + DSR", "BacktestValidationAgent", "No backtest"),
            _pillar_from_agent("Hedge Fund Quant", "QuantHedgeFundAgent", "No quant data"),
            judge_pillar,
            ev_pillar,
            rr_pillar,
        ]
        # Keep top-5 core summary alignment count for compact ring while exposing all 12 factors
        aligned_count = sum(1 for p in pillars[:9] if p.aligned)
        if score >= 82 and db_verdict != "BEAR_PREVAILS":
            grade = "A+"
        elif score >= 70:
            grade = "A"
        elif score >= 55:
            grade = "B"
        elif score >= 40:
            grade = "C"
        else:
            grade = "NO-TRADE"

        toll_phrase = f" ({cancelled_n} cancelled claim penalty applied)" if cancelled_n > 0 else ""
        headline = (
            f"{aligned_count}/9 specialists aligned · Judge: {db_verdict.replace('_', ' ')} "
            f"({grade} · {score}/100){toll_phrase}"
        )
        return ConvictionSummary(
            score_0_100=score,
            grade=grade,
            aligned_count=aligned_count,
            total_pillars=9,
            headline=headline,
            pillars=pillars,
        )

    async def run_single_agent(
        self,
        agent_name: str,
        request: MultiAgentAnalyzeRequest,
    ) -> dict[str, Any]:
        """Run one atomic specialist agent (for visual node-per-agent n8n workflows)."""
        clean_symbol = request.symbol.strip().upper()
        identity = resolve_company(clean_symbol)
        ctx, _, trace = await self._gather_execution_context(
            symbol=clean_symbol,
            identity=identity,
            horizon=request.horizon,
            question=request.question,
            use_llm=request.use_llm,
            existing_position_pct=request.existing_position_pct,
            portfolio_equity=request.portfolio_equity,
        )
        key = agent_name.strip().lower().replace("agent", "").replace("-", "").replace("_", "")
        pool = [*self._specialists, self._risk_manager, self._coordinator]
        selected = next(
            (
                a
                for a in pool
                if a.name.lower().replace("agent", "") == key
                or key in a.name.lower()
            ),
            None,
        )
        if selected is None:
            raise ValueError(
                f"Unknown agent '{agent_name}'. Available: "
                + ", ".join(a.name for a in pool)
            )
        report = await selected.execute(ctx)
        return {
            "symbol": clean_symbol,
            "canonical_name": identity.canonical_name,
            "agent": report.agent,
            "report": report.model_dump(mode="json"),
            "rag_trace": trace.model_dump(mode="json"),
            "evidence_count": len(ctx.evidence),
        }

    @staticmethod
    def _build_company_overview(ctx: AgentExecutionContext) -> str | None:
        """Return a concise single-paragraph plain-English company description."""
        fund = ctx.fundamentals or {}
        raw = " ".join(str(fund.get("business_summary") or "").split()).strip()
        if raw:
            if len(raw) <= 420:
                return raw
            # Trim cleanly at a sentence boundary within 420 chars.
            cutoff = raw[:420]
            last_period = max(cutoff.rfind(". "), cutoff.rfind("! "), cutoff.rfind("? "))
            if last_period >= 140:
                return cutoff[: last_period + 1].strip()
            return cutoff.rsplit(" ", 1)[0].rstrip(",;:") + "..."

        sector = str(fund.get("sector") or "").strip()
        industry = str(fund.get("industry") or "").strip()
        if industry and sector and industry.lower() != sector.lower():
            return f"{ctx.canonical_name} operates in the {industry} industry within the {sector} sector."
        if industry or sector:
            return f"{ctx.canonical_name} operates in the {industry or sector} sector."
        return None

    async def run(
        self,
        request: MultiAgentAnalyzeRequest,
        *,
        preloaded_context: AgentExecutionContext | None = None,
        signal_result: SignalResult | None = None,
        on_event: Any | None = None,
    ) -> MultiAgentAnalysisResponse:
        """Execute the compiled LangGraph workflow and return structured analysis."""
        run_start = time.perf_counter()
        graph = self._build_graph(preloaded_context=preloaded_context, on_event=on_event)
        initial_state: MultiAgentGraphState = {
            "request": request,
            "timings_ms": {},
        }
        if signal_result is not None:
            initial_state["signal_result"] = signal_result

        final_state = await graph.ainvoke(initial_state)
        ctx: AgentExecutionContext = final_state["context"]
        specialist_reports: list[AgentReport] = final_state["specialist_reports"]
        coordinator: AgentReport = final_state["coordinator_report"]
        advisory_risk: AgentReport = final_state["advisory_risk_report"]
        decision: DecisionEngineOutput = final_state["decision"]
        risk_validation: RiskEngineOutput = final_state["risk_validation"]
        timings: dict[str, float] = dict(final_state.get("timings_ms") or {})
        timings["total"] = round((time.perf_counter() - run_start) * 1000, 2)

        prompt_versions: dict[str, str] = {}
        for rep in [*specialist_reports, advisory_risk, coordinator]:
            if rep.prompt_version:
                prompt_versions[rep.agent] = rep.prompt_version

        gate = ctx.evidence_gate
        from app.domain.schemas.trade_plan import TradeHorizon
        from app.services.agents.explainer import ExplainerAgent
        from app.services.calibration import compute_walk_forward_calibration
        from app.services.decision.horizons import build_trade_plan

        closes = list(ctx.market_snapshot.get("_closes") or [])
        calibrations, _ = compute_walk_forward_calibration(closes)
        comp = decision.component_scores
        horizon_map: dict[str, TradeHorizon] = {
            "short": "swing",
            "medium": "positional",
            "long": "long_term",
        }
        primary_hz: TradeHorizon = horizon_map.get(str(request.horizon), "positional")
        trade_plan = build_trade_plan(
            symbol=ctx.symbol,
            canonical_name=ctx.canonical_name,
            current_price=(
                float(ctx.market_snapshot["price"])
                if isinstance(ctx.market_snapshot.get("price"), (int, float))
                else None
            ),
            technical_score=float(comp.get("TechnicalAnalysisAgent", decision.score)),
            fundamental_score=float(comp.get("FundamentalAnalysisAgent", 0.0)),
            forecast_score=float(comp.get("ForecastAgent", 0.0)),
            news_score=float(comp.get("NewsAnalysisAgent", 0.0)),
            market_snapshot=ctx.market_snapshot,
            fundamentals=ctx.fundamentals,
            evidence_gate=gate,
            calibrations=calibrations,
            risk_approved_action=(
                risk_validation.decision_after_risk if risk_validation.approved else None
            ),
        )
        plain_summary = await ExplainerAgent().explain(
            trade_plan,
            primary_horizon=primary_hz,
            use_llm=False,
            llm=None,
        )
        conviction = self._build_conviction(
            specialist_reports=specialist_reports,
            decision=decision,
            risk_validation=risk_validation,
            gate=gate,
        )
        chart_rep = next(
            (r for r in specialist_reports if r.agent == "ChartPatternAgent"),
            None,
        )
        chart_data = dict(chart_rep.supporting_data or {}) if chart_rep else {}
        primary_rec = trade_plan.horizons.get(primary_hz) if trade_plan else None
        chart_annotations = ChartAnnotations(
            recommended_indicators=list(chart_data.get("recommended_indicators") or ["ema20", "rsi"]),
            detected_patterns=list(chart_data.get("detected_patterns") or []),
            trend_verdict=str(chart_data.get("trend_verdict") or (chart_rep.direction if chart_rep else "NEUTRAL")),
            summary=chart_rep.summary if chart_rep else "",
            support_levels=[float(x) for x in (ctx.market_snapshot.get("support") or []) if isinstance(x, (int, float))],
            resistance_levels=[float(x) for x in (ctx.market_snapshot.get("resistance") or []) if isinstance(x, (int, float))],
            entry_zone=list(primary_rec.entry_zone) if primary_rec else [],
            stop_loss=primary_rec.stop_loss if primary_rec else risk_validation.stop_loss,
            target_1=primary_rec.target_1 if primary_rec else risk_validation.take_profit,
            target_2=primary_rec.target_2 if primary_rec else None,
        )

        rag_trace = final_state.get("rag_trace") or RAGPipelineTrace()
        company_overview = self._build_company_overview(ctx)

        # Proprietary LightGBM Alpha Ranker & Calibrated Triple-Barrier Meta-Labeler inference
        ml_prediction: dict[str, Any] | None = None
        if len(closes) >= 60:
            try:
                import numpy as _np

                from app.ml.features import compute_live_feature_vector
                from app.ml.registry import get_quant_registry
                from app.services.mlops.metrics import ML_INFERENCE_LATENCY

                reg = get_quant_registry()
                if reg.is_ready():
                    bars = list(ctx.market_snapshot.get("_bars") or [])
                    highs = _np.asarray([float(b["high"]) for b in bars], dtype=float) if len(bars) == len(closes) else None
                    lows = _np.asarray([float(b["low"]) for b in bars], dtype=float) if len(bars) == len(closes) else None
                    vols = _np.asarray([float(b.get("volume") or 0.0) for b in bars], dtype=float) if len(bars) == len(closes) else None
                    m_reg = ctx.macro_regime or {}
                    reg_indices = m_reg.get("regional_indices") or {}
                    home_idx = reg_indices.get(ctx.region) or reg_indices.get("US") or {}
                    b20 = float(home_idx.get("ret_20_pct") or 0.0) / 100.0
                    b60 = float(home_idx.get("ret_60_pct") or 0.0) / 100.0
                    vix_v = float(m_reg.get("india_vix") if ctx.region == "IN" and m_reg.get("india_vix") else (m_reg.get("us_vix") or 16.0))
                    fvec = compute_live_feature_vector(
                        _np.asarray(closes, dtype=float),
                        highs=highs,
                        lows=lows,
                        volumes=vols,
                        bench_ret_20d=b20,
                        bench_ret_60d=b60,
                        vix_level=vix_v,
                    )
                    if fvec is not None:
                        t_ml = time.perf_counter()
                        alpha_res = reg.predict_alpha_rank(fvec)
                        meta_res = reg.predict_meta_win_prob(fvec)
                        ML_INFERENCE_LATENCY.labels(model_type="quant_ensemble").observe(time.perf_counter() - t_ml)
                        if alpha_res or meta_res:
                            ml_prediction = {
                                "model_version": (meta_res or alpha_res or {}).get("model_version"),
                                "alpha_score_0_100": (alpha_res or {}).get("alpha_score_0_100"),
                                "calibrated_win_prob": (meta_res or {}).get("calibrated_win_prob"),
                                "raw_win_prob": (meta_res or {}).get("raw_win_prob"),
                                "challenger_version": (meta_res or {}).get("challenger_version"),
                                "challenger_win_prob": (meta_res or {}).get("challenger_win_prob"),
                                "oos_brier_score": (meta_res or {}).get("oos_brier_score"),
                                "oos_roc_auc": (meta_res or {}).get("oos_roc_auc"),
                                "top_drivers": (meta_res or alpha_res or {}).get("top_drivers", []),
                                "feature_snapshot": {k: round(float(v), 5) for k, v in fvec.items()},
                            }
            except Exception:
                ml_prediction = None

        research_memory: dict[str, Any] | None = None
        try:
            from app.services.agents.memory import compare_and_update_memory

            px_now = ctx.market_snapshot.get("price")
            alpha_now = (ml_prediction or {}).get("alpha_score_0_100")
            research_memory = compare_and_update_memory(
                symbol=ctx.symbol,
                horizon=request.horizon,
                action=str(decision.action),
                price=float(px_now) if isinstance(px_now, (int, float)) else None,
                ml_alpha=float(alpha_now) if isinstance(alpha_now, (int, float)) else None,
                summary=plain_summary,
            )
        except Exception:
            research_memory = None

        # Phase 3 & 4: FinMem Retrieval + Always-On Bull/Bear Courtroom + Fact Cancellation + Supervisor
        debate_result: dict[str, Any] | None = None
        system_health: dict[str, Any] | None = None
        try:
            from app.services.agents.debate import run_adversarial_debate
            from app.services.agents.finmem import FinMemLayeredStore
            from app.services.agents.supervisor import evaluate_system_health

            if not hasattr(self, "_finmem_store"):
                self._finmem_store = FinMemLayeredStore()
            prior_lessons = self._finmem_store.retrieve(ctx.symbol, limit=3)

            serialized_reports = [r.model_dump(mode="json") for r in specialist_reports]
            evidence_dicts = [
                e.model_dump(mode="json") if hasattr(e, "model_dump") else dict(e)
                for e in (ctx.evidence or [])
                if e is not None
            ]
            allowed_cids = ctx.allowed_citation_ids()
            debate_result = run_adversarial_debate(
                serialized_reports,
                float(decision.score),
                allowed_citation_ids=allowed_cids,
                evidence_items=evidence_dicts,
                finmem_lessons=prior_lessons,
                max_rounds=2,
                always_run=True,
            )
            system_health = evaluate_system_health(
                serialized_reports,
                allowed_citation_ids=allowed_cids,
                debate_result=debate_result,
            )
            # Blend Judge net score + credibility toll directly into DecisionEngine score (25% judge weight)
            net_judge = float(debate_result.get("net_judge_score") or 0.0)
            cred_toll = float(debate_result.get("credibility_toll") or 0.0)
            adj_score = max(-1.0, min(1.0, 0.75 * float(decision.score) + 0.25 * net_judge - cred_toll * 0.12))
            if abs(adj_score - float(decision.score)) >= 0.01:
                decision = decision.model_copy(update={"score": round(adj_score, 4)})
            # Re-compute unified 12-factor X/100 conviction WITH Judge + Cancelled Fact Toll + Health
            conviction = self._build_conviction(
                specialist_reports=specialist_reports,
                decision=decision,
                risk_validation=risk_validation,
                gate=gate,
                debate_result=debate_result,
                system_health=system_health,
            )
            # Apply Debate / Supervisor sizing haircut safely without overriding Risk Engine hard blocks
            comb_mult = min(
                float(debate_result.get("size_multiplier", 1.0)),
                float(system_health.get("recommended_size_haircut", 1.0)),
            )
            if comb_mult < 1.0 and risk_validation.recommended_position_pct > 0:
                risk_validation = risk_validation.model_copy(
                    update={
                        "recommended_position_pct": round(
                            risk_validation.recommended_position_pct * comb_mult, 4
                        ),
                        "warnings": list(risk_validation.warnings)
                        + [
                            f"Debate/Supervisor sizing haircut applied ({comb_mult:.2f}x): "
                            f"{debate_result.get('verdict')} / Health {system_health.get('system_health_score')}/100"
                        ],
                    }
                )
            # Store run takeaway into FinMem 3-tier store
            self._finmem_store.add(
                ctx.symbol,
                "short_term",
                f"{decision.action} ({decision.score:+.2f}) | Debate: {debate_result.get('verdict')} | Health: {system_health.get('system_health_score')}/100",
                importance=0.72,
                tags=(str(decision.action), str(debate_result.get("verdict"))),
            )
        except Exception:
            debate_result = None
            system_health = None

        return MultiAgentAnalysisResponse(
            run_id=str(uuid.uuid4()),
            symbol=ctx.symbol,
            canonical_name=ctx.canonical_name,
            horizon=request.horizon,
            question=ctx.question,
            evidence_status=gate.status if gate is not None else "NO_EVIDENCE",
            evidence_confidence=round(float(gate.score), 4) if gate is not None else 0.0,
            agent_reports=specialist_reports,
            coordinator_report=coordinator,
            advisory_risk_report=advisory_risk,
            decision=decision,
            risk_validation=risk_validation,
            trade_plan=trade_plan,
            chart_annotations=chart_annotations,
            plain_english_summary=plain_summary,
            company_overview=company_overview,
            ml_prediction=ml_prediction,
            research_memory=research_memory,
            debate_result=debate_result,
            system_health=system_health,
            conviction=conviction,
            rag_trace=rag_trace,
            evidence=list(ctx.evidence),
            citations=list(ctx.citations),
            timings_ms=timings,
            prompt_versions=prompt_versions,
            generated_at=datetime.now(UTC),
        )

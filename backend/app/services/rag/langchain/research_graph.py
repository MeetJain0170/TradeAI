"""Bounded LangGraph workflow for TradeAI evidence-grounded research."""

from __future__ import annotations

import asyncio
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, TypedDict

from langgraph.graph import END, StateGraph

from app.domain.schemas.rag import (
    Citation,
    CorpusOrigin,
    Evidence,
    EvidencePack,
    RAGSearchRequest,
)
from app.domain.schemas.research import (
    FundamentalResearch,
    FundamentalsSnapshot,
    MarketResearchSnapshot,
    ResearchAnalysis,
    ResearchClaim,
    ResearchRequest,
    SentimentSummary,
    SignalComponent,
    TechnicalResearch,
)
from app.services.rag.citations import (
    attach_citations,
    citation_cap,
    citation_report,
    validate_claims,
)
from app.services.rag.context_budget import PromptBlock, fit_prompt
from app.services.rag.langchain.prompt_templates import (
    SYNTHESIS_JSON_SCHEMA,
    SYSTEM_PROMPT_TEMPLATE,
    prompt_versions_snapshot,
)
from app.services.rag.service import RAGService
from app.services.research.dedup import deduplicate
from app.services.research.entity import (
    CompanyIdentity,
    resolve_company,
)
from app.services.research.evidence_gate import EvidenceGateResult, evaluate_evidence
from app.services.research.evidence_selection import (
    CandidateDisposition,
    SelectionPolicy,
    select_evidence,
)
from app.services.research.sentiment import analyze as analyze_sentiment
from app.services.research.signal import (
    ComponentScore,
    aggregate,
    fundamental_score,
    news_score,
    rag_score,
    technical_score,
)
from app.services.research.source_registry import canonical_source, source_quality
from app.services.research.url_resolution import CanonicalURLResolver

if TYPE_CHECKING:
    from app.services.research.orchestrator import ResearchOrchestrator


@dataclass(slots=True)
class StageTelemetry:
    """Observable per-node execution metric."""

    stage_name: str
    duration_ms: float
    input_count: int
    output_count: int
    status: str = "SUCCESS"
    error: str | None = None
    model_name: str | None = None
    cache_hit: bool | None = None
    token_count: int | None = None


class ResearchGraphState(TypedDict, total=False):
    """Typed state shared across bounded LangGraph research nodes."""

    request: ResearchRequest
    symbol: str
    started_at: float
    identity: CompanyIdentity
    company: str
    region: str
    horizon: str
    enhanced_question: str
    query_plan: list[str]

    quote: Any
    market_snapshot: MarketResearchSnapshot
    technical_context: dict[str, Any]
    fundamentals: FundamentalsSnapshot | None
    events: list[Any]
    event_groups: dict[str, list[Any]]
    derivative: Any

    articles: list[Any]
    sentiment: SentimentSummary
    fetch_summary: dict[str, Any]
    persistent_evidence: list[Evidence]
    fresh_evidence: list[Evidence]
    rag_search_error: str | None
    rag_ingest_error: str | None
    rag_ingest_status: str
    corpus_status: dict[str, Any]
    rag_diagnostics: dict[str, Any]

    fused_evidence: list[Evidence]
    entity_valid_evidence: list[Evidence]
    rejected_evidence_count: int
    rejection_reasons: dict[str, int]
    pre_rejected_dispositions: dict[str, int]
    selected_evidence: list[Evidence]
    context_evidence: list[Evidence]
    excluded_non_substantive: int
    candidate_accounting: dict[str, Any]
    selection_stats: dict[str, Any]
    selection_reasons: dict[str, int]

    evidence_gate: EvidenceGateResult
    citations: list[Citation]
    evidence_confidence: float
    confidence_caps: list[str]
    citation_status_counts: dict[str, int]
    evidence_pack: EvidencePack
    missing_evidence: list[str]

    retry_count: int
    max_retries: int

    technical: TechnicalResearch
    fundamentals_view: FundamentalResearch
    forecast: Any
    signal_result: Any
    final_signal: str
    final_score: float
    final_confidence: float
    forecast_alignment: str
    entry_zone: list[float]
    invalidation: float | None
    risk_reward: float | None
    trade_readiness: str

    context_budget: dict[str, Any]
    prompt: str
    system_prompt: str
    generated: dict[str, Any]
    llm_status: str
    claims: list[ResearchClaim]
    claim_validation_stats: dict[str, int]
    summary: str
    catalysts: list[str]
    risks: list[str]
    decision_context: Any

    timings_ms: dict[str, float]
    stage_telemetry: list[dict[str, Any]]
    errors: list[str]
    analysis: ResearchAnalysis


def _record_stage(
    state: ResearchGraphState,
    telemetry: StageTelemetry,
) -> tuple[dict[str, float], list[dict[str, Any]]]:
    timings = dict(state.get("timings_ms") or {})
    timings[f"{telemetry.stage_name}_ms"] = round(telemetry.duration_ms, 2)
    records = list(state.get("stage_telemetry") or [])
    records.append(asdict(telemetry))
    return timings, records


class ResearchGraphRunner:
    """Bounded LangGraph runner orchestrating TradeAI's RAG research flow."""

    def __init__(
        self,
        orchestrator: ResearchOrchestrator,
        *,
        max_retries: int = 1,
    ) -> None:
        self.orchestrator = orchestrator
        self.max_retries = max(0, max_retries)
        self._graph = self._compile_graph()

    def _compile_graph(self) -> Any:
        workflow = StateGraph(ResearchGraphState)
        workflow.add_node("company_resolution", self._node_company_resolution)
        workflow.add_node("research_planning", self._node_research_planning)
        workflow.add_node("parallel_retrieval", self._node_parallel_retrieval)
        workflow.add_node("candidate_fusion", self._node_candidate_fusion)
        workflow.add_node("evidence_qualification", self._node_evidence_qualification)
        workflow.add_node("evidence_gate", self._node_evidence_gate)
        workflow.add_node("missing_evidence_analysis", self._node_missing_evidence)
        workflow.add_node("bounded_retry_retrieval", self._node_bounded_retry)
        workflow.add_node("financial_integration", self._node_financial_integration)
        workflow.add_node("forecast_integration", self._node_forecast_integration)
        workflow.add_node("structured_synthesis", self._node_structured_synthesis)
        workflow.add_node("claim_validation", self._node_claim_validation)
        workflow.add_node("report_assembly", self._node_report_assembly)

        workflow.set_entry_point("company_resolution")
        workflow.add_edge("company_resolution", "research_planning")
        workflow.add_edge("research_planning", "parallel_retrieval")
        workflow.add_edge("parallel_retrieval", "candidate_fusion")
        workflow.add_edge("candidate_fusion", "evidence_qualification")
        workflow.add_edge("evidence_qualification", "evidence_gate")
        workflow.add_conditional_edges(
            "evidence_gate",
            self._route_after_gate,
            {
                "retry": "missing_evidence_analysis",
                "proceed": "financial_integration",
            },
        )
        workflow.add_edge("missing_evidence_analysis", "bounded_retry_retrieval")
        workflow.add_edge("bounded_retry_retrieval", "candidate_fusion")
        workflow.add_edge("financial_integration", "forecast_integration")
        workflow.add_edge("forecast_integration", "structured_synthesis")
        workflow.add_edge("structured_synthesis", "claim_validation")
        workflow.add_edge("claim_validation", "report_assembly")
        workflow.add_edge("report_assembly", END)
        return workflow.compile()

    @staticmethod
    def _route_after_gate(state: ResearchGraphState) -> str:
        gate = state.get("evidence_gate")
        if gate is None or gate.passed:
            return "proceed"
        retry_count = int(state.get("retry_count", 0))
        max_retries = int(state.get("max_retries", 0))
        if retry_count >= max_retries:
            return "proceed"
        if state.get("rag_search_error"):
            return "proceed"
        # Retry only if persistent retrieval could yield additional candidates.
        corpus = state.get("corpus_status") or {}
        if str(corpus.get("status") or "").upper() in {
            "EMPTY_CORPUS",
            "NO_COLLECTION",
        }:
            return "proceed"
        return "retry"

    async def run(self, request: ResearchRequest) -> ResearchAnalysis:
        initial: ResearchGraphState = {
            "request": request,
            "symbol": request.symbol.strip().upper(),
            "horizon": request.horizon,
            "started_at": time.perf_counter(),
            "retry_count": 0,
            "max_retries": self.max_retries,
            "timings_ms": {},
            "stage_telemetry": [],
            "errors": [],
        }
        final_state = await self._graph.ainvoke(initial)
        analysis = final_state.get("analysis")
        if not isinstance(analysis, ResearchAnalysis):
            raise RuntimeError("Research graph completed without producing a report.")
        return analysis

    async def _node_company_resolution(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        symbol = state["symbol"]
        orch = self.orchestrator
        (
            quote_result,
            feature_result,
            fundamentals_result,
            events_result,
            derivative_result,
        ) = await asyncio.gather(
            orch.market_data.get_quote(symbol),
            orch._features(symbol),
            orch.fundamentals.get(symbol),
            orch.events.get(symbol),
            orch._derivatives(symbol),
            return_exceptions=True,
        )
        quote = None if isinstance(quote_result, Exception) else quote_result
        if isinstance(feature_result, tuple):
            market_snapshot, technical_context = feature_result
        else:
            market_snapshot, technical_context = MarketResearchSnapshot(), {}
        fundamentals = (
            fundamentals_result
            if isinstance(fundamentals_result, FundamentalsSnapshot)
            else None
        )
        events = events_result if isinstance(events_result, list) else []
        event_groups = orch._group_events(events)
        derivative = (
            derivative_result if hasattr(derivative_result, "market_bias") else None
        )
        company = (
            orch._company_from_quote(quote, symbol)
            if quote
            else symbol.replace(".NS", "").replace(".BO", "")
        )
        identity = resolve_company(symbol, company)
        if quote:
            prev_close = float(quote.prev_close) if quote.prev_close else None
            market_snapshot = market_snapshot.model_copy(
                update={
                    "price": float(quote.price),
                    "change_pct": (
                        float(
                            (float(quote.price) - float(prev_close))
                            / float(prev_close)
                            * 100
                        )
                        if prev_close
                        else None
                    ),
                    "volume": quote.volume,
                }
            )
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="company_resolution",
                duration_ms=duration_ms,
                input_count=1,
                output_count=1,
            ),
        )
        timings["market_features_fundamentals_events_ms"] = round(duration_ms, 2)
        return {
            "quote": quote,
            "market_snapshot": market_snapshot,
            "technical_context": technical_context,
            "fundamentals": fundamentals,
            "events": events,
            "event_groups": event_groups,
            "derivative": derivative,
            "company": company,
            "identity": identity,
            "region": identity.region,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_research_planning(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        request = state["request"]
        identity = state["identity"]
        enhanced_question = (
            f"What is the investment outlook for {identity.canonical_name} "
            f"({request.symbol}) considering {request.question} over "
            f"{request.horizon}? Include financial fundamentals, technical "
            "analysis, and market sentiment."
        )
        intents = self.orchestrator._question_intents(enhanced_question)
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="research_planning",
                duration_ms=duration_ms,
                input_count=1,
                output_count=len(intents),
            ),
        )
        return {
            "enhanced_question": enhanced_question,
            "query_plan": intents,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_parallel_retrieval(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        symbol = state["symbol"]
        identity = state["identity"]
        company = state["company"]
        region = state["region"]

        rag_task = asyncio.create_task(
            orch._retrieve_evidence(
                symbol,
                state["enhanced_question"],
                request.top_k,
                request.top_n,
                freshness_days=orch._freshness_days(request.horizon),
                company=company,
                horizon=request.horizon,
                corpus_origin=CorpusOrigin.PERSISTENT,
            )
        )

        articles: list[Any] = []
        if request.refresh_news:
            batches = await asyncio.gather(
                *[
                    provider.search(symbol, company, max(12, request.news_limit))
                    for provider in orch.news_providers
                ],
                return_exceptions=True,
            )
            for batch in batches:
                if isinstance(batch, list):
                    articles.extend(batch)

        if orch.url_resolution_enabled and articles:
            try:
                resolver = CanonicalURLResolver(
                    timeout_seconds=orch.url_resolution_timeout,
                )
                articles = await resolver.resolve_articles(
                    articles, limit=orch.url_resolution_limit
                )
            except Exception:
                pass

        fetch_summary: dict[str, Any] = {"status": "SKIPPED"}
        if orch.article_fetcher.enabled and articles:
            try:
                articles, fetch_summary = await orch.article_fetcher.enrich(articles)
            except Exception as exc:
                fetch_summary = {
                    "status": "FAILED",
                    "error": f"{type(exc).__name__}: {exc}",
                }
        orch._last_fetch_summary = fetch_summary

        enriched_articles = []
        for article in articles:
            publisher_url = article.canonical_url or article.source_url
            enriched_articles.append(
                article.model_copy(
                    update={
                        "symbol": symbol,
                        "company": company,
                        "metadata": {
                            **article.metadata,
                            "source_quality": source_quality(
                                article.source,
                                publisher_url,
                                region,
                            ),
                            "canonical_source": canonical_source(
                                article.source,
                                publisher_url,
                            ),
                            "corpus_origin": CorpusOrigin.FRESH_NEWS,
                            "canonical_company_id": identity.ticker,
                        },
                    }
                )
            )
        articles = deduplicate(enriched_articles)
        articles, sentiment = analyze_sentiment(articles)

        fresh_evidence: list[Evidence] = []
        if articles:
            rerank_scores: list[float] | None = None
            try:
                rerank_scores = await asyncio.to_thread(
                    orch.rag.reranker_provider.rerank,
                    f"{identity.canonical_name} {request.question}",
                    [
                        f"{article.title}\n{article.content}"
                        for article in articles[: min(12, max(8, request.news_limit))]
                    ],
                )
            except Exception:
                rerank_scores = None
            fresh_evidence = RAGService.build_fresh_evidence(
                articles=articles,
                identity=identity,
                query=f"{identity.canonical_name} {request.question}",
                region=region,
                horizon=request.horizon,
                freshness_days=orch._freshness_days(request.horizon),
                rerank_scores=rerank_scores,
                limit=min(12, max(8, request.news_limit)),
            )

        rag_ingest_error: str | None = None
        rag_ingest_status = "NOT_RUN"
        if orch.persist_fresh_news and articles:
            documents = orch._fresh_documents(
                articles, identity, symbol, company, region
            )
            if documents:
                try:
                    await orch.rag.ingest_many(documents)
                    rag_ingest_status = "SUCCESS"
                except Exception as exc:
                    rag_ingest_error = f"{type(exc).__name__}: {exc}"

        rag_search_error: str | None = None
        persistent_evidence: list[Evidence] = []
        try:
            persistent_evidence = await rag_task
        except Exception as exc:
            rag_search_error = f"{type(exc).__name__}: {exc}"

        corpus_status: dict[str, Any] = {
            "status": "UNKNOWN",
            "collection": getattr(
                getattr(orch.rag, "vector_store", None), "collection", None
            ),
        }
        if rag_search_error is None:
            try:
                corpus_status = await orch.rag.corpus_status()
            except Exception as exc:
                corpus_status = {
                    "status": "DIAGNOSTIC_FAILED",
                    "error": f"{type(exc).__name__}: {exc}",
                }

        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="parallel_retrieval",
                duration_ms=duration_ms,
                input_count=len(orch.news_providers),
                output_count=len(persistent_evidence) + len(fresh_evidence),
                status="FAILED" if rag_search_error else "SUCCESS",
                error=rag_search_error,
                model_name=getattr(
                    getattr(orch.rag, "embedding_provider", None),
                    "model_name",
                    None,
                ),
            ),
        )
        timings["rag_search_ms"] = round(duration_ms, 2)
        return {
            "articles": articles,
            "sentiment": sentiment,
            "fetch_summary": fetch_summary,
            "fresh_evidence": fresh_evidence,
            "persistent_evidence": persistent_evidence,
            "rag_search_error": rag_search_error,
            "rag_ingest_error": rag_ingest_error,
            "rag_ingest_status": rag_ingest_status,
            "corpus_status": corpus_status,
            "rag_diagnostics": dict(getattr(orch, "_last_rag_diagnostics", {})),
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_candidate_fusion(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        persistent = list(state.get("persistent_evidence") or [])
        fresh = list(state.get("fresh_evidence") or [])
        fused = orch._fuse_evidence(
            persistent,
            fresh,
            limit=max(request.top_n, orch.final_k),
        )
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="candidate_fusion",
                duration_ms=duration_ms,
                input_count=len(persistent) + len(fresh),
                output_count=len(fused),
            ),
        )
        return {
            "fused_evidence": fused,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_evidence_qualification(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        identity = state["identity"]
        fused = list(state.get("fused_evidence") or [])

        (
            entity_valid_evidence,
            rejected_entity_count,
            entity_rejection_reasons,
        ) = orch._filter_entity_evidence(fused, identity)

        pre_dispositions: dict[str, int] = {}
        for reason, count in entity_rejection_reasons.items():
            if reason in {
                "directory_or_multi_entity_list",
                "non_financial_product_document",
            }:
                disp = CandidateDisposition.REJECTED_WRONG_DOCUMENT_TYPE.value
            else:
                disp = CandidateDisposition.REJECTED_WRONG_ENTITY.value
            pre_dispositions[disp] = pre_dispositions.get(disp, 0) + count

        selection = select_evidence(
            entity_valid_evidence,
            policy=SelectionPolicy(max_document_age_days=orch.max_document_age_days),
            pre_rejected_dispositions=pre_dispositions,
        )
        excluded_non_substantive = int(
            selection.stats.get("excluded_non_substantive", 0)
        )
        combined_reasons = {
            **entity_rejection_reasons,
            **dict(selection.reasons),
        }
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="evidence_qualification",
                duration_ms=duration_ms,
                input_count=len(fused),
                output_count=len(selection.selected),
            ),
        )
        return {
            "entity_valid_evidence": entity_valid_evidence,
            "rejected_evidence_count": rejected_entity_count,
            "rejection_reasons": combined_reasons,
            "pre_rejected_dispositions": pre_dispositions,
            "selected_evidence": selection.selected,
            "context_evidence": selection.context_only,
            "excluded_non_substantive": excluded_non_substantive,
            "selection_stats": dict(selection.stats),
            "selection_reasons": dict(selection.reasons),
            "candidate_accounting": dict(selection.accounting),
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_evidence_gate(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        identity = state["identity"]
        symbol = state["symbol"]
        evidence = list(state.get("selected_evidence") or [])
        context_evidence = list(state.get("context_evidence") or [])
        rejected_count = int(state.get("rejected_evidence_count", 0))
        excluded_non_substantive = int(state.get("excluded_non_substantive", 0))
        rejection_reasons = dict(state.get("rejection_reasons") or {})

        evidence_gate = evaluate_evidence(
            evidence,
            policy=orch.gate_policy,
            rejected_count=rejected_count + excluded_non_substantive,
            rejection_reasons=rejection_reasons,
        )
        evidence, citations = attach_citations(evidence)
        citation_cap_value, citation_cap_reason = citation_cap(citations)
        confidence_caps = [*list(evidence_gate.confidence_caps)]
        if citation_cap_reason:
            confidence_caps.append(citation_cap_reason)
        evidence_confidence = (
            min(evidence_gate.score, citation_cap_value)
            if citation_cap_value is not None
            else evidence_gate.score
        )
        citation_status_counts = citation_report(citations).get("by_status", {})

        evidence_pack = EvidencePack(
            company=identity.canonical_name,
            symbol=symbol,
            horizon=request.horizon,
            evidence=evidence,
            context_only=context_evidence,
            source_diversity=len({item.source for item in evidence if item.source}),
            primary_source_count=sum(1 for item in evidence if item.source_primary),
            tier_1_source_count=sum(
                1 for item in evidence if (item.source_tier or 99) <= 1
            ),
            persistent_evidence_count=sum(
                1
                for item in evidence
                if item.corpus_origin == CorpusOrigin.PERSISTENT
            ),
            fresh_evidence_count=sum(
                1
                for item in evidence
                if item.corpus_origin != CorpusOrigin.PERSISTENT
            ),
            citation_valid_count=sum(1 for item in citations if item.valid),
            citation_status_counts=dict(citation_status_counts),
            citations=citations,
            decision_relevance_average=(
                sum(item.decision_relevance_score for item in evidence) / len(evidence)
                if evidence
                else 0.0
            ),
            quality_score=evidence_gate.score,
            confidence=evidence_confidence,
            confidence_caps=confidence_caps,
            substantive_count=sum(
                1
                for item in evidence
                if str(item.content_quality_status).upper() == "SUBSTANTIVE"
            ),
            context_only_count=len(context_evidence),
            event_cluster_count=evidence_gate.event_cluster_count,
            selection_reasons=dict(state.get("selection_reasons") or {}),
            sufficiency_status=evidence_gate.status,
            rejection_count=rejected_count + excluded_non_substantive,
            rejection_reasons=rejection_reasons,
            warnings=[
                *list(evidence_gate.warnings),
                *(
                    [str(state["rag_ingest_error"])]
                    if state.get("rag_ingest_error")
                    else []
                ),
                *(
                    [str(state["rag_search_error"])]
                    if state.get("rag_search_error")
                    else []
                ),
            ],
        )
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="evidence_gate",
                duration_ms=duration_ms,
                input_count=len(evidence),
                output_count=len(evidence),
                status=evidence_gate.status,
            ),
        )
        return {
            "selected_evidence": evidence,
            "evidence_gate": evidence_gate,
            "citations": citations,
            "evidence_confidence": evidence_confidence,
            "confidence_caps": confidence_caps,
            "citation_status_counts": dict(citation_status_counts),
            "evidence_pack": evidence_pack,
            "missing_evidence": list(evidence_gate.reasons),
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_missing_evidence(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        gate = state["evidence_gate"]
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="missing_evidence_analysis",
                duration_ms=duration_ms,
                input_count=len(gate.reasons),
                output_count=len(gate.reasons),
            ),
        )
        return {
            "missing_evidence": list(gate.reasons),
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_bounded_retry(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        identity = state["identity"]
        existing = list(state.get("persistent_evidence") or [])
        extra: list[Evidence] = []
        try:
            response = await orch.rag.search(
                RAGSearchRequest(
                    query=(
                        f"{identity.canonical_name} {identity.nse or state['symbol']} "
                        "earnings filing results balance sheet guidance"
                    ),
                    symbol=None,
                    region=state["region"],
                    corpus_origins=[CorpusOrigin.PERSISTENT],
                    top_k=min(40, max(request.top_k, 20)),
                    top_n=min(10, max(request.top_n, 6)),
                    freshness_days=orch._freshness_days("long"),
                    horizon=request.horizon,
                    rerank=True,
                )
            )
            extra = list(response.evidence)
        except Exception:
            extra = []

        by_chunk = {item.chunk_id: item for item in existing}
        for item in extra:
            by_chunk.setdefault(item.chunk_id, item)
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="bounded_retry_retrieval",
                duration_ms=duration_ms,
                input_count=len(existing),
                output_count=len(by_chunk),
            ),
        )
        return {
            "persistent_evidence": list(by_chunk.values()),
            "retry_count": int(state.get("retry_count", 0)) + 1,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_financial_integration(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        market_snapshot = state["market_snapshot"]
        technical_context = state["technical_context"]
        fundamentals = state["fundamentals"]
        articles = state["articles"]
        events = state["events"]
        derivative = state["derivative"]
        evidence = list(state.get("selected_evidence") or [])
        evidence_gate = state["evidence_gate"]

        technical_score_value, technical_confidence = technical_score(
            technical_context,
            market_snapshot.price,
        )
        fundamental_score_value, fundamental_confidence = fundamental_score(
            fundamentals
        )
        news_score_value, news_confidence = news_score(articles)
        rag_score_value, rag_confidence = rag_score(
            [item.model_dump(mode="json") for item in evidence]
        )
        event_score_value, event_confidence = orch._event_score(events)

        weights = {
            "short": {
                "technical": 0.42,
                "fundamental": 0.20,
                "news": 0.22,
                "rag": 0.10,
                "events": 0.06,
            },
            "medium": {
                "technical": 0.32,
                "fundamental": 0.28,
                "news": 0.18,
                "rag": 0.12,
                "events": 0.10,
            },
            "long": {
                "technical": 0.20,
                "fundamental": 0.40,
                "news": 0.15,
                "rag": 0.15,
                "events": 0.10,
            },
        }[request.horizon]
        signal_result = aggregate(
            technical=ComponentScore(
                technical_score_value, technical_confidence, weights["technical"]
            ),
            fundamental=ComponentScore(
                fundamental_score_value, fundamental_confidence, weights["fundamental"]
            ),
            news=ComponentScore(news_score_value, news_confidence, weights["news"]),
            rag=ComponentScore(rag_score_value, rag_confidence, weights["rag"]),
            events=ComponentScore(
                event_score_value, event_confidence, weights["events"]
            ),
        )

        if evidence_gate.passed:
            final_signal = signal_result.signal
            final_score = signal_result.score
            final_confidence = signal_result.confidence
        else:
            final_signal = "UNAVAILABLE"
            final_score = 0.0
            final_confidence = 0.0

        technical = TechnicalResearch(
            trend=market_snapshot.trend,
            momentum=(
                "overbought"
                if market_snapshot.rsi is not None and market_snapshot.rsi >= 70
                else "oversold"
                if market_snapshot.rsi is not None and market_snapshot.rsi <= 30
                else "bullish"
                if market_snapshot.rsi is not None and market_snapshot.rsi >= 55
                else "bearish"
                if market_snapshot.rsi is not None and market_snapshot.rsi <= 45
                else "neutral"
                if market_snapshot.rsi is not None
                else None
            ),
            volatility=market_snapshot.volatility,
            rsi=market_snapshot.rsi,
            macd=market_snapshot.macd,
            moving_averages={
                "ma20": market_snapshot.ma20,
                "ma50": market_snapshot.ma50,
                "ma200": technical_context.get("sma200"),
            },
            support=technical_context.get("support", []),
            resistance=technical_context.get("resistance", []),
        )
        fundamentals_view = orch._build_fundamentals_view(fundamentals)
        if derivative:
            market_snapshot = market_snapshot.model_copy(
                update={
                    "fno_bias": derivative.market_bias,
                    "pcr_oi": derivative.pcr_oi,
                    "max_pain": derivative.max_pain,
                }
            )

        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="financial_integration",
                duration_ms=duration_ms,
                input_count=len(evidence),
                output_count=1,
            ),
        )
        return {
            "market_snapshot": market_snapshot,
            "technical": technical,
            "fundamentals_view": fundamentals_view,
            "signal_result": signal_result,
            "final_signal": final_signal,
            "final_score": final_score,
            "final_confidence": final_confidence,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_forecast_integration(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        symbol = state["symbol"]
        market_snapshot = state["market_snapshot"]
        technical = state["technical"]
        evidence_gate = state["evidence_gate"]
        final_signal = state["final_signal"]
        final_score = state["final_score"]
        final_confidence = state["final_confidence"]

        forecast_response = await orch._forecast(
            symbol,
            request.horizon,
            market_snapshot.price,
        )
        forecast = forecast_response.ensemble if forecast_response else None
        forecast_alignment = (
            orch._forecast_alignment(
                market_snapshot.trend,
                forecast.direction,
                forecast.agreement,
            )
            if forecast
            else "UNAVAILABLE"
        )
        if evidence_gate.passed and forecast and forecast.status != "UNAVAILABLE":
            final_score = max(
                -1.0,
                min(1.0, 0.90 * final_score + 0.10 * forecast.score),
            )
            final_confidence = max(
                0.0,
                min(
                    1.0,
                    0.90 * final_confidence + 0.10 * forecast.confidence,
                ),
            )
            if final_score >= 0.45:
                final_signal = "BULLISH"
            elif final_score >= 0.15:
                final_signal = "WATCH_BULLISH"
            elif final_score <= -0.45:
                final_signal = "BEARISH"
            elif final_score <= -0.15:
                final_signal = "WATCH_BEARISH"
            else:
                final_signal = "NEUTRAL"

        entry_zone = (
            technical.resistance[:1]
            if final_signal in {"BULLISH", "WATCH_BULLISH"}
            else technical.support[:1]
            if final_signal in {"BEARISH", "WATCH_BEARISH"}
            else []
        )
        invalidation = (
            min(technical.support)
            if final_signal in {"BULLISH", "WATCH_BULLISH"} and technical.support
            else max(technical.resistance)
            if final_signal in {"BEARISH", "WATCH_BEARISH"} and technical.resistance
            else None
        )
        risk_reward = orch._risk_reward(
            price=market_snapshot.price,
            resistance=technical.resistance,
            support=technical.support,
            signal=final_signal,
        )
        trade_readiness = orch._trade_readiness(
            signal=final_signal,
            confidence=final_confidence,
            evidence_ok=evidence_gate.passed,
            forecast_alignment=forecast_alignment,
            price=market_snapshot.price,
            resistance=technical.resistance,
            support=technical.support,
        )

        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="forecast_integration",
                duration_ms=duration_ms,
                input_count=1,
                output_count=forecast.available_model_count if forecast else 0,
            ),
        )
        timings["forecast_ms"] = round(duration_ms, 2)
        return {
            "forecast": forecast,
            "forecast_alignment": forecast_alignment,
            "final_signal": final_signal,
            "final_score": final_score,
            "final_confidence": final_confidence,
            "entry_zone": entry_zone,
            "invalidation": invalidation,
            "risk_reward": risk_reward,
            "trade_readiness": trade_readiness,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_structured_synthesis(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        symbol = state["symbol"]
        identity = state["identity"]
        market_snapshot = state["market_snapshot"]
        technical = state["technical"]
        fundamentals_view = state["fundamentals_view"]
        sentiment = state["sentiment"]
        articles = state["articles"]
        events = state["events"]
        derivative = state["derivative"]
        forecast = state.get("forecast")
        evidence = list(state.get("selected_evidence") or [])
        context_evidence = list(state.get("context_evidence") or [])
        signal_result = state["signal_result"]
        final_signal = state["final_signal"]
        final_score = state["final_score"]
        final_confidence = state["final_confidence"]

        evidence_refs: dict[str, Any] = {
            f"E{index + 1:02d}": item for index, item in enumerate(evidence)
        }

        def _scalar_lines(
            payload: dict[str, Any],
            *,
            exclude: set[str] | None = None,
            limit: int = 12,
        ) -> str:
            skip = exclude or set()
            parts: list[str] = []
            for key, value in payload.items():
                if len(parts) >= limit:
                    break
                if key in skip or isinstance(value, (dict, list)):
                    continue
                if value is None or value == "":
                    continue
                parts.append(f"{key}={value}")
            return " | ".join(parts)

        def render_evidence(excerpt_chars: int) -> list[tuple[str, str]]:
            rendered: list[tuple[str, str]] = []
            for label, item in evidence_refs.items():
                excerpt = " ".join(str(item.content or "").split())
                if excerpt_chars > 0:
                    excerpt = excerpt[:excerpt_chars]
                document_type = getattr(item.document_type, "value", item.document_type)
                meta = " | ".join(
                    part
                    for part in (
                        f"SOURCE={item.source}",
                        f"TYPE={document_type}",
                        f"TIER={item.source_tier}"
                        if item.source_tier is not None
                        else "",
                        "PRIMARY=yes" if item.source_primary else "PRIMARY=no",
                        f"PUBLISHED={item.published_at.date().isoformat()}"
                        if item.published_at
                        else "",
                        f"ORIGIN={item.corpus_origin}",
                        f"QUALITY={item.content_quality_status}",
                    )
                    if part
                )
                rendered.append(
                    (label, f"{meta}\nTITLE: {item.title}\nEXCERPT: {excerpt}")
                )
            return rendered

        moving_averages = [
            f"{key}={value}"
            for key, value in list(technical.moving_averages.items())[:4]
            if value is not None
        ]
        fundamentals_metrics = [
            f"{key}={value}"
            for key, value in (
                ("revenue_growth", fundamentals_view.revenue_growth),
                ("ebitda_margin", fundamentals_view.ebitda_margin),
                ("roe", fundamentals_view.roe),
                ("roce", fundamentals_view.roce),
                ("debt_to_equity", fundamentals_view.debt_to_equity),
                ("interest_coverage", fundamentals_view.interest_coverage),
                ("free_cash_flow", fundamentals_view.free_cash_flow),
                ("nim", fundamentals_view.nim),
                ("gnpa", fundamentals_view.gnpa),
                ("capital_adequacy", fundamentals_view.capital_adequacy),
            )
            if value is not None
        ]
        signal_components = ", ".join(
            f"{key}: score={value.score:.2f} weight={value.weight:.2f} "
            f"confidence={value.confidence:.2f}"
            for key, value in signal_result.components.items()
        )
        event_lines = [
            " | ".join(
                part
                for part in (
                    str(getattr(event, "event_date", "") or ""),
                    str(getattr(event, "event_type", "") or ""),
                    str(getattr(event, "title", "") or "")[:160],
                )
                if part
            )
            for event in events[:5]
        ]
        headline_lines = []
        for index, item in enumerate(context_evidence[:6]):
            pub_dt = getattr(item, "published_at", None)
            date_label = pub_dt.date().isoformat() if pub_dt is not None else "date unknown"
            headline_lines.append(
                " | ".join(
                    part
                    for part in (
                        f"H{index + 1:02d}",
                        str(getattr(item, "source", "") or ""),
                        date_label,
                        " ".join(str(getattr(item, "title", "") or "").split())[:140],
                    )
                    if part
                )
            )
        forecast_line = ""
        if forecast is not None:
            forecast_line = " | ".join(
                part
                for part in (
                    f"direction={getattr(forecast, 'direction', None)}",
                    f"expected_return={getattr(forecast, 'expected_return', None)}",
                    f"confidence={getattr(forecast, 'confidence', None)}",
                    f"agreement={getattr(forecast, 'agreement', None)}",
                    f"models={getattr(forecast, 'available_model_count', None)}"
                    f"/{getattr(forecast, 'model_count', None)}",
                )
                if part and not part.endswith("=None")
            )
        derivatives_line = ""
        if derivative is not None:
            derivatives_line = " | ".join(
                f"{key}={value}"
                for key, value in (
                    ("market_bias", derivative.market_bias),
                    ("pcr_oi", derivative.pcr_oi),
                    ("max_pain", derivative.max_pain),
                )
                if value is not None
            )

        prompt_blocks: list[PromptBlock] = [
            block
            for block in (
                PromptBlock(
                    "market",
                    "MARKET SNAPSHOT: "
                    + _scalar_lines(market_snapshot.model_dump(mode="json")),
                    10,
                ),
                PromptBlock(
                    "technicals",
                    "TECHNICALS: "
                    + _scalar_lines(
                        technical.model_dump(mode="json"),
                        exclude={"moving_averages", "support", "resistance"},
                    )
                    + (f" | ma: {', '.join(moving_averages)}" if moving_averages else "")
                    + (
                        " | support="
                        + ", ".join(f"{v:.2f}" for v in technical.support[:3])
                        if technical.support
                        else ""
                    )
                    + (
                        " | resistance="
                        + ", ".join(f"{v:.2f}" for v in technical.resistance[:3])
                        if technical.resistance
                        else ""
                    ),
                    20,
                ),
                PromptBlock(
                    "fundamentals",
                    "FUNDAMENTALS: "
                    + _scalar_lines(
                        fundamentals_view.model_dump(mode="json"),
                        exclude={
                            "strengths",
                            "weaknesses",
                            "metrics",
                            "trends",
                            "observations",
                        },
                        limit=8,
                    )
                    + (
                        f" | metrics: {', '.join(fundamentals_metrics)}"
                        if fundamentals_metrics
                        else ""
                    )
                    + (
                        " | strengths: " + "; ".join(fundamentals_view.strengths[:4])
                        if fundamentals_view.strengths
                        else ""
                    )
                    + (
                        " | weaknesses: " + "; ".join(fundamentals_view.weaknesses[:4])
                        if fundamentals_view.weaknesses
                        else ""
                    ),
                    30,
                ),
                PromptBlock(
                    "signal",
                    f"DETERMINISTIC SIGNAL: signal={final_signal} "
                    f"score={final_score:.2f} confidence={final_confidence:.2f} "
                    f"components: {signal_components}",
                    40,
                ),
                PromptBlock("forecast", f"LOCAL FORECAST: {forecast_line}", 50),
                PromptBlock(
                    "news",
                    "NEWS SENTIMENT: "
                    + _scalar_lines(sentiment.model_dump(mode="json"))
                    + f" | articles={len(articles)}",
                    60,
                ),
                PromptBlock("events", "EVENTS:\n" + "\n".join(event_lines), 70),
                PromptBlock("derivatives", f"DERIVATIVES: {derivatives_line}", 80),
                PromptBlock(
                    "headlines",
                    "REPORTED HEADLINES (non-substantive context only; never "
                    "cite, never use for claims):\n"
                    + "\n".join(headline_lines),
                    90,
                ),
            )
            if block.text.strip() and not block.text.rstrip().endswith(":")
        ]
        prompt_header = (
            "Synthesize only the narrative fields. The application overwrites "
            "signal, confidence, technicals, fundamentals, sentiment and events "
            "with deterministic values; do not restate them as your own findings.\n"
            f"SYMBOL: {symbol}\n"
            f"COMPANY: {identity.canonical_name}\n"
            f"HORIZON: {request.horizon}\n"
            f"AS OF: {datetime.now(UTC).isoformat()}\n"
            f"QUESTION: {request.question}"
        )

        context_budget = fit_prompt(
            header=prompt_header,
            blocks=prompt_blocks,
            render_evidence=render_evidence,
            budget_tokens=orch.context_budget_tokens,
            excerpt_ladder=tuple(
                dict.fromkeys(
                    (
                        orch.prompt_excerpt_chars,
                        max(120, int(orch.prompt_excerpt_chars * 0.7)),
                        max(120, int(orch.prompt_excerpt_chars * 0.5)),
                        max(120, int(orch.prompt_excerpt_chars * 0.33)),
                    )
                )
            ),
            min_evidence_items=orch.prompt_min_evidence_items,
        )
        budget_info = {
            "tokens_estimate": context_budget.tokens_estimate,
            "budget_tokens": context_budget.budget_tokens,
            "excerpt_chars_used": context_budget.excerpt_chars_used,
            "evidence_included": context_budget.evidence_included,
            "evidence_dropped": context_budget.evidence_dropped,
            "dropped_blocks": context_budget.dropped_blocks,
            "within_budget": context_budget.within_budget,
            "hard_sliced": context_budget.hard_sliced,
            "llm_prompt_truncated": False,
        }
        orch._last_context_budget = budget_info

        generated: dict[str, Any] = {}
        llm_status = "withheld_no_evidence"
        if evidence:
            try:
                synthesis_output = await orch.synthesis_chain.ainvoke_with_prompt(
                    system_prompt=SYSTEM_PROMPT_TEMPLATE,
                    user_prompt=context_budget.prompt,
                    schema=SYNTHESIS_JSON_SCHEMA,
                )
                generated = {
                    "summary": synthesis_output.summary,
                    "catalysts": synthesis_output.catalysts,
                    "risks": synthesis_output.risks,
                    "overall_assessment": synthesis_output.overall_assessment,
                    "missing_evidence": synthesis_output.missing_evidence,
                    "conflicting_findings": synthesis_output.conflicting_findings,
                    "claims": [
                        claim.model_dump() for claim in synthesis_output.claims
                    ],
                }
                llm_status = "available"
            except Exception:
                llm_status = "unavailable"

        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="structured_synthesis",
                duration_ms=duration_ms,
                input_count=len(evidence),
                output_count=1 if llm_status == "available" else 0,
                status="SUCCESS" if llm_status == "available" else llm_status.upper(),
                model_name=getattr(orch.llm, "model", None),
                token_count=context_budget.tokens_estimate,
            ),
        )
        timings["llm_ms"] = round(duration_ms, 2)
        return {
            "context_budget": budget_info,
            "prompt": context_budget.prompt,
            "system_prompt": SYSTEM_PROMPT_TEMPLATE,
            "generated": generated,
            "llm_status": llm_status,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_claim_validation(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        evidence = list(state.get("selected_evidence") or [])
        citations = list(state.get("citations") or [])
        generated = dict(state.get("generated") or {})
        evidence_gate = state["evidence_gate"]
        market_snapshot = state["market_snapshot"]
        technical = state["technical"]
        fundamentals_view = state["fundamentals_view"]
        forecast = state.get("forecast")
        final_signal = state["final_signal"]
        final_confidence = state["final_confidence"]
        trade_readiness = state["trade_readiness"]
        forecast_alignment = state["forecast_alignment"]
        entry_zone = list(state.get("entry_zone") or [])
        invalidation = state.get("invalidation")
        risk_reward = state.get("risk_reward")

        evidence_refs = {
            f"E{index + 1:02d}": item for index, item in enumerate(evidence)
        }
        claims, claim_stats = validate_claims(
            generated.get("claims", []),
            evidence,
            citations,
            evidence_refs=evidence_refs,
        )

        reason_labels = {
            "insufficient_company_specific_evidence": (
                "fewer than 3 company-specific evidence items passed "
                "entity validation"
            ),
            "insufficient_source_diversity": (
                "fewer than 2 independent sources passed the evidence gate"
            ),
            "no_primary_source": "no primary source was available",
            "no_company_specific_evidence": (
                "no company-specific evidence passed entity validation"
            ),
            "low_decision_relevance": (
                "the retrieved evidence was not sufficiently relevant "
                "to the requested decision horizon"
            ),
            "low_content_quality": (
                "the retrieved material was mostly headlines or snippets "
                "rather than substantive documents"
            ),
            "no_substantive_document": (
                "no full article, filing or report was available"
            ),
        }
        gate_reason_text = "; ".join(
            reason_labels.get(reason, reason.replace("_", " "))
            for reason in evidence_gate.reasons
        )
        deterministic_thesis = orch._deterministic_trade_thesis(
            signal=final_signal,
            confidence=final_confidence,
            technical=technical,
            fundamentals=fundamentals_view,
            forecast=forecast,
            trade_readiness=trade_readiness,
            forecast_alignment=forecast_alignment,
            entry_zone=entry_zone,
            invalidation=invalidation,
        )
        generated_summary = str(generated.get("summary") or "").strip()
        summary = orch._compose_summary(
            passed=evidence_gate.passed,
            evidence_present=bool(evidence),
            generated_summary=generated_summary,
            fallback_thesis=deterministic_thesis,
            gate_reason_text=gate_reason_text,
        )

        lower_summary = summary.lower()
        contradiction = (
            (market_snapshot.trend == "bearish" and "bullish trend" in lower_summary)
            or (market_snapshot.trend == "bullish" and "bearish trend" in lower_summary)
            or (
                fundamentals_view.growth == "negative growth"
                and "strong growth" in lower_summary
            )
        )
        if contradiction:
            summary = (
                f"{final_signal.replace('_', ' ').title()} research signal with "
                f"{final_confidence:.0%} confidence. Technical trend is "
                f"{market_snapshot.trend or 'unavailable'}; fundamentals are "
                f"{fundamentals_view.growth or 'partially available'}. "
                "The narrative was withheld because generated text conflicted "
                "with authoritative structured data."
            )

        catalysts = orch._grounded_list(generated.get("catalysts", []), evidence, limit=5)
        risks = orch._grounded_list(generated.get("risks", []), evidence, limit=5)
        decision_context = orch._decision_context(
            technical=technical,
            fundamentals=fundamentals_view,
            market=market_snapshot,
            evidence=evidence,
            trade_readiness=trade_readiness,
            forecast_alignment=forecast_alignment,
            entry_zone=entry_zone,
            invalidation=invalidation,
            risk_reward=risk_reward,
        )
        duration_ms = (time.perf_counter() - started) * 1000
        timings, telemetry = _record_stage(
            state,
            StageTelemetry(
                stage_name="claim_validation",
                duration_ms=duration_ms,
                input_count=claim_stats["submitted"],
                output_count=claim_stats["accepted"],
            ),
        )
        return {
            "claims": claims,
            "claim_validation_stats": claim_stats,
            "summary": summary,
            "catalysts": catalysts,
            "risks": risks,
            "decision_context": decision_context,
            "timings_ms": timings,
            "stage_telemetry": telemetry,
        }

    async def _node_report_assembly(
        self, state: ResearchGraphState
    ) -> dict[str, Any]:
        started = time.perf_counter()
        orch = self.orchestrator
        request = state["request"]
        symbol = state["symbol"]
        identity = state["identity"]
        market_snapshot = state["market_snapshot"]
        technical = state["technical"]
        fundamentals = state["fundamentals"]
        fundamentals_view = state["fundamentals_view"]
        articles = state["articles"]
        sentiment = state["sentiment"]
        events = state["events"]
        event_groups = state["event_groups"]
        forecast = state.get("forecast")
        evidence = list(state.get("selected_evidence") or [])
        context_evidence = list(state.get("context_evidence") or [])
        citations = list(state.get("citations") or [])
        evidence_gate = state["evidence_gate"]
        evidence_pack = state["evidence_pack"]
        evidence_confidence = float(state.get("evidence_confidence", 0.0))
        confidence_caps = list(state.get("confidence_caps") or [])
        citation_status_counts = dict(state.get("citation_status_counts") or {})
        signal_result = state["signal_result"]
        final_signal = state["final_signal"]
        final_score = float(state["final_score"])
        final_confidence = float(state["final_confidence"])
        trade_readiness = state["trade_readiness"]
        forecast_alignment = state["forecast_alignment"]
        generated = dict(state.get("generated") or {})
        rag_search_error = state.get("rag_search_error")
        rag_ingest_error = state.get("rag_ingest_error")
        rag_ingest_status = state.get("rag_ingest_status", "NOT_RUN")
        corpus_status = dict(state.get("corpus_status") or {})
        rag_diagnostics = dict(state.get("rag_diagnostics") or {})

        raw_evidence_count = len(state.get("fused_evidence") or [])
        entity_valid_count = len(state.get("entity_valid_evidence") or [])
        rejected_evidence_count = int(state.get("rejected_evidence_count", 0))
        rejection_reasons = dict(state.get("rejection_reasons") or {})

        rag_search_status = str(rag_diagnostics.get("status", "EMPTY"))
        if rag_search_error:
            rag_search_status = "FAILED"
        elif evidence:
            rag_search_status = "SUCCESS"
        elif rag_search_status == "READY":
            rag_search_status = "EMPTY"

        data_quality = orch._data_quality(
            evidence=evidence,
            articles=articles,
            fundamentals=fundamentals,
            market=market_snapshot,
            events=events,
            rag_ingest_status=rag_ingest_status,
            rag_search_status=rag_search_status,
        )
        data_quality["llm"] = state.get("llm_status", "unavailable")
        data_quality["rag"] = (
            "available"
            if evidence_gate.passed
            else "partial"
            if evidence
            else "error"
            if rag_search_error
            else "insufficient_evidence"
        )
        data_quality["forecast"] = (
            "available"
            if forecast and forecast.status == "AVAILABLE"
            else "partial"
            if forecast
            else "unavailable"
        )

        if rag_search_error:
            gate_state = "RETRIEVAL_FAILED"
        elif not evidence and raw_evidence_count == 0:
            gate_state = (
                "NO_CORPUS"
                if str(corpus_status.get("status") or "").upper()
                in {"EMPTY_CORPUS", "NO_COLLECTION", "UNKNOWN"}
                else "EMPTY"
            )
        elif not evidence:
            gate_state = "EMPTY"
        elif evidence_gate.passed:
            gate_state = "READY"
        elif evidence_gate.status == "PARTIAL_EVIDENCE":
            gate_state = "DEGRADED"
        else:
            gate_state = "INSUFFICIENT_EVIDENCE"

        timings = dict(state.get("timings_ms") or {})
        assembly_ms = (time.perf_counter() - started) * 1000
        timings["report_assembly_ms"] = round(assembly_ms, 2)
        timings["research_total_ms"] = round(
            (time.perf_counter() - state["started_at"]) * 1000, 2
        )
        slowest_stage, slowest_ms = max(
            (
                (name, float(value))
                for name, value in timings.items()
                if isinstance(value, (int, float))
                and name != "research_total_ms"
            ),
            key=lambda entry: entry[1],
            default=("unknown", 0.0),
        )

        llm_stats = dict(getattr(orch.llm, "last_stats", {}) or {})
        num_ctx_contract = getattr(orch.llm, "context_budget_contract", {})
        rag_diagnostics = {
            **rag_diagnostics,
            "status": (
                "INFRASTRUCTURE_ERROR"
                if rag_search_error
                else "EVIDENCE_GATE_FAILED"
                if not evidence_gate.passed
                else "HEALTHY"
            ),
            "retrieval_status": str(rag_diagnostics.get("status", "NOT_RUN")),
            "candidate_count": raw_evidence_count,
            "persistent_candidates": len(state.get("persistent_evidence") or []),
            "fresh_candidates": len(state.get("fresh_evidence") or []),
            "fused_candidates": raw_evidence_count,
            "entity_valid_candidates": entity_valid_count,
            "entity_valid_count": entity_valid_count,
            "accepted_count": len(evidence),
            "context_only_count": len(context_evidence),
            "excluded_non_substantive": int(state.get("excluded_non_substantive", 0)),
            "rejected_count": rejected_evidence_count,
            "rejection_reasons": rejection_reasons,
            "candidate_accounting": dict(state.get("candidate_accounting") or {}),
            "selection": {
                **dict(state.get("selection_stats") or {}),
                "reasons": dict(state.get("selection_reasons") or {}),
            },
            "confidence": {
                "gate_score": evidence_gate.score,
                "confidence": evidence_confidence,
                "signal_confidence": final_confidence,
                "forecast_confidence": (
                    float(forecast.confidence) if forecast else 0.0
                ),
                "model_confidence": (
                    sum(forecast.individual_confidences.values())
                    / max(1, len(forecast.individual_confidences))
                    if forecast and getattr(forecast, "individual_confidences", None)
                    else 0.0
                ),
                "caps": confidence_caps,
            },
            "source_diversity": evidence_pack.source_diversity,
            "primary_sources": evidence_pack.primary_source_count,
            "tier_1_sources": evidence_pack.tier_1_source_count,
            "fresh_evidence": evidence_pack.fresh_evidence_count,
            "decision_relevance_average": evidence_pack.decision_relevance_average,
            "gate_status": evidence_gate.status,
            "evidence_gate_status": evidence_gate.status,
            "gate_state": gate_state,
            "gate_reasons": list(evidence_gate.reasons),
            "gate_warnings": list(evidence_gate.warnings),
            "confidence_caps": confidence_caps,
            "missing_evidence": list(state.get("missing_evidence") or []),
            "gate_counts": {
                "company_evidence": evidence_gate.company_evidence_count,
                "unique_sources": evidence_gate.unique_sources,
                "primary_sources": evidence_gate.primary_sources,
                "substantive_documents": evidence_gate.substantive_documents,
                "persistent_evidence": evidence_gate.persistent_evidence,
                "fresh_evidence": evidence_gate.fresh_evidence,
                "event_clusters": evidence_gate.event_cluster_count,
                "content_quality_average": evidence_gate.content_quality_average,
                "decision_relevance_average": evidence_gate.decision_relevance_average,
            },
            "ingest_status": rag_ingest_status,
            "ingestion_error": rag_ingest_error,
            "search_error": rag_search_error,
            "llm_status": data_quality["llm"],
            "prompts": prompt_versions_snapshot(),
            "graph": {
                "engine": "langgraph",
                "retry_count": int(state.get("retry_count", 0)),
                "max_retries": int(state.get("max_retries", 0)),
                "stage_telemetry": list(state.get("stage_telemetry") or []),
            },
            "context": {
                **dict(state.get("context_budget") or {}),
                "llm": llm_stats,
                "num_ctx_contract": num_ctx_contract,
            },
            "citations": citation_report(citations),
            "citation_status": citation_status_counts,
            "claim_validation": dict(state.get("claim_validation_stats") or {}),
            "article_fetch": dict(state.get("fetch_summary") or {}),
            "timings_ms": timings,
            "slowest_stage": {
                "stage": slowest_stage,
                "ms": round(slowest_ms, 2),
            },
            "qdrant": corpus_status,
        }

        validation = {
            "grounded_claims": len(state.get("claims") or []),
            "claim_validation": dict(state.get("claim_validation_stats") or {}),
            "evidence_count": len(evidence),
            "raw_retrieved_evidence_count": raw_evidence_count,
            "entity_valid_evidence_count": entity_valid_count,
            "rejected_evidence_count": rejected_evidence_count,
            "rejection_reasons": rejection_reasons,
            "candidate_accounting": dict(state.get("candidate_accounting") or {}),
            "citations": citation_report(citations),
            "selection": rag_diagnostics["selection"],
            "confidence_caps": confidence_caps,
            "uncapped_evidence_score": evidence_gate.score,
            "capped_evidence_confidence": evidence_confidence,
            "persistent_evidence": evidence_pack.persistent_evidence_count,
            "fresh_evidence": evidence_pack.fresh_evidence_count,
            "entity_resolution": {
                "canonical_name": identity.canonical_name,
                "ticker": identity.ticker,
                "nse": identity.nse,
                "bse": identity.bse,
                "isin": identity.isin,
            },
            "evidence_sufficiency": {
                "status": evidence_gate.status,
                "score": evidence_gate.score,
                "reasons": list(evidence_gate.reasons),
                "warnings": list(evidence_gate.warnings),
                "company_evidence_count": evidence_gate.company_evidence_count,
                "unique_sources": evidence_gate.unique_sources,
                "primary_sources": evidence_gate.primary_sources,
                "tier_1_sources": evidence_gate.tier_1_sources,
                "fresh_evidence": evidence_gate.fresh_evidence,
                "persistent_evidence": evidence_gate.persistent_evidence,
                "substantive_documents": evidence_gate.substantive_documents,
                "event_cluster_count": evidence_gate.event_cluster_count,
                "content_quality_average": evidence_gate.content_quality_average,
                "confidence_caps": list(evidence_gate.confidence_caps),
                "sections_covered": list(evidence_gate.sections_covered),
                "decision_relevance_average": evidence_gate.decision_relevance_average,
            },
            "signal_source": "deterministic",
            "confidence_source": "deterministic",
            "grounded_catalysts": len(state.get("catalysts") or []),
            "grounded_risks": len(state.get("risks") or []),
            "primary_evidence_count": evidence_pack.primary_source_count,
            "source_diversity": evidence_pack.source_diversity,
            "trade_readiness": trade_readiness,
            "forecast_alignment": forecast_alignment,
            "decision_relevance_average": evidence_pack.decision_relevance_average,
            "fundamental_provenance": (
                {
                    "source": fundamentals.source,
                    "retrieved_at": fundamentals.retrieved_at.isoformat(),
                    "currency": "INR" if identity.region == "IN" else "USD",
                    "data_completeness": fundamentals_view.data_completeness,
                }
                if fundamentals
                else None
            ),
        }

        confidence_breakdown = {
            **dict(signal_result.breakdown),
            "signal_confidence": final_confidence,
            "evidence_confidence": evidence_confidence,
            "forecast_confidence": float(forecast.confidence) if forecast else 0.0,
        }

        _, news_confidence = news_score(articles)
        technical_score_value, _ = technical_score(
            state["technical_context"], market_snapshot.price
        )
        fundamental_score_value, _ = fundamental_score(fundamentals)
        news_score_value, _ = news_score(articles)
        rag_score_value, _ = rag_score(
            [item.model_dump(mode="json") for item in evidence]
        )
        event_score_value, _ = orch._event_score(events)

        analysis = ResearchAnalysis(
            symbol=symbol,
            research_status=(
                "COMPLETE" if evidence_gate.passed else "INSUFFICIENT_EVIDENCE"
            ),
            evidence_status=evidence_gate.status,
            evidence_confidence=evidence_confidence,
            evidence_confidence_caps=confidence_caps,
            question=request.question,
            summary=state["summary"],
            market_view={
                "trend": final_signal,
                "fno_bias": market_snapshot.fno_bias,
            },
            technical_analysis=technical,
            fundamentals=fundamentals_view,
            fundamental_detail=fundamentals,
            news_sentiment=sentiment.model_copy(
                update={
                    "confidence": news_confidence,
                    "window": "Current available coverage",
                    "sources": sorted(
                        {article.source for article in articles if article.source}
                    ),
                }
            ),
            catalysts=list(state.get("catalysts") or []),
            risks=list(state.get("risks") or []),
            upcoming_events=event_groups["upcoming"][:10],
            event_groups=event_groups,
            overall_assessment=(
                str(generated.get("overall_assessment"))
                if generated.get("overall_assessment")
                else final_signal.lower()
            ),
            signal=final_signal,
            signal_score=final_score,
            confidence=final_confidence,
            signal_components={
                key: SignalComponent(
                    score=value.score,
                    weight=value.weight,
                    confidence=value.confidence,
                )
                for key, value in signal_result.components.items()
            },
            confidence_breakdown=confidence_breakdown,
            claims=list(state.get("claims") or []),
            validation=validation,
            decision_context=state["decision_context"],
            evidence=evidence,
            context_evidence=context_evidence,
            citations=citations,
            generated_at=datetime.now(UTC),
            data_quality=data_quality,
            rag_diagnostics=rag_diagnostics,
            forecast=forecast,
            trade_readiness=trade_readiness,
            forecast_alignment=forecast_alignment,
            news_intelligence=orch._news_intelligence(articles),
            contradictions=orch._contradictions(
                technical_score_value=technical_score_value,
                fundamental_score_value=fundamental_score_value,
                news_score_value=news_score_value,
                rag_score_value=rag_score_value,
                events_score_value=event_score_value,
                fundamentals=fundamentals,
                evidence=evidence,
            ),
            research_timing={
                **timings,
                "total_ms": timings["research_total_ms"],
            },
        )
        return {"analysis": analysis}


__all__ = ["ResearchGraphRunner", "ResearchGraphState", "StageTelemetry"]

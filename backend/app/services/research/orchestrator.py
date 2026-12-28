"""TradeAI research intelligence orchestration.

The orchestrator combines authoritative structured market/fundamental data with
quality-ranked qualitative evidence. Qwen is a narrative synthesizer, never the
source of truth for signal or confidence.
"""

from __future__ import annotations

import asyncio
import re
import time
from datetime import UTC, datetime
from typing import Any, Literal, cast

from pydantic import HttpUrl

from app.domain.schemas.forecasting import ForecastHorizon
from app.domain.schemas.rag import (
    CorpusOrigin,
    DocumentType,
    RAGDocument,
    RAGSearchRequest,
)
from app.domain.schemas.research import (
    CorporateEvent,
    DecisionContext,
    FundamentalResearch,
    FundamentalsSnapshot,
    MarketResearchSnapshot,
    ResearchAnalysis,
    ResearchRequest,
    TechnicalResearch,
)
from app.services.derivatives import build_derivatives_analytics
from app.services.feature_engineering.pipeline import FeaturePipeline
from app.services.forecasting.service import ForecastingService
from app.services.llm.ollama import OllamaQwenProvider
from app.services.market_data.service import MarketDataService
from app.services.rag.langchain.research_graph import ResearchGraphRunner
from app.services.rag.langchain.synthesis import (
    TradeAISynthesisChain,
    create_synthesis_chain,
)
from app.services.rag.service import RAGService
from app.services.research.article_content import ArticleContentFetcher
from app.services.research.entity import (
    CompanyIdentity,
    enrich_evidence_metadata,
    resolve_company,
)
from app.services.research.events import YahooEventsProvider
from app.services.research.evidence_gate import (
    EvidenceGatePolicy,
)
from app.services.research.evidence_quality import contradiction_pairs
from app.services.research.fundamentals import YahooFundamentalsProvider
from app.services.research.providers.base import NewsProvider
from app.services.research.source_registry import (
    canonical_source,
    is_discovery_url,
    source_quality,
)

RESEARCH_DIMENSIONS = (
    "recent financial performance earnings revenue profit growth",
    "debt leverage debt to EBITDA interest coverage cash flow receivables",
    "credit rating rating upgrade downgrade financial stability",
    "regulatory legal governance promoter pledge encumbrance",
    "operational performance capacity production utilisation margins",
    "recent material company news catalysts",
    "company specific risks downside concerns",
    "management commentary guidance outlook",
    "industry sector conditions competitive environment",
    "corporate actions dividends AGM board meetings fundraising",
)

# Question-aware intents. A research question such as "should I invest?" is
# decomposed into the dimensions the user actually asked about, so retrieval is
# steered by the question rather than always issuing the same generic families.
_INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "promoters_shareholding": (
        "promoter",
        "shareholding",
        "stake",
        "fii",
        "dii",
        "pledge",
        "pledged",
        "insider",
        "governance",
    ),
    "fundamentals_kpis": (
        "fundamental",
        "valuation",
        "kpi",
        "roe",
        "roce",
        "margin",
        "earnings",
        "revenue",
        "profit",
        "eps",
        "debt",
        "cash flow",
    ),
    "technicals": (
        "technical",
        "trend",
        "momentum",
        "rsi",
        "macd",
        "moving average",
        "support",
        "resistance",
        "breakout",
    ),
    "catalysts": (
        "catalyst",
        "trigger",
        "rerating",
        "re-rating",
        "growth driver",
        "upside",
    ),
    "risks": (
        "risk",
        "downside",
        "threat",
        "concern",
        "litigation",
        "regulatory",
        "penalty",
        "investigation",
    ),
    "future_prospects": (
        "future",
        "prospect",
        "outlook",
        "guidance",
        "strategy",
        "expansion",
        "capex",
        "order book",
    ),
    "industry": ("industry", "sector", "competition", "market share", "peer"),
    "corporate_actions": (
        "dividend",
        "buyback",
        "bonus",
        "split",
        "demerger",
        "ipo",
        "rights issue",
    ),
}

_INTENT_QUERIES: dict[str, str] = {
    "promoters_shareholding": (
        "promoter holding pledge shareholding pattern FII DII insider activity"
    ),
    "fundamentals_kpis": (
        "revenue profit margin ROE ROCE EPS debt cash flow valuation"
    ),
    "technicals": "price trend momentum moving averages support resistance",
    "catalysts": "forward looking catalysts triggers growth drivers re-rating",
    "risks": "company specific risks downside regulatory litigation concerns",
    "future_prospects": (
        "management guidance future outlook strategy capex order book expansion"
    ),
    "industry": "industry conditions sector demand competition market share",
    "corporate_actions": (
        "dividend buyback bonus demerger corporate actions board meeting"
    ),
}


class ResearchOrchestrator:
    def __init__(
        self,
        market_data: MarketDataService,
        rag: RAGService,
        llm: OllamaQwenProvider,
        news_providers: list[NewsProvider],
        forecasting: ForecastingService | None = None,
        *,
        gate_policy: EvidenceGatePolicy | None = None,
        persist_fresh_news: bool = False,
        url_resolution_enabled: bool = True,
        url_resolution_limit: int = 12,
        url_resolution_timeout: float = 3.0,
        article_fetch_enabled: bool = True,
        article_fetch_limit: int = 20,
        article_fetch_concurrency: int = 6,
        article_fetch_timeout: float = 8.0,
        article_fetch_min_chars: int = 320,
        article_fetch_budget: float = 20.0,
        max_document_age_days: int = 1_095,
        final_k: int = 10,
        retrieval_candidate_limit: int = 60,
        context_budget_tokens: int = 6_000,
        prompt_excerpt_chars: int = 600,
        prompt_min_evidence_items: int = 3,
        synthesis_chain: TradeAISynthesisChain | None = None,
    ) -> None:
        self.market_data = market_data
        self.rag = rag
        self.llm = llm
        self.news_providers = news_providers
        self.fundamentals = YahooFundamentalsProvider()
        self.events = YahooEventsProvider()
        self.forecasting = forecasting or ForecastingService()
        self.gate_policy = gate_policy or EvidenceGatePolicy()
        self.persist_fresh_news = persist_fresh_news
        self.url_resolution_enabled = url_resolution_enabled
        self.url_resolution_limit = url_resolution_limit
        self.url_resolution_timeout = url_resolution_timeout
        self.article_fetcher = ArticleContentFetcher(
            enabled=article_fetch_enabled,
            limit=article_fetch_limit,
            concurrency=article_fetch_concurrency,
            timeout_seconds=article_fetch_timeout,
            total_budget_seconds=article_fetch_budget,
            min_chars=article_fetch_min_chars,
        )
        self.max_document_age_days = max_document_age_days
        self.final_k = final_k
        self.retrieval_candidate_limit = retrieval_candidate_limit
        self.context_budget_tokens = context_budget_tokens
        self.prompt_excerpt_chars = prompt_excerpt_chars
        self.prompt_min_evidence_items = prompt_min_evidence_items
        self._last_context_budget: dict[str, Any] = {}
        self._last_rag_diagnostics: dict[str, Any] = {
            "status": "NOT_RUN",
        }
        self._last_fetch_summary: dict[str, Any] = {"status": "NOT_RUN"}

        # Bind the synthesis chain to the injected LLM provider so timeout,
        # effective context length, and diagnostics stay unified.
        self.synthesis_chain = synthesis_chain or create_synthesis_chain(llm=llm)
        self._graph_runner = ResearchGraphRunner(self)

    @staticmethod
    def _company_from_quote(quote: Any, symbol: str) -> str:
        return str(quote.name or symbol.replace(".NS", "").replace(".BO", "")).strip()

    async def _features(
        self, symbol: str
    ) -> tuple[MarketResearchSnapshot, dict[str, Any]]:
        try:
            pipeline = FeaturePipeline(period="1mo", interval="1d")
            history = await self.market_data.get_history(
                symbol, period=pipeline.warmup_period, interval="1d"
            )
            calculated = pipeline.prepare(history.bars)
            if not calculated:
                return MarketResearchSnapshot(), {}

            last = calculated[-1]
            indicators = last.get("indicators", {})
            values = {str(k).lower(): v for k, v in indicators.items()}

            def num(*names: str) -> float | None:
                for name in names:
                    value = values.get(name.lower())
                    if isinstance(value, (int, float)):
                        return float(value)
                return None

            close = float(last["close"])
            rsi = num("rsi14", "rsi", "rsi_14")
            macd = num("macd", "macd_line")
            macd_signal = num("macd_signal")
            hist = num("macd_histogram")
            ma20 = num("sma20", "ma20", "sma_20")
            ma50 = num("sma50", "ma50", "sma_50")
            ma200 = num("sma200", "ma200", "sma_200")
            atr_pct = num("atr_percent")
            volatility = (
                "high"
                if atr_pct is not None and atr_pct >= 4
                else "elevated"
                if atr_pct is not None and atr_pct >= 2.5
                else "normal"
                if atr_pct is not None
                else None
            )

            # Price location is authoritative. MA20 > MA50 alone is not enough
            # to call a stock bullish.
            bullish_votes = sum(
                value is not None and condition
                for value, condition in (
                    (ma20, close > ma20 if ma20 is not None else False),
                    (ma50, close > ma50 if ma50 is not None else False),
                    (ma200, close > ma200 if ma200 is not None else False),
                    (
                        ma20,
                        ma20 > ma50 if ma20 is not None and ma50 is not None else False,
                    ),
                )
            )
            bearish_votes = sum(
                value is not None and condition
                for value, condition in (
                    (ma20, close < ma20 if ma20 is not None else False),
                    (ma50, close < ma50 if ma50 is not None else False),
                    (ma200, close < ma200 if ma200 is not None else False),
                    (
                        ma20,
                        ma20 < ma50 if ma20 is not None and ma50 is not None else False,
                    ),
                )
            )
            trend = (
                "bullish"
                if bullish_votes > bearish_votes
                else "bearish"
                if bearish_votes > bullish_votes
                else "neutral"
                if bullish_votes or bearish_votes
                else None
            )
            # Simple, explainable support/resistance from recent completed bars.
            recent = [
                float(item["close"])
                for item in calculated[-20:]
                if item.get("close") is not None
            ]
            support = [min(recent)] if recent else []
            resistance = [max(recent)] if recent else []

            snapshot = MarketResearchSnapshot(
                price=close,
                volume=int(last["volume"]),
                trend=trend,
                rsi=rsi,
                macd=macd,
                ma20=ma20,
                ma50=ma50,
                volatility=volatility,
            )
            technical_context = {
                **indicators,
                "close": close,
                "macd_signal": macd_signal,
                "macd_histogram": hist,
                "sma200": ma200,
                "support": support,
                "resistance": resistance,
            }
            return snapshot, technical_context
        except Exception:
            return MarketResearchSnapshot(), {}

    async def _derivatives(self, symbol: str) -> Any:
        if not symbol.endswith(".NS"):
            return None
        try:
            options = await self.market_data.get_options_chain(symbol)
            futures = await self.market_data.get_futures(symbol)
            quote = await self.market_data.get_quote(symbol)
            return build_derivatives_analytics(
                symbol=symbol,
                options=options.options,
                futures=futures.futures,
                expiries=options.expiries,
                selected_expiry=options.expiry,
                spot_price=float(quote.price),
                provider_note=options.provider_note or futures.provider_note,
            )
        except Exception:
            return None

    @staticmethod
    def _event_score(events: list[CorporateEvent]) -> tuple[float, float]:
        if not events:
            return 0.0, 0.0
        positive = ("upgrade", "approved", "award", "contract", "dividend", "repayment")
        negative = (
            "downgrade",
            "penalty",
            "litigation",
            "probe",
            "suspend",
            "default",
            "warning",
        )
        score = 0.0
        for event in events:
            text = f"{event.title} {event.event_type}".lower()
            if any(word in text for word in negative):
                score -= 0.7
            elif any(word in text for word in positive):
                score += 0.5
        return max(-1.0, min(1.0, score / max(1, len(events)))), min(
            1.0, len(events) / 5
        )

    @staticmethod
    def _data_quality(
        *,
        evidence: list[Any],
        articles: list[Any],
        fundamentals: Any,
        market: MarketResearchSnapshot,
        events: list[Any],
        rag_ingest_status: str = "NOT_RUN",
        rag_search_status: str = "NOT_RUN",
    ) -> dict[str, str]:
        return {
            "llm": "unavailable",
            "rag": "success" if evidence else "insufficient_evidence",
            "rag_ingest": rag_ingest_status.lower(),
            "rag_search": rag_search_status.lower(),
            "news": "available" if articles else "unavailable",
            "fundamentals": (
                "available"
                if fundamentals and len(fundamentals.observations) >= 2
                else "partial"
                if fundamentals
                else "unavailable"
            ),
            "events": "available" if events else "unavailable",
            "technical": "available" if market.price is not None else "unavailable",
        }

    @staticmethod
    def _question_intents(question: str) -> list[str]:
        """Map a natural-language research question to retrieval intents."""

        lowered = question.lower()
        return [
            intent
            for intent, keywords in _INTENT_KEYWORDS.items()
            if any(keyword in lowered for keyword in keywords)
        ]

    async def _retrieve_evidence(
        self,
        symbol: str,
        question: str,
        top_k: int,
        top_n: int,
        freshness_days: int | None = None,
        company: str | None = None,
        horizon: str = "medium",
        corpus_origin: str | None = CorpusOrigin.PERSISTENT,
    ) -> list[Any]:
        """Retrieve decision-quality evidence with recall-first fallback.

        The first pass uses the instrument symbol for precision. If that pass
        does not produce enough entity-matching evidence, a second recall pass
        removes the symbol metadata filter while retaining the geographic
        constraint. Deterministic entity resolution then decides what survives.

        This prevents missing valid documents whose corpus metadata contains
        ``RELIANCE`` instead of ``RELIANCE.NS`` (or has no symbol field) while
        still rejecting semantically similar documents about other companies.
        """
        identity = resolve_company(symbol, company)
        base_symbol = symbol.replace(".NS", "").replace(".BO", "")
        company_anchor = identity.canonical_name
        region = identity.region
        query_limit = min(40, max(top_k, 12))
        result_limit = min(8, max(4, top_n))

        query_families = (
            "financial performance earnings revenue profit margins growth",
            "quarterly results annual report balance sheet debt leverage cash flow "
            "liquidity",
            "shareholding promoter FII DII governance management directors",
            "regulatory legal compliance litigation approvals investigations",
            "operations capacity production utilisation margins",
            "management commentary guidance outlook strategy future plans",
            "industry sector competition market share conditions",
            "corporate actions dividends AGM board fundraising acquisitions",
            "recent material catalysts risks downside developments",
        )

        origin_filter = [corpus_origin] if corpus_origin else None

        def build_queries(*, strict_symbol: bool) -> list[RAGSearchRequest]:
            def request_for(query: str) -> RAGSearchRequest:
                return RAGSearchRequest(
                    query=query,
                    symbol=symbol if strict_symbol else None,
                    region=region,
                    corpus_origins=origin_filter,
                    top_k=query_limit,
                    top_n=result_limit,
                    freshness_days=freshness_days,
                    horizon=horizon,
                    # Candidate retrieval only.  A single global BGE rerank pass
                    # runs after all query families have been fused.
                    rerank=False,
                )

            # Question-aware intents come first so the dimensions the user
            # actually asked about dominate the fused candidate pool, followed
            # by the fixed coverage families.
            requests: list[RAGSearchRequest] = [
                request_for(
                    f"{company_anchor} {base_symbol} {_INTENT_QUERIES[intent]}"
                )
                for intent in self._question_intents(question)
            ]
            requests.extend(
                request_for(f"{company_anchor} {base_symbol} {family}")
                for family in query_families
            )

            for anchor in identity.entity_anchors:
                requests.append(
                    request_for(f"{company_anchor} {base_symbol} {anchor}")
                )

            requests.append(request_for(f"{company_anchor} {question}"))
            return requests

        rag_query_errors: list[str] = []
        retrieval_metrics: dict[str, Any] = {
            "queries_total": 0,
            "queries_successful": 0,
            "queries_failed": 0,
            "candidates_retrieved": 0,
            "errors": [],
        }

        async def collect(
            requests: list[RAGSearchRequest],
        ) -> dict[str, Any]:
            responses = await self.rag.search_many(requests)
            by_chunk: dict[str, Any] = {}
            for response in responses:
                if response.retrieval_status in {"SUCCESS", "DEGRADED", "EMPTY"}:
                    retrieval_metrics["queries_successful"] += 1
                else:
                    retrieval_metrics["queries_failed"] += 1
                retrieval_metrics["candidates_retrieved"] += response.candidates
                for error in response.errors:
                    if error not in retrieval_metrics["errors"]:
                        retrieval_metrics["errors"].append(error)
                for error in response.errors:
                    if error not in rag_query_errors:
                        rag_query_errors.append(error)
                for item in response.evidence:
                    current = by_chunk.get(item.chunk_id)
                    if current is None or (
                        item.final_evidence_score or 0.0
                    ) > (current.final_evidence_score or 0.0):
                        by_chunk[item.chunk_id] = item
            retrieval_metrics["queries_total"] += len(requests)
            return by_chunk

        # Precision pass: use the exact instrument metadata when available.
        by_chunk = await collect(build_queries(strict_symbol=True))

        def count_entity_candidates(items: dict[str, Any]) -> int:
            count = 0
            for item in items.values():
                relevance = enrich_evidence_metadata(item, identity)
                if relevance.score >= 0.75 and not relevance.negative_entity_match:
                    count += 1
            return count

        # Recall pass: only broaden retrieval when precision retrieval is weak.
        # Entity resolution remains the hard safety boundary.
        if count_entity_candidates(by_chunk) < max(3, min(top_n, 3)):
            fallback = await collect(build_queries(strict_symbol=False))
            for chunk_id, item in fallback.items():
                current = by_chunk.get(chunk_id)
                if current is None or (
                    item.final_evidence_score or 0.0
                ) > (current.final_evidence_score or 0.0):
                    by_chunk[chunk_id] = item

        # Global reranking: one CrossEncoder batch over the fused candidate
        # pool is substantially cheaper than reranking every query family
        # independently.  It also produces a single comparable score for the
        # final evidence set.
        global_rerank_started = time.perf_counter()
        # Bounded rerank input: the cross-encoder runs exactly once per request
        # and only over a configuration-limited candidate pool.
        global_rerank_limit = min(
            len(by_chunk),
            max(20, self.retrieval_candidate_limit),
        )
        global_rerank_error: str | None = None
        global_reranked = 0
        if by_chunk:
            candidates_for_rerank = sorted(
                by_chunk.values(),
                key=lambda item: item.retrieval_score,
                reverse=True,
            )[:global_rerank_limit]
            try:
                rerank_scores = await asyncio.to_thread(
                    self.rag.reranker_provider.rerank,
                    f"{company_anchor} {question}",
                    [item.content for item in candidates_for_rerank],
                )
                for item, rerank_score in zip(
                    candidates_for_rerank,
                    rerank_scores,
                    strict=False,
                ):
                    updated = item.model_copy(
                        update={
                            "rerank_score": float(rerank_score),
                            "raw_rerank_score": float(rerank_score),
                            "metadata": {
                                **getattr(item, "metadata", {}),
                                "global_rerank": True,
                            },
                        }
                    )
                    by_chunk[item.chunk_id] = updated
                    global_reranked += 1
            except Exception as exc:
                global_rerank_error = f"{type(exc).__name__}: {exc}"
        retrieval_metrics["global_rerank_candidates"] = global_rerank_limit
        retrieval_metrics["global_reranked"] = global_reranked
        retrieval_metrics["global_rerank_ms"] = (
            time.perf_counter() - global_rerank_started
        ) * 1000
        if global_rerank_error:
            retrieval_metrics["errors"].append(global_rerank_error)
            rag_query_errors.append(global_rerank_error)

        if not by_chunk and rag_query_errors:
            self._last_rag_diagnostics = {
                "status": "FAILED",
                **retrieval_metrics,
                "stage": "retrieval",
            }
            raise RuntimeError(
                "All RAG retrieval queries failed: "
                + " | ".join(rag_query_errors[:3])
            )

        self._last_rag_diagnostics = {
            "status": (
                "DEGRADED"
                if retrieval_metrics["queries_failed"] > 0
                else "READY"
            ),
            **retrieval_metrics,
            "stage": "retrieval",
            "unique_chunks": len(by_chunk),
        }

        ranked = sorted(
            by_chunk.values(),
            key=lambda item: item.final_evidence_score or 0.0,
            reverse=True,
        )
        entity_candidates = 0
        entity_rejected_count = 0
        for item in ranked:
            relevance = enrich_evidence_metadata(item, identity)
            if relevance.score >= 0.75 and not relevance.negative_entity_match:
                entity_candidates += 1
            else:
                entity_rejected_count += 1
        self._last_rag_diagnostics.update(
            {
                "entity_candidates": entity_candidates,
                "entity_rejected": entity_rejected_count,
                "global_rerank_candidates": global_rerank_limit,
                "global_reranked": global_reranked,
                "global_rerank_ms": retrieval_metrics.get("global_rerank_ms", 0.0),
                "entity_filter_started": True,
            }
        )

        # Apply entity resolution before diversity selection so unrelated
        # semantic matches cannot consume the limited evidence slots.
        entity_ranked: list[Any] = []
        for item in ranked:
            relevance = enrich_evidence_metadata(item, identity)
            if relevance.score >= 0.75 and not relevance.negative_entity_match:
                updated = item.model_copy(
                    update={
                        "entity_relevance_score": relevance.score,
                        "metadata": {
                            **getattr(item, "metadata", {}),
                            "entity_relevance_score": relevance.score,
                            "canonical_company": identity.canonical_name,
                        },
                    }
                )
                updated = updated.model_copy(
                    update={
                        "final_evidence_score": RAGService.evidence_score_with_entity(
                            updated,
                            relevance.score,
                        )
                    }
                )
                entity_ranked.append(updated)

        selected: list[Any] = []
        source_counts: dict[str, int] = {}
        cluster_counts: dict[str, int] = {}
        for item in entity_ranked:
            source_key = item.source.lower().strip() or "unknown"
            cluster_key = str(
                item.metadata.get("event_cluster_id") or item.document_id
            )
            source_limit = 3 if item.source_tier == 1 else 2
            if source_counts.get(source_key, 0) >= source_limit:
                continue
            if cluster_counts.get(cluster_key, 0) >= 1:
                continue

            selected.append(item)
            source_counts[source_key] = source_counts.get(source_key, 0) + 1
            cluster_counts[cluster_key] = cluster_counts.get(cluster_key, 0) + 1

            if len(selected) >= max(top_n, 8):
                break

        # If a Tier-1 source is available, expose it unless its evidence score
        # is materially below the current cutoff.
        if selected and not any(item.source_tier == 1 for item in selected):
            primary = next(
                (item for item in entity_ranked if item.source_tier == 1),
                None,
            )
            if primary and (
                (selected[-1].final_evidence_score or 0.0)
                - (primary.final_evidence_score or 0.0)
                <= 0.18
            ):
                selected[-1] = primary

        # Do not manufacture diversity by admitting unrelated documents.
        selected = selected[: max(top_n, 8)]
        self._last_rag_diagnostics.update(
            {
                "selected_entity_evidence": len(selected),
                "source_diversity": len(
                    {item.source for item in selected if item.source}
                ),
                "primary_sources": sum(
                    1 for item in selected if item.source_primary
                ),
            }
        )
        return selected

    @staticmethod
    def _filter_entity_evidence(
        evidence: list[Any],
        identity: CompanyIdentity,
    ) -> tuple[list[Any], int, dict[str, int]]:
        """Hard-filter RAG evidence that lacks a deterministic target entity anchor."""
        accepted: list[Any] = []
        rejection_reasons: dict[str, int] = {}
        for item in evidence:
            relevance = enrich_evidence_metadata(item, identity)
            if relevance.score < 0.75 or relevance.negative_entity_match:
                reason = relevance.rejection_reason or "entity_mismatch"
                rejection_reasons[reason] = rejection_reasons.get(reason, 0) + 1
                continue
            updated = item.model_copy(
                update={
                    "entity_relevance_score": relevance.score,
                    "metadata": {
                        **getattr(item, "metadata", {}),
                        "entity_relevance_score": relevance.score,
                        "canonical_company": identity.canonical_name,
                    },
                }
            )
            updated = updated.model_copy(
                update={
                    "final_evidence_score": RAGService.evidence_score_with_entity(
                        updated,
                        relevance.score,
                    )
                }
            )
            accepted.append(updated)
        return accepted, len(evidence) - len(accepted), rejection_reasons

    @staticmethod
    def _compose_summary(
        *,
        passed: bool,
        evidence_present: bool,
        generated_summary: str,
        fallback_thesis: str,
        gate_reason_text: str,
    ) -> str:
        """Compose the report summary independently of the signal decision.

        The evidence gate decides whether a deterministic SIGNAL may be issued.
        It must not decide whether the user gets an explanation. When evidence
        exists but sufficiency is not met, this returns a clearly-labelled
        provisional narrative instead of an empty report.
        """

        if passed:
            return generated_summary or fallback_thesis
        if evidence_present:
            body = generated_summary or fallback_thesis
            lead = (
                "Provisional assessment. The deterministic trading signal "
                "remains withheld until evidence sufficiency improves"
            )
            if gate_reason_text:
                lead += f" ({gate_reason_text})"
            return f"{lead}.\n\n{body}"
        return (
            "Research narrative unavailable because no company-specific "
            "evidence was retrieved. Reasons: "
            f"{gate_reason_text or 'insufficient evidence'}."
        )

    @staticmethod
    def _grounded_list(items: Any, evidence: list[Any], *, limit: int = 5) -> list[str]:
        """Keep LLM-generated bullets only when they overlap retrieved evidence."""
        if not isinstance(items, list):
            return []
        evidence_text = " ".join(
            f"{getattr(item, 'title', '')} {getattr(item, 'content', '')}"
            for item in evidence
        ).lower()
        evidence_terms = {
            token
            for token in re.findall(r"[a-z0-9]{4,}", evidence_text)
            if token
            not in {"that", "this", "with", "from", "company", "stock", "shares"}
        }
        accepted: list[str] = []
        for item in items:
            text = str(item or "").strip()
            if not text:
                continue
            terms = {
                token
                for token in re.findall(r"[a-z0-9]{4,}", text.lower())
                if token
                not in {"that", "this", "with", "from", "company", "stock", "shares"}
            }
            overlap = len(terms & evidence_terms) / max(1, len(terms))
            if overlap >= 0.18:
                accepted.append(text)
            if len(accepted) >= limit:
                break
        return accepted

    @staticmethod
    def _decision_context(
        *,
        technical: TechnicalResearch,
        fundamentals: FundamentalResearch,
        market: MarketResearchSnapshot,
        evidence: list[Any],
        trade_readiness: str = "UNAVAILABLE",
        forecast_alignment: str = "UNAVAILABLE",
        entry_zone: list[float] | None = None,
        invalidation: float | None = None,
        risk_reward: float | None = None,
    ) -> DecisionContext:
        bullish: list[str] = []
        bearish: list[str] = []
        unknowns: list[str] = []

        if market.price is not None and market.ma50 is not None:
            if market.price > market.ma50:
                bullish.append(
                    f"Price is above the 50-day moving average ({market.ma50:.2f})."
                )
            else:
                bullish.append(
                    f"Price reclaiming the 50-day moving average ({market.ma50:.2f}) "
                    "would confirm a bullish reversal."
                )
                bearish.append(
                    f"Continued trading below the 50-day moving average "
                    f"({market.ma50:.2f}) confirms bearish pressure."
                )
        ma200 = technical.moving_averages.get("ma200")
        if market.price is not None and ma200 is not None:
            if market.price > ma200:
                bullish.append(
                    f"Price is above the 200-day moving average ({ma200:.2f})."
                )
            else:
                bullish.append(
                    f"Price reclaiming the 200-day moving average ({ma200:.2f}) "
                    "would confirm long-term trend recovery."
                )
                bearish.append(
                    f"Sustained rejection below the 200-day moving average "
                    f"({ma200:.2f}) keeps long-term bearish pressure intact."
                )

        if fundamentals.is_financial_institution:
            if (
                fundamentals.credit_growth is not None
                and fundamentals.credit_growth > 0
            ):
                bullish.append(
                    "Positive credit growth would support the operating-growth case."
                )
            if fundamentals.nim is not None:
                if fundamentals.nim >= 0.035:
                    bullish.append(f"NIM remains supportive at {fundamentals.nim:.2%}.")
                else:
                    bearish.append(
                        f"NIM needs to stabilize or improve from "
                        f"{fundamentals.nim:.2%}."
                    )
            if fundamentals.gnpa is not None:
                if fundamentals.gnpa <= 0.02:
                    bullish.append(
                        f"Gross NPA remains contained at {fundamentals.gnpa:.2%}."
                    )
                elif fundamentals.gnpa > 0.04:
                    bearish.append(f"Gross NPA is elevated at {fundamentals.gnpa:.2%}.")
            if fundamentals.capital_adequacy is None:
                unknowns.append(
                    "Capital adequacy data is unavailable from the current provider."
                )
        else:
            if fundamentals.revenue_growth is not None:
                if fundamentals.revenue_growth > 0:
                    bullish.append(
                        f"Positive revenue growth ({fundamentals.revenue_growth:.1%}) "
                        "supports the fundamental case."
                    )
                else:
                    bearish.append(
                        "A return to positive revenue growth is needed to improve "
                        "the fundamental case."
                    )
            else:
                unknowns.append("Revenue growth data is unavailable or insufficient.")
            if (
                fundamentals.free_cash_flow is not None
                and fundamentals.free_cash_flow <= 0
            ):
                bearish.append(
                    "Free cash flow needs to recover into positive territory."
                )
            if (
                fundamentals.interest_coverage is not None
                and fundamentals.interest_coverage < 2
            ):
                bearish.append(
                    "Interest coverage below 2x would require improvement for "
                    "stronger balance-sheet confirmation."
                )

        if not evidence:
            unknowns.append("No qualifying RAG evidence was retrieved.")
        else:
            primary_count = sum(
                1 for item in evidence if getattr(item, "source_primary", False)
            )
            if primary_count == 0:
                unknowns.append("No Tier-1 primary source made the final evidence set.")
        if not technical.trend:
            unknowns.append("Technical trend could not be established.")

        return DecisionContext(
            bullish_confirmation=bullish[:4],
            bearish_confirmation=bearish[:4],
            key_unknowns=unknowns[:4],
            trade_readiness=trade_readiness,
            forecast_alignment=forecast_alignment,
            entry_zone=entry_zone or [],
            invalidation=invalidation,
            risk_reward=risk_reward,
        )

    @staticmethod
    def _news_intelligence(articles: list[Any]) -> dict[str, Any]:
        """Build deterministic news metadata without asking the LLM to count facts."""
        if not articles:
            return {
                "article_count": 0,
                "themes": [],
                "materiality": {"high": 0, "medium": 0, "low": 0},
                "sources": [],
            }

        theme_keywords = {
            "leadership_and_governance": (
                "ceo",
                "chief executive",
                "board",
                "management",
                "leadership",
                "director",
            ),
            "financial_performance": (
                "profit",
                "revenue",
                "earnings",
                "margin",
                "eps",
                "results",
            ),
            "capital_and_balance_sheet": (
                "debt",
                "fundraise",
                "capital",
                "rating",
                "liquidity",
                "cash",
            ),
            "operations_and_growth": (
                "capacity",
                "production",
                "expansion",
                "contract",
                "order",
                "growth",
            ),
            "regulatory_and_legal": (
                "regulatory",
                "sebi",
                "rbi",
                "court",
                "probe",
                "penalty",
                "litigation",
            ),
            "corporate_actions": (
                "dividend",
                "agm",
                "acquisition",
                "merger",
                "buyback",
                "split",
            ),
            "competition_and_market": (
                "market share",
                "competitor",
                "competition",
                "nifty",
                "sector",
            ),
        }
        counts = {key: 0 for key in theme_keywords}
        materiality = {"high": 0, "medium": 0, "low": 0}
        sources: set[str] = set()
        for article in articles:
            text = (
                f"{getattr(article, 'title', '')} {getattr(article, 'content', '')}"
            ).lower()
            for theme, keywords in theme_keywords.items():
                if any(keyword in text for keyword in keywords):
                    counts[theme] += 1
            level = str(
                getattr(article, "metadata", {}).get("materiality", "medium")
            ).lower()
            materiality[level if level in materiality else "medium"] += 1
            source = str(getattr(article, "source", "")).strip()
            if source:
                sources.add(source)
        themes = [
            {"theme": theme, "article_count": count}
            for theme, count in sorted(
                counts.items(), key=lambda item: item[1], reverse=True
            )
            if count
        ]
        return {
            "article_count": len(articles),
            "themes": themes,
            "materiality": materiality,
            "sources": sorted(sources),
        }

    @staticmethod
    def _contradictions(
        *,
        technical_score_value: float,
        fundamental_score_value: float,
        news_score_value: float,
        rag_score_value: float,
        events_score_value: float,
        fundamentals: FundamentalsSnapshot | None,
        evidence: list[Any] | None = None,
    ) -> dict[str, Any]:
        components = {
            "technical": technical_score_value,
            "fundamental": fundamental_score_value,
            "news": news_score_value,
            "rag": rag_score_value,
            "events": events_score_value,
        }
        bullish = [name for name, value in components.items() if value >= 0.15]
        bearish = [name for name, value in components.items() if value <= -0.15]
        conflicts: list[str] = []
        if technical_score_value <= -0.15 and fundamental_score_value >= 0.15:
            conflicts.append(
                "Technical conditions are bearish while fundamentals are supportive."
            )
        if news_score_value <= -0.15 and fundamental_score_value >= 0.15:
            conflicts.append(
                "News tone is negative while structured fundamentals are supportive."
            )
        if news_score_value >= 0.15 and technical_score_value <= -0.15:
            conflicts.append(
                "News tone is positive while price/technical conditions remain bearish."
            )
        if rag_score_value <= -0.15 and fundamental_score_value >= 0.15:
            conflicts.append(
                "Retrieved qualitative evidence is cautious while structured "
                "fundamentals are supportive."
            )
        unknowns = []
        if fundamentals is None:
            unknowns.append("Fundamental data unavailable.")
        elif fundamentals.is_financial_institution and not any(
            value is not None
            for value in (
                fundamentals.nim,
                fundamentals.gnpa,
                fundamentals.nnpa,
                fundamentals.capital_adequacy,
            )
        ):
            unknowns.append(
                "Bank-specific asset-quality and capital metrics are unavailable "
                "from the current provider."
            )
        evidence_conflicts = contradiction_pairs(
            [
                {
                    "content": str(getattr(item, "content", "")),
                }
                for item in (evidence or [])
            ]
        )
        return {
            "bullish_components": bullish,
            "bearish_components": bearish,
            "conflicts": conflicts + evidence_conflicts,
            "unknowns": unknowns,
        }

    @staticmethod
    def _group_events(events: list[CorporateEvent]) -> dict[str, list[CorporateEvent]]:
        """Classify events relative to now so past events are never
        labelled upcoming."""
        now = datetime.now(UTC)
        groups: dict[str, list[CorporateEvent]] = {
            "upcoming": [],
            "recent": [],
            "historical": [],
            "unresolved": [],
        }
        for event in events:
            if event.event_date is None:
                groups["unresolved"].append(event)
                continue
            dt = event.event_date
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            age_days = (now - dt.astimezone(UTC)).total_seconds() / 86400
            if age_days < 0:
                groups["upcoming"].append(event)
            elif age_days <= 90:
                groups["recent"].append(event)
            else:
                groups["historical"].append(event)
        return groups

    @staticmethod
    def _forecast_alignment(
        technical_trend: str | None,
        forecast_direction: str,
        agreement: str,
    ) -> str:
        if not forecast_direction or forecast_direction == "NEUTRAL":
            return "NEUTRAL" if forecast_direction else "UNAVAILABLE"
        if agreement == "LOW":
            return "HIGH_DISAGREEMENT"
        trend = (technical_trend or "").lower()
        direction = forecast_direction.lower()
        if trend and trend == direction:
            if agreement == "HIGH":
                return "STRONGLY_SUPPORTIVE"
            return "SUPPORTIVE"
        if trend in {"bullish", "bearish"} and trend != direction:
            return "CONTRADICTORY"
        return "SUPPORTIVE" if agreement in {"HIGH", "SINGLE_MODEL", "MODERATE"} else "NEUTRAL"

    @staticmethod
    def _trade_readiness(
        *,
        signal: str,
        confidence: float,
        evidence_ok: bool,
        forecast_alignment: str,
        price: float | None,
        resistance: list[float],
        support: list[float],
    ) -> str:
        if not evidence_ok or signal == "UNAVAILABLE":
            return "UNAVAILABLE"
        if confidence < 0.55:
            return "NOT_READY"
        normalized = signal.upper()
        if normalized in {"BULLISH", "WATCH_BULLISH"}:
            if forecast_alignment == "CONTRADICTORY":
                return "NOT_READY"
            if (
                price is not None
                and resistance
                and price >= max(resistance)
            ):
                return "CONDITIONAL_ENTRY"
            return "WATCH"
        if normalized in {"BEARISH", "WATCH_BEARISH"}:
            if forecast_alignment == "CONTRADICTORY":
                return "NOT_READY"
            if price is not None and support and price <= min(support):
                return "CONDITIONAL_ENTRY"
            return "WATCH"
        return "NOT_READY"

    @staticmethod
    def _risk_reward(
        *,
        price: float | None,
        resistance: list[float],
        support: list[float],
        signal: str = "BULLISH",
        atr: float | None = None,
    ) -> float | None:
        """Delegate R:R computation to the canonical RiskEngine."""
        from app.domain.schemas.agents import DecisionEngineOutput
        from app.services.research.evidence_gate import EvidenceGateResult
        from app.services.risk.engine import RiskEngine

        if price is None or price <= 0:
            return None
        normalized = signal.upper()
        action: Literal["BUY", "SELL", "HOLD", "NO-TRADE"]
        sig_dir: Literal["BULLISH", "BEARISH", "NEUTRAL", "UNAVAILABLE"]
        if normalized in {"BULLISH", "WATCH_BULLISH"}:
            if support and ((price - min(support)) / price) < 0.002:
                return None
            action = "BUY"
            sig_dir = "BULLISH"
        elif normalized in {"BEARISH", "WATCH_BEARISH"}:
            if resistance and ((max(resistance) - price) / price) < 0.002:
                return None
            action = "SELL"
            sig_dir = "BEARISH"
        else:
            return None

        pseudo_decision = DecisionEngineOutput(
            action=action,
            signal=sig_dir,
            score=0.5 if action == "BUY" else -0.5,
            confidence=0.65,
        )
        pseudo_gate = EvidenceGateResult(
            status="SUFFICIENT_EVIDENCE",
            score=0.8,
            company_evidence_count=3,
            unique_sources=2,
            primary_sources=1,
            tier_1_sources=1,
            fresh_evidence=2,
            decision_relevance_average=0.6,
        )
        risk = RiskEngine().validate(
            decision=pseudo_decision,
            market_snapshot={
                "price": price,
                "atr14": atr,
                "support": support,
                "resistance": resistance,
            },
            evidence_gate=pseudo_gate,
        )
        return risk.risk_reward_ratio

    async def _forecast(
        self,
        symbol: str,
        horizon: str,
        current_price: float | None,
    ) -> Any:
        try:
            history = await self.market_data.get_history(
                symbol,
                period="2y",
                interval="1d",
            )
            timestamps = [bar.timestamp for bar in history.bars]
            values = [float(bar.close) for bar in history.bars]
            if len(values) < 20:
                return None
            return await self.forecasting.forecast(
                symbol,
                values,
                timestamps,
                cast(ForecastHorizon, horizon),
                current_price=current_price,
            )
        except Exception:
            return None

    @staticmethod
    def _deterministic_trade_thesis(
        *,
        signal: str,
        confidence: float,
        technical: TechnicalResearch,
        fundamentals: FundamentalResearch,
        forecast: Any,
        trade_readiness: str,
        forecast_alignment: str,
        entry_zone: list[float],
        invalidation: float | None,
    ) -> str:
        parts = [
            f"{signal.replace('_', ' ').title()} setup with "
            f"{confidence:.0%} confidence.",
        ]
        if technical.trend:
            parts.append(f"Technical trend is {technical.trend}.")
        if fundamentals.growth:
            parts.append(f"Fundamental growth is {fundamentals.growth}.")
        if forecast:
            direction = str(forecast.direction).lower()
            expected = (
                f"{forecast.expected_return:.1%}"
                if forecast.expected_return is not None
                else "unavailable"
            )
            parts.append(
                f"Local forecasting is {direction} with an expected move of "
                f"{expected} and {forecast.agreement.lower()} model agreement."
            )
        if forecast_alignment != "UNAVAILABLE":
            parts.append(
                f"Forecast alignment is {forecast_alignment.lower().replace('_', ' ')}."
            )
        if entry_zone:
            parts.append(
                f"Confirmation level is around {entry_zone[0]:.2f}."
            )
        if invalidation is not None:
            parts.append(f"Invalidation is around {invalidation:.2f}.")
        parts.append(
            f"Trade readiness is {trade_readiness.lower().replace('_', ' ')}; "
            "wait for the stated confirmation rather than treating the signal "
            "as an unconditional entry."
        )
        return " ".join(parts)

    @staticmethod
    def _freshness_days(horizon: str) -> int:
        return 365 if horizon in {"short", "medium"} else 1_095

    @staticmethod
    def _fuse_evidence(
        persistent: list[Any],
        fresh: list[Any],
        *,
        limit: int,
    ) -> list[Any]:
        """Merge persistent and fresh evidence without double counting.

        Persistent and fresh items describing the same content hash or canonical
        URL collapse to a single representative, so the same story cannot be
        counted twice as independent evidence.
        """

        fused: dict[str, Any] = {}
        for item in [*persistent, *fresh]:
            key = (
                item.content_hash
                or item.canonical_url
                or item.document_id
                or item.chunk_id
            )
            current = fused.get(key)
            if current is None:
                fused[key] = item
                continue
            current_score = current.final_evidence_score or 0.0
            item_score = item.final_evidence_score or 0.0
            current_persistent = current.corpus_origin == CorpusOrigin.PERSISTENT
            item_persistent = item.corpus_origin == CorpusOrigin.PERSISTENT
            if item_score > current_score or (
                item_score == current_score
                and item_persistent
                and not current_persistent
            ):
                fused[key] = item
        ranked = sorted(
            fused.values(),
            key=lambda item: (
                (item.final_evidence_score or 0.0)
                + (
                    0.03
                    if item.corpus_origin == CorpusOrigin.PERSISTENT
                    else 0.0
                )
            ),
            reverse=True,
        )
        return ranked[:limit]

    @staticmethod
    def _fresh_documents(
        articles: list[Any],
        identity: CompanyIdentity,
        symbol: str,
        company: str,
        region: str,
    ) -> list[RAGDocument]:
        """Build fresh-news documents for the opt-in persistence policy."""

        valid_types = {item.value for item in DocumentType}
        documents: list[RAGDocument] = []
        for article in articles[:60]:
            try:
                document_type = (
                    DocumentType(article.document_type)
                    if article.document_type in valid_types
                    else DocumentType.NEWS
                )
                publisher_url = (
                    article.canonical_url
                    if article.canonical_url and not is_discovery_url(article.canonical_url)
                    else None
                )
                discovery_url = article.discovery_url
                if (
                    discovery_url is None
                    and article.source_url
                    and is_discovery_url(article.source_url)
                ):
                    discovery_url = article.source_url
                documents.append(
                    RAGDocument(
                        document_id=article.id,
                        title=article.title,
                        source=article.source,
                        source_url=HttpUrl(article.source_url)
                        if article.source_url
                        else None,
                        canonical_url=HttpUrl(publisher_url)
                        if publisher_url
                        else None,
                        discovery_url=HttpUrl(discovery_url)
                        if discovery_url
                        else None,
                        document_type=document_type,
                        symbol=symbol,
                        company=company,
                        published_at=article.published_at,
                        retrieved_at=article.retrieved_at,
                        canonical_company_id=identity.ticker,
                        canonical_source=canonical_source(
                            article.source, publisher_url or article.source_url
                        ),
                        corpus_origin=CorpusOrigin.FRESH_NEWS,
                        event_cluster_id=article.metadata.get("event_cluster_id"),
                        metadata={
                            **article.metadata,
                            "sentiment_label": article.sentiment_label,
                            "sentiment_score": article.sentiment_score,
                            "source_quality": source_quality(
                                article.source,
                                publisher_url,
                                region,
                            ),
                        },
                        content=article.content,
                    )
                )
            except Exception:
                continue
        return documents

    @staticmethod
    def _build_fundamentals_view(
        fundamentals: FundamentalsSnapshot | None,
    ) -> FundamentalResearch:
        if not fundamentals:
            return FundamentalResearch()
        metrics: dict[str, float | None] = {
            key: value
            for key, value in {
                "market_cap": fundamentals.market_cap,
                "revenue": fundamentals.revenue,
                "revenue_growth": fundamentals.revenue_growth,
                "ebitda": fundamentals.ebitda,
                "ebitda_margin": fundamentals.ebitda_margin,
                "operating_profit": fundamentals.operating_profit,
                "operating_margin": fundamentals.operating_margin,
                "net_profit": fundamentals.net_profit,
                "net_margin": fundamentals.net_margin,
                "eps": fundamentals.eps,
                "eps_growth": fundamentals.eps_growth,
                "pe": fundamentals.pe,
                "pb": fundamentals.pb,
                "ev_ebitda": fundamentals.ev_ebitda,
                "roe": fundamentals.roe,
                "roa": fundamentals.roa,
                "roce": fundamentals.roce,
                "debt": fundamentals.debt,
                "net_debt": fundamentals.net_debt,
                "debt_to_equity": fundamentals.debt_to_equity,
                "interest_coverage": fundamentals.interest_coverage,
                "cash_flow": fundamentals.cash_flow,
                "operating_cash_flow": fundamentals.operating_cash_flow,
                "free_cash_flow": fundamentals.free_cash_flow,
                "dividend": fundamentals.dividend,
                "dividend_yield": fundamentals.dividend_yield,
                "nii": fundamentals.nii,
                "nim": fundamentals.nim,
                "gnpa": fundamentals.gnpa,
                "nnpa": fundamentals.nnpa,
                "provision_coverage": fundamentals.provision_coverage,
                "capital_adequacy": fundamentals.capital_adequacy,
                "cet1": fundamentals.cet1,
                "credit_growth": fundamentals.credit_growth,
                "deposit_growth": fundamentals.deposit_growth,
                "casa": fundamentals.casa,
                "slippages": fundamentals.slippages,
                "cost_to_income": fundamentals.cost_to_income,
                "provisions": fundamentals.provisions,
            }.items()
            if value is not None
        }
        expected = 12 if fundamentals.is_financial_institution else 10
        completeness = min(1.0, len(metrics) / expected)
        strengths: list[str] = []
        weaknesses: list[str] = []
        if fundamentals.is_financial_institution:
            if fundamentals.roa is not None and fundamentals.roa >= 0.01:
                strengths.append(f"ROA is {fundamentals.roa:.2%}.")
            if fundamentals.gnpa is not None and fundamentals.gnpa <= 0.02:
                strengths.append(f"Gross NPA is contained at {fundamentals.gnpa:.2%}.")
            if fundamentals.nnpa is not None and fundamentals.nnpa <= 0.01:
                strengths.append(f"Net NPA is contained at {fundamentals.nnpa:.2%}.")
            if fundamentals.credit_growth is not None and fundamentals.credit_growth > 0:
                strengths.append(
                    f"Credit growth is positive at {fundamentals.credit_growth:.1%}."
                )
            if fundamentals.nim is not None and fundamentals.nim < 0.03:
                weaknesses.append(f"NIM is relatively low at {fundamentals.nim:.2%}.")
            if fundamentals.gnpa is not None and fundamentals.gnpa > 0.04:
                weaknesses.append(f"Gross NPA is elevated at {fundamentals.gnpa:.2%}.")
            if (
                fundamentals.capital_adequacy is not None
                and fundamentals.capital_adequacy < 0.12
            ):
                weaknesses.append(
                    f"Capital adequacy is below 12% at {fundamentals.capital_adequacy:.2%}."
                )
        else:
            if fundamentals.revenue_growth is not None and fundamentals.revenue_growth > 0:
                strengths.append(f"Revenue growth is {fundamentals.revenue_growth:.1%}.")
            if fundamentals.net_profit is not None and fundamentals.net_profit > 0:
                strengths.append("The latest available net income is positive.")
            if fundamentals.free_cash_flow is not None and fundamentals.free_cash_flow > 0:
                strengths.append("Free cash flow is positive.")
            if fundamentals.debt_to_equity is not None and fundamentals.debt_to_equity > 1:
                weaknesses.append(
                    f"Debt-to-equity is elevated at {fundamentals.debt_to_equity:.2f}."
                )
            if (
                fundamentals.interest_coverage is not None
                and fundamentals.interest_coverage < 2
            ):
                weaknesses.append(
                    f"Interest coverage is weak at {fundamentals.interest_coverage:.2f}x."
                )

        return FundamentalResearch(
            valuation=(
                "high valuation"
                if fundamentals.pe is not None and fundamentals.pe > 30
                else "moderate valuation"
                if fundamentals.pe is not None
                else None
            ),
            growth=(
                "positive growth"
                if fundamentals.revenue_growth is not None
                and fundamentals.revenue_growth > 0
                else "negative growth"
                if fundamentals.revenue_growth is not None
                else None
            ),
            profitability=(
                "profitable"
                if fundamentals.net_profit is not None and fundamentals.net_profit > 0
                else "loss-making"
                if fundamentals.net_profit is not None
                else None
            ),
            financial_health=(
                "banking metrics available"
                if fundamentals.is_financial_institution
                and any(
                    v is not None
                    for v in (
                        fundamentals.nim,
                        fundamentals.gnpa,
                        fundamentals.nnpa,
                        fundamentals.capital_adequacy,
                    )
                )
                else (
                    "high leverage"
                    if fundamentals.debt_to_equity is not None
                    and fundamentals.debt_to_equity >= 1.5
                    else "elevated leverage"
                    if fundamentals.debt_to_equity is not None
                    and fundamentals.debt_to_equity >= 0.75
                    else "manageable leverage"
                    if fundamentals.debt_to_equity is not None
                    else None
                )
            ),
            sector=fundamentals.sector,
            industry=fundamentals.industry,
            is_financial_institution=fundamentals.is_financial_institution,
            metrics=metrics,
            trends=fundamentals.trends,
            observations=fundamentals.observations,
            strengths=strengths[:5],
            weaknesses=weaknesses[:5],
            data_completeness=completeness,
            revenue_growth=fundamentals.revenue_growth,
            ebitda_margin=fundamentals.ebitda_margin,
            roe=fundamentals.roe,
            roce=fundamentals.roce,
            debt_to_equity=fundamentals.debt_to_equity,
            interest_coverage=fundamentals.interest_coverage,
            free_cash_flow=fundamentals.free_cash_flow,
            cash_flow=fundamentals.cash_flow,
            nim=fundamentals.nim,
            gnpa=fundamentals.gnpa,
            nnpa=fundamentals.nnpa,
            capital_adequacy=fundamentals.capital_adequacy,
            credit_growth=fundamentals.credit_growth,
            deposit_growth=fundamentals.deposit_growth,
        )

    async def analyze(self, request: ResearchRequest) -> ResearchAnalysis:
        """Execute the bounded LangGraph research intelligence pipeline."""
        return await self._graph_runner.run(request)

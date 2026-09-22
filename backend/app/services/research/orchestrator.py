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
from typing import Any, cast

from pydantic import HttpUrl

from app.domain.schemas.forecasting import ForecastHorizon
from app.domain.schemas.rag import (
    DocumentType,
    EvidencePack,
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
    ResearchClaim,
    ResearchRequest,
    SignalComponent,
    TechnicalResearch,
)
from app.services.derivatives import build_derivatives_analytics
from app.services.feature_engineering.pipeline import FeaturePipeline
from app.services.forecasting.service import ForecastingService
from app.services.llm.ollama import OllamaQwenProvider
from app.services.market_data.service import MarketDataService
from app.services.rag.service import RAGService
from app.services.research.dedup import deduplicate
from app.services.research.entity import (
    CompanyIdentity,
    enrich_evidence_metadata,
    resolve_company,
)
from app.services.research.events import YahooEventsProvider
from app.services.research.evidence_gate import evaluate_evidence
from app.services.research.evidence_quality import contradiction_pairs
from app.services.research.fundamentals import YahooFundamentalsProvider
from app.services.research.providers.base import NewsProvider
from app.services.research.sentiment import analyze
from app.services.research.signal import (
    ComponentScore,
    aggregate,
    fundamental_score,
    news_score,
    rag_score,
    technical_score,
)
from app.services.research.source_registry import (
    canonical_source,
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


class ResearchOrchestrator:
    def __init__(
        self,
        market_data: MarketDataService,
        rag: RAGService,
        llm: OllamaQwenProvider,
        news_providers: list[NewsProvider],
        forecasting: ForecastingService | None = None,
    ) -> None:
        self.market_data = market_data
        self.rag = rag
        self.llm = llm
        self.news_providers = news_providers
        self.fundamentals = YahooFundamentalsProvider()
        self.events = YahooEventsProvider()
        self.forecasting = forecasting or ForecastingService()
        self._last_rag_diagnostics: dict[str, Any] = {
            "status": "NOT_RUN",
        }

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

    async def _retrieve_evidence(
        self,
        symbol: str,
        question: str,
        top_k: int,
        top_n: int,
        freshness_days: int | None = None,
        company: str | None = None,
        horizon: str = "medium",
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

        def build_queries(*, strict_symbol: bool) -> list[RAGSearchRequest]:
            requests: list[RAGSearchRequest] = [
                RAGSearchRequest(
                    query=f"{company_anchor} {base_symbol} {family}",
                    symbol=symbol if strict_symbol else None,
                    region=region,
                    top_k=query_limit,
                    top_n=result_limit,
                    freshness_days=freshness_days,
                    horizon=horizon,
                )
                for family in query_families
            ]

            for anchor in identity.entity_anchors:
                requests.append(
                    RAGSearchRequest(
                        query=f"{company_anchor} {base_symbol} {anchor}",
                        symbol=symbol if strict_symbol else None,
                        region=region,
                        top_k=query_limit,
                        top_n=result_limit,
                        freshness_days=freshness_days,
                        horizon=horizon,
                    )
                )

            requests.append(
                RAGSearchRequest(
                    query=f"{company_anchor} {question}",
                    symbol=symbol if strict_symbol else None,
                    region=region,
                    top_k=query_limit,
                    top_n=result_limit,
                    freshness_days=freshness_days,
                    horizon=horizon,
                )
            )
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
                "entity_candidates":entity_candidates,
                "entity_rejected": entity_rejected_count,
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
                bearish.append(
                    f"Price needs to reclaim the 50-day moving average "
                    f"({market.ma50:.2f})."
                )
        ma200 = technical.moving_averages.get("ma200")
        if market.price is not None and ma200 is not None:
            if market.price > ma200:
                bullish.append(
                    f"Price is above the 200-day moving average ({ma200:.2f})."
                )
            else:
                bearish.append(
                    f"Price needs to reclaim the 200-day moving average ({ma200:.2f}) "
                    "for long-term confirmation."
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
        evidence: list[RAGDocument] | None = None,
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
            return "STRONGLY_SUPPORTIVE" if agreement == "HIGH" else "SUPPORTIVE"
        if trend in {"bullish", "bearish"} and trend != direction:
            return "CONTRADICTORY"
        return "SUPPORTIVE" if agreement == "HIGH" else "NEUTRAL"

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
    ) -> float | None:
        if price is None or not resistance or not support:
            return None
        target = max(resistance)
        stop = min(support)
        risk = price - stop
        reward = target - price
        if risk <= 0 or reward <= 0:
            return None
        return reward / risk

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

    async def analyze(self, request: ResearchRequest) -> ResearchAnalysis:
        symbol = request.symbol.strip().upper()
        research_started = time.perf_counter()
        timings: dict[str, float] = {}

        quote_task = self.market_data.get_quote(symbol)
        feature_task = self._features(symbol)
        fundamentals_task = self.fundamentals.get(symbol)
        events_task = self.events.get(symbol)
        derivative_task = self._derivatives(symbol)
        (
            quote_result,
            feature_result,
            fundamentals_result,
            events_result,
            derivative_result,
        ) = await asyncio.gather(
            quote_task,
            feature_task,
            fundamentals_task,
            events_task,
            derivative_task,
            return_exceptions=True,
        )
        timings["market_features_fundamentals_events_ms"] = (
            time.perf_counter() - research_started
        ) * 1000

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
        event_groups = self._group_events(events)
        derivative = (
            derivative_result if hasattr(derivative_result, "market_bias") else None
        )
        company = (
            self._company_from_quote(quote, symbol)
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

        news_started = time.perf_counter()
        # Country-aware news discovery. The source-aware RSS provider is expected
        # to be supplied by the API layer; other providers remain corroborators.
        articles: list[Any] = []
        if request.refresh_news:
            batches = await asyncio.gather(
                *[
                    provider.search(symbol, company, max(12, request.news_limit))
                    for provider in self.news_providers
                ],
                return_exceptions=True,
            )
            for batch in batches:
                if isinstance(batch, list):
                    articles.extend(batch)

        enriched_articles = []
        region = identity.region
        for article in articles:
            enriched_articles.append(
                article.model_copy(
                    update={
                        "symbol": symbol,
                        "company": company,
                        "metadata": {
                            **article.metadata,
                            "source_quality": source_quality(
                                article.source,
                                article.source_url,
                                region,
                            ),
                            "canonical_source": canonical_source(
                                article.source,
                                article.source_url,
                            ),
                            "corpus_origin": "fresh_news",
                            "canonical_company_id": identity.ticker,
                        },
                    }
                )
            )

        articles = deduplicate(enriched_articles)
        articles, sentiment = analyze(articles)
        timings["news_ms"] = (time.perf_counter() - news_started) * 1000

        # Bulk-index fresh news. One batched embedding/upsert is materially cheaper
        # than repeating collection checks and HTTP setup for every article.
        documents: list[RAGDocument] = []
        for article in articles[: max(30, request.news_limit * 2)]:
            try:
                document_type = (
                    DocumentType(article.document_type)
                    if article.document_type in {item.value for item in DocumentType}
                    else DocumentType.NEWS
                )
                documents.append(
                    RAGDocument(
                        document_id=article.id,
                        title=article.title,
                        source=article.source,
                        source_url=HttpUrl(article.source_url)
                        if article.source_url
                        else None,
                        document_type=document_type,
                        symbol=symbol,
                        company=company,
                        published_at=article.published_at,
                        retrieved_at=article.retrieved_at,
                        canonical_company_id=identity.ticker,
                        canonical_source=canonical_source(
                            article.source,
                            article.source_url,
                        ),
                        corpus_origin="fresh_news",
                        event_cluster_id=article.metadata.get("event_cluster_id"),
                        metadata={
                            **article.metadata,
                            "sentiment_label": article.sentiment_label,
                            "sentiment_score": article.sentiment_score,
                            "source_quality": source_quality(
                                article.source,
                                article.source_url,
                                region,
                            ),
                        },
                        content=article.content,
                    )
                )
            except Exception:
                continue
        rag_ingest_started = time.perf_counter()
        rag_ingest_error: str | None = None
        if documents:
            try:
                await self.rag.ingest_many(documents)
            except Exception as exc:
                # Never hide ingestion failures: an empty evidence set can mean
                # either "no evidence" or "RAG infrastructure failed".
                rag_ingest_error = f"{type(exc).__name__}: {exc}"
        timings["rag_ingest_ms"] = (time.perf_counter() - rag_ingest_started) * 1000
        rag_ingest_status = (
            "FAILED"
            if rag_ingest_error
            else "SUCCESS"
            if documents
            else "NO_DOCUMENTS"
        )

        rag_search_started = time.perf_counter()
        rag_search_error: str | None = None
        try:
            evidence = await self._retrieve_evidence(
                symbol,
                request.question,
                request.top_k,
                request.top_n,
                freshness_days=365 if request.horizon in {"short", "medium"} else 1095,
                company=company,
                horizon=request.horizon,
            )
        except Exception as exc:
            rag_search_error = f"{type(exc).__name__}: {exc}"
            evidence = []
        rag_diagnostics = getattr(self, "_last_rag_diagnostics", {})
        raw_evidence_count = len(evidence)
        (
            evidence,
            rejected_evidence_count,
            rejection_reasons,
        ) = self._filter_entity_evidence(evidence, identity)
        evidence_gate = evaluate_evidence(
            evidence,
            rejected_count=rejected_evidence_count,
            rejection_reasons=rejection_reasons,
        )
        evidence_pack = EvidencePack(
            company=identity.canonical_name,
            symbol=symbol,
            horizon=request.horizon,
            evidence=evidence,
            source_diversity=len(
                {item.source for item in evidence if item.source}
            ),
            primary_source_count=sum(
                1 for item in evidence if item.source_primary
            ),
            tier_1_source_count=sum(
                1 for item in evidence if item.source_tier == 1
            ),
            fresh_evidence_count=sum(
                1
                for item in evidence
                if (item.freshness_score or 0.0) >= 0.45
            ),
            decision_relevance_average=(
                sum(item.decision_relevance_score for item in evidence)
                / len(evidence)
                if evidence
                else 0.0
            ),
            quality_score=evidence_gate.score,
            sufficiency_status=evidence_gate.status,
            rejection_count=rejected_evidence_count,
            rejection_reasons=rejection_reasons,
            warnings=[
                *list(evidence_gate.warnings),
                *([rag_ingest_error] if rag_ingest_error else []),
                *([rag_search_error] if rag_search_error else []),
            ],
        )
        timings["rag_search_ms"] = (time.perf_counter() - rag_search_started) * 1000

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
        event_score_value, event_confidence = self._event_score(events)

        forecast_started = time.perf_counter()
        forecast_response = await self._forecast(
            symbol,
            request.horizon,
            market_snapshot.price,
        )
        forecast = forecast_response.ensemble if forecast_response else None
        timings["forecast_ms"] = (time.perf_counter() - forecast_started) * 1000

        # Time-horizon-aware weights. These are deterministic policy defaults;
        # the LLM cannot change them. Short-term research leans on price action,
        # while long-term research leans on fundamentals and qualitative context.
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
        result = aggregate(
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
            final_signal = result.signal
            final_score = result.score
            final_confidence = result.confidence
        else:
            final_signal = "UNAVAILABLE"
            final_score = 0.0
            final_confidence = 0.0

        forecast_alignment = (
            self._forecast_alignment(
                market_snapshot.trend,
                forecast.direction,
                forecast.agreement,
            )
            if forecast
            else "UNAVAILABLE"
        )
        if evidence_gate.passed and forecast and forecast.status != "UNAVAILABLE":
            # Forecasting is a bounded tenth-weight modifier. Existing signal
            # components retain 90% of their influence and remain inspectable.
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

        fundamentals_view = FundamentalResearch()
        if fundamentals:
            fundamentals_view = FundamentalResearch(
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
                    if fundamentals.net_profit is not None
                    and fundamentals.net_profit > 0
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
                metrics={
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
                },
                trends=fundamentals.trends,
                observations=fundamentals.observations,
                strengths=[],
                weaknesses=[],
                data_completeness=0.0,
            )
            metric_total = len(fundamentals_view.metrics)
            expected = 12 if fundamentals.is_financial_institution else 10
            completeness = min(1.0, metric_total / expected)
            fundamentals_view.data_completeness = completeness

            if fundamentals.is_financial_institution:
                strengths = []
                weaknesses = []
                if fundamentals.roa is not None and fundamentals.roa >= 0.01:
                    strengths.append(f"ROA is {fundamentals.roa:.2%}.")
                if fundamentals.gnpa is not None and fundamentals.gnpa <= 0.02:
                    strengths.append(
                        f"Gross NPA is contained at {fundamentals.gnpa:.2%}."
                    )
                if fundamentals.nnpa is not None and fundamentals.nnpa <= 0.01:
                    strengths.append(
                        f"Net NPA is contained at {fundamentals.nnpa:.2%}."
                    )
                if (
                    fundamentals.credit_growth is not None
                    and fundamentals.credit_growth > 0
                ):
                    strengths.append(
                        f"Credit growth is positive at "
                        f"{fundamentals.credit_growth:.1%}."
                    )
                if fundamentals.nim is not None and fundamentals.nim < 0.03:
                    weaknesses.append(
                        f"NIM is relatively low at {fundamentals.nim:.2%}."
                    )
                if fundamentals.gnpa is not None and fundamentals.gnpa > 0.04:
                    weaknesses.append(
                        f"Gross NPA is elevated at {fundamentals.gnpa:.2%}."
                    )
                if (
                    fundamentals.capital_adequacy is not None
                    and fundamentals.capital_adequacy < 0.12
                ):
                    weaknesses.append(
                        f"Capital adequacy is below 12% at "
                        f"{fundamentals.capital_adequacy:.2%}."
                    )
                fundamentals_view.strengths = strengths[:5]
                fundamentals_view.weaknesses = weaknesses[:5]
            else:
                strengths = []
                weaknesses = []
                if (
                    fundamentals.revenue_growth is not None
                    and fundamentals.revenue_growth > 0
                ):
                    strengths.append(
                        f"Revenue growth is {fundamentals.revenue_growth:.1%}."
                    )
                if fundamentals.net_profit is not None and fundamentals.net_profit > 0:
                    strengths.append("The latest available net income is positive.")
                if (
                    fundamentals.free_cash_flow is not None
                    and fundamentals.free_cash_flow > 0
                ):
                    strengths.append("Free cash flow is positive.")
                if (
                    fundamentals.debt_to_equity is not None
                    and fundamentals.debt_to_equity > 1
                ):
                    weaknesses.append(
                        f"Debt-to-equity is elevated at "
                        f"{fundamentals.debt_to_equity:.2f}."
                    )
                if (
                    fundamentals.interest_coverage is not None
                    and fundamentals.interest_coverage < 2
                ):
                    weaknesses.append(
                        f"Interest coverage is weak at "
                        f"{fundamentals.interest_coverage:.2f}x."
                    )
                fundamentals_view.strengths = strengths[:5]
                fundamentals_view.weaknesses = weaknesses[:5]

        # Derivatives are supplemental context and never allowed to override the
        # core signal when their dataset is missing or low quality.
        if derivative:
            market_snapshot = market_snapshot.model_copy(
                update={
                    "fno_bias": derivative.market_bias,
                    "pcr_oi": derivative.pcr_oi,
                    "max_pain": derivative.max_pain,
                }
            )

        evidence_for_llm = []
        for item in evidence:
            payload = item.model_dump(mode="json")
            payload["content"] = str(payload.get("content") or "")[:1400]
            evidence_for_llm.append(payload)

        entry_zone = (
            technical.resistance[:1]
            if final_signal in {"BULLISH", "WATCH_BULLISH"}
            else technical.support[:1]
        )
        invalidation = (
            min(technical.support)
            if final_signal in {"BULLISH", "WATCH_BULLISH"} and technical.support
            else max(technical.resistance)
            if final_signal in {"BEARISH", "WATCH_BEARISH"} and technical.resistance
            else None
        )
        risk_reward = self._risk_reward(
            price=market_snapshot.price,
            resistance=technical.resistance,
            support=technical.support,
        )
        trade_readiness = self._trade_readiness(
            signal=final_signal,
            confidence=final_confidence,
            evidence_ok=evidence_gate.passed,
            forecast_alignment=forecast_alignment,
            price=market_snapshot.price,
            resistance=technical.resistance,
            support=technical.support,
        )

        context = {
            "authoritative_market": market_snapshot.model_dump(mode="json"),
            "authoritative_technical": technical.model_dump(mode="json"),
            "authoritative_fundamentals": fundamentals.model_dump(mode="json")
            if fundamentals
            else None,
            "fundamental_research": fundamentals_view.model_dump(mode="json"),
            "news_intelligence": {
                **sentiment.model_dump(mode="json"),
                **self._news_intelligence(articles),
            },
            "events": [event.model_dump(mode="json") for event in events[:10]],
            "derivatives": derivative.model_dump(mode="json") if derivative else None,
            "signal": {
                "signal": final_signal,
                "score": final_score,
                "confidence": final_confidence,
                "components": {
                    key: {
                        "score": value.score,
                        "weight": value.weight,
                        "confidence": value.confidence,
                    }
                    for key, value in result.components.items()
                },
                "breakdown": result.breakdown,
            },
            "evidence_quality": {
                "count": len(evidence),
                "raw_retrieved_count": raw_evidence_count,
                "rejected_count": rejected_evidence_count,
                "rejection_reasons": rejection_reasons,
                "primary_sources": sum(1 for item in evidence if item.source_primary),
                "source_diversity": len(
                    {item.source for item in evidence if item.source}
                ),
                "fresh_evidence": sum(
                    1 for item in evidence if (item.freshness_score or 0) >= 0.45
                ),
                "entity_relevant": evidence_gate.company_evidence_count,
                "entity_relevance_threshold": 0.75,
                "sufficiency": {
                    "status": evidence_gate.status,
                    "score": evidence_gate.score,
                    "reasons": list(evidence_gate.reasons),
                    "sections_covered": list(evidence_gate.sections_covered),
                    "unique_sources": evidence_gate.unique_sources,
                    "tier_1_sources": evidence_gate.tier_1_sources,
                    "decision_relevance_average": (
                        evidence_gate.decision_relevance_average
                    ),
                },
            },
            "evidence_pack": evidence_pack.model_dump(mode="json"),
            "contradictions": self._contradictions(
                technical_score_value=technical_score_value,
                fundamental_score_value=fundamental_score_value,
                news_score_value=news_score_value,
                rag_score_value=rag_score_value,
                events_score_value=event_score_value,
                fundamentals=fundamentals,
                evidence=evidence,
            ),
            "decision_context": self._decision_context(
                technical=technical,
                fundamentals=fundamentals_view,
                market=market_snapshot,
                evidence=evidence,
                trade_readiness=trade_readiness,
                forecast_alignment=forecast_alignment,
                entry_zone=entry_zone,
                invalidation=invalidation,
                risk_reward=risk_reward,
            ).model_dump(mode="json"),
            "forecast": forecast.model_dump(mode="json") if forecast else None,
            "evidence": evidence_for_llm,
        }

        system = """You are TradeAI's evidence-grounded financial research synthesizer.

The input contains AUTHORITATIVE STRUCTURED DATA, FINANCIAL NEWS INTELLIGENCE,
RETRIEVED EVIDENCE, and (when available) LOCAL FORECASTING OUTPUT.

Your primary narrative job is to produce a concise TRADE THESIS, not a source
recap. Explain the current posture, the strongest supporting factors, the
strongest opposing factors, forecast alignment, confirmation conditions,
invalidation/risk conditions, and what remains unknown.

RULES:
1. Authoritative structured data is the source of truth.
2. Never contradict technical or fundamental values.
3. Never invent prices, metrics, dates, events, sources, or facts.
4. Never invent a bullish trend when authoritative technical trend is bearish.
5. Never describe negative growth as positive growth.
6. Never treat duplicate reports of one event as independent events.
7. Every material qualitative claim must be supported by supplied evidence.
8. If evidence is insufficient, say "insufficient evidence".
9. Explain conflicts between technicals, fundamentals, news and qualitative evidence.
10. Every claim object must reference one or more supplied evidence document/chunk IDs.
11. Do not choose or alter the final signal or confidence.
12. The summary must synthesize at least two independent dimensions
(for example technicals plus fundamentals) and mention material conflicts
when they exist.
12a. The summary should be decision-oriented: state the current posture,
why it exists, what would confirm it, what would invalidate it, and whether
the setup appears ready, conditional, or not ready.
12b. Use the supplied forecast only as an additional model signal. Never treat
a forecast as certainty and explicitly mention meaningful model disagreement.
13. Catalysts must be forward-looking drivers supported by retrieved evidence;
do not label corroboration or sentiment as a catalyst.
14. Risks must be company-specific and supported by retrieved evidence or
authoritative structured metrics.
15. Do not give hidden chain-of-thought.
16. Return JSON only.
17. Do not issue a personalized buy/sell instruction; provide a research
assessment.
18. Prefer concrete supplied numbers and directional trends over generic
financial language.
19. Explicitly reconcile major conflicts between technical, fundamental,
news, event and RAG signals.
20. When discussing a financial institution, prioritize banking metrics such
as NIM, ROA/ROE, asset quality, capital and credit/deposit growth.
21. Treat historical events as historical and unresolved dates as unresolved.
22. Do not call something a catalyst unless it is a forward-looking,
evidence-supported driver.
23. If a requested metric is unavailable, state that it is unavailable rather
than inferring it from an unrelated metric.
"""

        synthesis_schema = {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "catalysts": {"type": "array", "items": {"type": "string"}},
                "risks": {"type": "array", "items": {"type": "string"}},
                "overall_assessment": {"type": "string"},
                "claims": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "claim": {"type": "string"},
                            "evidence_ids": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                            "importance": {"type": "string"},
                            "direction": {"type": ["string", "null"]},
                        },
                        "required": ["claim", "evidence_ids", "importance"],
                    },
                },
            },
            "required": [
                "summary",
                "catalysts",
                "risks",
                "overall_assessment",
                "claims",
            ],
        }
        prompt = (
            "Synthesize only the narrative fields. The application will overwrite "
            "signal, confidence, technicals, fundamentals, sentiment and events "
            "with deterministic values. Do not mention unsupported facts.\n"
            f"SYMBOL: {symbol}\n"
            f"HORIZON: {request.horizon}\n"
            f"QUESTION: {request.question}\n"
            f"CONTEXT:\n{context}"
        )

        rag_search_status = str(rag_diagnostics.get("status", "EMPTY"))
        if rag_search_error:
            rag_search_status = "FAILED"
        elif evidence:
            rag_search_status = "SUCCESS"
        elif rag_search_status == "READY":
            rag_search_status = "EMPTY"

        data_quality = self._data_quality(
            evidence=evidence,
            articles=articles,
            fundamentals=fundamentals,
            market=market_snapshot,
            events=events,
            rag_ingest_status=rag_ingest_status,
            rag_search_status=rag_search_status,
        )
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
        rag_diagnostics = {
            **rag_diagnostics,
            "status": (
                "INFRASTRUCTURE_ERROR"
                if rag_search_error
                else "EVIDENCE_GATE_FAILED"
                if not evidence_gate.passed
                else "HEALTHY"
            ),
            "candidate_count": raw_evidence_count,
            "accepted_count": len(evidence),
            "rejected_count": rejected_evidence_count,
            "rejection_reasons": rejection_reasons,
            "source_diversity": evidence_pack.source_diversity,
            "primary_sources": evidence_pack.primary_source_count,
            "tier_1_sources": evidence_pack.tier_1_source_count,
            "fresh_evidence": evidence_pack.fresh_evidence_count,
            "decision_relevance_average": evidence_pack.decision_relevance_average,
            "gate_status": evidence_gate.status,
            "gate_reasons": list(evidence_gate.reasons),
            "gate_warnings": list(evidence_gate.warnings),
            "ingest_status": rag_ingest_status,
            "ingestion_error": rag_ingest_error,
            "search_error": rag_search_error,
            "persistent_corpus_supported": True,
        }

        generated: dict[str, Any] = {}
        llm_started = time.perf_counter()
        if evidence_gate.passed:
            try:
                generated = await self.llm.generate_json(
                    system,
                    prompt,
                    synthesis_schema,
                )
                data_quality["llm"] = "available"
            except Exception:
                data_quality["llm"] = "unavailable"
        else:
            data_quality["llm"] = "withheld_insufficient_evidence"
        timings["llm_ms"] = (time.perf_counter() - llm_started) * 1000

        evidence_ids = {item.document_id for item in evidence} | {
            item.chunk_id for item in evidence
        }
        raw_claims = generated.get("claims", [])
        claims: list[ResearchClaim] = []
        for raw_claim in raw_claims if isinstance(raw_claims, list) else []:
            if (
                not isinstance(raw_claim, dict)
                or not str(raw_claim.get("claim") or "").strip()
            ):
                continue
            valid_ids = [
                str(value)
                for value in raw_claim.get("evidence_ids", [])
                if str(value) in evidence_ids
            ]
            # Material claims without valid evidence are discarded rather than
            # presented as grounded facts.
            if not valid_ids:
                continue
            claims.append(
                ResearchClaim(
                    claim=str(raw_claim["claim"]).strip(),
                    evidence_ids=valid_ids,
                    importance=str(raw_claim.get("importance") or "normal"),
                    direction=(
                        str(raw_claim["direction"])
                        if raw_claim.get("direction") is not None
                        else None
                    ),
                )
            )

        if not evidence_gate.passed:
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
            }
            human_reasons = [
                reason_labels.get(reason, reason.replace("_", " "))
                for reason in evidence_gate.reasons
            ]
            summary = (
                "Research conclusion withheld because the evidence gate did not "
                "pass. "
                f"Reasons: {'; '.join(human_reasons) or 'insufficient evidence'}."
            )
        else:
            summary = str(
                generated.get("summary")
                or self._deterministic_trade_thesis(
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
            ).strip()

        # Lightweight contradiction guard for the exact failure class observed in
        # RTNPOWER. Structured data remains authoritative; if the generated prose
        # directly reverses it, discard the prose instead of displaying a conflict.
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

        catalysts = (
            self._grounded_list(generated.get("catalysts", []), evidence, limit=5)
            if evidence_gate.passed
            else []
        )
        risks = (
            self._grounded_list(generated.get("risks", []), evidence, limit=5)
            if evidence_gate.passed
            else []
        )
        decision_context = self._decision_context(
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
        validation = {
            "grounded_claims": len(claims),
            "evidence_count": len(evidence),
            "raw_retrieved_evidence_count": raw_evidence_count,
            "rejected_evidence_count": rejected_evidence_count,
            "rejection_reasons": rejection_reasons,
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
                "company_evidence_count": evidence_gate.company_evidence_count,
                "unique_sources": evidence_gate.unique_sources,
                "primary_sources": evidence_gate.primary_sources,
                "tier_1_sources": evidence_gate.tier_1_sources,
                "fresh_evidence": evidence_gate.fresh_evidence,
                "sections_covered": list(evidence_gate.sections_covered),
                "decision_relevance_average": (
                    evidence_gate.decision_relevance_average
                ),
            },
            "summary_contradiction": contradiction,
            "signal_source": "deterministic",
            "confidence_source": "deterministic",
            "grounded_catalysts": len(catalysts),
            "grounded_risks": len(risks),
            "primary_evidence_count": sum(
                1 for item in evidence if item.source_primary
            ),
            "source_diversity": len({item.source for item in evidence if item.source}),
            "trade_readiness": trade_readiness,
            "forecast_alignment": forecast_alignment,
            "decision_relevance_average": (
                sum(item.decision_relevance_score for item in evidence)
                / len(evidence)
                if evidence
                else 0.0
            ),
        }

        return ResearchAnalysis(
            symbol=symbol,
            research_status=(
                "COMPLETE"
                if evidence_gate.passed
                else "INSUFFICIENT_EVIDENCE"
            ),
            question=request.question,
            summary=summary,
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
            catalysts=catalysts,
            risks=risks,
            upcoming_events=event_groups["upcoming"][:10],
            event_groups=event_groups,
            overall_assessment=(
                str(generated.get("overall_assessment"))
                if evidence_gate.passed and generated.get("overall_assessment")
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
                for key, value in result.components.items()
            },
            confidence_breakdown=result.breakdown,
            claims=claims,
            validation=validation,
            decision_context=decision_context,
            evidence=evidence,
            generated_at=datetime.now(UTC),
            data_quality=data_quality,
            rag_diagnostics=rag_diagnostics,
            forecast=forecast,
            trade_readiness=trade_readiness,
            forecast_alignment=forecast_alignment,
            news_intelligence=self._news_intelligence(articles),
            contradictions=self._contradictions(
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
                "total_ms": (time.perf_counter() - research_started) * 1000,
            },
        )

"""TradeAI research intelligence orchestration.

The orchestrator combines authoritative structured market/fundamental data with
quality-ranked qualitative evidence. Qwen is a narrative synthesizer, never the
source of truth for signal or confidence.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import time
from datetime import UTC, datetime
from typing import Any

from pydantic import HttpUrl

from app.domain.schemas.rag import DocumentType, RAGDocument, RAGSearchRequest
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
from app.services.llm.ollama import OllamaQwenProvider
from app.services.market_data.service import MarketDataService
from app.services.rag.service import RAGService
from app.services.research.dedup import deduplicate
from app.services.research.events import YahooEventsProvider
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
from app.services.research.source_registry import region_for_symbol, source_quality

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
    ) -> None:
        self.market_data = market_data
        self.rag = rag
        self.llm = llm
        self.news_providers = news_providers
        self.fundamentals = YahooFundamentalsProvider()
        self.events = YahooEventsProvider()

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
    ) -> dict[str, str]:
        return {
            "llm": "unavailable",
            "rag": "available" if evidence else "no_evidence",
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
    ) -> list[Any]:
        """Retrieve a compact set of high-value research families.

        Queries are embedded in one batch, searched concurrently, then merged
        with source/event diversity. This reduces local embedding overhead while
        retaining broad research coverage.
        """
        base_symbol = symbol.replace(".NS", "").replace(".BO", "")
        query_families = (
            "financial performance earnings revenue profit margins growth",
            "balance sheet debt leverage cash flow liquidity receivables",
            "rating regulatory legal governance promoter risk",
            "operations capacity production utilisation margins",
            "management commentary guidance outlook strategy",
            "industry sector competition market share conditions",
            "corporate actions dividends AGM board fundraising acquisitions",
            "recent material catalysts risks downside developments",
        )
        queries = [
            RAGSearchRequest(
                query=f"{base_symbol} {family}",
                symbol=symbol,
                region=region_for_symbol(symbol),
                top_k=min(40, max(top_k, 12)),
                top_n=min(8, max(4, top_n)),
                freshness_days=freshness_days,
            )
            for family in query_families
        ]
        queries.append(
            RAGSearchRequest(
                query=question,
                symbol=symbol,
                region=region_for_symbol(symbol),
                top_k=min(40, max(top_k, 12)),
                top_n=min(8, max(4, top_n)),
                freshness_days=freshness_days,
            )
        )

        responses = await self.rag.search_many(queries)

        by_chunk: dict[str, Any] = {}
        for response in responses:
            for item in response.evidence:
                current = by_chunk.get(item.chunk_id)
                if current is None or (item.final_evidence_score or 0) > (
                    current.final_evidence_score or 0
                ):
                    by_chunk[item.chunk_id] = item

        ranked = sorted(
            by_chunk.values(),
            key=lambda item: item.final_evidence_score or 0,
            reverse=True,
        )

        selected: list[Any] = []
        source_counts: dict[str, int] = {}
        cluster_counts: dict[str, int] = {}
        for item in ranked:
            source_key = item.source.lower().strip() or "unknown"
            cluster_key = str(item.metadata.get("event_cluster_id") or item.document_id)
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
        return selected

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
        return {
            "bullish_components": bullish,
            "bearish_components": bearish,
            "conflicts": conflicts,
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
        region = region_for_symbol(symbol)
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
                        language=article.language,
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
        if documents:
            with contextlib.suppress(Exception):
                await self.rag.ingest_many(documents)
        timings["rag_ingest_ms"] = (time.perf_counter() - rag_ingest_started) * 1000

        rag_search_started = time.perf_counter()
        try:
            evidence = await self._retrieve_evidence(
                symbol,
                request.question,
                request.top_k,
                request.top_n,
                freshness_days=365 if request.horizon in {"short", "medium"} else 1095,
            )
        except Exception:
            evidence = []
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
                "signal": result.signal,
                "score": result.score,
                "confidence": result.confidence,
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
                "primary_sources": sum(1 for item in evidence if item.source_primary),
                "source_diversity": len(
                    {item.source for item in evidence if item.source}
                ),
                "fresh_evidence": sum(
                    1 for item in evidence if (item.freshness_score or 0) >= 0.45
                ),
            },
            "contradictions": self._contradictions(
                technical_score_value=technical_score_value,
                fundamental_score_value=fundamental_score_value,
                news_score_value=news_score_value,
                rag_score_value=rag_score_value,
                events_score_value=event_score_value,
                fundamentals=fundamentals,
            ),
            "decision_context": self._decision_context(
                technical=technical,
                fundamentals=fundamentals_view,
                market=market_snapshot,
                evidence=evidence,
            ).model_dump(mode="json"),
            "evidence": evidence_for_llm,
        }

        system = """You are TradeAI's evidence-grounded financial research synthesizer.

The input contains AUTHORITATIVE STRUCTURED DATA, FINANCIAL NEWS INTELLIGENCE,
and RETRIEVED EVIDENCE.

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

        data_quality = self._data_quality(
            evidence=evidence,
            articles=articles,
            fundamentals=fundamentals,
            market=market_snapshot,
            events=events,
        )

        generated: dict[str, Any] = {}
        llm_started = time.perf_counter()
        try:
            generated = await self.llm.generate_json(system, prompt, synthesis_schema)
            data_quality["llm"] = "available"
        except Exception:
            data_quality["llm"] = "unavailable"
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

        summary = str(
            generated.get("summary")
            or f"Deterministic research signal: {result.signal}. "
            f"Technical conditions are {market_snapshot.trend or 'unavailable'}."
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
                f"{result.signal.replace('_', ' ').title()} research signal with "
                f"{result.confidence:.0%} confidence. Technical trend is "
                f"{market_snapshot.trend or 'unavailable'}; fundamentals are "
                f"{fundamentals_view.growth or 'partially available'}. "
                "The narrative was withheld because generated text conflicted "
                "with authoritative structured data."
            )

        catalysts = self._grounded_list(
            generated.get("catalysts", []), evidence, limit=5
        )
        risks = self._grounded_list(generated.get("risks", []), evidence, limit=5)
        decision_context = self._decision_context(
            technical=technical,
            fundamentals=fundamentals_view,
            market=market_snapshot,
            evidence=evidence,
        )
        validation = {
            "grounded_claims": len(claims),
            "evidence_count": len(evidence),
            "summary_contradiction": contradiction,
            "signal_source": "deterministic",
            "confidence_source": "deterministic",
            "grounded_catalysts": len(catalysts),
            "grounded_risks": len(risks),
            "primary_evidence_count": sum(
                1 for item in evidence if item.source_primary
            ),
            "source_diversity": len({item.source for item in evidence if item.source}),
        }

        return ResearchAnalysis(
            symbol=symbol,
            question=request.question,
            summary=summary,
            market_view={
                "trend": result.signal,
                "fno_bias": market_snapshot.fno_bias,
            },
            technical_analysis=technical,
            fundamentals=fundamentals_view,
            fundamental_detail=fundamentals,
            news_sentiment=sentiment.model_copy(
                update={
                    "confidence": news_confidence,
                    "sources": sorted(
                        {article.source for article in articles if article.source}
                    ),
                }
            ),
            catalysts=catalysts,
            risks=risks,
            upcoming_events=event_groups["upcoming"][:10],
            event_groups=event_groups,
            overall_assessment=str(
                generated.get("overall_assessment") or result.signal.lower()
            ),
            signal=result.signal,
            signal_score=result.score,
            confidence=result.confidence,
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
            news_intelligence=self._news_intelligence(articles),
            contradictions=self._contradictions(
                technical_score_value=technical_score_value,
                fundamental_score_value=fundamental_score_value,
                news_score_value=news_score_value,
                rag_score_value=rag_score_value,
                events_score_value=event_score_value,
                fundamentals=fundamentals,
            ),
            research_timing={
                **timings,
                "total_ms": (time.perf_counter() - research_started) * 1000,
            },
        )

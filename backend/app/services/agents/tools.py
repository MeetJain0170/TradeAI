"""Read-only LangChain tools wrapping TradeAI's deterministic and RAG services."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from langchain_core.tools import BaseTool, tool

from app.domain.schemas.forecasting import ForecastHorizon
from app.domain.schemas.rag import Evidence, RAGSearchRequest
from app.services.derivatives import build_derivatives_analytics
from app.services.feature_engineering.pipeline import FeaturePipeline
from app.services.forecasting.service import ForecastingService
from app.services.market_data.service import MarketDataService
from app.services.rag.citations import attach_citations
from app.services.rag.runtime import build_gate_policy, get_rag_service
from app.services.rag.service import RAGService
from app.services.research.entity import enrich_evidence_metadata, resolve_company
from app.services.research.events import YahooEventsProvider
from app.services.research.evidence_gate import evaluate_evidence
from app.services.research.evidence_selection import (
    CandidateDisposition,
    select_evidence,
)
from app.services.research.fundamentals import YahooFundamentalsProvider


@dataclass
class AgentToolContext:
    """Dependency container shared by read-only LangChain agent tools."""

    market_data: MarketDataService | None = None
    rag_service: RAGService | None = None
    forecasting: ForecastingService | None = None
    fundamentals: YahooFundamentalsProvider | None = None
    events: YahooEventsProvider | None = None

    def get_rag(self) -> RAGService:
        if self.rag_service is None:
            self.rag_service = get_rag_service()
        return self.rag_service

    def get_forecasting(self) -> ForecastingService:
        if self.forecasting is None:
            self.forecasting = ForecastingService()
        return self.forecasting

    def get_fundamentals(self) -> YahooFundamentalsProvider:
        if self.fundamentals is None:
            self.fundamentals = YahooFundamentalsProvider()
        return self.fundamentals

    def get_events(self) -> YahooEventsProvider:
        if self.events is None:
            self.events = YahooEventsProvider()
        return self.events


def _json_dump(payload: Any) -> str:
    return json.dumps(payload, default=str)


def build_tradeai_tools(ctx: AgentToolContext) -> list[BaseTool]:
    """Construct read-only LangChain tools bound to injected TradeAI services."""

    @tool("resolve_company_identity")
    async def resolve_company_tool(symbol: str, company: str | None = None) -> str:
        """Resolve a stock ticker or company name into canonical exchange/ISIN metadata."""
        identity = resolve_company(symbol, company)
        return _json_dump(
            {
                "ticker": identity.ticker,
                "canonical_name": identity.canonical_name,
                "nse": identity.nse,
                "bse": identity.bse,
                "isin": identity.isin,
                "region": identity.region,
                "domain": identity.domain,
                "aliases": list(identity.aliases),
            }
        )

    @tool("get_quote_and_features")
    async def get_quote_and_features_tool(symbol: str) -> str:
        """Fetch latest quote, moving averages, RSI, MACD, and support/resistance levels."""
        if ctx.market_data is None:
            return _json_dump(
                {"status": "UNAVAILABLE", "reason": "market_data_not_configured"}
            )
        clean = symbol.strip().upper()
        quote = await ctx.market_data.get_quote(clean)
        pipeline = FeaturePipeline(period="1mo", interval="1d")
        history = await ctx.market_data.get_history(
            clean, period=pipeline.warmup_period, interval="1d"
        )
        calculated = pipeline.prepare(history.bars)
        latest = calculated[-1] if calculated else {}
        indicators = latest.get("indicators", {})
        closes = [
            float(val)
            for b in calculated[-20:]
            if isinstance((val := b.get("close")), (int, float))
        ]
        return _json_dump(
            {
                "symbol": clean,
                "price": float(quote.price),
                "prev_close": (
                    float(quote.prev_close) if quote.prev_close is not None else None
                ),
                "volume": quote.volume,
                "rsi": indicators.get("rsi_14") or indicators.get("rsi"),
                "macd": indicators.get("macd"),
                "ma20": indicators.get("sma_20") or indicators.get("ma20"),
                "ma50": indicators.get("sma_50") or indicators.get("ma50"),
                "ma200": indicators.get("sma_200") or indicators.get("ma200"),
                "volatility": (
                    indicators.get("volatility_regime") or indicators.get("volatility")
                ),
                "support": [min(closes)] if closes else [],
                "resistance": [max(closes)] if closes else [],
            }
        )

    @tool("get_derivatives_bias")
    async def get_derivatives_bias_tool(symbol: str) -> str:
        """Fetch NSE F&O Put/Call ratio, max pain, and deterministic positioning bias."""
        clean = symbol.strip().upper()
        if ctx.market_data is None or not clean.endswith(".NS"):
            return _json_dump({"status": "UNAVAILABLE", "symbol": clean})
        try:
            options = await ctx.market_data.get_options_chain(clean)
            futures = await ctx.market_data.get_futures(clean)
            quote = await ctx.market_data.get_quote(clean)
            analytics = build_derivatives_analytics(
                symbol=clean,
                options=options.options,
                futures=futures.futures,
                expiries=options.expiries,
                selected_expiry=options.expiry,
                spot_price=float(quote.price),
                provider_note=options.provider_note or futures.provider_note,
            )
            return _json_dump(
                {
                    "status": "AVAILABLE",
                    "symbol": clean,
                    "pcr_oi": getattr(analytics, "pcr_oi", None),
                    "max_pain": getattr(analytics, "max_pain", None),
                    "bias": getattr(analytics, "bias", None),
                }
            )
        except Exception as exc:
            return _json_dump(
                {"status": "UNAVAILABLE", "symbol": clean, "error": str(exc)}
            )

    @tool("get_fundamentals_and_events")
    async def get_fundamentals_and_events_tool(symbol: str) -> str:
        """Fetch structured financial metrics and upcoming corporate events for a symbol."""
        clean = symbol.strip().upper()
        fund = await ctx.get_fundamentals().get(clean)
        events = await ctx.get_events().get(clean)
        return _json_dump(
            {
                "symbol": clean,
                "fundamentals": fund.model_dump() if fund is not None else None,
                "events": [ev.model_dump() for ev in (events or [])[:8]],
            }
        )

    @tool("search_rag_evidence")
    async def search_rag_evidence_tool(
        query: str,
        symbol: str,
        horizon: str = "medium",
        top_n: int = 6,
    ) -> str:
        """Retrieve, entity-filter, select, gate, and cite hybrid RAG evidence."""
        clean = symbol.strip().upper()
        identity = resolve_company(clean)
        rag = ctx.get_rag()
        resp = await rag.search(
            RAGSearchRequest(
                query=query,
                symbol=clean,
                region=identity.region,
                top_k=max(10, top_n * 3),
                top_n=top_n,
                horizon=horizon,
                rerank=True,
            )
        )
        qualified: list[Evidence] = []
        rejection_counts: dict[str, int] = {}
        for item in resp.evidence:
            rel = enrich_evidence_metadata(item, identity)
            if rel.is_directory_or_list or rel.rejection_reason == "non_financial_product_document":
                key = CandidateDisposition.REJECTED_WRONG_DOCUMENT_TYPE.value
                rejection_counts[key] = rejection_counts.get(key, 0) + 1
            elif rel.score < 0.75:
                key = CandidateDisposition.REJECTED_WRONG_ENTITY.value
                rejection_counts[key] = rejection_counts.get(key, 0) + 1
            else:
                qualified.append(item)

        selection = select_evidence(
            qualified, pre_rejected_dispositions=rejection_counts
        )
        gate = evaluate_evidence(
            selection.selected,
            policy=build_gate_policy(),
            rejected_count=int(selection.accounting.get("rejected_candidates", 0)),
            rejection_reasons=selection.reasons,
        )
        cited, citations = attach_citations(selection.selected)
        return _json_dump(
            {
                "symbol": clean,
                "retrieval_status": resp.retrieval_status,
                "gate_status": gate.status,
                "gate_passed": gate.passed,
                "gate_reasons": list(gate.reasons),
                "accounting": selection.accounting,
                "citations": [c.model_dump() for c in citations],
                "evidence": [
                    {
                        "citation_id": item.citation_id,
                        "title": item.title,
                        "source": item.source,
                        "content": item.content[:450],
                        "entity_relevance_score": item.entity_relevance_score,
                    }
                    for item in cited
                ],
            }
        )

    @tool("get_forecast_ensemble")
    async def get_forecast_ensemble_tool(
        symbol: str, horizon: ForecastHorizon = "medium"
    ) -> str:
        """Compute statistical/foundation-model forecast ensemble with single-model flags."""
        if ctx.market_data is None:
            return _json_dump(
                {"status": "UNAVAILABLE", "reason": "market_data_not_configured"}
            )
        clean = symbol.strip().upper()
        history = await ctx.market_data.get_history(clean, period="2y", interval="1d")
        values = [float(bar.close) for bar in history.bars]
        timestamps = [bar.timestamp for bar in history.bars]
        if len(values) < 20:
            return _json_dump({"status": "INSUFFICIENT_HISTORY", "points": len(values)})
        resp = await ctx.get_forecasting().forecast(
            clean, values, timestamps, horizon, current_price=values[-1]
        )
        return _json_dump(resp.ensemble.model_dump())

    return [
        resolve_company_tool,
        get_quote_and_features_tool,
        get_derivatives_bias_tool,
        get_fundamentals_and_events_tool,
        search_rag_evidence_tool,
        get_forecast_ensemble_tool,
    ]

"""Comprehensive regression tests for the LangChain RAG & Research Intelligence stack."""

from __future__ import annotations

import importlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest
from app.api.dependencies import (
    get_current_active_user,
    get_db,
    get_market_data_service,
)
from app.domain.schemas.forecasting import ForecastResult
from app.domain.schemas.market_data import HistoryResponse, OHLCVBar, QuoteResponse
from app.domain.schemas.rag import (
    Citation,
    CorpusOrigin,
    DocumentType,
    Evidence,
    RAGDocument,
    RAGSearchResponse,
)
from app.domain.schemas.research import (
    FundamentalResearch,
    MarketResearchSnapshot,
    NewsArticle,
    ResearchRequest,
    TechnicalResearch,
)
from app.main import app as fastapi_app
from app.services.forecasting.service import ForecastingService
from app.services.rag.citations import validate_claims
from app.services.rag.langchain.bge_embedding_wrapper import BGELangChainEmbeddings
from app.services.rag.langchain.bge_reranker_wrapper import BGEReranker
from app.services.rag.langchain.evidence_pack import EvidencePackBuilder
from app.services.rag.langchain.hybrid_retriever import (
    EntityRetriever,
    LexicalRetriever,
    SemanticRetriever,
    TradeAIHybridRetriever,
)
from app.services.rag.langchain.ingestion import (
    BoilerplateCleanerTransformer,
    TradeAIRecordLoader,
    TradeAITextSplitter,
)
from app.services.rag.langchain.ollama_wrapper import OllamaQwen3_8B
from app.services.rag.langchain.prompt_templates import (
    PROMPT_REGISTRY,
    SYNTHESIS_JSON_SCHEMA,
)
from app.services.rag.langchain.research_graph import ResearchGraphRunner
from app.services.rag.langchain.synthesis import SynthesisConfig, TradeAISynthesisChain
from app.services.rag.service import RAGService
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from app.services.research.article_content import extract_body
from app.services.research.dedup import deduplicate
from app.services.research.entity import (
    classify_document_category,
    entity_relevance,
    is_multi_entity_directory,
    resolve_company,
)
from app.services.research.evidence_gate import EvidenceGatePolicy
from app.services.research.evidence_quality import assess_content_quality
from app.services.research.evidence_selection import (
    CandidateDisposition,
    check_hard_eligibility,
    select_evidence,
)
from app.services.research.orchestrator import ResearchOrchestrator


def _make_evidence(
    *,
    doc_id: str,
    symbol: str,
    title: str,
    content: str,
    source: str = "Reuters",
    url: str = "https://www.reuters.com/markets/company-update-12345",
    document_type: DocumentType = DocumentType.NEWS,
    corpus_origin: CorpusOrigin = CorpusOrigin.FRESH_NEWS,
    published_at: datetime | None = None,
    metadata: dict | None = None,
    content_quality_status: str = "SUBSTANTIVE",
    citation_id: str | None = None,
) -> Evidence:
    merged_meta = {"entity_relevance_score": 0.95, "canonical_company_id": symbol}
    if metadata:
        merged_meta.update(metadata)
    return Evidence(
        document_id=doc_id,
        chunk_id=f"{doc_id}:0",
        title=title,
        content=content,
        source=source,
        source_url=url,
        citation_id=citation_id,
        canonical_source=source,
        canonical_url=url,
        citation_status="VALID",
        symbol=symbol,
        document_type=document_type,
        corpus_origin=corpus_origin,
        published_at=published_at or (datetime.now(UTC) - timedelta(days=2)),
        retrieval_score=0.85,
        rerank_score=0.88,
        rank=1,
        final_evidence_score=0.85,
        source_quality=0.9,
        source_primary=document_type == DocumentType.FILING,
        entity_relevance_score=float(merged_meta.get("entity_relevance_score", 0.95)),
        decision_relevance_score=0.85,
        content_quality_score=0.9,
        content_quality_status=content_quality_status,
        metadata=merged_meta,
    )


def test_company_resolution_targets_reliance_nvda_and_rtnpower() -> None:
    rel = resolve_company("RELIANCE.NS")
    assert rel.ticker == "RELIANCE.NS"
    assert "Reliance Industries" in rel.canonical_name
    assert rel.region == "IN"

    nvda = resolve_company("NVDA")
    assert nvda.ticker == "NVDA"
    assert nvda.canonical_name == "NVIDIA Corporation"

    nvda_ns = resolve_company("NVDA.NS")
    assert nvda_ns.canonical_name == "NVIDIA Corporation"

    rtn = resolve_company("RTNPOWER.NS")
    assert rtn.ticker == "RTNPOWER.NS"
    assert "RattanIndia Power" in rtn.canonical_name
    assert rtn.region == "IN"


def test_nvda_rejects_physx_product_release_note_and_wikipedia_classification() -> None:
    nvda = resolve_company("NVDA")
    match = entity_relevance(
        nvda,
        title="NVIDIA PhysX System Software 9.21.0713 Release Notes",
        content=(
            "This GeForce game ready driver package installs NVIDIA PhysX "
            "system software for Windows 11 GPUs and DirectX titles."
        ),
        source="NVIDIA Drivers",
        source_url="https://www.nvidia.com/en-us/drivers/physx-9-21-0713/",
        document_type="WEB_PAGE",
        symbol="NVDA",
    )
    assert match.score < 0.75
    assert match.rejection_reason == "non_financial_product_document"

    assert classify_document_category(
        title="Nvidia - Wikipedia",
        content="Nvidia Corporation is an American technology company founded in 1993.",
        source="Wikipedia",
        document_type="COMPANY_PROFILE",
        identity=nvda,
    ) == "company_profile"


def test_rtnpower_rejects_87k_char_nse_directory_listing() -> None:
    rtn = resolve_company("RTNPOWER.NS")
    rows = "\n".join(
        f"Company {i} Limited - NSE Equity Symbol CMP{i:03d} - Sector Power & Utilities"
        for i in range(400)
    )
    huge_directory = (
        rows
        + "\nRattanIndia Power Limited RTNPOWER listed on NSE equity directory table.\n"
        + ("Peer equity table row data valuation sector market cap. " * 1200)
    )
    assert len(huge_directory) > 80_000
    assert is_multi_entity_directory(
        title="NSE Listed Companies Directory - All Equity Symbols",
        content=huge_directory,
        identity=rtn,
    )

    match = entity_relevance(
        rtn,
        title="NSE Listed Companies Directory - All Equity Symbols",
        content=huge_directory,
        source="NSE Directory",
        source_url="https://www.nseindia.com/market-data/securities-available-for-trading",
        document_type="WEB_PAGE",
        symbol="RTNPOWER.NS",
    )
    assert match.score < 0.75
    assert match.is_directory_or_list is True
    assert match.rejection_reason == "directory_or_multi_entity_list"


def test_boilerplate_cleaning_and_ingestion_pipeline_preserve_metadata() -> None:
    dirty_html = """
    <html><body>
      <nav>Home Markets Sign In Subscribe Menu Cookie Policy Terms</nav>
      <article>
        <h1>Reliance Industries Q3 EBITDA rises 12% on telecom and retail growth</h1>
        <p>Reliance Industries reported strong quarterly operating profit of Rs 44,500 crore led by Jio ARPU expansion and retail store additions across India.</p>
        <p>Management reiterated capital expenditure discipline and net debt reduction targets through FY27, while oil-to-chemicals refining margins stabilized amid stronger regional demand and disciplined working capital execution across core operating segments.</p>
      </article>
      <footer>Privacy Policy Terms of Service Cookie Settings Sign up for our newsletter</footer>
    </body></html>
    """
    extracted = extract_body(
        dirty_html,
        "https://economictimes.indiatimes.com/markets/reliance-q3-results/123456.cms",
        min_chars=80,
    )
    body = extracted.text
    assert "Cookie Settings" not in body
    assert "Jio ARPU expansion" in body

    record = RAGDocument(
        document_id="doc-rel-q3",
        title="Reliance Industries Q3 EBITDA rises 12%",
        content="Cookie settings: manage preferences\nSubscribe now for alerts\n" + body,
        source="Economic Times",
        source_url="https://economictimes.indiatimes.com/markets/reliance-q3-results/123456.cms",
        canonical_url="https://economictimes.indiatimes.com/markets/reliance-q3-results/123456.cms",
        symbol="RELIANCE.NS",
        company="Reliance Industries",
        document_type=DocumentType.FILING,
        corpus_origin=CorpusOrigin.FRESH_FILING,
    )
    lc_docs = TradeAIRecordLoader([record]).load()
    cleaned = BoilerplateCleanerTransformer().transform_documents(lc_docs)
    assert len(cleaned) == 1
    assert "Cookie settings" not in cleaned[0].page_content
    assert cleaned[0].metadata["canonical_company_id"] == "RELIANCE.NS"
    assert cleaned[0].metadata["document_id"] == "doc-rel-q3"

    split = TradeAITextSplitter(chunk_size_words=40, chunk_overlap_words=10).split_documents(cleaned)
    assert len(split) >= 1
    assert all(chunk.metadata.get("chunk_id") for chunk in split)
    assert all(chunk.metadata.get("content_hash") for chunk in split)

    quality = assess_content_quality(
        source="Economic Times",
        canonical_url="https://economictimes.indiatimes.com/markets/reliance-q3-results/123456.cms",
        title=record.title,
        content=cleaned[0].page_content,
        document_type="FILING",
        published_at=datetime.now(UTC),
    )
    assert quality.status == "SUBSTANTIVE"
    assert quality.boilerplate_ratio < 0.3


def test_retrievers_and_syndicated_dedup_and_candidate_accounting() -> None:
    fake_rag = MagicMock(spec=RAGService)
    fake_qdrant = MagicMock(spec=QdrantVectorStore)
    fake_emb = SimpleNamespace(embed_query=lambda _q: [0.1, 0.2, 0.3])
    fake_qdrant.search = AsyncMock(
        return_value=[
            {
                "id": "pt-1",
                "score": 0.91,
                "payload": {
                    "document_id": "ev-1",
                    "chunk_id": "ev-1:0",
                    "title": "Reliance Q3 results beat street estimates",
                    "content": "Reliance Industries Q3 EBITDA increased 12.4% YoY.",
                    "canonical_company_id": "RELIANCE.NS",
                    "source": "Reuters",
                },
            }
        ]
    )
    fake_qdrant.scroll = AsyncMock(
        return_value=[
            {
                "id": "pt-1",
                "payload": {
                    "document_id": "ev-1",
                    "chunk_id": "ev-1:0",
                    "title": "Reliance Q3 results beat street estimates",
                    "content": "Reliance Industries Q3 EBITDA increased 12.4% YoY.",
                    "canonical_company_id": "RELIANCE.NS",
                    "source": "Reuters",
                },
            }
        ]
    )
    ev_a = _make_evidence(
        doc_id="ev-1",
        symbol="RELIANCE.NS",
        title="Reliance Q3 results beat street estimates as retail margin expands",
        content=(
            "Reliance Industries Q3 consolidated EBITDA increased 12.4% year-on-year to Rs 44,500 crore "
            "driven by Jio tariff flows and retail footfall growth across metro and tier-2 cities."
        ),
        source="PTI via Business Standard",
        url="https://www.business-standard.com/companies/news/reliance-q3-1",
    )
    ev_b = _make_evidence(
        doc_id="ev-2",
        symbol="RELIANCE.NS",
        title="PTI: Reliance Q3 results beat street estimates as retail margin expands",
        content=(
            "PTI - Reliance Industries Q3 consolidated EBITDA increased 12.4% year-on-year to Rs 44,500 crore "
            "driven by Jio tariff flows and retail footfall growth across metro and tier-2 cities."
        ),
        source="PTI via Mint",
        url="https://www.livemint.com/companies/news/reliance-q3-2",
    )
    ev_physx = _make_evidence(
        doc_id="ev-physx",
        symbol="RELIANCE.NS",
        title="Directory list",
        content="List row",
        source="NSE Directory",
        url="https://www.nseindia.com/list",
        metadata={"is_directory_or_list": True, "entity_relevance_score": 0.9},
    )

    fake_rag.search = AsyncMock(
        return_value=RAGSearchResponse(
            query="RELIANCE.NS Q3",
            candidates=3,
            evidence=[ev_a, ev_b, ev_physx],
            retrieval_status="RETRIEVED",
            collection="tradeai_knowledge",
            diagnostics={"hybrid": True},
        )
    )
    docs_sem = SemanticRetriever(
        qdrant_client=fake_qdrant, embedding_provider=fake_emb, k=5
    ).invoke("RELIANCE.NS Q3")
    docs_lex = LexicalRetriever(qdrant_client=fake_qdrant, k=5).invoke("Reliance EBITDA")
    docs_ent = EntityRetriever(
        qdrant_client=fake_qdrant, embedding_provider=fake_emb, symbol="RELIANCE.NS", k=5
    ).invoke("Reliance")
    docs_hyb = TradeAIHybridRetriever(rag_service=fake_rag, k=5, top_n=5).invoke("RELIANCE.NS")
    assert len(docs_sem) == 1
    assert len(docs_lex) == 1
    assert len(docs_ent) == 1
    assert len(docs_hyb) == 3

    news_a = NewsArticle(
        id="news-1",
        title="Reliance Q3 results beat street estimates as retail margin expands",
        content=(
            "Reliance Industries Q3 consolidated EBITDA increased 12.4% year-on-year to Rs 44,500 crore "
            "driven by Jio tariff flows and retail footfall growth across metro and tier-2 cities."
        ),
        source="PTI via Business Standard",
        source_url="https://www.business-standard.com/companies/news/reliance-q3-1",
        published_at=datetime.now(UTC) - timedelta(hours=4),
        retrieved_at=datetime.now(UTC),
    )
    news_b = NewsArticle(
        id="news-2",
        title="PTI: Reliance Q3 results beat street estimates as retail margin expands",
        content=(
            "PTI - Reliance Industries Q3 consolidated EBITDA increased 12.4% year-on-year to Rs 44,500 crore "
            "driven by Jio tariff flows and retail footfall growth across metro and tier-2 cities."
        ),
        source="PTI via Mint",
        source_url="https://www.livemint.com/companies/news/reliance-q3-2",
        published_at=datetime.now(UTC) - timedelta(hours=2),
        retrieved_at=datetime.now(UTC),
    )
    deduped = deduplicate([news_a, news_b])
    assert len(deduped) == 1
    assert deduped[0].metadata.get("independent_source_count") == 1

    ok, disp, reason = check_hard_eligibility(ev_physx)
    assert not ok
    assert disp == CandidateDisposition.REJECTED_WRONG_DOCUMENT_TYPE
    assert reason == "directory_or_multi_entity_list"

    selection = select_evidence(
        [ev_a, ev_physx],
        pre_rejected_dispositions={CandidateDisposition.REJECTED_WRONG_ENTITY.value: 2},
    )
    acct = selection.accounting
    assert acct["invariant_holds"] is True
    assert acct["retrieved_candidates"] == (
        acct["accepted_candidates"] + acct["rejected_candidates"] + acct["pending_candidates"]
    )
    assert acct["rejected_candidates"] >= 3


def test_claim_citation_validation_and_prompt_versions() -> None:
    assert "evidence_synthesis" in PROMPT_REGISTRY
    assert PROMPT_REGISTRY["evidence_synthesis"].version == "2.0.0"

    ev_news = _make_evidence(
        doc_id="doc-news",
        symbol="RELIANCE.NS",
        title="Reliance Q3 EBITDA rises 12%",
        content="Reliance Industries reported Q3 EBITDA of Rs 44,500 crore and revenue growth of 9%.",
        source="Reuters",
        url="https://www.reuters.com/world/india/reliance-q3-2026",
        citation_id="cit-1",
    )
    ev_broker = _make_evidence(
        doc_id="doc-broker",
        symbol="RELIANCE.NS",
        title="Motilal Oswal maintains Buy on Reliance with Rs 3,400 target",
        content="Motilal Oswal reiterated Buy rating citing Jio monetization and new energy ramp-up.",
        source="Motilal Oswal Research",
        url="https://www.moneycontrol.com/news/business/stocks/motilal-reliance-123.html",
        document_type=DocumentType.RESEARCH,
        citation_id="cit-2",
    )
    c1 = Citation(
        citation_id="cit-1",
        document_id="doc-news",
        chunk_id="doc-news:0",
        title=ev_news.title,
        canonical_source=ev_news.source,
        canonical_url=ev_news.canonical_url or "https://www.reuters.com/world/india/reliance-q3-2026",
        document_type=ev_news.document_type,
        excerpt=ev_news.content,
    )
    c2 = Citation(
        citation_id="cit-2",
        document_id="doc-broker",
        chunk_id="doc-broker:0",
        title=ev_broker.title,
        canonical_source=ev_broker.source,
        canonical_url=ev_broker.canonical_url or "https://www.moneycontrol.com/news/business/stocks/motilal-reliance-123.html",
        document_type=ev_broker.document_type,
        excerpt=ev_broker.content,
    )
    claims, stats = validate_claims(
        [
            {"claim": "Reliance grew Q3 EBITDA by 12%.", "evidence_ids": ["cit-1"], "importance": "high"},
            {"claim": "Invented target price claim.", "evidence_ids": ["FAKE-ID-999"], "importance": "high"},
            {"claim": "Target price is Rs 3,400 per Motilal Oswal.", "evidence_ids": ["cit-2"], "importance": "medium"},
        ],
        [ev_news, ev_broker],
        [c1, c2],
    )
    assert stats["rejected_invalid_citation"] == 1
    assert len(claims) == 2
    assert claims[1].claim_type == "analyst_opinion"
    assert claims[1].attribution == "Motilal Oswal Research"


@pytest.mark.asyncio
async def test_synthesis_chain_timeout_budget_and_invalid_json_recovery() -> None:
    calls: list[dict] = []

    class FakeLLM:
        base_url = "http://localhost:11434"
        model = "qwen3:8b"
        context_length = 4096
        timeout = 180.0
        temperature = 0.1
        effective_context_length = 4096
        prompt_budget_tokens = 3000
        output_reserve_tokens = 1500
        max_num_ctx = 16384

        def __init__(self, fail_mode: str | None = None) -> None:
            self.fail_mode = fail_mode
            self.attempts = 0
            self.last_stats = {"model": "qwen3:8b", "num_ctx": 4096}

        async def generate_json(self, system_prompt: str, user_prompt: str, schema=None):
            return await self.agenerate_json(system_prompt, user_prompt, schema=schema)

        async def agenerate_json(self, system_prompt: str, user_prompt: str, schema=None):
            self.attempts += 1
            calls.append({"system": system_prompt, "user": user_prompt, "schema": schema})
            if self.fail_mode == "timeout":
                raise TimeoutError("Ollama timed out after 180s")
            if self.fail_mode == "invalid_then_ok" and self.attempts == 1:
                return {"not_a_summary": 123}
            return {
                "summary": "Evidence supports steady operating performance [C1].",
                "overall_assessment": "Operational metrics remain constructive [C1].",
                "thesis": "Jio ARPU and retail margins remain core earnings drivers [C1].",
                "claims": [
                    {
                        "claim": "Q3 EBITDA rose 12% YoY [C1].",
                        "evidence_ids": ["C1"],
                        "importance": "high",
                        "direction": "bullish",
                    }
                ],
                "catalysts": ["Tariff revision upside [C1]"],
                "risks": ["Refining margin volatility [C1]"],
                "contradictions": [],
                "unknowns": ["Q4 capex cadence not disclosed"],
            }

    wrapper = OllamaQwen3_8B(provider=FakeLLM(fail_mode="invalid_then_ok"))  # type: ignore[arg-type]
    chain = TradeAISynthesisChain(
        llm=wrapper,
        config=SynthesisConfig(
            timeout_seconds=180.0,
            max_retries=2,
            retry_delay_seconds=0.01,
            schema=SYNTHESIS_JSON_SCHEMA,
        ),
    )
    payload = {
        "symbol": "RELIANCE.NS",
        "company": "Reliance Industries",
        "horizon": "medium",
        "as_of": "2026-11-30",
        "question": "Analyze Reliance Industries",
        "market_snapshot": "Price: 2850",
        "technicals": "Trend: bullish",
        "fundamentals": "Revenue growth: 9%",
        "deterministic_signal": "BULLISH",
        "forecast": "Single model only",
        "news_sentiment": "positive",
        "events": "Earnings release",
        "derivatives": "N/A",
        "headlines": "H01 | Reuters",
        "evidence": "[C1] Reliance EBITDA rose 12%.",
    }
    output = await chain.ainvoke(payload)
    assert "Evidence supports steady operating performance" in output.summary
    assert chain.last_result is not None
    assert chain.last_result.retries == 1
    assert calls[0]["schema"] is SYNTHESIS_JSON_SCHEMA

    timeout_chain = TradeAISynthesisChain(
        llm=FakeLLM(fail_mode="timeout"),  # type: ignore[arg-type]
        config=SynthesisConfig(
            timeout_seconds=180.0,
            max_retries=1,
            retry_delay_seconds=0.01,
        ),
    )
    res = await timeout_chain._invoke_with_retry_internal(
        system_msg="sys",
        user_msg="usr",
        prompt_input={},
        use_preformatted=True,
    )
    assert not res.success
    assert "timeout" in (res.error or "").lower()


@pytest.mark.asyncio
async def test_forecasting_single_model_consensus_and_orchestrator_guards() -> None:
    class FakeProvider:
        def __init__(self, name: str, available: bool, conf: float = 0.72) -> None:
            self.model_name = name
            self._available = available
            self._conf = conf

        async def forecast(
            self,
            symbol: str,
            values: list[float],
            timestamps: list[datetime],
            horizon: str,
        ) -> ForecastResult:
            del values, timestamps
            steps = 30
            if not self._available:
                return ForecastResult(
                    symbol=symbol,
                    model_name=self.model_name,
                    horizon=horizon,  # type: ignore[arg-type]
                    status="UNAVAILABLE",
                    confidence=0.0,
                    error="torch missing",
                )
            return ForecastResult(
                symbol=symbol,
                model_name=self.model_name,
                horizon=horizon,  # type: ignore[arg-type]
                status="AVAILABLE",
                point_forecast=[102.0] * steps,
                lower_bound=[98.0] * steps,
                upper_bound=[106.0] * steps,
                expected_return=0.02,
                direction="BULLISH",
                confidence=self._conf,
                context_points=60,
            )

    svc = ForecastingService(
        providers=[FakeProvider("naive", True, 0.72), FakeProvider("chronos", False)]  # type: ignore[list-item]
    )
    timestamps = [datetime.now(UTC) - timedelta(days=i) for i in range(60, 0, -1)]
    values = [100.0 + (i * 0.05) for i in range(60)]
    resp = await svc.forecast("RELIANCE.NS", values, timestamps, horizon="medium")
    ens = resp.ensemble
    assert ens.available_model_count == 1
    assert ens.single_model_only is True
    assert ens.agreement == "SINGLE_MODEL"
    assert ens.consensus_status == "SINGLE_MODEL_ONLY"
    assert "chronos" in ens.failed_models
    assert ens.confidence <= 0.65

    assert ResearchOrchestrator._risk_reward(
        price=100.0, resistance=[110.0], support=[95.0], signal="BULLISH"
    ) == 2.0
    assert ResearchOrchestrator._risk_reward(
        price=100.0, resistance=[105.0], support=[90.0], signal="BEARISH"
    ) == 2.0
    assert ResearchOrchestrator._risk_reward(
        price=100.0, resistance=[110.0], support=[99.99], signal="BULLISH"
    ) is None

    dc = ResearchOrchestrator._decision_context(
        technical=TechnicalResearch(trend="bearish", momentum="bearish", moving_averages={"ma50": 110.0, "ma200": 120.0}),
        fundamentals=FundamentalResearch(),
        market=MarketResearchSnapshot(price=100.0, ma50=110.0),
        evidence=[],
    )
    assert any("reclaiming the 50-day moving average" in item for item in dc.bullish_confirmation)
    assert all("reclaiming the 50-day" not in item for item in dc.bearish_confirmation)


def test_evidence_pack_builder_and_wrappers_construct_cleanly() -> None:
    ev = _make_evidence(
        doc_id="d1",
        symbol="RELIANCE.NS",
        title="Reliance Industries Q3 filings",
        content="Consolidated revenue grew 9.1% YoY to Rs 2.4 lakh crore with expanding retail EBITDA margin.",
        source="NSE Filing",
        url="https://www.nseindia.com/filings/reliance-q3-2026",
        document_type=DocumentType.FILING,
        corpus_origin=CorpusOrigin.FRESH_FILING,
    )
    ev2 = _make_evidence(
        doc_id="d2",
        symbol="RELIANCE.NS",
        title="Reliance Retail FY26 quarterly earnings commentary",
        content=(
            "Reliance Retail posted steady revenue growth and margin expansion across grocery and digital formats, "
            "while Jio Platforms added subscribers with disciplined capex guidance."
        ),
        source="Reuters",
        url="https://www.reuters.com/markets/reliance-retail-fy26-earnings",
        document_type=DocumentType.NEWS,
        corpus_origin=CorpusOrigin.FRESH_NEWS,
        citation_id="c2",
    )
    builder = EvidencePackBuilder(
        evidence_gate_policy=EvidenceGatePolicy(
            min_company_evidence=2,
            min_unique_sources=2,
            min_primary_sources=1,
            min_substantive_documents=1,
        )
    )
    pack = builder.invoke(
        {
            "company": "Reliance Industries",
            "symbol": "RELIANCE.NS",
            "horizon": "medium",
            "evidence": [ev, ev2],
            "citations": [
                Citation(
                    citation_id="c1",
                    document_id="d1",
                    chunk_id="d1:0",
                    title=ev.title,
                    canonical_source=ev.source,
                    canonical_url=ev.canonical_url or "https://www.nseindia.com/filings/reliance-q3-2026",
                    document_type=ev.document_type,
                    excerpt=ev.content,
                ),
                Citation(
                    citation_id="c2",
                    document_id="d2",
                    chunk_id="d2:0",
                    title=ev2.title,
                    canonical_source=ev2.source,
                    canonical_url=ev2.canonical_url or "https://www.reuters.com/markets/reliance-retail-fy26-earnings",
                    document_type=ev2.document_type,
                    excerpt=ev2.content,
                ),
            ],
        }
    )
    assert pack.symbol == "RELIANCE.NS"
    assert builder.last_gate_result is not None
    assert builder.last_gate_result.passed is True
    assert BGELangChainEmbeddings is not None
    assert BGEReranker is not None
    assert ResearchGraphRunner is not None


@pytest.mark.asyncio
async def test_api_endpoints_question_default_and_rag_contracts(monkeypatch) -> None:
    app = fastapi_app
    fake_user = SimpleNamespace(id=uuid4(), is_active=True, email="test@tradeai.local")

    class FakeSession:
        async def execute(self, *args, **kwargs):
            return SimpleNamespace(
                scalars=lambda: SimpleNamespace(all=lambda: []),
                scalar_one=lambda: 0,
                scalar=lambda: 0,
            )

        def add(self, obj):
            del obj

        async def flush(self):
            return None

    fake_session = FakeSession()

    class FakeMarketData:
        async def get_quote(self, symbol: str):
            return QuoteResponse(
                symbol=symbol,
                price=Decimal("2850.0"),
                prev_close=Decimal("2840.0"),
                volume=100000,
                provider="mock",
                provider_symbol=symbol,
                fetched_at=datetime.now(UTC),
            )

        async def get_history(self, symbol: str, period: str = "2y", interval: str = "1d"):
            now = datetime.now(UTC)
            bars = [
                OHLCVBar(
                    timestamp=now - timedelta(days=i),
                    open=Decimal("2800.0"),
                    high=Decimal("2860.0"),
                    low=Decimal("2790.0"),
                    close=Decimal(str(2820.0 + (i * 0.2))),
                    volume=100000,
                    interval=interval,
                    provider="mock",
                    provider_symbol=symbol,
                )
                for i in range(65, 0, -1)
            ]
            return HistoryResponse(
                symbol=symbol,
                interval=interval,
                period=period,
                count=len(bars),
                bars=bars,
            )

        async def get_fundamentals(self, symbol: str):
            return SimpleNamespace(symbol=symbol, revenue_growth=0.09, net_profit=18000.0, free_cash_flow=9000.0, pe=24.0)

    class FakeOrchestrator:
        async def analyze(self, request: ResearchRequest):
            from app.domain.schemas.research import (
                DecisionContext,
                ResearchAnalysis,
                SentimentSummary,
            )

            assert len(request.question) >= 20
            return ResearchAnalysis(
                symbol=request.symbol,
                question=request.question,
                summary="No verifiable evidence met quality threshold.",
                market_view={"outlook": "neutral"},
                technical_analysis=TechnicalResearch(),
                fundamentals=FundamentalResearch(),
                news_sentiment=SentimentSummary(window="7d"),
                decision_context=DecisionContext(),
                signal="NEUTRAL",
                confidence=0.35,
                evidence_status="INSUFFICIENT",
                evidence_confidence=0.2,
                generated_at=datetime.now(UTC),
                rag_diagnostics={"status": "HEALTHY", "candidate_count": 0, "accepted_count": 0, "rejected_count": 0},
            )

    research_router_mod = importlib.import_module("app.api.v1.research.router")
    rag_router_mod = importlib.import_module("app.api.v1.rag.router")
    monkeypatch.setattr(research_router_mod, "get_orchestrator", lambda _md: FakeOrchestrator())
    fake_rag_svc = SimpleNamespace(
        search=AsyncMock(
            return_value=RAGSearchResponse(
                query="reliance",
                candidates=0,
                evidence=[],
                retrieval_status="EMPTY_CORPUS",
                collection="tradeai_knowledge",
                diagnostics={},
            )
        )
    )
    monkeypatch.setattr(rag_router_mod, "get_rag_service", lambda: fake_rag_svc)

    app.dependency_overrides[get_current_active_user] = lambda: fake_user
    app.dependency_overrides[get_db] = lambda: fake_session
    app.dependency_overrides[get_market_data_service] = lambda: FakeMarketData()
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp_omitted = await client.post("/api/v1/research/analyze", json={"symbol": "RELIANCE.NS"})
            assert resp_omitted.status_code == 200
            assert resp_omitted.json()["data"]["symbol"] == "RELIANCE.NS"

            resp_blank = await client.post("/api/v1/research/analyze", json={"symbol": "RELIANCE.NS", "question": "   "})
            assert resp_blank.status_code == 200

            resp_invalid = await client.post("/api/v1/research/analyze", json={"symbol": ""})
            assert resp_invalid.status_code == 422
            assert resp_invalid.json()["error"]["code"] == "VALIDATION_ERROR"

            resp_docs = await client.get("/api/v1/rag/documents?symbol=RELIANCE.NS")
            assert resp_docs.status_code == 200
            assert resp_docs.json()["data"]["documents"] == []

            resp_query = await client.post("/api/v1/rag/query", json={"query": "Reliance EBITDA", "symbol": "RELIANCE.NS"})
            assert resp_query.status_code == 200
            assert resp_query.json()["data"]["diagnostics"]["retrieval_status"] == "EMPTY_CORPUS"
            assert resp_query.json()["data"]["evidence_gate_status"] == "NO_EVIDENCE"
    finally:
        app.dependency_overrides.clear()

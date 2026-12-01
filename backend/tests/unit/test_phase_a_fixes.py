"""Regression tests for Phase A correctness fixes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from app.domain.schemas.rag import CorpusOrigin, DocumentType, Evidence
from app.services.forecasting.providers import NaiveForecastProvider
from app.services.rag.langchain.ingestion import strip_boilerplate_text
from app.services.research.entity import entity_relevance, resolve_company
from app.services.research.evidence_selection import (
    classify_evidence_role,
    select_evidence,
)
from app.services.research.orchestrator import ResearchOrchestrator


def test_lowercase_english_reliance_does_not_match_reliance_industries() -> None:
    identity = resolve_company("RELIANCE.NS")
    rel = entity_relevance(
        identity,
        title="RBI urges banks to expedite MSME lending, reduce reliance on collateral",
        content=(
            "The Reserve Bank of India has urged banks to expedite credit sanctions "
            "to MSMEs and reduce their reliance on collateral through digital channels."
        ),
        source="Business Standard",
        document_type="NEWS",
    )
    assert rel.score < 0.75
    assert not rel.exact_ticker_match
    assert not rel.alias_match

    # Distinct brand names like "Nvidia" (title-case) must still match NVDA
    nvda_identity = resolve_company("NVDA")
    nvda_rel = entity_relevance(
        nvda_identity,
        title="Nvidia reports record data center revenue on AI chip demand",
        content="Nvidia beat quarterly earnings expectations as hyperscalers ramped GPU orders.",
        source="Reuters",
        document_type="NEWS",
    )
    assert nvda_rel.score >= 0.75
    assert nvda_rel.alias_match


def test_pilgrimage_and_wikipedia_are_demoted_to_context_not_decision_evidence() -> None:
    now = datetime.now(UTC)
    pilgrimage = Evidence(
        document_id="mint-pilgrimage",
        chunk_id="mint-pilgrimage:0",
        title="Anant Ambani completes Govardhan Parikrama; Reliance announces Rs 18 cr Braj initiative",
        content=(
            "Anant Ambani walked alongside devotees during the pilgrimage participating in "
            "bhajans and kirtans and visited the temple offering chhappan bhog and free meals "
            "to pilgrims undertaking the parikrama."
        ),
        source="Livemint",
        source_url="https://www.livemint.com/companies/news/anant-ambani-parikrama",
        canonical_source="Livemint",
        canonical_url="https://www.livemint.com/companies/news/anant-ambani-parikrama",
        symbol="RELIANCE.NS",
        document_type=DocumentType.NEWS,
        corpus_origin=CorpusOrigin.FRESH_NEWS,
        published_at=now,
        retrieval_score=0.5,
        rank=1,
        content_quality_status="SUBSTANTIVE",
        content_quality_score=0.8,
        decision_relevance_score=0.206,
        metadata={"source_tier": 2},
    )
    wiki = Evidence(
        document_id="wiki-ril",
        chunk_id="wiki-ril:0",
        title="Reliance Industries",
        content="Reliance Industries Limited is an Indian multinational conglomerate headquartered in Mumbai.",
        source="Wikipedia",
        source_url="https://en.wikipedia.org/wiki/Reliance_Industries",
        canonical_source="Wikipedia",
        canonical_url="https://en.wikipedia.org/wiki/Reliance_Industries",
        symbol="RELIANCE.NS",
        document_type=DocumentType.COMPANY_PROFILE,
        corpus_origin=CorpusOrigin.FRESH_NEWS,
        retrieval_score=0.73,
        rank=2,
        content_quality_status="SUBSTANTIVE",
        content_quality_score=0.7,
        decision_relevance_score=0.35,
        metadata={"source_tier": 4},
    )

    assert classify_evidence_role(pilgrimage) == "CONTEXT"
    assert classify_evidence_role(wiki) == "CONTEXT"

    sel = select_evidence([pilgrimage, wiki])
    assert sel.selected == []
    assert len(sel.context_only) == 2


def test_strip_boilerplate_removes_breadcrumbs_and_publisher_footers() -> None:
    noisy = (
        "Home / Economy / News / RBI urges banks Listen to This Article "
        "Reliance Industries Limited reported consolidated Q3 EBITDA growth of 12 percent "
        "driven by Jio tariff revisions and retail margin expansion across India. "
        "More From This Section Tech Mahindra shares Nvidia chip Topics : RBI MSME "
        "Buzzing : Box office collection Download The Mint News App"
    )
    cleaned, _ = strip_boilerplate_text(noisy)
    assert "Home / Economy" not in cleaned
    assert "Listen to This Article" not in cleaned
    assert "More From This Section" not in cleaned
    assert "Download The Mint News App" not in cleaned
    assert "Reliance Industries Limited reported consolidated Q3 EBITDA" in cleaned


@pytest.mark.asyncio
async def test_naive_forecast_shrinks_drift_and_never_compounds_to_30_percent() -> None:
    now = datetime.now(UTC)
    # 60 flat days followed by a sharp +1.5%/day 20-day rally
    values = [1000.0] * 60
    for _ in range(20):
        values.append(values[-1] * 1.015)
    timestamps = [now - timedelta(days=len(values) - i) for i in range(len(values))]

    res = await NaiveForecastProvider().forecast("RELIANCE.NS", values, timestamps, "medium")
    assert res.status == "AVAILABLE"
    assert res.expected_return is not None
    assert abs(res.expected_return) < 0.08


def test_orchestrator_risk_reward_uses_canonical_risk_engine() -> None:
    rr = ResearchOrchestrator._risk_reward(
        price=1383.4,
        resistance=[1396.2],
        support=[1164.9],
        signal="WATCH_BULLISH",
        atr=22.0,
    )
    assert rr is not None
    assert rr >= 1.2

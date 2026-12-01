"""Tests for the Phase 6 content pipeline: extraction, quality, ingestion."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from app.domain.schemas.rag import CorpusOrigin, DocumentType
from app.domain.schemas.research import NewsArticle
from app.services.research.article_content import (
    EXTRACTED,
    TOO_SHORT,
    ArticleContentFetcher,
    extract_body,
    fallback_extract,
)
from app.services.research.evidence_quality import assess_content_quality
from app.services.research.orchestrator import ResearchOrchestrator
from app.services.research.persistent_corpus import (
    parse_bse_announcements,
    parse_nse_announcements,
    pdf_text,
)

_ARTICLE_HTML = (
    "<html><head><style>.x{color:red}</style></head><body>"
    "<nav>Home Markets Portfolio</nav>"
    "<article><h1>Reliance Industries results</h1>"
    + "".join(
        "<p>Reliance Industries reported quarterly revenue growth, expanded "
        "retail margins, stable digital subscriber additions and lower net "
        "debt during the period.</p>"
        for _ in range(4)
    )
    + "</article><footer>Copyright 2026</footer></body></html>"
)

_SUBSTANTIVE_BODY = (
    "Reliance Industries Limited reported quarterly revenue growth, expanded "
    "retail margins and stable digital subscriber additions. Management "
    "guidance points to higher capital expenditure while free cash flow "
    "improved and debt reduced. Analysts noted the energy, retail and digital "
    "segments all contributed to the medium-term outlook for the group."
) * 2


def _article(url: str = "https://www.reuters.com/markets/article") -> NewsArticle:
    return NewsArticle(
        id="article-1",
        title="Reliance Industries results",
        content="Reliance Industries results",
        source="Reuters",
        source_url=url,
        canonical_url=url,
        retrieved_at=datetime.now(UTC),
    )


def test_fallback_extract_prefers_article_container() -> None:
    text = fallback_extract(_ARTICLE_HTML)
    assert "quarterly revenue growth" in text
    assert "Copyright" not in text
    assert "Portfolio" not in text


def test_extract_body_respects_minimum_length() -> None:
    long_body = extract_body(_ARTICLE_HTML, "https://x.com/a", min_chars=80)
    assert long_body.status == EXTRACTED
    assert long_body.char_count >= 80
    short_body = extract_body(_ARTICLE_HTML, "https://x.com/a", min_chars=100_000)
    assert short_body.status == TOO_SHORT


@pytest.mark.asyncio
async def test_fetcher_extracts_publisher_body() -> None:
    ArticleContentFetcher.reset_cache()

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/html; charset=utf-8"},
            text=_ARTICLE_HTML,
        )

    fetcher = ArticleContentFetcher(
        min_chars=100,
        transport=httpx.MockTransport(handler),
    )
    updated, summary = await fetcher.enrich([_article()])
    assert summary["extracted"] == 1
    assert updated[0].metadata["extraction_status"] == EXTRACTED
    assert "quarterly revenue growth" in updated[0].content


@pytest.mark.asyncio
async def test_fetcher_skips_unresolved_discovery_urls() -> None:
    ArticleContentFetcher.reset_cache()
    discovery = NewsArticle(
        id="g1",
        title="Reliance headline",
        content="Reliance headline",
        source="Google News",
        source_url="https://news.google.com/rss/articles/abc",
        discovery_url="https://news.google.com/rss/articles/abc",
        retrieved_at=datetime.now(UTC),
    )
    fetcher = ArticleContentFetcher(min_chars=50)
    updated, summary = await fetcher.enrich([discovery])
    assert summary["candidates"] == 0
    assert updated[0].content == "Reliance headline"


@pytest.mark.asyncio
async def test_fetcher_skips_already_substantive_content() -> None:
    ArticleContentFetcher.reset_cache()
    article = _article().model_copy(update={"content": _SUBSTANTIVE_BODY})
    fetcher = ArticleContentFetcher(min_chars=50)
    updated, summary = await fetcher.enrich([article])
    assert summary["candidates"] == 0
    assert updated[0].content == _SUBSTANTIVE_BODY


def test_extraction_status_boosts_content_quality() -> None:
    # A body long enough not to be a snippet, but recorded as truncated. A
    # confirmed extraction should lift the completeness penalty.
    body = (
        "Reliance Industries Limited reported revenue growth across its "
        "energy, retail and digital segments during the quarter. Margins "
        "improved and net debt declined while management guidance pointed to "
        "higher capital expenditure. Free cash flow remained healthy and "
        "continued investment in new energy supported the medium-term "
        "outlook for the group ..."
    )
    baseline = assess_content_quality(
        title="Q1 FY27 results",
        content=body,
        document_type="NEWS",
        canonical_url="https://www.reuters.com/a",
    )
    extracted = assess_content_quality(
        title="Q1 FY27 results",
        content=body,
        document_type="NEWS",
        canonical_url="https://www.reuters.com/a",
        extraction_status="EXTRACTED",
    )
    assert "extracted_body" in extracted.reasons
    assert "truncated" not in extracted.reasons
    assert extracted.score > baseline.score


def test_extraction_status_does_not_rescue_title_only_content() -> None:
    assessment = assess_content_quality(
        title="Reliance Industries Substantial Acquisition of Shares",
        content="Reliance Industries Substantial Acquisition of Shares",
        document_type="NEWS",
        extraction_status="EXTRACTED",
    )
    assert assessment.status == "TITLE_ONLY"


def test_parse_nse_announcements_builds_persistent_filings() -> None:
    payload = [
        {
            "desc": "Reliance Industries Ltd - Outcome of Board Meeting",
            "attchmntText": (
                "The board approved quarterly results and declared a dividend."
            ),
            "attchmntFile": "https://nsearchives.nseindia.com/x.pdf",
            "an_dt": "12-Aug-2026 15:30:00",
            "sm_name": "Board Meeting",
        }
    ]
    documents = parse_nse_announcements(
        payload,
        symbol="RELIANCE.NS",
        company="Reliance Industries Limited",
        canonical_company_id="RELIANCE",
    )
    assert len(documents) == 1
    assert documents[0].corpus_origin == CorpusOrigin.PERSISTENT
    assert documents[0].document_type == DocumentType.FILING
    assert documents[0].symbol == "RELIANCE.NS"
    assert documents[0].published_at is not None


def test_parse_bse_announcements_handles_table_shape() -> None:
    payload = {
        "Table": [
            {
                "NEWSSUB": "Reliance board approves fundraise",
                "MORE": "The board approved a fundraise through a QIP.",
                "NEWS_DT": "2026-08-12T15:30:00",
                "ATTACHMENTNAME": "abc.pdf",
                "CATEGORYNAME": "Fund Raising",
            }
        ]
    }
    documents = parse_bse_announcements(
        payload,
        symbol="RELIANCE.NS",
        company="Reliance Industries Limited",
    )
    assert len(documents) == 1
    assert documents[0].source == "BSE"
    assert "bseindia.com" in str(documents[0].canonical_url)
    assert documents[0].corpus_origin == CorpusOrigin.PERSISTENT


def test_parse_helpers_tolerate_unexpected_payloads() -> None:
    assert parse_nse_announcements(None, symbol="X.NS", company="X") == []
    assert parse_bse_announcements([], symbol="X.NS", company="X") == []
    assert pdf_text(b"not really a pdf") == ""


def test_compose_summary_still_narrates_when_signal_withheld() -> None:
    summary = ResearchOrchestrator._compose_summary(
        passed=False,
        evidence_present=True,
        generated_summary="Revenue growth continued while margins compressed.",
        fallback_thesis="fallback",
        gate_reason_text="the retrieved material was mostly headlines",
    )
    assert "Provisional assessment" in summary
    assert "Revenue growth continued while margins compressed." in summary
    assert "withheld" in summary


def test_compose_summary_uses_generated_text_when_gate_passes() -> None:
    summary = ResearchOrchestrator._compose_summary(
        passed=True,
        evidence_present=True,
        generated_summary="Grounded thesis.",
        fallback_thesis="fallback",
        gate_reason_text="",
    )
    assert summary == "Grounded thesis."


def test_compose_summary_explains_when_no_evidence() -> None:
    summary = ResearchOrchestrator._compose_summary(
        passed=False,
        evidence_present=False,
        generated_summary="",
        fallback_thesis="fallback",
        gate_reason_text="insufficient_company_specific_evidence",
    )
    assert "unavailable" in summary
    assert "fallback" not in summary


def test_question_intents_are_derived_from_the_question() -> None:
    question = (
        "Analyze Reliance.NS promoters, technicals, fundamentals, KPIs and "
        "future prospects. Should I invest?"
    )
    intents = ResearchOrchestrator._question_intents(question)
    assert "promoters_shareholding" in intents
    assert "fundamentals_kpis" in intents
    assert "technicals" in intents
    assert "future_prospects" in intents
    assert "risks" not in intents

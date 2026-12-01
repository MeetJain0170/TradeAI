"""Phase 6 selection, citation-status and confidence-cap contract tests.

These cover the rule that authority and retrieval rank are not evidence value:
headline-only items stay visible as context, but they can never become evidence,
citations or confidence.
"""

from __future__ import annotations

from app.domain.schemas.rag import Citation, DocumentType, Evidence
from app.services.rag.citations import (
    SITE_ROOT,
    UNRESOLVED,
    VALID,
    attach_citations,
    citation_cap,
    citation_report,
    is_site_root,
)
from app.services.research.evidence_gate import evaluate_evidence
from app.services.research.evidence_selection import (
    SelectionPolicy,
    is_substantive,
    select_evidence,
)


def make_evidence(
    *,
    title: str,
    content: str,
    source: str = "Reuters",
    decision: float = 0.6,
    quality_status: str = "SUBSTANTIVE",
    quality_score: float = 0.8,
    corpus_origin: str = "persistent",
    canonical_url: str | None = "https://www.reuters.com/article",
    cluster: str | None = None,
    metadata: dict[str, object] | None = None,
) -> Evidence:
    return Evidence(
        document_id=f"doc-{title}",
        chunk_id=f"chunk-{title}",
        content=content,
        title=title,
        source=source,
        canonical_source=source,
        canonical_url=canonical_url,
        document_type=DocumentType.NEWS,
        retrieval_score=0.8,
        rerank_score=0.7,
        rank=1,
        source_tier=2,
        source_primary=False,
        freshness_score=0.8,
        entity_relevance_score=0.95,
        decision_relevance_score=decision,
        content_quality_score=quality_score,
        content_quality_status=quality_status,
        corpus_origin=corpus_origin,
        event_cluster_id=cluster,
        metadata={
            "entity_relevance_score": 0.95,
            "decision_relevance_score": decision,
            **(metadata or {}),
        },
    )


def test_headline_only_evidence_is_context_not_evidence() -> None:
    headline = make_evidence(
        title="Reliance SAST filing - BSE",
        content="Reliance SAST filing - BSE",
        quality_status="TITLE_ONLY",
        quality_score=0.1,
    )
    article = make_evidence(
        title="Reliance Q1 results",
        content="Revenue rose. " * 40,
    )
    result = select_evidence([headline, article])

    assert [item.document_id for item in result.selected] == ["doc-Reliance Q1 results"]
    assert [item.document_id for item in result.context_only] == [
        "doc-Reliance SAST filing - BSE"
    ]
    assert result.reasons["headline_only"] == 1
    assert result.stats["substantive_count"] == 1
    assert result.stats["context_only_count"] == 1


def test_navigation_and_snippet_content_are_not_substantive() -> None:
    assert not is_substantive(
        make_evidence(
            title="Markets",
            content="Sign in subscribe cookie policy related stories read more",
            quality_status="NAVIGATION_ONLY",
            quality_score=0.05,
        )
    )
    assert not is_substantive(
        make_evidence(
            title="Update",
            content="Short snippet",
            quality_status="SNIPPET_ONLY",
            quality_score=0.38,
        )
    )


def test_selection_caps_single_source_and_single_event_cluster() -> None:
    duplicated = [
        make_evidence(
            title=f"Same event {index}",
            content="Identical event body. " * 30,
            source="Moneycontrol",
            cluster="jio_ipo",
        )
        for index in range(5)
    ]
    policy = SelectionPolicy(max_selected=6, max_per_source=2, max_per_event_cluster=2)
    result = select_evidence(duplicated, policy=policy)

    assert len(result.selected) == 2
    assert result.reasons["source_cap"] == 3
    assert result.stats["event_cluster_count"] == 1


def test_selection_keeps_diverse_sources_and_counts_real_clusters() -> None:
    evidence = [
        make_evidence(
            title=f"Source {index} event {index}",
            content="Substantive body text. " * 30,
            source=f"Publisher {index}",
            cluster=f"cluster-{index}",
        )
        for index in range(4)
    ]
    result = select_evidence(evidence)
    assert len(result.selected) == 4
    assert result.stats["source_diversity"] == 4
    assert result.stats["event_cluster_count"] == 4


def test_site_root_publisher_url_is_not_a_valid_citation() -> None:
    assert is_site_root("https://beta.bseindia.com")
    assert is_site_root("https://www.bseindia.com/")
    assert not is_site_root("https://www.bseindia.com/xml-data/corpfiling/a.pdf")

    item = make_evidence(
        title="Reliance SAST filing",
        content="Filing body. " * 30,
        canonical_url=None,
        metadata={"publisher_url": "https://beta.bseindia.com"},
    )
    _, citations = attach_citations([item])
    citation = citations[0]
    assert citation.citation_status == SITE_ROOT
    assert citation.valid is False
    assert citation.site_root is True
    assert "publisher_url_is_site_root" in citation.validation_errors
    assert citation.citation_domain == "beta.bseindia.com"


def test_publisher_metadata_beats_google_news_discovery_url() -> None:
    item = make_evidence(
        title="Reliance bonds",
        content="Bond sale details. " * 30,
        source="Reuters",
        canonical_url=None,
        metadata={
            "publisher_url": "https://www.reuters.com/markets/deals/reliance-bonds",
            "discovery_url": "https://news.google.com/rss/articles/abc",
        },
    ).model_copy(
        update={"discovery_url": "https://news.google.com/rss/articles/abc"}
    )
    _, citations = attach_citations([item])
    citation = citations[0]
    assert citation.citation_status == VALID
    assert citation.canonical_url == (
        "https://www.reuters.com/markets/deals/reliance-bonds"
    )
    assert citation.citation_type == "publisher_metadata"
    assert citation.discovery_url == "https://news.google.com/rss/articles/abc"


def test_citation_without_publisher_url_is_unresolved_and_reported() -> None:
    item = make_evidence(
        title="Headline only",
        content="Headline only",
        canonical_url=None,
    ).model_copy(update={"discovery_url": "https://news.google.com/rss/articles/x"})
    _, citations = attach_citations([item])
    assert citations[0].citation_status == UNRESOLVED
    report = citation_report(citations)
    assert report["valid"] == 0
    assert report["unresolved"] == 1
    assert report["by_status"][UNRESOLVED] == 1


def test_citation_cap_scales_with_resolvability() -> None:
    no_citations = citation_cap([])
    assert no_citations == (0.20, "no_citations")

    resolved = Citation(
        citation_id="[1]",
        document_id="d",
        chunk_id="c",
        title="T",
        canonical_source="Reuters",
        canonical_url="https://www.reuters.com/a",
        document_type=DocumentType.NEWS,
        excerpt="body",
        citation_status=VALID,
    )
    assert citation_cap([resolved]) == (None, None)

    mixed = [
        resolved,
        *[
            resolved.model_copy(
                update={
                    "citation_id": f"[{index + 2}]",
                    "canonical_url": "",
                    "citation_status": UNRESOLVED,
                }
            )
            for index in range(3)
        ],
    ]
    cap, reason = citation_cap(mixed)
    assert cap == 0.50
    assert reason == "mostly_unresolved_citations"


def test_confidence_caps_apply_for_headline_and_fresh_only_evidence() -> None:
    headline_only = [
        make_evidence(
            title=f"Headline {index}",
            content=f"Headline {index}",
            source=f"Source {index}",
            quality_status="TITLE_ONLY",
            quality_score=0.1,
            cluster=f"cluster-{index}",
        )
        for index in range(4)
    ]
    result = evaluate_evidence(headline_only)
    assert "no_substantive_document" in result.confidence_caps
    assert result.score <= 0.25

    fresh_substantive = [
        make_evidence(
            title=f"Fresh {index}",
            content="Substantive body. " * 30,
            source=f"Publisher {index}",
            corpus_origin="fresh_news",
            cluster=f"cluster-{index}",
        )
        for index in range(3)
    ]
    fresh_result = evaluate_evidence(fresh_substantive)
    assert "no_persistent_evidence" in fresh_result.confidence_caps
    assert fresh_result.score <= 0.60


def test_event_cluster_count_prevents_duplicate_corroboration() -> None:
    duplicate_event = [
        make_evidence(
            title=f"Wire report {index}",
            content="Same event body. " * 30,
            source=f"Wire {index}",
            cluster="single_event",
        )
        for index in range(4)
    ]
    result = evaluate_evidence(duplicate_event)
    assert result.event_cluster_count == 1
    assert "single_event_cluster" in result.confidence_caps
    assert result.score <= 0.45

from datetime import UTC, datetime

from app.domain.schemas.rag import DocumentType, Evidence
from app.services.research.entity import entity_relevance, resolve_company
from app.services.research.evidence_gate import evaluate_evidence


def make_evidence(
    *,
    content: str,
    title: str,
    source: str,
    score: float,
    primary: bool = False,
    tier: int = 3,
    section: str | None = None,
) -> Evidence:
    metadata = {"entity_relevance_score": score}
    if section:
        metadata["research_section"] = section
    return Evidence(
        document_id=f"doc-{title}",
        chunk_id=f"chunk-{title}",
        content=content,
        title=title,
        source=source,
        document_type=DocumentType.FILING,
        retrieval_score=0.9,
        rerank_score=0.9,
        rank=1,
        source_tier=tier,
        source_primary=primary,
        freshness_score=0.9,
        metadata=metadata,
        published_at=datetime.now(UTC),
    )


def test_sparc_identity_resolves_canonical_identifiers():
    identity = resolve_company("SPARC.NS", "Sun Pharma Advanced Research Company Ltd")
    assert identity.canonical_name == "Sun Pharma Advanced Research Company Limited"
    assert identity.nse == "SPARC"
    assert identity.bse == "532872"
    assert identity.isin == "INE232I01014"
    assert "PDP-716" in identity.entity_anchors


def test_toyota_is_hard_rejected_for_sparc():
    identity = resolve_company("SPARC.NS")
    result = entity_relevance(
        identity,
        title="Toyota Motor Corporation",
        content="Toyota Motor Corporation reports vehicle sales and profits.",
        source="Wikipedia",
    )
    assert result.score == 0.0
    assert result.negative_entity_match
    assert result.rejection_reason == "entity_mismatch"




def test_target_symbol_metadata_cannot_admit_unrelated_article():
    identity = resolve_company("SPARC.NS")
    result = entity_relevance(
        identity,
        title="Toyota vehicle production rises",
        content="Toyota reports stronger vehicle sales and production.",
        symbol="SPARC.NS",
        company="Sun Pharma Advanced Research Company Limited",
        source="Yahoo Finance",
    )
    assert result.score == 0.0
    assert result.negative_entity_match


def test_generic_antidepressant_page_without_sparc_anchor_is_rejected():
    identity = resolve_company("SPARC.NS")
    result = entity_relevance(
        identity,
        title="List of investigational antidepressants",
        content="The page discusses antidepressant candidates and mechanisms.",
        source="Wikipedia",
    )
    assert result.score == 0.0
    assert result.rejection_reason == "missing_entity_anchor"


def test_sparc_filing_with_isin_is_high_confidence():
    identity = resolve_company("SPARC.NS")
    result = entity_relevance(
        identity,
        title="Quarterly results",
        content="Sun Pharma Advanced Research Company Limited, ISIN INE232I01014.",
        source="NSE",
    )
    assert result.score == 1.0
    assert result.isin_match


def test_evidence_gate_fails_closed_for_unrelated_evidence():
    evidence = [
        make_evidence(
            content="Toyota Motor Corporation vehicle results.",
            title="Toyota",
            source="Wikipedia",
            score=0.0,
        )
    ]
    result = evaluate_evidence(
        evidence,
        rejected_count=2,
        rejection_reasons={"entity_mismatch": 1, "missing_entity_anchor": 1},
    )
    assert result.status == "NO_EVIDENCE"
    assert not result.passed
    assert "insufficient_company_specific_evidence" in result.reasons
    assert "no_primary_source" in result.reasons


def test_evidence_gate_passes_with_company_specific_diverse_primary_evidence():
    evidence = [
        make_evidence(
            content="SPARC annual results.",
            title="SPARC Annual Report",
            source="NSE",
            score=1.0,
            primary=True,
            tier=1,
            section="fundamentals",
        ),
        make_evidence(
            content="SPARC regulatory disclosure.",
            title="SPARC Filing",
            source="BSE",
            score=0.98,
            primary=True,
            tier=1,
            section="regulatory",
        ),
        make_evidence(
            content="Sun Pharma Advanced Research pipeline update.",
            title="Pipeline Update",
            source="Company IR",
            score=0.96,
            primary=True,
            tier=1,
            section="pipeline",
        ),
    ]
    result = evaluate_evidence(evidence)
    assert result.passed
    assert result.status == "SUFFICIENT_EVIDENCE"
    assert result.company_evidence_count == 3
    assert result.unique_sources == 3
    assert result.primary_sources == 3
    assert set(result.sections_covered) == {"fundamentals", "pipeline", "regulatory"}

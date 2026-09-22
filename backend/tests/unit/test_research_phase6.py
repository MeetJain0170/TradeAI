from datetime import UTC, datetime, timedelta

from app.domain.schemas.rag import DocumentType, Evidence
from app.services.research.evidence_gate import evaluate_evidence
from app.services.research.evidence_quality import decision_relevance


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


def test_current_earnings_are_more_decision_relevant_than_stale_profile() -> None:
    now = datetime.now(UTC)

    earnings = decision_relevance(
        title="Quarterly earnings and guidance",
        content="Revenue growth, profit and management guidance improved.",
        document_type="FILING",
        published_at=now - timedelta(days=2),
    )

    stale = decision_relevance(
        title="Company corporate profile",
        content="Company business profile and history.",
        document_type="COMPANY_PROFILE",
        published_at=now - timedelta(days=1800),
    )

    assert earnings > stale
    assert earnings >= 0.30


def test_evidence_gate_can_pass_with_diverse_current_secondary_sources() -> None:
    evidence = [
        make_evidence(
            content="Reliance quarterly earnings and revenue increased.",
            title="Reliance quarterly earnings",
            source="Reuters",
            score=0.96,
            primary=False,
            tier=2,
            section="fundamentals",
        ),
        make_evidence(
            content="Reliance Industries guidance and cash flow outlook improved.",
            title="Reliance guidance outlook",
            source="Bloomberg",
            score=0.94,
            primary=False,
            tier=2,
            section="fundamentals",
        ),
        make_evidence(
            content="Reliance announces a material business catalyst.",
            title="Reliance catalyst",
            source="CNBC",
            score=0.91,
            primary=False,
            tier=2,
            section="news",
        ),
    ]

    for item in evidence:
        item.decision_relevance_score = 0.75

    result = evaluate_evidence(evidence)

    assert result.passed
    assert "no_primary_source" in result.warnings
    assert "no_primary_source" not in result.reasons
"""Deterministic evidence quality and sufficiency gate for research.

This gate deliberately separates *retrieval success* from *research sufficiency*.
Having documents is not the same as having enough trustworthy, independent,
substantive evidence to support a conclusion. The status vocabulary is:

``NO_EVIDENCE``          nothing entity-relevant was retrieved
``INSUFFICIENT_EVIDENCE`` relevant, but two or more hard requirements failed
``PARTIAL_EVIDENCE``      relevant and close, but exactly one requirement failed
``SUFFICIENT_EVIDENCE``   every hard requirement is met
``STRONG_EVIDENCE``       every requirement met with margin

Thresholds live in :class:`EvidenceGatePolicy` so they can be tuned through
configuration rather than scattered magic numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

NO_EVIDENCE = "NO_EVIDENCE"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
PARTIAL_EVIDENCE = "PARTIAL_EVIDENCE"
SUFFICIENT_EVIDENCE = "SUFFICIENT_EVIDENCE"
STRONG_EVIDENCE = "STRONG_EVIDENCE"

PASSING_STATUSES = frozenset({SUFFICIENT_EVIDENCE, STRONG_EVIDENCE})


@dataclass(frozen=True)
class EvidenceGatePolicy:
    """Tunable sufficiency policy for a research horizon."""

    entity_threshold: float = 0.75
    min_company_evidence: int = 3
    min_unique_sources: int = 2
    min_primary_sources: int = 1
    min_decision_relevance: float = 0.30
    min_content_quality: float = 0.35
    min_substantive_documents: int = 1
    strong_company_evidence: int = 5
    strong_source_diversity: int = 4
    strong_primary_sources: int = 2


@dataclass(frozen=True)
class EvidenceGateResult:
    status: str
    score: float
    company_evidence_count: int
    unique_sources: int
    primary_sources: int
    tier_1_sources: int
    fresh_evidence: int
    decision_relevance_average: float
    persistent_evidence: int = 0
    content_quality_average: float = 0.0
    substantive_documents: int = 0
    event_cluster_count: int = 0
    sections_covered: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    confidence_caps: tuple[str, ...] = ()
    rejected_count: int = 0
    rejection_reasons: dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.status in PASSING_STATUSES


def _section_for(item: Any) -> str | None:
    metadata = getattr(item, "metadata", {}) or {}
    value = metadata.get("research_section") or metadata.get("section")
    if value:
        return str(value).lower()
    document_type = str(getattr(item, "document_type", "")).upper()
    if document_type == "FILING":
        return "regulatory"
    if document_type == "FUNDAMENTAL":
        return "fundamentals"
    if document_type == "COMPANY_PROFILE":
        return "business"
    if document_type == "NEWS":
        return "news"
    return None


def _content_quality(item: Any) -> float | None:
    status = str(getattr(item, "content_quality_status", "UNKNOWN") or "UNKNOWN")
    if status == "UNKNOWN":
        metadata = getattr(item, "metadata", {}) or {}
        if "content_quality_score" not in metadata:
            return None
    return float(getattr(item, "content_quality_score", 0.0) or 0.0)


def evaluate_evidence(
    evidence: list[Any],
    *,
    policy: EvidenceGatePolicy | None = None,
    rejected_count: int = 0,
    rejection_reasons: dict[str, int] | None = None,
) -> EvidenceGateResult:
    policy = policy or EvidenceGatePolicy()
    relevant = [
        item
        for item in evidence
        if float(
            (getattr(item, "metadata", {}) or {}).get("entity_relevance_score", 0.0)
        )
        >= policy.entity_threshold
    ]
    sources = {
        str(
            getattr(item, "canonical_source", None)
            or getattr(item, "source", "")
        )
        .strip()
        .lower()
        for item in relevant
        if str(
            getattr(item, "canonical_source", None) or getattr(item, "source", "")
        ).strip()
    }
    primary = sum(bool(getattr(item, "source_primary", False)) for item in relevant)
    tier_1 = sum(
        1
        for item in relevant
        if (getattr(item, "source_tier", None) or 99) <= 1
    )
    fresh = sum(
        float(getattr(item, "freshness_score", 0.0) or 0.0) >= 0.45
        for item in relevant
    )
    persistent = sum(
        1
        for item in relevant
        if str(getattr(item, "corpus_origin", "persistent") or "persistent")
        == "persistent"
    )
    # Independent events, not retrieved chunks: three articles describing one
    # event are one piece of corroboration, never three.
    event_clusters: set[str] = set()
    for item in relevant:
        metadata = getattr(item, "metadata", {}) or {}
        cluster = getattr(item, "event_cluster_id", None) or metadata.get(
            "event_cluster_id"
        )
        event_clusters.add(
            str(cluster)
            if cluster
            else str(getattr(item, "document_id", "") or getattr(item, "chunk_id", ""))
        )
    event_cluster_count = len(event_clusters)
    decision_values: list[float] = []
    quality_values: list[float] = []
    substantive = 0
    for item in relevant:
        decision = getattr(item, "decision_relevance_score", None)
        metadata = getattr(item, "metadata", {}) or {}
        if decision in (None, 0.0) and "decision_relevance_score" not in metadata:
            decision = 0.5
        decision_values.append(float(decision or 0.0))
        quality = _content_quality(item)
        if quality is not None:
            quality_values.append(quality)
            if str(getattr(item, "content_quality_status", "")) in {
                "SUBSTANTIVE",
                "VERIFIED_SUMMARY",
            }:
                substantive += 1
    decision_average = (
        sum(decision_values) / len(decision_values) if decision_values else 0.0
    )
    quality_average = (
        sum(quality_values) / len(quality_values) if quality_values else 0.0
    )
    sections = tuple(
        sorted({section for item in relevant if (section := _section_for(item))})
    )

    reasons: list[str] = []
    if len(relevant) < policy.min_company_evidence:
        reasons.append("insufficient_company_specific_evidence")
    if len(sources) < policy.min_unique_sources:
        reasons.append("insufficient_source_diversity")
    warnings: list[str] = []
    if primary < policy.min_primary_sources:
        # A primary source is preferred, but a current, diverse set of credible
        # secondary sources can still be sufficient for market research.
        if (
            len(relevant) >= policy.min_company_evidence
            and len(sources) >= policy.min_unique_sources
            and decision_average >= policy.min_decision_relevance
        ):
            warnings.append("no_primary_source")
        else:
            reasons.append("no_primary_source")
    if relevant and decision_average < policy.min_decision_relevance:
        reasons.append("low_decision_relevance")
    if quality_values and quality_average < policy.min_content_quality:
        reasons.append("low_content_quality")
    if quality_values and substantive < policy.min_substantive_documents:
        reasons.append("no_substantive_document")
    if not relevant:
        reasons.append("no_company_specific_evidence")

    if not relevant:
        status = NO_EVIDENCE
    elif len(reasons) >= 2:
        status = INSUFFICIENT_EVIDENCE
    elif len(reasons) == 1:
        status = PARTIAL_EVIDENCE
    elif (
        len(relevant) >= policy.strong_company_evidence
        and len(sources) >= policy.strong_source_diversity
        and primary >= policy.strong_primary_sources
    ):
        status = STRONG_EVIDENCE
    else:
        status = SUFFICIENT_EVIDENCE

    # Confidence must describe evidence quality, not merely the number of
    # retrieved documents.  A large pile of low-relevance headlines must never
    # produce a high confidence value.
    evidence_score = min(1.0, len(relevant) / 6)
    source_score = min(1.0, len(sources) / 4)
    primary_score = min(1.0, primary / 2)
    freshness_score = min(1.0, fresh / max(1, len(relevant)))
    substantive_score = min(1.0, substantive / 2)
    coverage_score = min(
        1.0,
        len(sections) / 5,
    )
    # Geometric coupling prevents one strong dimension from masking a weak one.
    # In particular, decision relevance and content quality jointly constrain
    # evidence confidence.
    paired_quality = (max(0.0, decision_average) * max(0.0, quality_average)) ** 0.5
    score = (
        0.26 * paired_quality
        + 0.18 * evidence_score
        + 0.15 * source_score
        + 0.12 * primary_score
        + 0.08 * freshness_score
        + 0.09 * substantive_score
        + 0.07 * coverage_score
        + 0.05 * persistent / max(1, len(relevant))
    )
    # Hard caps make the displayed confidence truthful when the evidence is
    # semantically weak even if retrieval/source counts are high. Caps are
    # recorded by name so the UI and future agents can explain the ceiling
    # instead of guessing why confidence is low.
    caps: list[str] = []
    if decision_average < 0.15:
        score = min(score, 0.25)
        caps.append("very_low_decision_relevance")
    elif decision_average < 0.25:
        score = min(score, 0.45)
        caps.append("low_decision_relevance")
    if quality_average < 0.25:
        score = min(score, 0.40)
        caps.append("very_low_content_quality")
    if substantive == 0:
        score = min(score, 0.25)
        caps.append("no_substantive_document")
    elif substantive < policy.min_substantive_documents:
        score = min(score, 0.45)
        caps.append("insufficient_substantive_documents")
    if relevant and persistent == 0:
        # Fresh-news-only evidence cannot claim corpus-backed confidence.
        score = min(score, 0.60 if substantive >= 2 else 0.35)
        caps.append("no_persistent_evidence")
    if relevant and event_cluster_count < 2:
        score = min(score, 0.45)
        caps.append("single_event_cluster")

    return EvidenceGateResult(
        status=status,
        score=max(0.0, min(1.0, score)),
        company_evidence_count=len(relevant),
        unique_sources=len(sources),
        primary_sources=primary,
        tier_1_sources=tier_1,
        fresh_evidence=fresh,
        persistent_evidence=persistent,
        content_quality_average=quality_average,
        substantive_documents=substantive,
        event_cluster_count=event_cluster_count,
        decision_relevance_average=decision_average,
        sections_covered=sections,
        reasons=tuple(reasons),
        warnings=tuple(warnings),
        confidence_caps=tuple(caps),
        rejected_count=rejected_count,
        rejection_reasons=dict(rejection_reasons or {}),
    )

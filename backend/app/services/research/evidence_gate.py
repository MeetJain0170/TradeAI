"""Deterministic evidence quality and sufficiency gate for research."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ENTITY_THRESHOLD = 0.75
MIN_COMPANY_EVIDENCE = 3
MIN_UNIQUE_SOURCES = 2
MIN_PRIMARY_SOURCES = 1
MIN_DECISION_RELEVANCE = 0.30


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
    sections_covered: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    rejected_count: int = 0
    rejection_reasons: dict[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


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


def evaluate_evidence(
    evidence: list[Any],
    *,
    rejected_count: int = 0,
    rejection_reasons: dict[str, int] | None = None,
) -> EvidenceGateResult:
    relevant = [
        item
        for item in evidence
        if float(
            (getattr(item, "metadata", {}) or {}).get(
                "entity_relevance_score",
                0.0,
            )
        )
        >= ENTITY_THRESHOLD
    ]
    sources = {
        str(getattr(item, "source", "")).strip().lower()
        for item in relevant
        if str(getattr(item, "source", "")).strip()
    }
    primary = sum(bool(getattr(item, "source_primary", False)) for item in relevant)
    tier_1 = sum(getattr(item, "source_tier", None) == 1 for item in relevant)
    fresh = sum(
        float(getattr(item, "freshness_score", 0.0) or 0.0) >= 0.45
        for item in relevant
    )
    decision_values: list[float] = []
    for item in relevant:
        raw = getattr(item, "decision_relevance_score", None)
        metadata = getattr(item, "metadata", {}) or {}
        if raw in (None, 0.0) and "decision_relevance_score" not in metadata:
            raw = 0.5
        decision_values.append(float(raw or 0.0))
    decision_average = (
        sum(decision_values) / len(decision_values) if decision_values else 0.0
    )
    sections = tuple(
        sorted({section for item in relevant if (section := _section_for(item))})
    )

    reasons: list[str] = []
    if len(relevant) < MIN_COMPANY_EVIDENCE:
        reasons.append("insufficient_company_specific_evidence")
    if len(sources) < MIN_UNIQUE_SOURCES:
        reasons.append("insufficient_source_diversity")
    warnings: list[str] = []
    if primary < MIN_PRIMARY_SOURCES:
        # A primary source is preferred, but a current, diverse set of credible
        # secondary sources can still be sufficient for market research.
        if (
            len(relevant) >= MIN_COMPANY_EVIDENCE
            and len(sources) >= MIN_UNIQUE_SOURCES
            and decision_average >= MIN_DECISION_RELEVANCE
        ):
            warnings.append("no_primary_source")
        else:
            reasons.append("no_primary_source")
    if relevant and decision_average < MIN_DECISION_RELEVANCE:
        reasons.append("low_decision_relevance")
    if not relevant:
        reasons.append("no_company_specific_evidence")

    # Quality score is diagnostic; hard requirements above determine PASS/FAIL.
    evidence_score = min(1.0, len(relevant) / 8)
    source_score = min(1.0, len(sources) / 4)
    primary_score = min(1.0, primary / 2)
    freshness_score = min(1.0, fresh / max(1, len(relevant)))
    score = (
        0.36 * evidence_score
        + 0.23 * source_score
        + 0.18 * primary_score
        + 0.13 * freshness_score
        + 0.10 * decision_average
    )

    return EvidenceGateResult(
        status="PASS" if not reasons else "FAIL",
        score=score,
        company_evidence_count=len(relevant),
        unique_sources=len(sources),
        primary_sources=primary,
        tier_1_sources=tier_1,
        fresh_evidence=fresh,
        decision_relevance_average=decision_average,
        sections_covered=sections,
        reasons=tuple(reasons),
        warnings=tuple(warnings),
        rejected_count=rejected_count,
        rejection_reasons=dict(rejection_reasons or {}),
    )

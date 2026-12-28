"""Deterministic evidence selection, hard eligibility filtering, and candidate accounting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from app.services.research.source_registry import is_discovery_url

SUBSTANTIVE = "SUBSTANTIVE"

_LIFESTYLE_OR_CSR_TERMS = (
    "pilgrimage",
    "parikrama",
    "bhajan",
    "kirtan",
    "aarti",
    "darshan",
    "chhappan bhog",
    "devotees",
    "temple visit",
    "wedding",
    "astrology",
    "horoscope",
    "box office",
)

_FINANCIAL_MATERIALITY_TERMS = (
    "earnings",
    "revenue",
    "ebitda",
    "profit",
    "margin",
    "guidance",
    "capex",
    "dividend",
    "quarter",
    "q1",
    "q2",
    "q3",
    "q4",
    "fy",
    "sebi",
    "debt",
    "cash flow",
    "acquisition",
    "merger",
    "order book",
    "buyback",
    "filing",
    "stake",
)


_MARKET_REPORT_SPAM_TERMS = (
    "global strategic business report",
    "global market report",
    "capitalize on",
    "cagr through 203",
    "cagr by 203",
    "globe newswire",
    "globenewswire",
    "research and markets",
    "researchandmarkets",
    "marketsandmarkets",
    "prnewswire",
    "business wire market report",
)

_ROUTINE_COMPLIANCE_NOISE_TERMS = (
    "general updates",
    "scrutinizers report",
    "scrutinizer report",
    "srutinizers report",
    "intimation of board meeting",
    "closure of trading window",
    "trading window closure",
    "loss of share certificate",
    "duplicate share certificate",
    "newspaper publication",
    "newspaper advertisement",
    "copy of newspaper",
    "postal ballot notice",
    "reconciliation of share capital",
    "certificate under regulation 74",
    "voting results",
    "schedule of meet",
    "analysts/institutional investor meet",
    "con. call updates",
)

_STRATEGIC_GROWTH_TERMS = (
    "acquisition",
    "controlling stake",
    "bagging",
    "receiving of orders",
    "order win",
    "contract award",
    "order book",
    "capex",
    "capacity expansion",
    "new plant",
    "commissioning",
    "joint venture",
    "strategic partnership",
    "expansion plan",
    "guidance",
    "turnaround",
    "new product",
    "export order",
    "revenue growth",
    "margin expansion",
    "quarterly results",
    "financial results",
    "earnings",
    "credit rating",
    "buyback",
    "dividend",
    "demerger",
    "merger",
)


def classify_strategic_tier(item: Any) -> str:
    """Classify an article/filing as STRATEGIC_HIGH, MARKET_SIGNAL, or ROUTINE_NOISE."""
    title = str(getattr(item, "title", "") or "")
    content = str(getattr(item, "content", "") or "")
    lowered = f"{title} {content[:1500]}".lower()
    has_strategic = any(term in lowered for term in _STRATEGIC_GROWTH_TERMS)
    has_routine = any(term in lowered for term in _ROUTINE_COMPLIANCE_NOISE_TERMS)
    if has_strategic:
        return "STRATEGIC_HIGH"
    if has_routine:
        return "ROUTINE_NOISE"
    return "MARKET_SIGNAL"


def classify_evidence_role(item: Any) -> str:
    """Classify an eligible item as ``DECISION`` or ``CONTEXT``.

    Background company profiles (Tier-4 / Wikipedia), paid market-research
    press-release spam (GlobeNewswire / ResearchAndMarkets), routine exchange
    compliance boilerplate (General Updates, Trading Window, Scrutinizer
    reports), and non-material lifestyle articles are kept as context rather
    than primary decision evidence.
    """
    doc_type = str(getattr(item, "document_type", "") or "").upper()
    source = str(getattr(item, "source", "") or "").lower()
    metadata = getattr(item, "metadata", {}) or {}
    tier = int(metadata.get("source_tier", getattr(item, "source_tier", 3)) or 3)
    if doc_type == "COMPANY_PROFILE" or "wikipedia" in source or tier >= 4:
        return "CONTEXT"

    title = str(getattr(item, "title", "") or "")
    content = str(getattr(item, "content", "") or "")
    lowered = f"{title} {content[:2000]}".lower()
    if any(term in lowered for term in _MARKET_REPORT_SPAM_TERMS):
        return "CONTEXT"
    if classify_strategic_tier(item) == "ROUTINE_NOISE":
        return "CONTEXT"
    if any(term in lowered for term in _LIFESTYLE_OR_CSR_TERMS) and not any(
        term in lowered for term in _FINANCIAL_MATERIALITY_TERMS
    ):
        return "CONTEXT"
    return "DECISION"


class CandidateDisposition(StrEnum):
    """Terminal accounting disposition for every retrieved candidate."""

    ACCEPTED = "ACCEPTED"
    REJECTED_WRONG_ENTITY = "REJECTED_WRONG_ENTITY"
    REJECTED_LOW_RELEVANCE = "REJECTED_LOW_RELEVANCE"
    REJECTED_STALE = "REJECTED_STALE"
    REJECTED_LOW_QUALITY = "REJECTED_LOW_QUALITY"
    REJECTED_DUPLICATE = "REJECTED_DUPLICATE"
    REJECTED_INSUFFICIENT_CONTENT = "REJECTED_INSUFFICIENT_CONTENT"
    REJECTED_WRONG_DOCUMENT_TYPE = "REJECTED_WRONG_DOCUMENT_TYPE"
    REJECTED_SOURCE_POLICY = "REJECTED_SOURCE_POLICY"
    REJECTED_EXTRACTION_FAILURE = "REJECTED_EXTRACTION_FAILURE"
    REJECTED_OTHER = "REJECTED_OTHER"


@dataclass
class CandidateAccounting:
    """Enforces ``retrieved == accepted + rejected + pending``."""

    retrieved_candidates: int = 0
    accepted_candidates: int = 0
    rejected_candidates: int = 0
    pending_candidates: int = 0
    dispositions: dict[str, int] = field(default_factory=dict)
    rejection_reasons: dict[str, int] = field(default_factory=dict)

    def record(self, disposition: CandidateDisposition, reason: str | None = None) -> None:
        key = disposition.value
        self.dispositions[key] = self.dispositions.get(key, 0) + 1
        if disposition == CandidateDisposition.ACCEPTED:
            self.accepted_candidates += 1
        else:
            self.rejected_candidates += 1
            reason_key = reason or key.lower()
            self.rejection_reasons[reason_key] = (
                self.rejection_reasons.get(reason_key, 0) + 1
            )

    @property
    def invariant_holds(self) -> bool:
        return (
            self.retrieved_candidates
            == self.accepted_candidates + self.rejected_candidates + self.pending_candidates
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "retrieved_candidates": self.retrieved_candidates,
            "accepted_candidates": self.accepted_candidates,
            "rejected_candidates": self.rejected_candidates,
            "pending_candidates": self.pending_candidates,
            "invariant_holds": self.invariant_holds,
            "dispositions": dict(self.dispositions),
            "rejection_reasons": dict(self.rejection_reasons),
        }


@dataclass(frozen=True, slots=True)
class SelectionPolicy:
    """Tunable, deterministic selection policy (v4 expanded multi-filing capacity)."""

    max_selected: int = 50
    max_context_only: int = 12
    max_per_source: int = 10
    max_per_event_cluster: int = 5
    min_decision_relevance: float = 0.20
    min_content_quality: float = 0.35
    max_document_age_days: int = 7_300


@dataclass(frozen=True, slots=True)
class SelectionResult:
    """Selected evidence plus a fully explained exclusion ledger."""

    selected: list[Any] = field(default_factory=list)
    context_only: list[Any] = field(default_factory=list)
    reasons: dict[str, int] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)
    accounting: dict[str, Any] = field(default_factory=dict)

    @property
    def selected_count(self) -> int:
        return len(self.selected)


def _rank_key(item: Any) -> tuple[float, float, str]:
    """Deterministic ordering: composite score, then decision relevance, then id."""

    score = getattr(item, "final_evidence_score", None)
    if score is None:
        retrieval = float(getattr(item, "retrieval_score", 0.0) or 0.0)
        rerank = getattr(item, "rerank_score", None)
        score = (
            0.4 * retrieval + 0.6 * float(rerank)
            if rerank is not None
            else retrieval
        )
    decision = float(getattr(item, "decision_relevance_score", 0.0) or 0.0)
    identifier = str(getattr(item, "document_id", "") or getattr(item, "chunk_id", ""))
    return (-float(score), -decision, identifier)


def _is_verified_rss_journalism(item: Any) -> bool:
    """True when an RSS/Google-News item comes from a real named publisher with a substantive headline."""
    src = str(getattr(item, "canonical_source", None) or getattr(item, "source", "") or "").strip().lower()
    if not src or src in {"unknown", "google news", "google news rss", "google"}:
        return False
    title = str(getattr(item, "title", "") or "").strip()
    if len(title) < 25:
        return False
    metadata = getattr(item, "metadata", {}) or {}
    ent = metadata.get("entity_relevance_score")
    if ent is not None and float(ent) < 0.75:
        return False
    provider = str(metadata.get("provider", "") or "").lower()
    src_url = str(getattr(item, "source_url", "") or "")
    return provider in {"google_news_rss", "rss", "publisher_rss", "gdelt", "yahoo_news"} or is_discovery_url(src_url)


def is_substantive(item: Any, policy: SelectionPolicy | None = None) -> bool:
    """Whether a document carries enough inspectable content to be evidence."""

    policy = policy or SelectionPolicy()
    status = str(
        getattr(item, "content_quality_status", "UNKNOWN") or "UNKNOWN"
    )
    quality = float(getattr(item, "content_quality_score", 0.0) or 0.0)
    metadata = getattr(item, "metadata", {}) or {}
    extraction_status = str(metadata.get("extraction_status", "") or "").upper()
    if _is_verified_rss_journalism(item) and status.upper() in {
        SUBSTANTIVE,
        "VERIFIED_SUMMARY",
        "SNIPPET_ONLY",
        "TITLE_ONLY",
    }:
        return True
    if status.upper() not in {SUBSTANTIVE, "VERIFIED_SUMMARY"}:
        return False
    return not (
        quality < policy.min_content_quality
        and extraction_status != "EXTRACTED"
    )


def non_substantive_reason(item: Any) -> str:
    """Machine-readable reason a document is context-only."""

    status = str(
        getattr(item, "content_quality_status", "UNKNOWN") or "UNKNOWN"
    ).upper()
    if status == "TITLE_ONLY":
        return "headline_only"
    if status == "NAVIGATION_ONLY":
        return "navigation_or_search_page"
    if status == "SNIPPET_ONLY":
        return "snippet_only"
    if status == "TRUNCATED":
        return "truncated_content"
    if status == "UNKNOWN":
        return "unassessed_content"
    return "below_substantive_quality"


def _source_key(item: Any) -> str:
    return str(
        getattr(item, "canonical_source", None)
        or getattr(item, "source", "")
        or "unknown"
    ).strip().lower()


def _event_key(item: Any) -> str:
    metadata = getattr(item, "metadata", {}) or {}
    cluster = getattr(item, "event_cluster_id", None) or metadata.get(
        "event_cluster_id"
    )
    if cluster:
        return str(cluster)
    return str(getattr(item, "document_id", "") or getattr(item, "chunk_id", ""))


def _is_stale(item: Any, max_age_days: int) -> bool:
    published_at = getattr(item, "published_at", None)
    if published_at is None:
        return False
    try:
        dt = (
            datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            if isinstance(published_at, str)
            else published_at
        )
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        age_days = (datetime.now(UTC) - dt.astimezone(UTC)).total_seconds() / 86400
        return age_days > max_age_days
    except (TypeError, ValueError, AttributeError):
        return False


def check_hard_eligibility(
    item: Any,
    *,
    policy: SelectionPolicy | None = None,
) -> tuple[bool, CandidateDisposition, str | None]:
    """Deterministic hard eligibility filter run BEFORE rerank/ranking.

    A high reranker score can never rescue wrong-company, directory, stale,
    navigation-heavy, or disallowed-source documents.
    """
    policy = policy or SelectionPolicy()
    metadata = getattr(item, "metadata", {}) or {}

    if metadata.get("is_directory_or_list"):
        return (
            False,
            CandidateDisposition.REJECTED_WRONG_DOCUMENT_TYPE,
            "directory_or_multi_entity_list",
        )

    rejection_reason = metadata.get("entity_rejection_reason")
    if rejection_reason == "non_financial_product_document":
        return (
            False,
            CandidateDisposition.REJECTED_WRONG_DOCUMENT_TYPE,
            "non_financial_product_document",
        )
    if metadata.get("document_category") == "entity_discovery":
        return (
            False,
            CandidateDisposition.REJECTED_WRONG_DOCUMENT_TYPE,
            "entity_discovery_only",
        )
    if metadata.get("entity_relevance_score") is not None and float(
        metadata.get("entity_relevance_score", 0.0)
    ) < 0.75:
        return (
            False,
            CandidateDisposition.REJECTED_WRONG_ENTITY,
            str(rejection_reason or "entity_mismatch"),
        )

    if _is_stale(item, policy.max_document_age_days):
        return False, CandidateDisposition.REJECTED_STALE, "stale_document"

    canonical_url = getattr(item, "canonical_url", None)
    source_url = getattr(item, "source_url", None)
    verified_rss = _is_verified_rss_journalism(item)
    if canonical_url and is_discovery_url(str(canonical_url)) and not verified_rss:
        return (
            False,
            CandidateDisposition.REJECTED_SOURCE_POLICY,
            "discovery_url_not_allowed",
        )
    if (
        not canonical_url
        and source_url
        and is_discovery_url(str(source_url))
        and str(getattr(item, "content_quality_status", "")) != SUBSTANTIVE
        and not verified_rss
    ):
        return (
            False,
            CandidateDisposition.REJECTED_INSUFFICIENT_CONTENT,
            "unresolved_discovery_snippet",
        )

    return True, CandidateDisposition.ACCEPTED, None


def select_evidence(
    evidence: list[Any],
    *,
    policy: SelectionPolicy | None = None,
    pre_rejected_dispositions: dict[str, int] | None = None,
) -> SelectionResult:
    """Split entity-valid evidence into selected evidence and context only."""

    policy = policy or SelectionPolicy()
    accounting = CandidateAccounting(retrieved_candidates=len(evidence))
    reasons: dict[str, int] = {}
    substantive: list[Any] = []
    context_candidates: list[Any] = []

    for item in evidence:
        eligible, disposition, reason = check_hard_eligibility(item, policy=policy)
        if not eligible:
            reason_key = reason or disposition.value.lower()
            reasons[reason_key] = reasons.get(reason_key, 0) + 1
            accounting.record(disposition, reason_key)
            continue

        role = classify_evidence_role(item)
        item_meta = getattr(item, "metadata", None)
        if isinstance(item_meta, dict):
            item_meta["evidence_role"] = role

        if role == "CONTEXT":
            context_candidates.append(item)
            reasons["context_only_background"] = reasons.get(
                "context_only_background", 0
            ) + 1
            accounting.record(
                CandidateDisposition.REJECTED_LOW_RELEVANCE,
                "context_only_background",
            )
            continue

        if is_substantive(item, policy):
            substantive.append(item)
        else:
            context_candidates.append(item)
            non_sub_reason = non_substantive_reason(item)
            reasons[non_sub_reason] = reasons.get(non_sub_reason, 0) + 1
            if non_sub_reason in {"navigation_or_search_page", "truncated_content"}:
                accounting.record(
                    CandidateDisposition.REJECTED_LOW_QUALITY,
                    non_sub_reason,
                )
            else:
                accounting.record(
                    CandidateDisposition.REJECTED_INSUFFICIENT_CONTENT,
                    non_sub_reason,
                )

    ordered = sorted(substantive, key=_rank_key)
    selected: list[Any] = []
    per_source: dict[str, int] = {}
    per_event: dict[str, int] = {}
    # Source-diversity guard: when multiple independent publishers exist, prevent
    # any single feed (e.g. NSE India alone) from monopolizing >45% of evidence.
    distinct_available_sources = len({_source_key(item) for item in ordered})
    effective_source_cap = (
        min(policy.max_per_source, max(4, int(len(ordered) * 0.45)))
        if distinct_available_sources >= 3
        else policy.max_per_source
    )
    for item in ordered:
        if len(selected) >= policy.max_selected:
            reasons["selection_limit_reached"] = reasons.get(
                "selection_limit_reached", 0
            ) + 1
            accounting.record(
                CandidateDisposition.REJECTED_OTHER,
                "selection_limit_reached",
            )
            continue
        decision = float(getattr(item, "decision_relevance_score", 0.0) or 0.0)
        if decision < policy.min_decision_relevance:
            reasons["below_decision_relevance_floor"] = reasons.get(
                "below_decision_relevance_floor", 0
            ) + 1
            accounting.record(
                CandidateDisposition.REJECTED_LOW_RELEVANCE,
                "below_decision_relevance_floor",
            )
            continue
        source = _source_key(item)
        event = _event_key(item)
        if per_source.get(source, 0) >= effective_source_cap:
            reasons["source_cap"] = reasons.get("source_cap", 0) + 1
            accounting.record(CandidateDisposition.REJECTED_DUPLICATE, "source_cap")
            continue
        if per_event.get(event, 0) >= policy.max_per_event_cluster:
            reasons["event_cluster_duplicate"] = reasons.get(
                "event_cluster_duplicate", 0
            ) + 1
            accounting.record(
                CandidateDisposition.REJECTED_DUPLICATE,
                "event_cluster_duplicate",
            )
            continue
        per_source[source] = per_source.get(source, 0) + 1
        per_event[event] = per_event.get(event, 0) + 1
        selected.append(item)
        accounting.record(CandidateDisposition.ACCEPTED)

    if pre_rejected_dispositions:
        for disp_key, count in pre_rejected_dispositions.items():
            accounting.retrieved_candidates += int(count)
            accounting.rejected_candidates += int(count)
            accounting.dispositions[disp_key] = (
                accounting.dispositions.get(disp_key, 0) + int(count)
            )

    context_only = sorted(context_candidates, key=_rank_key)[: policy.max_context_only]

    persistent = sum(
        1
        for item in selected
        if str(getattr(item, "corpus_origin", "persistent") or "persistent")
        == "persistent"
    )
    stats: dict[str, Any] = {
        "input_count": len(evidence),
        "substantive_count": len(substantive),
        "selected_count": len(selected),
        "context_only_count": len(context_only),
        "excluded_non_substantive": len(context_candidates),
        "persistent_selected": persistent,
        "fresh_selected": len(selected) - persistent,
        "source_diversity": len({_source_key(item) for item in selected}),
        "event_cluster_count": len({_event_key(item) for item in selected}),
        "decision_relevance_average": (
            sum(
                float(getattr(item, "decision_relevance_score", 0.0) or 0.0)
                for item in selected
            )
            / len(selected)
            if selected
            else 0.0
        ),
    }
    return SelectionResult(
        selected=selected,
        context_only=context_only,
        reasons=reasons,
        stats=stats,
        accounting=accounting.to_dict(),
    )

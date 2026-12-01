"""Citation construction and deterministic claim/provenance validation."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from app.domain.schemas.rag import Citation, Evidence
from app.domain.schemas.research import ResearchClaim
from app.services.research.source_registry import is_discovery_url, source_category

_EXCERPT_CHARACTERS = 400

VALID = "VALID"
SITE_ROOT = "SITE_ROOT"
UNRESOLVED = "UNRESOLVED"
INVALID = "INVALID"

#: Only ``VALID`` citations count as resolved publisher citations.
RESOLVED_STATUSES = frozenset({VALID})

_OPINION_PATTERNS = re.compile(
    r"\b(target price|price target|brokerage|analyst|initiates|maintains buy|"
    r"maintains sell|outperform|underperform|upgrade[sd]? to)\b",
    re.IGNORECASE,
)


def _excerpt(content: str) -> str:
    text = " ".join((content or "").split())
    if len(text) <= _EXCERPT_CHARACTERS:
        return text
    return f"{text[:_EXCERPT_CHARACTERS].rstrip()}…"


def citation_domain(url: str) -> str | None:
    """Return the normalised host of a citation URL."""

    if not url:
        return None
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host or None


def is_site_root(url: str) -> bool:
    """Whether a URL points at a publisher homepage/section root."""

    if not url:
        return False
    parsed = urlparse(url)
    path = (parsed.path or "").strip("/")
    return not path


def citation_cap(citations: list[Citation]) -> tuple[float | None, str | None]:
    """Confidence cap implied by citation resolvability."""

    if not citations:
        return 0.20, "no_citations"
    valid = sum(1 for item in citations if item.citation_status == VALID)
    if valid == 0:
        return 0.30, "no_resolved_citation"
    if valid / len(citations) < 0.5:
        return 0.50, "mostly_unresolved_citations"
    return None, None


def _resolve_citation_url(
    item: Evidence,
) -> tuple[str | None, str]:
    """Pick the best publisher URL and label how it was obtained."""

    metadata = item.metadata or {}
    candidates: tuple[tuple[str, str], ...] = (
        (str(item.canonical_url or ""), "canonical"),
        (str(metadata.get("publisher_url") or ""), "publisher_metadata"),
        (str(metadata.get("canonical_url") or ""), "publisher_metadata"),
        (str(item.source_url or ""), "source_url"),
    )
    for url, origin in candidates:
        if url and not is_discovery_url(url):
            return url, origin
    return None, "none"


def validate_citation(citation: Citation) -> Citation:
    """Return the citation with an explicit status, domain and reasons."""

    display_errors: list[str] = []
    if not citation.canonical_source.strip():
        display_errors.append("missing_source")
    if not citation.title.strip():
        display_errors.append("missing_title")
    if not citation.excerpt.strip():
        display_errors.append("missing_excerpt")
    if not citation.document_id:
        display_errors.append("missing_document_id")
    if not citation.chunk_id:
        display_errors.append("missing_chunk_id")

    errors: list[str] = []
    domain = citation_domain(citation.canonical_url)
    root = is_site_root(citation.canonical_url)
    if not citation.canonical_url:
        status = UNRESOLVED
        errors.append("missing_canonical_url")
    elif is_discovery_url(citation.canonical_url):
        status = INVALID
        errors.append("discovery_url_is_not_a_citation")
    elif root:
        status = SITE_ROOT
        errors.append("publisher_url_is_site_root")
    else:
        status = VALID
    if display_errors:
        status = INVALID
        errors.extend(display_errors)
    return citation.model_copy(
        update={
            "valid": status == VALID,
            "validation_errors": errors,
            "citation_status": status,
            "citation_domain": domain,
            "site_root": root,
        }
    )


def attach_citations(
    evidence: list[Evidence],
) -> tuple[list[Evidence], list[Citation]]:
    """Assign stable ``[n]`` citation ids and build validated citations."""

    cited: list[Evidence] = []
    citations: list[Citation] = []
    for index, item in enumerate(evidence, start=1):
        citation_id = f"[{index}]"
        metadata = item.metadata or {}
        canonical_url, citation_type = _resolve_citation_url(item)
        citation = validate_citation(
            Citation(
                citation_id=citation_id,
                document_id=item.document_id,
                chunk_id=item.chunk_id,
                title=item.title,
                canonical_source=(
                    item.canonical_source
                    or (
                        str(metadata.get("canonical_source"))
                        if metadata.get("canonical_source")
                        else None
                    )
                    or item.source
                    or "Unknown source"
                ),
                canonical_url=str(canonical_url or ""),
                discovery_url=item.discovery_url,
                published_at=item.published_at,
                document_type=item.document_type,
                source_tier=item.source_tier,
                primary=item.source_primary,
                excerpt=_excerpt(item.content),
                content_hash=item.content_hash,
                citation_type=citation_type,
            )
        )
        citations.append(citation)
        cited.append(
            item.model_copy(
                update={
                    "citation_id": citation_id,
                    "canonical_url": str(canonical_url) if canonical_url else None,
                    "citation_status": citation.citation_status,
                    "citation_domain": citation.citation_domain,
                    "citation_type": citation.citation_type,
                }
            )
        )
    return cited, citations


def validate_claims(
    raw_claims: Any,
    evidence: list[Evidence],
    citations: list[Citation],
    *,
    evidence_refs: dict[str, Evidence] | None = None,
) -> tuple[list[ResearchClaim], dict[str, int]]:
    """Deterministically validate LLM claims against EvidencePack and citations.

    Rejects claims that invent citation IDs, cite non-existent evidence, or
    upgrade missing data into verified facts; preserves analyst attribution.
    """
    stats = {
        "submitted": len(raw_claims) if isinstance(raw_claims, list) else 0,
        "accepted": 0,
        "rejected_ungrounded": 0,
        "rejected_invalid_citation": 0,
    }
    if not isinstance(raw_claims, list) or not evidence:
        return [], stats

    refs = evidence_refs or {
        f"E{index + 1:02d}": item for index, item in enumerate(evidence)
    }
    citation_by_id = {c.citation_id: c for c in citations}
    evidence_by_key: dict[str, Evidence] = {}
    for label, item in refs.items():
        evidence_by_key[label] = item
        evidence_by_key[item.document_id] = item
        evidence_by_key[item.chunk_id] = item
        if item.citation_id:
            evidence_by_key[item.citation_id] = item

    validated: list[ResearchClaim] = []
    for raw_claim in raw_claims:
        if not isinstance(raw_claim, dict):
            stats["rejected_ungrounded"] += 1
            continue
        claim_text = str(raw_claim.get("claim") or "").strip()
        if not claim_text:
            stats["rejected_ungrounded"] += 1
            continue

        raw_ids = raw_claim.get("evidence_ids") or []
        if not isinstance(raw_ids, list):
            stats["rejected_invalid_citation"] += 1
            continue

        mapped_ids: list[str] = []
        backing_items: list[Evidence] = []
        for raw_id in raw_ids:
            key = str(raw_id).strip()
            found_item = evidence_by_key.get(key)
            if found_item is None:
                continue
            cid = found_item.citation_id or key
            if cid in citation_by_id or found_item in evidence:
                if cid not in mapped_ids:
                    mapped_ids.append(cid)
                backing_items.append(found_item)

        if not mapped_ids:
            stats["rejected_invalid_citation"] += 1
            continue

        claim_type = str(raw_claim.get("claim_type") or "factual")
        attribution = (
            str(raw_claim.get("attribution")).strip()
            if raw_claim.get("attribution")
            else None
        )
        limitations = [
            str(item) for item in (raw_claim.get("limitations") or []) if str(item).strip()
        ]

        # Enforce opinion attribution when claim or backing source is broker/analyst commentary.
        first_source = backing_items[0]
        src_cat = source_category(
            first_source.canonical_source or first_source.source,
            first_source.canonical_url,
            title=first_source.title,
            content=first_source.content,
        )
        if src_cat == "analyst_opinion" or _OPINION_PATTERNS.search(claim_text):
            claim_type = "analyst_opinion"
            attribution = attribution or (
                first_source.canonical_source or first_source.source
            )
            if "Attributed to named analyst/broker commentary; not an audited company fact." not in limitations:
                limitations.append(
                    "Attributed to named analyst/broker commentary; not an audited company fact."
                )

        unresolved_cids = [
            cid
            for cid in mapped_ids
            if cid in citation_by_id and not citation_by_id[cid].valid
        ]
        if unresolved_cids and "Publisher article URL unresolved." not in limitations:
            limitations.append("Publisher article URL unresolved.")

        try:
            confidence_val = float(raw_claim.get("confidence", 0.7 if not unresolved_cids else 0.4))
        except (TypeError, ValueError):
            confidence_val = 0.5
        confidence_val = max(0.0, min(1.0, confidence_val))

        validated.append(
            ResearchClaim(
                claim=claim_text,
                claim_type=claim_type,
                evidence_ids=mapped_ids,
                importance=str(raw_claim.get("importance") or "normal"),
                confidence=confidence_val,
                direction=(
                    str(raw_claim["direction"])
                    if raw_claim.get("direction") is not None
                    else None
                ),
                attribution=attribution,
                limitations=limitations,
            )
        )
        stats["accepted"] += 1

    return validated, stats


def citation_for_evidence_ids(
    citations: list[Citation],
    evidence_ids: list[str],
) -> list[str]:
    """Map a claim's evidence ids onto presentable citation ids."""

    by_id: dict[str, str] = {}
    for citation in citations:
        by_id[citation.document_id] = citation.citation_id
        by_id[citation.chunk_id] = citation.citation_id
    return [
        by_id[value]
        for value in evidence_ids
        if value in by_id
    ]


def citation_report(citations: list[Citation]) -> dict[str, Any]:
    """Summarize citation resolvability for diagnostics and API responses."""

    by_status: dict[str, int] = {}
    for item in citations:
        by_status[item.citation_status] = by_status.get(item.citation_status, 0) + 1
    valid = by_status.get(VALID, 0)
    invalid_reasons: dict[str, int] = {}
    for item in citations:
        for reason in item.validation_errors:
            invalid_reasons[reason] = invalid_reasons.get(reason, 0) + 1
    return {
        "total": len(citations),
        "valid": valid,
        "invalid": len(citations) - valid,
        "resolved": valid,
        "unresolved": len(citations) - valid,
        "site_root": by_status.get(SITE_ROOT, 0),
        "by_status": by_status,
        "invalid_reasons": invalid_reasons,
        "domains": sorted(
            {item.citation_domain for item in citations if item.citation_domain}
        ),
    }

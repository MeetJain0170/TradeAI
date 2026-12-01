"""Deterministic evidence quality helpers for financial research."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

_HIGH_VALUE_TERMS = (
    "earnings", "results", "guidance", "revenue", "profit", "cash flow",
    "debt", "acquisition", "merger", "order", "contract", "approval",
    "regulatory", "sebi", "rbi", "fda", "litigation", "promoter",
    "fii", "dii", "shareholding", "buyback", "dividend", "fundraise",
    "capital", "clinical", "trial", "product", "capacity", "outlook",
    "forecast", "insider", "material",
)
_LOW_VALUE_TERMS = ("2015", "2016", "2017", "2018", "2019", "2020", "2021")
_NAVIGATION_TERMS = (
    "sign in",
    "subscribe",
    "cookie",
    "privacy policy",
    "all rights reserved",
    "search results",
    "related stories",
    "read more",
    "menu",
    "advertisement",
    "terms of use",
)
_DISCOVERY_DOMAINS = {"news.google.com", "google.com"}


@dataclass(frozen=True, slots=True)
class ContentQualityPolicy:
    """Tunable thresholds for substantive financial-document detection."""

    minimum_substantive_characters: int = 320
    complete_document_characters: int = 1_500
    minimum_information_density: float = 0.32


@dataclass(frozen=True, slots=True)
class ContentQuality:
    """Explainable quality assessment for one retrieved document."""

    score: float
    status: str
    is_substantive: bool
    length_score: float
    title_overlap: float
    information_density: float
    extraction_completeness: float
    structured_document_score: float
    boilerplate_ratio: float = 0.0
    substantive_text_ratio: float = 1.0
    reasons: tuple[str, ...] = ()


def _normalise_words(value: str) -> list[str]:
    return re.findall(r"[a-z0-9]{2,}", value.lower())


def _discovery_url(value: str | None) -> bool:
    if not value:
        return False
    host = urlparse(value).netloc.lower().removeprefix("www.")
    return host in _DISCOVERY_DOMAINS or host.endswith(".google.com")


def assess_content_quality(
    *,
    title: str,
    content: str,
    document_type: str,
    source: str | None = None,
    canonical_url: str | None = None,
    discovery_url: str | None = None,
    extraction_status: str | None = None,
    boilerplate_ratio: float | None = None,
    published_at: datetime | str | None = None,
    policy: ContentQualityPolicy | None = None,
) -> ContentQuality:
    """Score whether content is substantive enough to support research."""
    del source
    policy = policy or ContentQualityPolicy()
    clean_title = " ".join(title.split())
    clean_content = " ".join(content.split())
    title_words = set(_normalise_words(clean_title))
    content_words = _normalise_words(clean_content)
    content_word_set = set(content_words)
    content_chars = len(clean_content)
    title_overlap = (
        len(title_words & content_word_set) / max(1, len(title_words))
        if title_words
        else 0.0
    )
    information_density = len(content_word_set) / max(1, len(content_words))
    length_score = min(1.0, content_chars / policy.complete_document_characters)
    text = clean_content.lower()
    navigation_hits = sum(term in text for term in _NAVIGATION_TERMS)
    computed_boilerplate = (
        float(boilerplate_ratio)
        if boilerplate_ratio is not None
        else min(1.0, navigation_hits * 0.12)
    )
    substantive_text_ratio = max(0.0, min(1.0, 1.0 - computed_boilerplate))

    truncated = clean_content.endswith("...") or clean_content.endswith("…")
    title_only = (
        not clean_content
        or clean_content.lower() == clean_title.lower()
        or (
            content_chars <= max(policy.minimum_substantive_characters // 2, 160)
            and title_overlap >= 0.85
        )
    )
    snippet_only = (
        not title_only
        and content_chars < policy.minimum_substantive_characters
    )
    navigation_only = (
        (navigation_hits >= 2 and information_density < (policy.minimum_information_density + 0.08))
        or computed_boilerplate >= 0.65
    )
    structured_types = {"FILING", "FUNDAMENTAL", "EVENT", "RESEARCH"}
    structured = 1.0 if document_type.upper() in structured_types else 0.45
    extraction_completeness = 1.0
    reasons: list[str] = []
    verified_summary = (
        not title_only
        and not navigation_only
        and not truncated
        and snippet_only
        and bool(canonical_url)
        and not _discovery_url(canonical_url)
        and content_chars >= 120
        and (
            document_type.upper() in structured_types
            or published_at is not None
        )
    )
    if title_only:
        extraction_completeness = 0.05
        reasons.append("title_only")
    elif verified_summary:
        extraction_completeness = 0.72
        reasons.append("verified_publisher_summary")
    elif snippet_only:
        extraction_completeness = 0.35
        reasons.append("snippet_only")
    if truncated:
        extraction_completeness = min(extraction_completeness, 0.45)
        reasons.append("truncated")
    if navigation_only:
        extraction_completeness = 0.05
        reasons.append("navigation_or_search_page")
    if information_density < policy.minimum_information_density:
        reasons.append("low_information_density")
    if (
        str(extraction_status or "").upper() == "EXTRACTED"
        and not title_only
        and not navigation_only
    ):
        extraction_completeness = 1.0
        if truncated:
            truncated = False
            reasons = [reason for reason in reasons if reason != "truncated"]
        reasons.append("extracted_body")

    metadata_bonus = 1.0 if (canonical_url and published_at) else 0.7 if canonical_url else 0.35
    score = (
        0.28 * length_score
        + 0.18 * min(1.0, information_density / 0.60)
        + 0.20 * extraction_completeness
        + 0.14 * structured
        + 0.10 * substantive_text_ratio
        + 0.10 * metadata_bonus
    )
    if _discovery_url(discovery_url) and not canonical_url:
        score = min(score, 0.25)
        reasons.append("discovery_url_only")
    if title_only:
        score = min(score, 0.15)
    elif verified_summary:
        score = max(score, 0.54)
        score = min(score, 0.72)
    elif snippet_only:
        score = min(score, 0.38)
    if navigation_only:
        score = min(score, 0.10)

    score = max(0.0, min(1.0, score))
    status = (
        "TITLE_ONLY"
        if title_only
        else "NAVIGATION_ONLY"
        if navigation_only
        else "VERIFIED_SUMMARY"
        if verified_summary
        else "SNIPPET_ONLY"
        if snippet_only
        else "TRUNCATED"
        if truncated
        else "SUBSTANTIVE"
    )
    return ContentQuality(
        score=score,
        status=status,
        is_substantive=(
            (
                status == "SUBSTANTIVE"
                and score >= 0.50
                and content_chars >= policy.minimum_substantive_characters
            )
            or (status == "VERIFIED_SUMMARY" and score >= 0.50)
        ),
        length_score=length_score,
        title_overlap=title_overlap,
        information_density=information_density,
        extraction_completeness=extraction_completeness,
        structured_document_score=structured,
        boilerplate_ratio=computed_boilerplate,
        substantive_text_ratio=substantive_text_ratio,
        reasons=tuple(dict.fromkeys(reasons)),
    )


def decision_relevance(
    *,
    title: str,
    content: str,
    document_type: str,
    published_at: datetime | str | None,
    horizon: str = "medium",
    content_quality_score: float | None = None,
    question: str | None = None,
) -> float:
    """Score whether an item can materially change a trading thesis."""
    text = f"{title} {content}".lower()
    term_hits = sum(1 for term in _HIGH_VALUE_TERMS if term in text)
    score = min(1.0, 0.20 + 0.08 * min(term_hits, 6))

    if question:
        q_terms = {
            w for w in re.findall(r"[a-z0-9]{4,}", question.lower())
            if w not in {"what", "when", "should", "invest", "stock", "company", "analysis"}
        }
        if q_terms:
            c_terms = set(re.findall(r"[a-z0-9]{4,}", text))
            q_overlap = len(q_terms & c_terms) / len(q_terms)
            score = min(1.0, score + 0.12 * q_overlap)

    if document_type.upper() in {"FILING", "FUNDAMENTAL", "EVENT"}:
        score += 0.15
    elif document_type.upper() == "COMPANY_PROFILE":
        score -= 0.10

    if any(term in text for term in _LOW_VALUE_TERMS):
        score -= 0.25

    if published_at is not None:
        try:
            if isinstance(published_at, str):
                date = datetime.fromisoformat(
                    published_at.replace("Z", "+00:00")
                )
            elif isinstance(published_at, datetime):
                date = published_at
            else:
                date = None

            if date is not None:
                if date.tzinfo is None:
                    date = date.replace(tzinfo=UTC)

                age_days = max(
                    0.0,
                    (
                        datetime.now(UTC) - date.astimezone(UTC)
                    ).total_seconds()
                    / 86400,
                )

                decay = {
                    "short": 45.0,
                    "medium": 120.0,
                    "long": 365.0,
                }.get(horizon, 120.0)

                score *= 0.5 ** (age_days / decay)

        except (TypeError, ValueError, AttributeError):
            pass
    if content_quality_score is not None:
        quality = max(0.0, min(1.0, float(content_quality_score)))
        score *= 0.45 + 0.55 * quality
    return max(0.0, min(1.0, score))


def evidence_terms(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]{4,}", text.lower())
        if token not in {"that", "this", "with", "from", "company", "stock", "shares"}
    }


def contradiction_pairs(items: list[dict[str, Any]]) -> list[str]:
    """Detect broad opposing evidence themes without using an LLM."""
    text = " ".join(
        str(item.get("content", "")) for item in items
    ).lower()
    positive = any(term in text for term in ("growth", "profit", "approval", "upgrade"))
    negative = any(
        term in text for term in ("loss", "decline", "downgrade", "penalty", "warning")
    )
    return (
        ["Evidence contains materially opposing positive and negative themes."]
        if positive and negative
        else []
    )

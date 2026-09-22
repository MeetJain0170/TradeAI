"""Deterministic evidence quality helpers for financial research."""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

_HIGH_VALUE_TERMS = (
    "earnings", "results", "guidance", "revenue", "profit", "cash flow",
    "debt", "acquisition", "merger", "order", "contract", "approval",
    "regulatory", "sebi", "rbi", "fda", "litigation", "promoter",
    "fii", "dii", "shareholding", "buyback", "dividend", "fundraise",
    "capital", "clinical", "trial", "product", "capacity", "outlook",
    "forecast", "insider", "material",
)
_LOW_VALUE_TERMS = ("2015", "2016", "2017", "2018", "2019", "2020", "2021")


def decision_relevance(
    *,
    title: str,
    content: str,
    document_type: str,
    published_at: datetime | str | None,
    horizon: str = "medium",
) -> float:
    """Score whether an item can materially change a trading thesis.

    This is intentionally explainable and independent of the LLM.
    """
    text = f"{title} {content}".lower()
    term_hits = sum(1 for term in _HIGH_VALUE_TERMS if term in text)
    score = min(1.0, 0.20 + 0.08 * min(term_hits, 6))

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
            # Invalid publication timestamps must not break retrieval.
            pass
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

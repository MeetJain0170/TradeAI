"""Deterministic financial-news sentiment and event intelligence.

This is deliberately local and dependency-light. It is substantially more
finance-aware than a generic positive/negative word counter and exposes enough
metadata for an optional FinBERT-class model to replace the scorer later.
"""

from __future__ import annotations

import re
from statistics import mean

from app.domain.schemas.research import NewsArticle, SentimentSummary

POSITIVE_TERMS: dict[str, float] = {
    "beat": 0.8,
    "beats": 0.8,
    "growth": 0.35,
    "strong": 0.45,
    "surge": 0.8,
    "gain": 0.5,
    "gains": 0.5,
    "profit": 0.35,
    "profits": 0.35,
    "upgrade": 0.85,
    "upgraded": 0.85,
    "bullish": 0.8,
    "record": 0.75,
    "positive": 0.55,
    "expansion": 0.55,
    "outperform": 0.7,
    "outperformed": 0.7,
    "optimistic": 0.55,
    "rise": 0.45,
    "rises": 0.45,
    "rising": 0.45,
    "approval": 0.65,
    "approved": 0.65,
    "order": 0.45,
    "contract": 0.5,
    "recovery": 0.45,
    "repaid": 0.6,
    "repayment": 0.5,
    "cashflow": 0.2,
}
NEGATIVE_TERMS: dict[str, float] = {
    "loss": -0.7,
    "losses": -0.7,
    "fall": -0.5,
    "falls": -0.5,
    "falling": -0.5,
    "drop": -0.55,
    "drops": -0.55,
    "decline": -0.55,
    "declined": -0.55,
    "weak": -0.45,
    "downgrade": -0.9,
    "downgraded": -0.9,
    "bearish": -0.8,
    "negative": -0.55,
    "fraud": -1.0,
    "probe": -0.8,
    "lawsuit": -0.8,
    "risk": -0.25,
    "risks": -0.25,
    "cut": -0.5,
    "cuts": -0.5,
    "warning": -0.7,
    "default": -1.0,
    "defaulted": -1.0,
    "suspended": -1.0,
    "suspension": -1.0,
    "penalty": -0.8,
    "investigation": -0.8,
    "insolvency": -1.0,
    "bankruptcy": -1.0,
    "pledge": -0.45,
    "pledged": -0.45,
    "debt": -0.25,
    "litigation": -0.75,
    "shutdown": -0.8,
}

PHRASES: tuple[tuple[str, float], ...] = (
    ("rating upgrade", 0.9),
    ("rating downgrad", -0.95),
    ("profit rises", 0.75),
    ("profit falls", -0.8),
    ("profit decline", -0.8),
    ("revenue growth", 0.35),
    ("revenue decline", -0.65),
    ("debt reduction", 0.65),
    ("debt repayment", 0.65),
    ("debt remains high", -0.7),
    ("high receivables", -0.7),
    ("cash flow pressure", -0.8),
    ("trading suspended", -1.0),
    ("regulatory action", -0.75),
    ("show cause notice", -0.8),
    ("strong operational", 0.55),
    ("plant utilisation", 0.2),
)

EVENT_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("earnings", ("earnings", "results", "profit", "revenue", "ebitda", "eps")),
    ("credit_rating", ("credit rating", "rating upgrade", "rating downgrade")),
    ("debt", ("debt", "borrowings", "repayment", "refinancing")),
    (
        "regulatory",
        ("sebi", "regulator", "regulatory", "exchange action", "show cause"),
    ),
    ("legal", ("lawsuit", "litigation", "court", "tribunal", "nclt")),
    ("governance", ("promoter", "pledge", "encumbrance", "governance", "insider")),
    ("operations", ("production", "utilisation", "capacity", "plant", "output")),
    ("order_contract", ("order", "contract", "award", "wins contract")),
    (
        "corporate_action",
        ("dividend", "buyback", "bonus", "split", "agm", "board meeting"),
    ),
    (
        "fundraising",
        ("fundraise", "fundraising", "equity issue", "rights issue", "qip"),
    ),
)


def _event_type(text: str) -> str:
    lowered = text.lower()
    for name, terms in EVENT_KEYWORDS:
        if any(term in lowered for term in terms):
            return name
    return "general_news"


def _phrase_score(text: str) -> float:
    lowered = text.lower()
    return sum(weight for phrase, weight in PHRASES if phrase in lowered)


def score_text(text: str) -> float:
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return 0.0
    score = _phrase_score(text)
    for index, word in enumerate(words):
        weight = POSITIVE_TERMS.get(word, 0.0) + NEGATIVE_TERMS.get(word, 0.0)
        if not weight:
            continue
        window = words[max(0, index - 3) : index]
        if any(
            token in {"not", "no", "without", "fails", "failed"} for token in window
        ):
            weight *= -0.75
        score += weight
    # Length-normalized but not crushed into near-zero for normal headlines.
    normalized = score / max(1.5, len(words) ** 0.42)
    return float(max(-1.0, min(1.0, normalized)))


def classify(score: float, *, materiality: str = "normal") -> str:
    threshold = 0.10 if materiality == "high" else 0.14
    if score >= threshold:
        return "positive"
    if score <= -threshold:
        return "negative"
    return "neutral"


def analyze(articles: list[NewsArticle]) -> tuple[list[NewsArticle], SentimentSummary]:
    enriched: list[NewsArticle] = []
    weighted_scores: list[float] = []
    counts = {"positive": 0, "neutral": 0, "negative": 0}

    for article in articles:
        text = f"{article.title}. {article.content}"
        raw = score_text(text)
        event_type = _event_type(text)
        materiality = (
            "high"
            if event_type in {"credit_rating", "regulatory", "legal", "earnings"}
            else "normal"
        )
        label = classify(raw, materiality=materiality)
        # Confidence scales with how much real text there is. A title-only
        # headline carries almost no sentiment weight, while an extracted
        # article body can approach full confidence.
        token_count = len(re.findall(r"[a-z]+", text.lower()))
        relevance = min(1.0, token_count / 80.0)
        sentiment_confidence = min(1.0, 0.15 + 0.85 * relevance)
        counts[label] += 1
        weighted_scores.append(raw * sentiment_confidence)
        enriched.append(
            article.model_copy(
                update={
                    "sentiment_label": label,
                    "sentiment_score": raw,
                    "metadata": {
                        **article.metadata,
                        "event_type": event_type,
                        "materiality": materiality,
                        "sentiment_confidence": sentiment_confidence,
                    },
                }
            )
        )

    if not enriched:
        return [], SentimentSummary()

    avg = mean(weighted_scores)
    # Overall news sentiment is confidence-aware. A tiny sample cannot claim
    # strong sentiment merely because one headline contains a positive word.
    overall_confidence = min(1.0, len(enriched) / 20.0) * (
        sum(float(item.metadata.get("sentiment_confidence", 0.0)) for item in enriched)
        / len(enriched)
    )
    overall = classify(avg) if overall_confidence >= 0.25 else "unavailable"
    return enriched, SentimentSummary(
        overall=overall,
        positive=counts["positive"],
        neutral=counts["neutral"],
        negative=counts["negative"],
        average_score=avg,
    )

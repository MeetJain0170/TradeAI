from __future__ import annotations

import re
from statistics import mean

from app.domain.schemas.research import NewsArticle, SentimentSummary


POSITIVE = {"beat", "growth", "strong", "surge", "gain", "gains", "profit", "profits", "upgrade", "bullish", "record", "positive", "expansion", "outperform", "optimistic", "rise", "rises", "rising"}
NEGATIVE = {"loss", "losses", "fall", "falls", "falling", "drop", "drops", "decline", "weak", "downgrade", "bearish", "negative", "fraud", "probe", "lawsuit", "risk", "risks", "cut", "cuts", "warning"}


def score_text(text: str) -> float:
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return 0.0
    pos = sum(word in POSITIVE for word in words)
    neg = sum(word in NEGATIVE for word in words)
    return max(-1.0, min(1.0, (pos - neg) / max(5, len(words) ** 0.5)))


def classify(score: float) -> str:
    if score > 0.12:
        return "positive"
    if score < -0.12:
        return "negative"
    return "neutral"


def analyze(articles: list[NewsArticle]) -> tuple[list[NewsArticle], SentimentSummary]:
    enriched: list[NewsArticle] = []
    scores: list[float] = []
    counts = {"positive": 0, "neutral": 0, "negative": 0}
    for article in articles:
        score = score_text(f"{article.title} {article.content}")
        label = classify(score)
        counts[label] += 1
        scores.append(score)
        enriched.append(article.model_copy(update={"sentiment_label": label, "sentiment_score": score}))
    if not enriched:
        return [], SentimentSummary()
    avg = mean(scores)
    overall = classify(avg)
    return enriched, SentimentSummary(overall=overall, positive=counts["positive"], neutral=counts["neutral"], negative=counts["negative"], average_score=avg)

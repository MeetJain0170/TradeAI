"""Deterministic research signal and confidence engine.

Financial truth is computed here, not delegated to the language model.
Scores are normalized to [-1, 1]; confidence is [0, 1].
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from typing import Any

from app.domain.schemas.research import FundamentalsSnapshot, NewsArticle


@dataclass(frozen=True, slots=True)
class ComponentScore:
    score: float
    confidence: float
    weight: float


@dataclass(frozen=True, slots=True)
class SignalResult:
    signal: str
    score: float
    confidence: float
    components: dict[str, ComponentScore]
    breakdown: dict[str, float]


def _clip(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _sign(value: float | None) -> float | None:
    if value is None or not isfinite(value):
        return None
    return 1.0 if value > 0 else -1.0 if value < 0 else 0.0


def technical_score(
    indicators: dict[str, Any], price: float | None
) -> tuple[float, float]:
    """Score trend, momentum, volume and volatility with availability-aware
    confidence.
    """
    signals: list[tuple[float, float]] = []

    def num(name: str) -> float | None:
        value = indicators.get(name)
        return (
            float(value)
            if isinstance(value, (int, float)) and isfinite(float(value))
            else None
        )

    ma20, ma50, ma200 = num("SMA20"), num("SMA50"), num("SMA200")
    macd, macd_signal, hist = num("MACD"), num("MACD_SIGNAL"), num("MACD_HISTOGRAM")
    rsi, adx = num("RSI14"), num("ADX14")
    di_plus, di_minus = num("ADX_POSITIVE"), num("ADX_NEGATIVE")
    roc = num("ROC")
    bbp = num("BB_PERCENT")
    volume, volume_avg = num("volume"), num("VOLUME_SMA20")
    close = price

    if close and ma20:
        signals.append((0.80 if close > ma20 else -0.80, 1.0))
    if close and ma50:
        signals.append((0.90 if close > ma50 else -0.90, 1.0))
    if close and ma200:
        signals.append((1.0 if close > ma200 else -1.0, 1.0))
    if ma20 and ma50:
        signals.append((0.75 if ma20 > ma50 else -0.75, 1.0))
    if ma50 and ma200:
        signals.append((0.80 if ma50 > ma200 else -0.80, 0.8))
    if macd is not None and macd_signal is not None:
        signals.append((0.75 if macd > macd_signal else -0.75, 1.0))
    elif macd is not None:
        signals.append((0.55 if macd > 0 else -0.55, 0.8))
    if hist is not None:
        signals.append((0.60 if hist > 0 else -0.60, 0.8))
    if rsi is not None:
        signals.append(
            (
                0.55
                if 50 <= rsi < 70
                else 0.80
                if rsi >= 70
                else -0.65
                if rsi < 40
                else -0.20,
                0.9,
            )
        )
    if roc is not None:
        signals.append((0.55 if roc > 0 else -0.55, 0.7))
    if adx is not None and di_plus is not None and di_minus is not None and adx >= 20:
        signals.append((0.70 if di_plus > di_minus else -0.70, 0.8))
    if bbp is not None:
        # Avoid interpreting extreme oversold alone as bearish; use it only as a
        # small momentum modifier.
        if 0.45 <= bbp <= 0.75:
            signals.append((0.10, 0.4))
        elif bbp < 0.20:
            signals.append((-0.15, 0.4))
        elif bbp > 0.80:
            signals.append((0.15, 0.4))
    if volume is not None and volume_avg and close is not None:
        # Volume is only a confirmation signal when price direction is known.
        direction = (
            1.0 if (ma20 and close > ma20) else -1.0 if (ma20 and close < ma20) else 0.0
        )
        ratio = volume / volume_avg if volume_avg else 1.0
        if direction and ratio >= 1.5:
            signals.append((0.35 * direction, 0.5))

    if not signals:
        return 0.0, 0.0
    weighted = sum(score * confidence for score, confidence in signals) / sum(
        conf for _, conf in signals
    )
    availability = min(1.0, len(signals) / 8.0)
    # Penalize internal disagreement so a mixed technical picture cannot look
    # falsely certain.
    mean_abs = sum(abs(score) * conf for score, conf in signals) / sum(
        conf for _, conf in signals
    )
    disagreement = 1.0 - min(1.0, abs(weighted) / max(0.05, mean_abs))
    confidence = availability * (0.70 + 0.30 * (1.0 - disagreement))
    return _clip(weighted), _clip(confidence, 0.0, 1.0)


def fundamental_score(f: FundamentalsSnapshot | None) -> tuple[float, float]:
    """Sector-aware deterministic fundamental score.

    Industrial companies use growth/profitability/valuation/balance-sheet
    signals. Banks/NBFCs use NIM, asset quality, capital and growth metrics.
    Missing data reduces confidence rather than being treated as neutral facts.
    """
    if f is None:
        return 0.0, 0.0

    signals: list[tuple[float, float]] = []

    def add(value: float | None, weight: float) -> None:
        if value is not None and isfinite(value):
            signals.append((_clip(value), weight))

    if f.is_financial_institution:
        if f.nim is not None:
            add(
                0.65
                if f.nim >= 0.045
                else 0.35
                if f.nim >= 0.035
                else 0.0
                if f.nim >= 0.025
                else -0.45,
                1.0,
            )
        if f.roa is not None:
            add(
                0.75
                if f.roa >= 0.015
                else 0.40
                if f.roa >= 0.01
                else -0.25
                if f.roa >= 0.005
                else -0.65,
                1.0,
            )
        if f.roe is not None:
            add(
                0.75
                if f.roe >= 0.15
                else 0.35
                if f.roe >= 0.10
                else -0.25
                if f.roe >= 0.05
                else -0.65,
                0.9,
            )
        if f.gnpa is not None:
            add(
                0.70
                if f.gnpa <= 0.02
                else 0.30
                if f.gnpa <= 0.04
                else -0.35
                if f.gnpa <= 0.06
                else -0.75,
                1.7,
            )
        if f.nnpa is not None:
            add(
                0.70
                if f.nnpa <= 0.01
                else 0.25
                if f.nnpa <= 0.02
                else -0.35
                if f.nnpa <= 0.04
                else -0.70,
                1.7,
            )
        if f.capital_adequacy is not None:
            add(
                0.65
                if f.capital_adequacy >= 0.18
                else 0.35
                if f.capital_adequacy >= 0.15
                else 0.0
                if f.capital_adequacy >= 0.12
                else -0.55,
                1.4,
            )
        if f.credit_growth is not None:
            add(
                0.60
                if f.credit_growth >= 0.12
                else 0.30
                if f.credit_growth >= 0.07
                else 0.0
                if f.credit_growth >= 0
                else -0.45,
                0.7,
            )
        if f.deposit_growth is not None:
            add(
                0.50
                if f.deposit_growth >= 0.10
                else 0.20
                if f.deposit_growth >= 0.05
                else -0.25,
                0.7,
            )
        if f.casa is not None:
            add(0.45 if f.casa >= 0.40 else 0.15 if f.casa >= 0.30 else -0.25, 0.5)
        if f.cost_to_income is not None:
            add(
                0.45
                if f.cost_to_income <= 0.45
                else 0.15
                if f.cost_to_income <= 0.55
                else -0.30
                if f.cost_to_income <= 0.65
                else -0.60,
                0.5,
            )
        if f.pe is not None and f.pe > 0:
            add(
                0.45
                if f.pe < 18
                else 0.15
                if f.pe < 25
                else -0.15
                if f.pe < 35
                else -0.50,
                0.5,
            )
        if f.pb is not None and f.pb > 0:
            add(
                0.50
                if f.pb < 2
                else 0.20
                if f.pb < 3
                else -0.15
                if f.pb < 4
                else -0.45,
                0.7,
            )
    else:
        if f.revenue_growth is not None:
            add(
                0.75
                if f.revenue_growth >= 0.20
                else 0.45
                if f.revenue_growth > 0.05
                else 0.10
                if f.revenue_growth >= 0
                else -0.60,
                1.0,
            )
        if f.ebitda_margin is not None:
            add(
                0.65
                if f.ebitda_margin >= 0.20
                else 0.30
                if f.ebitda_margin >= 0.10
                else -0.20,
                0.7,
            )
        if f.net_profit is not None:
            add(0.45 if f.net_profit > 0 else -0.90, 0.8)
        if f.roe is not None:
            add(0.70 if f.roe >= 0.15 else 0.25 if f.roe >= 0.08 else -0.20, 0.7)
        if f.roce is not None:
            add(0.75 if f.roce >= 0.15 else 0.30 if f.roce >= 0.08 else -0.15, 0.8)
        if f.debt_to_equity is not None:
            de = f.debt_to_equity
            add(
                0.40
                if de < 0.30
                else 0.10
                if de < 0.75
                else -0.35
                if de < 1.5
                else -0.75,
                1.0,
            )
        if f.interest_coverage is not None:
            add(
                0.55
                if f.interest_coverage >= 6
                else 0.25
                if f.interest_coverage >= 3
                else -0.40
                if f.interest_coverage >= 1.5
                else -0.75,
                0.7,
            )
        if f.pe is not None and f.pe > 0:
            add(
                0.55
                if f.pe < 15
                else 0.20
                if f.pe < 25
                else -0.15
                if f.pe < 40
                else -0.55,
                0.8,
            )
        if f.cash_flow is not None:
            add(0.55 if f.cash_flow > 0 else -0.60, 0.9)

    if not signals:
        return 0.0, 0.0
    score = sum(v * w for v, w in signals) / sum(w for _, w in signals)
    completeness = min(
        1.0, len(signals) / (10.0 if f.is_financial_institution else 7.0)
    )
    # Data completeness and internal consistency both influence confidence.
    values = [v for v, _ in signals]
    disagreement = sum(abs(v - score) for v in values) / len(values)
    agreement = 1.0 - min(1.0, disagreement / 1.2)
    confidence = completeness * (0.70 + 0.30 * agreement)
    return _clip(score), _clip(confidence)


def _freshness_from_article(article: NewsArticle) -> float:
    published = article.published_at

    if published is None:
        return 0.30

    try:
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)

        age_days: float = max(
            0.0,
            (datetime.now(UTC) - published).total_seconds() / 86400,
        )

        freshness: float = 0.5 ** (age_days / 120.0)
        return max(0.01, freshness)
    except (TypeError, AttributeError):
        return 0.30


def news_score(articles: list[NewsArticle]) -> tuple[float, float]:
    if not articles:
        return 0.0, 0.0
    # Deduplication has already produced one representative per underlying event.
    total_weight = 0.0
    total = 0.0
    independent_sources: set[str] = set()
    for article in articles:
        score = article.sentiment_score or 0.0
        conf = float(article.metadata.get("sentiment_confidence", 0.35))
        quality = float(article.metadata.get("source_quality", 0.5))
        materiality = str(article.metadata.get("materiality", "normal"))
        materiality_weight = 1.25 if materiality == "high" else 1.0
        weight = conf * quality * materiality_weight
        total += score * weight
        total_weight += weight
        independent_sources.add(article.source)
    if total_weight == 0:
        return 0.0, 0.0
    score = _clip(total / total_weight)
    sample = min(1.0, len(articles) / 15.0)
    diversity = min(1.0, len(independent_sources) / 5.0)
    freshness_values = [_freshness_from_article(article) for article in articles]
    freshness = (
        sum(freshness_values) / len(freshness_values) if freshness_values else 0.30
    )
    confidence = 0.85 * sample * (0.55 + 0.45 * diversity) * (0.70 + 0.30 * freshness)
    return score, confidence


def rag_score(evidence: list[dict[str, Any]]) -> tuple[float, float]:
    if not evidence:
        return 0.0, 0.0
    # RAG is qualitative context, deliberately lower influence than structured
    # market/fundamental truth.
    signed = 0.0
    weight = 0.0
    primary = 0
    sources: set[str] = set()
    for item in evidence:
        metadata = item.get("metadata") or {}
        score = float(
            item.get(
                "evidence_sentiment",
                metadata.get(
                    "evidence_sentiment", metadata.get("sentiment_score", 0.0)
                ),
            )
            or 0.0
        )
        relevance = max(
            0.0,
            min(
                1.0,
                float(
                    item.get(
                        "final_evidence_score",
                        metadata.get("final_evidence_score", 0.5),
                    )
                ),
            ),
        )
        signed += score * relevance
        weight += relevance
        source_tier = int(metadata.get("source_tier", item.get("source_tier", 3)) or 3)
        is_primary = bool(
            item.get("source_primary", metadata.get("source_primary", False))
        )
        if source_tier <= 1 or is_primary:
            primary += 1
        if item.get("source"):
            sources.add(str(item["source"]))
    if not weight:
        return 0.0, 0.0
    score = _clip(signed / weight)
    freshness_values = [
        float(
            item.get("freshness_score", metadata.get("freshness_score", 0.30)) or 0.30
        )
        for item in evidence
        for metadata in [item.get("metadata") or {}]
    ]
    decision_values = [
        float(
            item.get(
                "decision_relevance_score",
                metadata.get("decision_relevance_score", 0.0),
            )
            or 0.0
        )
        for item in evidence
        for metadata in [item.get("metadata") or {}]
    ]
    quality_values = [
        float(
            item.get(
                "content_quality_score",
                metadata.get("content_quality_score", 0.0),
            )
            or 0.0
        )
        for item in evidence
        for metadata in [item.get("metadata") or {}]
    ]
    freshness = sum(freshness_values) / max(1, len(freshness_values))
    decision_quality = sum(decision_values) / max(1, len(decision_values))
    content_quality = sum(quality_values) / max(1, len(quality_values))
    confidence = (
        min(1.0, len(evidence) / 5.0)
        * (0.60 + 0.40 * min(1.0, primary / 2.0))
        * min(1.0, len(sources) / 3.0)
        * (0.60 + 0.40 * freshness)
        * (0.55 + 0.45 * decision_quality)
        * (0.55 + 0.45 * content_quality)
    )
    # Never report high RAG confidence from weak evidence.
    if decision_quality < 0.15:
        confidence = min(confidence, 0.25)
    elif decision_quality < 0.25:
        confidence = min(confidence, 0.45)
    if content_quality < 0.25:
        confidence = min(confidence, 0.40)
    return score, confidence


def _signal(score: float) -> str:
    if score >= 0.45:
        return "BULLISH"
    if score >= 0.15:
        return "WATCH_BULLISH"
    if score <= -0.45:
        return "BEARISH"
    if score <= -0.15:
        return "WATCH_BEARISH"
    return "NEUTRAL"


def aggregate(
    *,
    technical: ComponentScore,
    fundamental: ComponentScore,
    news: ComponentScore,
    rag: ComponentScore,
    events: ComponentScore,
) -> SignalResult:
    components = {
        "technical": technical,
        "fundamental": fundamental,
        "news": news,
        "rag": rag,
        "events": events,
    }
    total_weight = sum(item.weight for item in components.values())
    score = sum(item.score * item.weight for item in components.values()) / total_weight
    weighted_confidence = (
        sum(item.confidence * item.weight for item in components.values())
        / total_weight
    )

    values = [item.score for item in components.values() if item.confidence >= 0.35]
    agreement = 1.0
    if len(values) >= 2:
        abs_mean = sum(abs(v) for v in values) / len(values)
        dispersion = sum(abs(v - score) for v in values) / len(values)
        agreement = 1.0 - min(1.0, dispersion / max(0.15, abs_mean + 0.15))

    active = [item for item in components.values() if item.confidence > 0]
    data_completeness = min(1.0, len(active) / len(components))
    confidence = (
        weighted_confidence
        * (0.60 + 0.40 * agreement)
        * (0.75 + 0.25 * data_completeness)
    )

    # Explicit caps prevent the exact overconfidence failure seen in RTNPOWER.
    if any(
        item.confidence < 0.40 for item in components.values() if item.weight >= 0.15
    ):
        confidence = min(confidence, 0.70)
    if agreement < 0.55:
        confidence = min(confidence, 0.65)
    if data_completeness < 0.60:
        confidence = min(confidence, 0.55)
    if len(active) < 3:
        confidence = min(confidence, 0.60)

    breakdown = {
        "data_completeness": data_completeness,
        "signal_agreement": agreement,
        "technical_confidence": technical.confidence,
        "fundamental_confidence": fundamental.confidence,
        "news_confidence": news.confidence,
        "rag_confidence": rag.confidence,
        "event_confidence": events.confidence,
    }
    final_score: float = _clip(float(score))
    final_confidence: float = _clip(float(confidence), 0.0, 1.0)
    return SignalResult(
        signal=_signal(final_score),
        score=final_score,
        confidence=final_confidence,
        components=components,
        breakdown=breakdown,
    )

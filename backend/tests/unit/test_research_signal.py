from app.services.research.signal import ComponentScore, aggregate, technical_score


def test_confidence_is_capped_when_components_conflict() -> None:
    result = aggregate(
        technical=ComponentScore(-0.8, 0.9, 0.32),
        fundamental=ComponentScore(0.7, 0.9, 0.28),
        news=ComponentScore(0.0, 0.4, 0.18),
        rag=ComponentScore(-0.2, 0.7, 0.12),
        events=ComponentScore(0.0, 0.4, 0.10),
    )
    assert result.confidence <= 0.70


def test_technical_score_uses_price_location_and_momentum() -> None:
    score, confidence = technical_score(
        {
            "SMA20": 101.0,
            "SMA50": 105.0,
            "SMA200": 110.0,
            "MACD": -1.0,
            "MACD_SIGNAL": -0.5,
            "MACD_HISTOGRAM": -0.5,
            "RSI14": 38.0,
            "ROC": -5.0,
        },
        95.0,
    )
    assert score < -0.45
    assert confidence > 0.4

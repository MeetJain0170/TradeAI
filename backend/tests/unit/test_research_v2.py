from datetime import UTC, datetime

from app.domain.schemas.research import FundamentalsSnapshot
from app.services.research.signal import fundamental_score


def make_financial(**overrides):
    data = dict(
        symbol="HDFCBANK.NS",
        company="HDFC Bank",
        source="test",
        retrieved_at=datetime.now(UTC),
        is_financial_institution=True,
        nim=0.04,
        roa=0.015,
        roe=0.16,
        gnpa=0.018,
        nnpa=0.006,
        capital_adequacy=0.18,
        credit_growth=0.12,
        deposit_growth=0.10,
        casa=0.40,
        pe=18,
        pb=2.2,
    )
    data.update(overrides)
    return FundamentalsSnapshot(**data)


def test_bank_fundamentals_use_bank_metrics():
    score, confidence = fundamental_score(make_financial())
    assert score > 0
    assert confidence > 0.5


def test_bank_asset_quality_deterioration_is_negative():
    score, _ = fundamental_score(
        make_financial(gnpa=0.07, nnpa=0.05, capital_adequacy=0.10)
    )
    assert score < 0


def test_missing_fundamentals_reduce_confidence():
    score, confidence = fundamental_score(
        make_financial(
            nim=None,
            roa=None,
            roe=None,
            gnpa=None,
            nnpa=None,
            capital_adequacy=None,
            credit_growth=None,
            deposit_growth=None,
            casa=None,
            pe=None,
            pb=None,
        )
    )
    assert -1 <= score <= 1
    assert confidence < 0.5

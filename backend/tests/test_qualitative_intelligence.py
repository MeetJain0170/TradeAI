"""Unit tests for the 10-Year Qualitative News & Filings Intelligence Engine."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services.research.qualitative_intelligence import (
    analyze_qualitative_intelligence,
    classify_entity_salience,
)


def test_passing_mentions_and_market_wraps_dropped() -> None:
    sal, w = classify_entity_salience(
        "Sensex falls 450 pts; Reliance, TCS, Infosys drag market lower",
        "Benchmark indices closed weak today.",
        symbol="RELIANCE.NS",
        canonical_name="Reliance Industries Ltd",
    )
    assert sal == "PASSING_MENTION"
    assert w == 0.0


def test_simhash_collapses_syndicated_reprints() -> None:
    now = datetime.now(UTC)
    items = [
        {
            "title": "Reliance Industries commissions 10 GW solar gigafactory in Jamnagar",
            "content": "Reliance Industries announced commissioning of its new plant and capacity expansion.",
            "source": "Economic Times",
            "published_at": now - timedelta(days=5),
        },
        {
            "title": "Reliance Industries commissions 10 GW solar gigafactory in Jamnagar",
            "content": "Reliance Industries announced commissioning of its new plant and capacity expansion.",
            "source": "Moneycontrol",
            "published_at": now - timedelta(days=5),
        },
    ]
    res = analyze_qualitative_intelligence(
        items, symbol="RELIANCE.NS", canonical_name="Reliance Industries Ltd", now_utc=now
    )
    assert res["canonical_count"] == 1
    assert res["reprints_collapsed"] == 1
    assert res["composite_score"] > 0.25


def test_10_year_bucketing_and_governance_red_flag_gate() -> None:
    now = datetime.now(UTC)
    items = [
        {
            "title": "Acme Corp wins major export order for new plant",
            "content": "Acme Corp secured a large order win and capacity expansion.",
            "source": "Mint",
            "published_at": now - timedelta(days=15),
        },
        {
            "title": "Acme Corp auditor resigns amid SEBI probe into accounting irregularity",
            "content": "Regulator issued show cause notice over governance lapse.",
            "source": "Reuters",
            "published_at": now - timedelta(days=1800),  # ~5 years ago
        },
    ]
    res = analyze_qualitative_intelligence(
        items, symbol="ACME.NS", canonical_name="Acme Corp", now_utc=now
    )
    assert res["horizon_buckets"]["0_3M"] == 1
    assert res["horizon_buckets"]["3_10Y"] == 1
    assert res["span_years"] >= 4.5
    assert res["governance_gate_triggered"] is True
    assert res["composite_score"] <= 0.12

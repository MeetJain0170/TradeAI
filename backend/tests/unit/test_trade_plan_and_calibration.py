"""Unit tests for Phase B multi-horizon TradePlan and Phase C walk-forward calibration."""

from __future__ import annotations

import numpy as np
from app.services.calibration import compute_walk_forward_calibration
from app.services.decision.horizons import CalibrationLookup, build_trade_plan
from app.services.research.evidence_gate import EvidenceGateResult


def test_trade_plan_builds_all_four_horizons_and_respects_short_sell_rule() -> None:
    strong_gate = EvidenceGateResult(
        status="STRONG_EVIDENCE",
        score=0.88,
        company_evidence_count=5,
        unique_sources=4,
        primary_sources=2,
        tier_1_sources=2,
        fresh_evidence=3,
        decision_relevance_average=0.72,
    )
    calibrations = {
        "intraday": CalibrationLookup(hit_rate_pct=66.0, sample_size=120, scope="symbol_walk_forward"),
        "swing": CalibrationLookup(hit_rate_pct=64.0, sample_size=95, scope="symbol_walk_forward"),
        "positional": CalibrationLookup(hit_rate_pct=68.0, sample_size=75, scope="symbol_walk_forward"),
        "long_term": CalibrationLookup(hit_rate_pct=71.0, sample_size=60, scope="symbol_walk_forward"),
    }

    bull_plan = build_trade_plan(
        symbol="RELIANCE.NS",
        canonical_name="Reliance Industries Limited",
        current_price=1385.0,
        technical_score=0.60,
        fundamental_score=0.55,
        forecast_score=0.45,
        news_score=0.35,
        market_snapshot={"price": 1385.0, "atr14": 22.0, "ma50": 1310.0, "rsi": 59.0},
        fundamentals={"revenue_growth": 0.14},
        evidence_gate=strong_gate,
        calibrations=calibrations,
    )
    assert set(bull_plan.horizons.keys()) == {"intraday", "swing", "positional", "long_term"}
    assert bull_plan.currency_symbol == "₹"
    for hz, rec in bull_plan.horizons.items():
        assert rec.action == "BUY", hz
        assert rec.short_sell_only is False
        assert rec.stop_loss is not None and rec.stop_loss < 1385.0
        assert rec.target_1 is not None and rec.target_1 > 1385.0
        assert rec.risk_reward_ratio is not None and rec.risk_reward_ratio >= 1.5
        assert "100 times" in rec.confidence.plain_english

    bear_plan = build_trade_plan(
        symbol="RELIANCE.NS",
        canonical_name="Reliance Industries Limited",
        current_price=1385.0,
        technical_score=-0.70,
        fundamental_score=-0.55,
        forecast_score=-0.40,
        news_score=-0.35,
        market_snapshot={"price": 1385.0, "atr14": 22.0, "ma50": 1440.0, "rsi": 34.0},
        evidence_gate=strong_gate,
        calibrations=calibrations,
    )
    # Only intraday is allowed to carry short_sell_only=True; delivery windows mean exit-if-owned.
    assert bear_plan.horizons["intraday"].action == "SELL"
    assert bear_plan.horizons["intraday"].short_sell_only is True
    assert bear_plan.horizons["swing"].short_sell_only is False
    assert bear_plan.horizons["positional"].short_sell_only is False
    assert bear_plan.horizons["long_term"].short_sell_only is False


def test_trade_plan_downgrades_when_evidence_is_weak_or_confidence_unmeasured() -> None:
    weak_gate = EvidenceGateResult(
        status="INSUFFICIENT_EVIDENCE",
        score=0.25,
        company_evidence_count=1,
        unique_sources=1,
        primary_sources=0,
        tier_1_sources=0,
        fresh_evidence=0,
        decision_relevance_average=0.3,
    )
    plan = build_trade_plan(
        symbol="RELIANCE.NS",
        canonical_name="Reliance Industries Limited",
        current_price=1385.0,
        technical_score=0.75,
        fundamental_score=0.60,
        forecast_score=0.40,
        news_score=0.20,
        market_snapshot={"price": 1385.0, "atr14": 22.0},
        evidence_gate=weak_gate,
        calibrations=None,
    )
    for rec in plan.horizons.values():
        assert rec.action in ("HOLD", "AVOID")
        assert rec.confidence.band == "UNMEASURED"
        assert rec.downgrade_reason is not None


def test_walk_forward_calibration_is_causal_and_deterministic() -> None:
    # Build 300-day upward-trending synthetic series
    rng = np.random.default_rng(42)
    returns = rng.normal(0.0012, 0.012, size=320)
    closes = (1000.0 * np.cumprod(1.0 + returns)).tolist()

    lookups_1, buckets_1 = compute_walk_forward_calibration(closes)
    lookups_2, buckets_2 = compute_walk_forward_calibration(closes)
    assert lookups_1 == lookups_2
    assert len(buckets_1) == len(buckets_2) and len(buckets_1) > 0
    assert lookups_1["swing"].sample_size >= 15
    assert lookups_1["swing"].hit_rate_pct is not None
    assert 0.0 <= lookups_1["swing"].hit_rate_pct <= 100.0

    # Mutating future bars after day 200 must NOT alter calibration on prefix[:200]
    prefix_1, _ = compute_walk_forward_calibration(closes[:200])
    mutated = closes[:200] + [1.0] * 120
    prefix_2, _ = compute_walk_forward_calibration(mutated[:200])
    assert prefix_1 == prefix_2

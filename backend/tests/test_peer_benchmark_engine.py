"""Unit tests for the 5-Dimension Institutional Peer Benchmarking Engine."""

from __future__ import annotations

from app.services.quant.peer_benchmark_engine import analyze_peer_standing


def test_category_leader_beats_peers_on_margins_and_roce() -> None:
    res = analyze_peer_standing(
        target_fundamentals={
            "operating_margin": 0.26,
            "roce": 0.29,
            "pe": 25.0,
            "revenue_growth": 0.19,
        },
        peer_data={
            "alpha_vs_peers_60d_pct": 11.0,
            "peers": [
                {"operating_margin": 0.16, "roce": 0.17, "pe": 24.0, "revenue_growth": 0.10},
                {"operating_margin": 0.18, "roce": 0.19, "pe": 26.0, "revenue_growth": 0.12},
            ],
        },
    )
    assert res["competitive_archetype"] == "CATEGORY_LEADER"
    assert res["composite_score"] > 0.50
    assert len(res["where_better"]) >= 3


def test_undervalued_challenger_discount_detected() -> None:
    res = analyze_peer_standing(
        target_fundamentals={
            "operating_margin": 0.22,
            "roce": 0.24,
            "pe": 16.0,
            "revenue_growth": 0.16,
        },
        peer_data={
            "alpha_vs_peers_60d_pct": 6.0,
            "peers": [
                {"operating_margin": 0.18, "roce": 0.18, "pe": 28.0, "revenue_growth": 0.11},
                {"operating_margin": 0.17, "roce": 0.19, "pe": 26.0, "revenue_growth": 0.10},
            ],
        },
    )
    assert res["competitive_archetype"] == "UNDERVALUED_CHALLENGER"
    assert res["valuation_vs_peers_pct"] is not None and res["valuation_vs_peers_pct"] < -20.0


def test_structural_laggard_flagged() -> None:
    res = analyze_peer_standing(
        target_fundamentals={
            "operating_margin": 0.08,
            "roce": 0.07,
            "pe": 32.0,
            "revenue_growth": 0.01,
        },
        peer_data={
            "alpha_vs_peers_60d_pct": -12.0,
            "peers": [
                {"operating_margin": 0.18, "roce": 0.20, "pe": 22.0, "revenue_growth": 0.14},
                {"operating_margin": 0.19, "roce": 0.21, "pe": 24.0, "revenue_growth": 0.15},
            ],
        },
    )
    assert res["competitive_archetype"] == "STRUCTURAL_LAGGARD"
    assert res["composite_score"] < -0.40
    assert len(res["where_lacks"]) >= 3

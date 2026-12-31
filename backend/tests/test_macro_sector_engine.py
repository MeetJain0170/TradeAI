"""Unit tests for the Institutional Macro, Intermarket & RRG Sector Engine."""

from __future__ import annotations

from app.services.quant.macro_sector_engine import (
    analyze_macro_and_sector,
    compute_rrg_coordinates,
)


def test_goldilocks_tech_leading_rrg_scores_bullish() -> None:
    closes = [100.0 + i * 0.45 for i in range(70)]
    res = analyze_macro_and_sector(
        region="IN",
        sector="Technology",
        industry="IT Services",
        macro_regime={
            "regime": "RISK_ON",
            "india_vix": 13.5,
            "us_10y_yield": 4.05,
            "fx_rates": {"USD/INR": 84.2},
            "regional_indices": {
                "IN": {"available": True, "trend": "BULLISH", "ret_20_pct": 2.0, "ret_60_pct": 6.0}
            },
        },
        closes=closes,
        alpha_vs_peers_20d_pct=4.5,
    )
    assert res["dalio_quadrant"] == "GOLDILOCKS"
    assert res["sector_cycle_fit"] == "TAILWIND"
    assert res["rrg_quadrant"] in ("LEADING", "WEAKENING")
    assert res["composite_score"] > 0.45


def test_risk_off_favors_defensives_over_cyclicals() -> None:
    closes = [100.0] * 70
    macro = {
        "regime": "RISK_OFF",
        "india_vix": 26.0,
        "us_10y_yield": 4.10,
        "regional_indices": {
            "IN": {"available": True, "trend": "BEARISH", "ret_20_pct": -4.0, "ret_60_pct": -8.0}
        },
    }
    defensive = analyze_macro_and_sector(
        region="IN",
        sector="Healthcare",
        industry="Pharmaceuticals",
        macro_regime=macro,
        closes=closes,
    )
    cyclical = analyze_macro_and_sector(
        region="IN",
        sector="Consumer Cyclical",
        industry="Auto Manufacturers",
        macro_regime=macro,
        closes=closes,
    )
    assert defensive["dalio_quadrant"] == "RISK_OFF_DEFLATION"
    assert defensive["sector_cycle_fit"] == "TAILWIND"
    assert cyclical["sector_cycle_fit"] == "HEADWIND"
    assert defensive["composite_score"] > cyclical["composite_score"]


def test_rrg_lagging_quadrant_when_underperforming() -> None:
    closes = [120.0 - i * 0.40 for i in range(70)]
    rrg = compute_rrg_coordinates(closes=closes, bench_ret_20=3.0, bench_ret_60=8.0)
    assert rrg["rrg_quadrant"] == "LAGGING"
    assert rrg["rs_ratio"] < 100.0
    assert rrg["rs_momentum"] < 100.0

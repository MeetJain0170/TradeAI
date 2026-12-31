"""Unit tests for the 6-pillar Institutional Fundamental & Forensic Engine."""

from __future__ import annotations

from app.services.quant.fundamental_forensics import analyze_fundamental_forensics


def test_coffee_can_compounder_scores_a_plus() -> None:
    res = analyze_fundamental_forensics(
        {
            "sector": "Consumer Defensive",
            "revenue_growth": 0.18,
            "earnings_growth": 0.21,
            "roce": 0.28,
            "roe": 0.26,
            "operating_margin": 0.24,
            "net_margin": 0.17,
            "debt_to_equity": 0.12,
            "current_ratio": 2.4,
            "interest_coverage": 25.0,
            "pe": 22.0,
            "ev_ebitda": 13.0,
            "free_cash_flow": 5_000_000_000,
            "operating_cash_flow": 6_200_000_000,
            "net_income": 5_500_000_000,
            "market_cap": 95_000_000_000,
            "promoter_pledge_pct": 0.0,
            "promoter_holding_pct": 62.0,
            "trends": {"revenue": {"status": "improving"}, "net_profit": {"status": "improving"}},
        },
        region="IN",
    )
    assert res["quality_grade"] in ("A+", "A")
    assert res["piotroski_f_score"] >= 7
    assert res["composite_score"] >= 0.45
    assert res["roic_wacc_spread_pct"] is not None and res["roic_wacc_spread_pct"] > 10.0
    assert res["forensic_flags"] == []


def test_value_trap_blocked_by_forensic_gate() -> None:
    res = analyze_fundamental_forensics(
        {
            "sector": "Industrials",
            "revenue_growth": -0.06,
            "roce": 0.05,
            "roe": 0.06,
            "operating_margin": 0.04,
            "debt_to_equity": 2.6,
            "interest_coverage": 1.3,
            "pe": 9.0,  # deceptively cheap P/E
            "free_cash_flow": -400_000_000,
            "net_income": 300_000_000,
            "trends": {"revenue": {"status": "deteriorating"}, "net_profit": {"status": "deteriorating"}},
        },
        region="IN",
    )
    assert res["distress_gate_triggered"] is True
    assert res["composite_score"] <= 0.14
    assert len(res["forensic_flags"]) >= 2


def test_dupont_leverage_trap_detected() -> None:
    res = analyze_fundamental_forensics(
        {
            "sector": "Manufacturing",
            "roe": 0.24,
            "roce": 0.09,
            "debt_to_equity": 2.4,
            "pe": 18.0,
        },
        region="IN",
    )
    assert res["dupont_leverage_trap"] is True
    assert "DUPONT_LEVERAGE_JUICED_ROE" in res["forensic_flags"]


def test_bank_exempt_from_non_financial_leverage_penalty() -> None:
    res = analyze_fundamental_forensics(
        {
            "sector": "Financial Services",
            "industry": "Banks - Regional",
            "roe": 0.165,
            "debt_to_equity": 4.5,
            "pe": 16.0,
            "pb": 2.3,
            "revenue_growth": 0.15,
        },
        region="IN",
    )
    assert res["dupont_leverage_trap"] is False
    assert res["distress_gate_triggered"] is False
    assert res["composite_score"] > 0.20

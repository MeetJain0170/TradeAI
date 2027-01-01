"""Comprehensive Unit & Regression Tests for TradeAI V4 Courtroom & Fact Cancellation."""

from __future__ import annotations

from app.services.agents.debate import run_adversarial_debate, verify_claim_grounding
from app.services.agents.fact_cancellation import (
    classify_topic,
    extract_amount_tokens,
    run_fact_cancellation_engine,
)
from app.services.agents.supervisor import evaluate_system_health


def test_amount_and_topic_normalization() -> None:
    assert "5000cr" in extract_amount_tokens("Company plans Rs. 5,000 crore QIP fundraiser")
    assert "5000cr" in extract_amount_tokens("Rs 5,000 Cr fundraiser fell through")
    assert classify_topic("Board approves QIP fund raise of Rs 5000 crore") == "FUNDRAISING_CAPITAL"
    assert classify_topic("Company signs MoU for strategic acquisition") == "DEALS_MNA_CONTRACTS"
    assert classify_topic("SEBI issues warning letter and penalty") == "REGULATORY_LEGAL_GOVERNANCE"


def test_fundraiser_announced_then_cancelled_applies_credibility_toll() -> None:
    reports = [
        {
            "agent": "NewsAnalysisAgent",
            "direction": "NEUTRAL",
            "confidence": 0.60,
            "summary": "Mixed corporate developments",
            "evidence_ids": ["E01", "E02"],
            "supporting_data": {
                "event_timeline": [
                    {
                        "headline": "Company announces plans to raise Rs 5,000 crore via QIP fundraiser",
                        "date": "2026-10-01",
                        "source": "ET",
                        "citation_id": "E01",
                    },
                    {
                        "headline": "Company Rs 5,000 crore fundraiser fell through and is now cancelled",
                        "date": "2026-11-02",
                        "source": "Mint",
                        "citation_id": "E02",
                    },
                ]
            },
            "risks": [],
        },
        {
            "agent": "FundamentalAnalysisAgent",
            "direction": "BULLISH",
            "confidence": 0.65,
            "summary": "Revenue rose strongly YoY",
            "evidence_ids": [],
            "supporting_data": {"forensic_flags": ["NEGATIVE_FREE_CASH_FLOW"]},
            "risks": ["Negative free cash flow"],
        },
        {
            "agent": "BacktestValidationAgent",
            "direction": "BULLISH",
            "confidence": 0.72,
            "summary": "Backtest returned +35%",
            "evidence_ids": [],
            "supporting_data": {"deflated_sharpe_prob": 0.31},
            "risks": ["Multiple-testing risk"],
        },
    ]
    res = run_adversarial_debate(
        reports, 0.45, allowed_citation_ids={"E01", "E02"}, always_run=True
    )
    assert res["triggered"] is True
    assert len(res["cancelled_facts"]) == 1
    assert res["credibility_toll"] >= 0.24
    assert len(res["undercut_defeaters"]) == 2
    assert res["verdict"] == "BEAR_PREVAILS"
    assert res["net_judge_score"] < 0
    assert any("Cancelled Commitment Toll" in c["thesis"] for c in res["bear_claims"])
    assert not any("announces plans to raise" in c["thesis"] for c in res["bull_claims"])


def test_unrelated_events_do_not_falsely_cancel() -> None:
    reports = [
        {
            "agent": "NewsAnalysisAgent",
            "direction": "BULLISH",
            "confidence": 0.65,
            "summary": "Strong expansion momentum",
            "evidence_ids": ["E01", "E02"],
            "supporting_data": {
                "event_timeline": [
                    {
                        "headline": "Company launches new greenfield solar factory in Gujarat",
                        "date": "2026-09-10",
                        "source": "Livemint",
                        "citation_id": "E01",
                    },
                    {
                        "headline": "Local court penalty issued in unrelated legacy tax dispute",
                        "date": "2026-10-15",
                        "source": "Reuters",
                        "citation_id": "E02",
                    },
                ]
            },
            "risks": [],
        }
    ]
    fc = run_fact_cancellation_engine(reports)
    assert fc["cancelled_count"] == 0
    assert fc["credibility_toll"] == 0.0


def test_always_on_courtroom_runs_on_unanimous_bull_and_supervisor_scores_optimal() -> None:
    reports = [
        {
            "agent": "TechnicalAnalysisAgent",
            "direction": "BULLISH",
            "confidence": 0.80,
            "mode": "DETERMINISTIC",
            "latency_ms": 12.0,
            "summary": "Stage 2 uptrend with volume",
            "signals": ["Stage 2 Markup", "Accumulation 1.8x"],
            "evidence_ids": [],
            "supporting_data": {"invalidation_price": 100.0},
            "risks": [],
        },
        {
            "agent": "FundamentalAnalysisAgent",
            "direction": "BULLISH",
            "confidence": 0.76,
            "mode": "DETERMINISTIC",
            "latency_ms": 5.0,
            "summary": "Strong ROIC and clean balance sheet",
            "signals": ["Piotroski 8/9", "Positive FCF"],
            "evidence_ids": [],
            "supporting_data": {"forensic_flags": []},
            "risks": [],
        },
        {
            "agent": "QuantHedgeFundAgent",
            "direction": "BULLISH",
            "confidence": 0.82,
            "mode": "DETERMINISTIC",
            "latency_ms": 40.0,
            "summary": "4/5 pods bullish",
            "signals": ["86% Bull odds", "Carver +16.2"],
            "evidence_ids": [],
            "supporting_data": {"bullish_pods": 4, "carver_forecast": 16.2},
            "risks": [],
        },
    ]
    assert verify_claim_grounding({"evidence_refs": ["FAKE"]}, {"agent:TechnicalAnalysisAgent"}) is False
    debate_res = run_adversarial_debate(reports, 0.65, always_run=True)
    assert debate_res["triggered"] is True
    assert debate_res["verdict"] == "BULL_PREVAILS"
    assert debate_res["net_judge_score"] > 0.5
    health = evaluate_system_health(reports, debate_result=debate_res)
    assert health["system_health_score"] >= 88.0
    assert health["status_grade"] == "OPTIMAL"
    assert health["circuit_breakers"] == []

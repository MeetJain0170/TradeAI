"""Unit & Chaos Tests for Adversarial Bull vs. Bear Debate & Meta-Evaluator Supervisor."""

from __future__ import annotations

from app.services.agents.debate import run_adversarial_debate, verify_claim_grounding
from app.services.agents.supervisor import evaluate_system_health


def test_ungrounded_claim_is_rejected_deterministically() -> None:
    bad = {"claim_id": "B9", "evidence_refs": ["FAKE_CITATION_999"]}
    assert verify_claim_grounding(bad, {"E01", "agent:TechnicalAnalysisAgent"}) is False
    good = {"claim_id": "B1", "evidence_refs": ["agent:TechnicalAnalysisAgent", "E01"]}
    assert verify_claim_grounding(good, {"E01", "agent:TechnicalAnalysisAgent"}) is True


def test_adversarial_debate_runs_2_rounds_on_contested_committee() -> None:
    reports = [
        {"agent": "TechnicalAnalysisAgent", "direction": "BULLISH", "confidence": 0.77, "summary": "Stage 2 uptrend", "evidence_ids": ["E01"], "supporting_data": {"invalidation_price": 14.64}, "risks": []},
        {"agent": "CompetitorBenchmarkAgent", "direction": "BULLISH", "confidence": 0.85, "summary": "Category leader", "evidence_ids": [], "supporting_data": {}, "risks": []},
        {"agent": "FundamentalAnalysisAgent", "direction": "BEARISH", "confidence": 0.65, "summary": "Stretched valuation", "evidence_ids": ["E02"], "supporting_data": {}, "risks": ["Forensic flag: stretched P/E"]},
        {"agent": "MacroAnalysisAgent", "direction": "BEARISH", "confidence": 0.70, "summary": "Stagflation headwind", "evidence_ids": [], "supporting_data": {}, "risks": ["High US 10Y yield"]},
    ]
    res = run_adversarial_debate(reports, 0.22, allowed_citation_ids={"E01", "E02"}, max_rounds=2)
    assert res["triggered"] is True
    assert res["rounds_completed"] == 2
    assert len(res["bull_claims"]) >= 2
    assert len(res["bear_claims"]) >= 2
    assert res["rejected_ungrounded_count"] == 0
    assert res["verdict"] in ("BULL_PREVAILS", "BEAR_PREVAILS", "DEADLOCK_REDUCE_SIZE")


def test_supervisor_catches_agent_crash_hallucination_and_sign_contradiction() -> None:
    chaos_reports = [
        {"agent": "TechnicalAnalysisAgent", "direction": "BULLISH", "confidence": 0.77, "mode": "DETERMINISTIC", "latency_ms": 18.0, "signals": ["S1", "S2"], "evidence_ids": ["E01"]},
        {"agent": "NewsAnalysisAgent", "direction": "UNAVAILABLE", "confidence": 0.0, "mode": "FALLBACK", "latency_ms": 35.0, "error": "NameError: catalysts", "limitations": ["execution_error: NameError"]},
        {"agent": "FundamentalAnalysisAgent", "direction": "BEARISH", "confidence": 0.55, "mode": "FALLBACK", "latency_ms": 8500.0, "error": "TimeoutError", "evidence_ids": ["FAKE_E99"]},
        {"agent": "QuantHedgeFundAgent", "direction": "BULLISH", "confidence": 0.69, "mode": "DETERMINISTIC", "latency_ms": 60.0, "signals": ["S1", "S2"], "supporting_data": {"bullish_pods": 3, "carver_forecast": -5.5}},
    ]
    health = evaluate_system_health(chaos_reports, allowed_citation_ids={"E01"})
    codes = {cb["code"] for cb in health["circuit_breakers"]}
    assert "AGENT_CRASH_EXEC_ERROR" in codes
    assert "HALLUCINATED_CITATION" in codes
    assert "UNIT_OR_SIGN_CONTRADICTION" in codes
    assert health["crashed_agents"] == 1
    assert health["recommended_size_haircut"] <= 0.75

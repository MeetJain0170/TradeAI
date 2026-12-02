"""Unit tests for Phase 10 DecisionEngine and Phase 11 RiskEngine."""

from __future__ import annotations

from app.domain.schemas.agents import AgentReport
from app.services.decision.engine import DecisionEngine
from app.services.research.evidence_gate import EvidenceGateResult
from app.services.risk.engine import RiskEngine


def _bullish_reports() -> list[AgentReport]:
    return [
        AgentReport(agent="MarketDataAgent", role="m", summary="ok", direction="BULLISH", confidence=0.8),
        AgentReport(agent="TechnicalAnalysisAgent", role="t", summary="ok", direction="BULLISH", confidence=0.85),
        AgentReport(agent="FundamentalAnalysisAgent", role="f", summary="ok", direction="BULLISH", confidence=0.78),
        AgentReport(agent="ForecastAgent", role="fc", summary="ok", direction="BULLISH", confidence=0.72),
        AgentReport(agent="NewsAnalysisAgent", role="n", summary="ok", direction="BULLISH", confidence=0.70),
        AgentReport(agent="MacroAnalysisAgent", role="ma", summary="ok", direction="NEUTRAL", confidence=0.60),
    ]


def test_decision_and_risk_engine_approve_well_grounded_setup() -> None:
    gate = EvidenceGateResult(
        status="SUFFICIENT_EVIDENCE",
        score=0.82,
        company_evidence_count=4,
        unique_sources=3,
        primary_sources=1,
        tier_1_sources=1,
        fresh_evidence=2,
        decision_relevance_average=0.85,
    )
    market = {
        "price": 1390.0,
        "atr14": 18.0,
        "support": [1350.0],
        "resistance": [1460.0],
    }
    decision = DecisionEngine().evaluate(
        specialist_reports=_bullish_reports(),
        evidence_gate=gate,
        market_snapshot=market,
    )
    assert decision.action == "BUY"
    assert decision.confidence >= 0.45

    risk = RiskEngine().validate(
        decision=decision,
        market_snapshot=market,
        evidence_gate=gate,
        existing_position_pct=0.02,
    )
    assert risk.approved is True
    assert risk.decision_after_risk == "BUY"
    assert 0.01 <= risk.recommended_position_pct <= 0.08
    assert risk.stop_loss is not None and risk.stop_loss < 1390.0
    assert risk.take_profit is not None and risk.take_profit > 1390.0
    assert risk.risk_reward_ratio is not None and risk.risk_reward_ratio >= 1.2


def test_risk_engine_vetoes_optimistic_agents_when_evidence_gate_fails() -> None:
    failed_gate = EvidenceGateResult(
        status="INSUFFICIENT_EVIDENCE",
        score=0.25,
        company_evidence_count=1,
        unique_sources=1,
        primary_sources=0,
        tier_1_sources=0,
        fresh_evidence=0,
        decision_relevance_average=0.35,
    )
    market = {"price": 1390.0, "atr14": 18.0, "support": [1350.0], "resistance": [1460.0]}
    decision = DecisionEngine().evaluate(
        specialist_reports=_bullish_reports(),
        evidence_gate=failed_gate,
        market_snapshot=market,
    )
    # DecisionEngine caps confidence when evidence gate fails
    assert decision.confidence <= 0.35
    assert decision.action == "HOLD"

    # Even if a forced bullish DecisionEngineOutput reached RiskEngine, RiskEngine MUST veto it!
    forced_buy = decision.model_copy(update={"action": "BUY", "confidence": 0.9})
    risk = RiskEngine().validate(
        decision=forced_buy,
        market_snapshot=market,
        evidence_gate=failed_gate,
    )
    assert risk.approved is False
    assert risk.decision_after_risk == "NO-TRADE"
    assert "EVIDENCE_GATE_FAILED" in risk.violated_rules
    assert risk.recommended_position_pct == 0.0


def test_risk_engine_enforces_position_limit_and_missing_price() -> None:
    gate = EvidenceGateResult(
        status="SUFFICIENT_EVIDENCE",
        score=0.82,
        company_evidence_count=4,
        unique_sources=3,
        primary_sources=1,
        tier_1_sources=1,
        fresh_evidence=2,
        decision_relevance_average=0.85,
    )
    market = {"price": 100.0, "support": [96.0], "resistance": [110.0]}
    decision = DecisionEngine().evaluate(
        specialist_reports=_bullish_reports(),
        evidence_gate=gate,
        market_snapshot=market,
    )
    capped = RiskEngine().validate(
        decision=decision,
        market_snapshot=market,
        evidence_gate=gate,
        existing_position_pct=0.10,
    )
    assert capped.approved is False
    assert capped.decision_after_risk == "HOLD"
    assert "POSITION_LIMIT_EXCEEDED" in capped.violated_rules

    no_price = RiskEngine().validate(
        decision=decision,
        market_snapshot={},
        evidence_gate=gate,
    )
    assert no_price.approved is False
    assert no_price.decision_after_risk == "NO-TRADE"
    assert "MISSING_MARKET_PRICE" in no_price.violated_rules

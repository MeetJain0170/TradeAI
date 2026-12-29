"""Unit tests for QuantHedgeFundAgent and Regime-Adaptive Dynamic Weighting in DecisionEngine."""

from __future__ import annotations

import asyncio

import numpy as np

from app.domain.schemas.agents import AgentReport
from app.services.agents.base import AgentExecutionContext
from app.services.agents.specialists import QuantHedgeFundAgent
from app.services.decision.engine import DecisionEngine
from app.services.research.evidence_gate import EvidenceGateResult


def _rep(
    name: str,
    direction: str = "BULLISH",
    confidence: float = 0.72,
    summary: str = "Strong alignment",
    supporting_data: dict | None = None,
) -> AgentReport:
    return AgentReport(
        agent=name,
        role=name,
        summary=summary,
        direction=direction,  # type: ignore[arg-type]
        confidence=confidence,
        supporting_data=supporting_data or {},
    )


def _all_nine(
    *,
    quant_consensus: str = "CONSENSUS_BULL",
    quant_agree: float = 1.0,
    vix: float = 14.0,
    forecast_summary: str = "High agreement bullish forecast",
    news_sources: int = 5,
    news_count: int = 8,
    backtest_sharpe: float = 1.4,
) -> list[AgentReport]:
    return [
        _rep("TechnicalAnalysisAgent", "BULLISH", 0.75),
        _rep("ChartPatternAgent", "BULLISH", 0.68),
        _rep("FundamentalAnalysisAgent", "BULLISH", 0.78),
        _rep("ForecastAgent", "BULLISH", 0.65, summary=forecast_summary),
        _rep(
            "NewsAnalysisAgent",
            "BULLISH",
            0.70,
            supporting_data={"source_breadth": news_sources, "evidence_count": news_count},
        ),
        _rep("MacroAnalysisAgent", "BULLISH", 0.72, supporting_data={"vix": vix}),
        _rep("CompetitorBenchmarkAgent", "BULLISH", 0.74, summary="Outperforming 12 peers"),
        _rep(
            "BacktestValidationAgent",
            "BULLISH",
            0.73,
            supporting_data={"best_metrics": {"sharpe_ratio": backtest_sharpe}},
        ),
        _rep(
            "QuantHedgeFundAgent",
            "BULLISH",
            0.80,
            supporting_data={"markov_consensus": quant_consensus, "agreement_score": quant_agree},
        ),
    ]


def _gate_pass() -> EvidenceGateResult:
    return EvidenceGateResult(
        status="SUFFICIENT_EVIDENCE",
        score=0.78,
        company_evidence_count=8,
        unique_sources=5,
        primary_sources=2,
        tier_1_sources=3,
        fresh_evidence=6,
        decision_relevance_average=0.75,
        substantive_documents=8,
    )


def test_trending_regime_boosts_trend_and_quant_over_chart_noise() -> None:
    eng = DecisionEngine()
    out = eng.evaluate(
        specialist_reports=_all_nine(quant_consensus="CONSENSUS_BULL"),
        evidence_gate=_gate_pass(),
        market_snapshot={"price": 1000.0, "indicators": {"ADX14": 32.0}},
    )
    assert out.regime_weighting_mode == "TRENDING"
    assert abs(sum(out.applied_weights.values()) - 1.0) <= 0.005
    # In a strong trend, Quant & Technical MUST carry more weight than short-term ChartPattern
    assert out.applied_weights["QuantHedgeFundAgent"] > out.applied_weights["ChartPatternAgent"]
    assert out.applied_weights["TechnicalAnalysisAgent"] > out.applied_weights["ChartPatternAgent"]
    # No single agent dominates (>24%)
    assert max(out.applied_weights.values()) <= 0.24


def test_range_regime_reduces_trend_chasing_and_boosts_fundamentals_and_chart_levels() -> None:
    eng = DecisionEngine()
    out = eng.evaluate(
        specialist_reports=_all_nine(quant_consensus="SIDEWAYS_OR_TRANSITION"),
        evidence_gate=_gate_pass(),
        market_snapshot={"price": 1000.0, "indicators": {"ADX14": 14.0}},
    )
    assert out.regime_weighting_mode == "RANGE"
    assert abs(sum(out.applied_weights.values()) - 1.0) <= 0.005
    # In sideways ranges, Fundamentals and Chart support/resistance MUST outweigh trend-chasing Technicals
    assert out.applied_weights["FundamentalAnalysisAgent"] > out.applied_weights["TechnicalAnalysisAgent"]
    assert out.applied_weights["ChartPatternAgent"] > out.applied_weights["TechnicalAnalysisAgent"]


def test_high_vol_chop_slashes_fragile_forecast_and_chart_weights() -> None:
    eng = DecisionEngine()
    out = eng.evaluate(
        specialist_reports=_all_nine(quant_consensus="SIDEWAYS_OR_TRANSITION", quant_agree=0.0, vix=29.5),
        evidence_gate=_gate_pass(),
        market_snapshot={"price": 1000.0, "indicators": {"ADX14": 20.0}},
    )
    assert out.regime_weighting_mode == "HIGH_VOL_CHOP"
    assert out.applied_weights["QuantHedgeFundAgent"] > out.applied_weights["ForecastAgent"] * 2.0
    assert out.applied_weights["FundamentalAnalysisAgent"] > out.applied_weights["ChartPatternAgent"] * 2.0


def test_low_probability_signals_automatically_lose_weight() -> None:
    eng = DecisionEngine()
    strong = eng.evaluate(
        specialist_reports=_all_nine(forecast_summary="HIGH agreement bullish", news_sources=6, news_count=10),
        evidence_gate=_gate_pass(),
        market_snapshot={"price": 1000.0, "indicators": {"ADX14": 22.0}},
    )
    weak = eng.evaluate(
        specialist_reports=_all_nine(forecast_summary="LOW agreement neutral", news_sources=1, news_count=2),
        evidence_gate=_gate_pass(),
        market_snapshot={"price": 1000.0, "indicators": {"ADX14": 22.0}},
    )
    assert weak.applied_weights["ForecastAgent"] < strong.applied_weights["ForecastAgent"] * 0.70
    assert weak.applied_weights["NewsAnalysisAgent"] < strong.applied_weights["NewsAnalysisAgent"] * 0.70


def test_quant_hedge_fund_agent_executes_fast_and_populates_telemetry() -> None:
    rng = np.random.default_rng(11)
    closes = (100.0 * np.cumprod(1.0 + 0.002 + 0.012 * rng.standard_normal(260))).tolist()
    volumes = [350_000.0] * len(closes)
    ctx = AgentExecutionContext(
        symbol="BEL.NS",
        canonical_name="Bharat Electronics Limited",
        horizon="medium",
        question="Analyze BEL.NS",
        region="IN",
        market_snapshot={"price": closes[-1], "_ohlcv": {"closes": closes, "volumes": volumes}},
        fundamentals={"roe": 0.24, "operating_margin": 0.23, "pe_ratio": 34.0},
    )
    rep = asyncio.run(QuantHedgeFundAgent().execute(ctx))
    assert rep.agent == "QuantHedgeFundAgent"
    assert rep.direction in ("BULLISH", "BEARISH", "NEUTRAL")
    assert rep.confidence >= 0.45
    assert "markov_consensus" in rep.supporting_data
    assert "carver_forecast" in rep.supporting_data
    assert rep.supporting_data["total_pods"] == 5

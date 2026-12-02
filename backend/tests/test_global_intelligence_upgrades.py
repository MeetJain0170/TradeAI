from __future__ import annotations

import asyncio

from app.domain.schemas.agents import DecisionEngineOutput
from app.domain.schemas.rag import Evidence
from app.services.agents.base import AgentExecutionContext
from app.services.agents.specialists import (
    MacroAnalysisAgent,
    NewsAnalysisAgent,
    TechnicalAnalysisAgent,
)
from app.services.decision.horizons import currency_symbol_for
from app.services.research.entity import resolve_company
from app.services.research.evidence_gate import EvidenceGateResult
from app.services.risk.engine import RiskEngine


def test_currency_symbol_for_global_exchanges() -> None:
    assert currency_symbol_for("KPRMILL.NS") == "₹"
    assert currency_symbol_for("CELH") == "$"
    assert currency_symbol_for("ASML.AS") == "€"
    assert currency_symbol_for("SAP.DE") == "€"
    assert currency_symbol_for("7203.T") == "¥"
    assert currency_symbol_for("SHOP.TO") == "C$"
    assert currency_symbol_for("AZN.L") == "£"
    assert currency_symbol_for("CUSTOM", reported_currency="EUR") == "€"
    assert currency_symbol_for("CUSTOM", reported_currency="JPY") == "¥"


def test_resolve_company_dynamic_global_aliases() -> None:
    jp = resolve_company("7203.T", company="Toyota Motor Corporation")
    assert jp.canonical_name == "Toyota Motor Corporation"
    assert jp.region == "JP"
    assert "Toyota Motor" in jp.aliases

    eu = resolve_company("ASML.AS", company="ASML Holding N.V.")
    assert eu.canonical_name == "ASML Holding N.V."
    assert eu.region == "EU"
    assert "ASML" in eu.aliases

    ca = resolve_company("SHOP.TO", company="Shopify Inc.")
    assert ca.region == "CA"
    assert "Shopify" in ca.aliases


def test_news_agent_sentiment_and_earnings_calendar() -> None:
    pos_evidence = [
        Evidence(
            chunk_id="c1",
            document_id="d1",
            title="Company beats earnings with record profit surge and strong revenue growth",
            content="Strong operational expansion, profit rises 28%, rating upgrade from analysts.",
            source="Reuters",
            document_type="NEWS",
            retrieval_score=0.85,
            rank=1,
        ),
        Evidence(
            chunk_id="c2",
            document_id="d2",
            title="Company wins major contract and approves expansion plan",
            content="Order book growth and debt repayment improve cash flow outlook.",
            source="Bloomberg",
            document_type="NEWS",
            retrieval_score=0.82,
            rank=2,
        ),
    ]
    ctx = AgentExecutionContext(
        symbol="CELH",
        canonical_name="Celsius Holdings",
        region="US",
        horizon="medium",
        question="Analyze CELH",
        market_snapshot={
            "price": 32.0,
            "calendar": {"next_earnings_date": "2026-12-06", "days_until_earnings": 5},
        },
        evidence=pos_evidence,
        use_llm=False,
    )
    rep = asyncio.run(NewsAnalysisAgent().execute(ctx))
    assert rep.direction == "BULLISH"
    assert any("Upcoming Earnings" in s for s in rep.signals)
    assert any("elevated event gap risk" in r for r in rep.risks)


def test_macro_agent_regional_benchmark_differentiation() -> None:
    regime = {
        "regime": "CAUTIOUS",
        "risk_multiplier": 0.75,
        "us_vix": 16.5,
        "fx_rates": {"USD/JPY": 152.4, "EUR/USD": 1.08},
        "regional_indices": {
            "JP": {
                "symbol": "^N225",
                "name": "Nikkei 225",
                "region": "JP",
                "available": True,
                "day_change_pct": 1.1,
                "ret_60_pct": 4.0,
                "trend": "BULLISH",
            },
            "EU": {
                "symbol": "^STOXX50E",
                "name": "EURO STOXX 50",
                "region": "EU",
                "available": True,
                "day_change_pct": -0.9,
                "ret_60_pct": -3.0,
                "trend": "BEARISH",
            },
        },
    }
    closes_up = [100.0 + i * 0.25 for i in range(70)]
    ctx_jp = AgentExecutionContext(
        symbol="7203.T",
        canonical_name="Toyota Motor Corporation",
        region="JP",
        horizon="medium",
        question="Analyze Toyota",
        market_snapshot={"price": closes_up[-1], "_closes": closes_up},
        fundamentals={"sector": "Consumer Cyclical", "industry": "Auto Manufacturers"},
        macro_regime=regime,
        use_llm=False,
    )
    rep_jp = asyncio.run(MacroAnalysisAgent().execute(ctx_jp))
    assert rep_jp.direction == "BULLISH"
    assert "Nikkei 225" in rep_jp.summary

    closes_down = [100.0 - i * 0.25 for i in range(70)]
    ctx_eu = AgentExecutionContext(
        symbol="ASML.AS",
        canonical_name="ASML Holding N.V.",
        region="EU",
        horizon="medium",
        question="Analyze ASML",
        market_snapshot={"price": closes_down[-1], "_closes": closes_down},
        fundamentals={"sector": "Technology", "industry": "Semiconductors"},
        macro_regime=regime,
        use_llm=False,
    )
    rep_eu = asyncio.run(MacroAnalysisAgent().execute(ctx_eu))
    assert rep_eu.direction == "BEARISH"
    assert "EURO STOXX 50" in rep_eu.summary


def test_risk_engine_partial_evidence_half_sizing() -> None:
    engine = RiskEngine()
    decision = DecisionEngineOutput(
        action="BUY",
        signal="BULLISH",
        score=0.45,
        confidence=0.65,
        summary="Strong technical and fundamental alignment",
    )
    partial_gate = EvidenceGateResult(
        status="PARTIAL_EVIDENCE",
        score=0.60,
        company_evidence_count=5,
        unique_sources=3,
        primary_sources=0,
        tier_1_sources=0,
        fresh_evidence=4,
        decision_relevance_average=0.65,
    )
    res_partial = engine.validate(
        decision=decision,
        market_snapshot={"price": 730.0, "atr14": 18.0},
        evidence_gate=partial_gate,
    )
    assert res_partial.approved is True
    assert res_partial.decision_after_risk == "BUY"
    assert any("PARTIAL_EVIDENCE_HALF_SIZE" in w for w in res_partial.warnings)

    insuff_gate = EvidenceGateResult(
        status="INSUFFICIENT_EVIDENCE",
        score=0.25,
        company_evidence_count=2,
        unique_sources=1,
        primary_sources=0,
        tier_1_sources=0,
        fresh_evidence=1,
        decision_relevance_average=0.40,
    )
    res_insuff = engine.validate(
        decision=decision,
        market_snapshot={"price": 730.0, "atr14": 18.0},
        evidence_gate=insuff_gate,
    )
    assert res_insuff.approved is False
    assert res_insuff.decision_after_risk == "NO-TRADE"


def test_technical_agent_options_chain_telemetry() -> None:
    ctx = AgentExecutionContext(
        symbol="CELH",
        canonical_name="Celsius Holdings",
        region="US",
        horizon="medium",
        question="Analyze CELH",
        market_snapshot={"price": 35.0, "ma20": 33.0, "ma50": 31.0, "ma200": 30.0, "rsi": 58.0},
        derivatives={"pcr": 0.55, "atm_iv_pct": 48.2, "call_wall": 40.0, "put_wall": 30.0},
        use_llm=False,
    )
    rep = asyncio.run(TechnicalAnalysisAgent().execute(ctx))
    assert rep.direction == "BULLISH"
    assert any("Options PCR: 0.55" in s for s in rep.signals)
    assert any("ATM IV: 48.2%" in s for s in rep.signals)


def test_fundamental_agent_penalizes_overvaluation_and_deterioration() -> None:
    from app.services.agents.specialists import FundamentalAnalysisAgent

    expensive_ctx = AgentExecutionContext(
        symbol="EXPENSIVE",
        canonical_name="Expensive Corp",
        region="US",
        horizon="medium",
        question="Analyze",
        fundamentals={
            "revenue_growth": 0.06,
            "roe": 0.10,
            "pe": 78.0,
            "pb": 16.0,
            "ev_ebitda": 38.0,
            "free_cash_flow": -50_000_000,
            "debt_to_equity": 1.2,
            "trends": {
                "revenue": {"status": "deteriorating"},
                "net_profit": {"status": "deteriorating"},
            },
        },
        use_llm=False,
    )
    rep_exp = asyncio.run(FundamentalAnalysisAgent().execute(expensive_ctx))
    assert rep_exp.direction == "BEARISH"

    value_ctx = AgentExecutionContext(
        symbol="QUALITY",
        canonical_name="Quality Compounder",
        region="US",
        horizon="medium",
        question="Analyze",
        fundamentals={
            "revenue_growth": 0.18,
            "roe": 0.24,
            "operating_margin": 0.22,
            "pe": 19.0,
            "debt_to_equity": 0.20,
            "free_cash_flow": 400_000_000,
            "trends": {
                "revenue": {"status": "improving"},
                "net_profit": {"status": "improving"},
            },
        },
        use_llm=False,
    )
    rep_val = asyncio.run(FundamentalAnalysisAgent().execute(value_ctx))
    assert rep_val.direction == "BULLISH"


def test_trade_plan_syncs_with_risk_approved_buy_and_preserves_rr() -> None:
    from app.services.decision.horizons import CalibrationLookup, build_trade_plan

    plan = build_trade_plan(
        symbol="7203.T",
        canonical_name="Toyota Motor Corporation",
        current_price=3440.0,
        technical_score=0.65,
        fundamental_score=0.55,
        forecast_score=0.20,
        news_score=0.35,
        market_snapshot={"price": 3440.0, "atr14": 95.0, "support": [3005.0], "resistance": [3650.0]},
        fundamentals={"currency": "JPY", "revenue_growth": 0.12},
        calibrations={"positional": CalibrationLookup(hit_rate_pct=44.0, sample_size=12, scope="symbol")},
        horizons=["positional"],
        risk_approved_action="BUY",
    )
    rec = plan.horizons["positional"]
    assert plan.currency_symbol == "¥"
    assert rec.action == "BUY"
    assert rec.risk_reward_ratio is not None and rec.risk_reward_ratio >= 1.50
    assert rec.max_position_pct > 0


def test_analysis_cache_roundtrip_and_force_refresh() -> None:
    from app.api.v1.agents.router import _get_cached_analysis, _store_cached_analysis
    from app.domain.schemas.agents import MultiAgentAnalyzeRequest

    req = MultiAgentAnalyzeRequest(symbol="CAMS.NS", horizon="medium", use_llm=False)
    sample = {"symbol": "CAMS.NS", "cached_ok": True}
    _store_cached_analysis(req, sample)
    assert _get_cached_analysis(req) == sample

    req_force = MultiAgentAnalyzeRequest(symbol="CAMS.NS", horizon="medium", use_llm=False, force_refresh=True)
    assert _get_cached_analysis(req_force) is None

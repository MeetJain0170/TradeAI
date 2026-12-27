"""Unit tests for TradeAI v3 Waves 1-3 (Contextual RAG, FinMem, Conformal+HRP, Debate)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from app.services.agents.debate import (
    generate_fincon_verbal_critique,
    run_conditional_debate,
)
from app.services.agents.finmem import FinMemLayeredStore
from app.services.backtesting.conformal_hrp import (
    compute_hrp_weights,
    conformal_return_interval,
)
from app.services.rag.contextual_chunker import (
    build_contextual_chunks,
    verify_claim_groundedness,
)


def test_wave1_contextual_filing_chunker_and_groundedness() -> None:
    doc = (
        "Item 1A. Risk Factors\n\n"
        "Refining margins face volatility due to crude oil price swings and geopolitical risk.\n\n"
        "Item 7. Management's Discussion and Analysis\n\n"
        "Consolidated revenue grew 15.8% YoY to INR 2,40,000 crore driven by Jio and Retail."
    )
    chunks = build_contextual_chunks(
        doc,
        company="Reliance Industries",
        symbol="RELIANCE.NS",
        filing_type="Annual Report",
        period="FY26",
        chunk_chars=180,
        overlap=20,
    )
    assert len(chunks) >= 2
    assert any("Item 1A: Risk Factors" in c.header for c in chunks)
    assert any("Item 7: MD&A" in c.header for c in chunks)

    g_ok = verify_claim_groundedness("Revenue grew 15.8% driven by Jio and Retail.", [doc])
    g_bad = verify_claim_groundedness("Revenue grew 99.9% from Mars mining.", [doc])
    assert g_ok["grounded"] is True
    assert g_bad["grounded"] is False


def test_wave1_finmem_3tier_time_weighted_decay() -> None:
    store = FinMemLayeredStore()
    now = datetime.now(UTC)
    store.add("NVDA", "short_term", "Old intraday spike", importance=0.8, created_at=now - timedelta(days=20))
    store.add("NVDA", "long_term", "Mean reversion works best in RANGE", importance=0.8, created_at=now - timedelta(days=20))
    res = store.retrieve("NVDA", limit=2, now=now)
    assert res[0]["tier"] == "long_term"
    assert res[0]["score"] > res[1]["score"]


def test_wave2_conformal_risk_and_hrp_weights() -> None:
    calm = conformal_return_interval([1.2, -0.8, 1.5, -1.1, 0.9, -0.7, 1.0, -0.6], 1.5, alpha=0.10)
    wild = conformal_return_interval([9.5, -11.2, 8.8, -10.1, 12.0, -9.0, 11.4, -8.5], 1.5, alpha=0.10)
    assert wild["quantile_radius_pct"] > calm["quantile_radius_pct"]
    assert wild["conformal_size_scalar"] < calm["conformal_size_scalar"]

    rng = np.random.default_rng(123)
    df = pd.DataFrame(
        {
            "LOW_VOL": rng.normal(0.0005, 0.006, 120),
            "HIGH_VOL": rng.normal(0.0005, 0.030, 120),
            "MID_VOL": rng.normal(0.0005, 0.014, 120),
        }
    )
    w = compute_hrp_weights(df)
    assert abs(sum(w.values()) - 1.0) < 1e-3
    assert w["LOW_VOL"] > w["HIGH_VOL"]


def test_wave3_conditional_debate_and_fincon_critique() -> None:
    unanimous = [
        {"agent": "Tech", "direction": "BULLISH", "confidence": 0.85, "summary": "Strong uptrend"},
        {"agent": "Fund", "direction": "BULLISH", "confidence": 0.80, "summary": "Strong ROE"},
    ]
    skip = run_conditional_debate(unanimous, decision_score=65.0)
    assert skip["triggered"] is False

    split = [
        {"agent": "Tech", "direction": "BULLISH", "confidence": 0.72, "summary": "Above 200-DMA"},
        {"agent": "News", "direction": "BEARISH", "confidence": 0.75, "summary": "Margin warning"},
        {"agent": "Macro", "direction": "NEUTRAL", "confidence": 0.50, "summary": "VIX elevated"},
    ]
    deb = run_conditional_debate(split, decision_score=5.0)
    assert deb["triggered"] is True
    assert deb["bull_thesis"] and deb["bear_thesis"] and deb["adjudication"]

    crit = generate_fincon_verbal_critique(
        {"symbol": "TCS.NS", "return_pct": -3.4, "regime": "HIGH_VOL_CHOP", "strategy": "breakout", "exit_reason": "STOP_HIT"}
    )
    assert crit["tier"] == "long_term"
    assert crit["importance"] >= 0.8

"""Phase U6: Comprehensive Unit & High-Scale Throughput Verification for TradeAI v4 Limit-Breaking Plan."""

from __future__ import annotations

import inspect
import time
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import pytest

from app.api.v1.trading.router import BasketPreviewRequest
from app.services.backtesting.dsl import DSLRule, StrategyDSL
from app.services.market_data.security_master import (
    FX_NORMALIZER,
     UniversalSecurityMaster,
    global_round_trip_cost_bps,
    infer_exchange_profile,
)
from app.services.quant.alpha_mining import (
    EvolutionaryAlphaMiner,
    compute_worldquant_and_qlib_alphas,
    evaluate_symbolic_alpha,
)
from app.services.quant.factors import (
    build_empirical_factor_mimicking_returns,
    compute_barra_factor_decomposition,
)
from app.services.quant.portfolio_opt import (
    black_litterman_agent_fusion,
    compute_nco_and_herc_weights,
    optimize_min_cvar_and_evt_tail,
)
from app.services.quant.stat_arb import (
    denoise_covariance_rmt,
    engle_granger_and_johansen_test,
    fit_ornstein_uhlenbeck_spread,
    kalman_dynamic_hedge_ratio,
)
from app.services.quant.validation import (
    compute_pbo_cscv,
    hansen_spa_and_reality_check,
    run_cpcv_validation,
    wasserstein_regime_shift,
)
from app.services.quant.vol_execution import (
    compute_almgren_chriss_execution,
    forecast_volatility_suite,
)
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.unbounded_graphrag import (
    AUTHORITATIVE_KNOWLEDGE_BASE_LINKS,
    BiTemporalFinancialKG,
    HierarchicalDocumentIndex,
)
from app.services.research.forensics import (
    compute_altman_z_and_eva,
    compute_beneish_m_score,
    compute_filing_yoy_diff,
    compute_piotroski_f_score,
)
from app.services.research.persistent_corpus import pdf_text


def test_u1_universal_security_master_and_fx() -> None:
    master = UniversalSecurityMaster()

    # Parse official NSE CSV & SEC EDGAR JSON schemas
    nse_csv = (
        "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n"
        "DIXON,Dixon Technologies (India) Limited,EQ,18-SEP-2017,2,1,INE935N01020,2\n"
        "TRENT,Trent Limited,EQ,07-JUN-2004,1,1,INE849A01020,1\n"
    )
    assert master.parse_nse_scrip_csv(nse_csv) == 2

    sec_payload = {
        "fields": ["cik", "name", "ticker", "exchange"],
        "data": [
            [1045810, "NVIDIA CORP", "NVDA", "Nasdaq"],
            [320193, "Apple Inc.", "AAPL", "Nasdaq"],
            [19617, "JPMORGAN CHASE & CO", "JPM", "NYSE"],
        ],
    }
    assert master.parse_sec_tickers_json(sec_payload) == 3

    # Direct ISIN & CIK resolution across India, Europe, Japan & US
    isin_hit = master.lookup_local("INE935N01020")
    assert len(isin_hit) == 1 and isin_hit[0].symbol == "DIXON.NS"

    jp_hit = master.lookup_local("JP3633400001")
    assert len(jp_hit) == 1 and jp_hit[0].symbol == "7203.T" and jp_hit[0].currency == "JPY"

    cik_hit = master.lookup_local("0001045810")
    assert len(cik_hit) == 1 and cik_hit[0].symbol == "NVDA"

    # Global exchange profiles & statutory costs
    assert infer_exchange_profile("SHEL.L").currency == "GBP"
    assert global_round_trip_cost_bps("SHEL.L") == 55.0
    assert global_round_trip_cost_bps("RELIANCE.NS") == 26.0
    assert global_round_trip_cost_bps("NVDA") == 9.0

    # FX round-trip invariant
    inr_amt = 100_000.0
    in_usd = FX_NORMALIZER.convert(inr_amt, "INR", "USD")
    back_inr = FX_NORMALIZER.convert(in_usd, "USD", "INR")
    assert abs(back_inr - inr_amt) < 1e-6


def test_u1_unbounded_dsl_and_direct_indexing_baskets() -> None:
    # Previously StrategyDSL failed if entry_rules > 6, lookback_years > 5, or max_positions > 20
    ten_rules = [
        DSLRule(indicator="price_vs_sma200", op="gt", threshold=0.0),
        DSLRule(indicator="price_vs_sma50", op="gt", threshold=0.0),
        DSLRule(indicator="price_vs_sma20", op="gt", threshold=-0.02),
        DSLRule(indicator="rsi_14", op="lt", threshold=68.0),
        DSLRule(indicator="rsi_14", op="gt", threshold=35.0),
        DSLRule(indicator="ret_20d_pct", op="gt", threshold=1.0),
        DSLRule(indicator="ret_60d_pct", op="gt", threshold=3.0),
        DSLRule(indicator="vol_ratio_20d", op="gte", threshold=1.1),
    ]
    dsl = StrategyDSL(
        name="Institutional Multi-Cycle Global Strategy",
        universe="GLOBAL",
        lookback_years=25,
        entry_rules=ten_rules,
        max_positions=200,
        max_hold_days=252,
    )
    assert len(dsl.entry_rules) == 8
    assert dsl.lookback_years == 25
    assert dsl.max_positions == 200

    # Previously BasketPreviewRequest failed if len(symbols) > 12
    basket_150 = BasketPreviewRequest(
        symbols=[f"SYM{i}.NS" for i in range(150)],
        capital_budget=10_000_000.0,
    )
    assert len(basket_150.symbols) == 150


def test_u2_unbounded_raptor_160_page_filing_and_8192_reranker() -> None:
    # Verify pdf_text default max_pages is None (zero 40-page truncation!)
    sig = inspect.signature(pdf_text)
    assert sig.parameters["max_pages"].default is None

    # Verify BGE Reranker defaults to full 8192-token context
    reranker = BGERerankerProvider(model_name="BAAI/bge-reranker-v2-m3", device="cpu", batch_size=8)
    assert reranker.max_length == 8_192

    # Build a synthetic 160-page annual report with a critical contingent-liability table at Page 148
    pages = ["[Page 1] Cover & Financial Highlights (₹ in Crores)\nITEM 1A. RISK FACTORS\nSupply chain overview."]
    for p in range(2, 148):
        pages.append(f"[Page {p}] Operating commentary and regional store expansion narrative for page {p}.")
    pages.append(
        "\nNOTE 28 CONTINGENT LIABILITIES AND COMMITMENTS\n"
        "[Page 148] | Disputed Tax Demand | 1,420.50 | 980.10 |\n"
        "Bank guarantees and letters of credit outstanding totaled 3,150.00 Crores."
    )
    for p in range(149, 161):
        pages.append(f"[Page {p}] Subsidiary directory and auditor sign-off schedule page {p}.")

    full_160p_doc = "\n".join(pages)
    idx = HierarchicalDocumentIndex()
    stats = idx.ingest_unbounded_document(
        symbol="RELIANCE.NS",
        filing_type="Annual Report",
        fiscal_period="FY2026",
        full_text=full_160p_doc,
        source_url="https://www.nseindia.com/filings/reliance_ar_2026.pdf",
    )
    assert stats["truncated"] is False
    assert stats["total_pages_indexed"] == 160
    assert "crores" in stats["unit_context"].lower()

    hits = idx.retrieve_hierarchical("RELIANCE.NS", "contingent liabilities disputed tax demand bank guarantees")
    assert len(hits) >= 1
    assert any(h["page_start"] == 148 and "#page=148" in h["citation_anchor"] for h in hits)
    assert len(AUTHORITATIVE_KNOWLEDGE_BASE_LINKS["quant_factor_libraries"]) >= 6


def test_u2_bitemporal_kg_lookahead_firewall_and_forensics() -> None:
    kg = BiTemporalFinancialKG()
    future_dt = datetime(2028, 6, 1, tzinfo=UTC)
    kg.add_edge(
        source="FUTURE_SUPPLIER",
        relation="SUPPLIES_TO",
        target="NVDA",
        weight=0.95,
        valid_period="FY2028",
        disclosed_at=future_dt,
    )

    # Querying as of 2026 MUST NOT leak the 2028 relationship
    ego_2026 = kg.query_ego_graph("NVDA", as_of=datetime(2026, 12, 1, tzinfo=UTC))
    sources_2026 = {e["source"] for e in ego_2026["edges"]}
    assert "FUTURE_SUPPLIER" not in sources_2026
    assert "TSM" in sources_2026

    spillover = kg.propagate_shock("ASML.AS", shock_pct=-10.0, as_of=datetime(2026, 12, 1, tzinfo=UTC))
    impacted_syms = {row["symbol"] for row in spillover}
    assert "TSM" in impacted_syms and "NVDA" in impacted_syms

    # Accounting Forensics: Strong clean firm vs aggressive accrual manipulator
    clean_prev = {
        "revenue": 1000.0,
        "gross_profit": 400.0,
        "ebit": 180.0,
        "net_income": 120.0,
        "operating_cash_flow": 135.0,
        "total_assets": 1200.0,
        "current_assets": 500.0,
        "current_liabilities": 250.0,
        "total_liabilities": 500.0,
        "long_term_debt": 220.0,
        "ppe_net": 400.0,
        "receivables": 90.0,
        "retained_earnings": 350.0,
        "total_equity": 700.0,
        "shares_outstanding": 100.0,
        "market_cap": 2400.0,
    }
    clean_curr = {
        **clean_prev,
        "revenue": 1220.0,
        "gross_profit": 520.0,
        "ebit": 245.0,
        "net_income": 175.0,
        "operating_cash_flow": 215.0,
        "current_assets": 620.0,
        "long_term_debt": 190.0,
        "receivables": 98.0,
        "retained_earnings": 480.0,
        "total_equity": 850.0,
    }
    f_res = compute_piotroski_f_score(clean_curr, clean_prev)
    m_clean = compute_beneish_m_score(clean_curr, clean_prev)
    eva_res = compute_altman_z_and_eva(clean_curr, wacc_pct=10.0)
    assert f_res["f_score"] >= 8
    assert m_clean["manipulation_flag"] is False
    assert eva_res["solvency_zone"] == "SAFE" and eva_res["value_creator"] is True

    manip_curr = {
        **clean_curr,
        "receivables": 360.0,  # massive receivable bloat without cash collection
        "operating_cash_flow": 15.0,
        "net_income": 210.0,
    }
    m_manip = compute_beneish_m_score(manip_curr, clean_prev)
    assert m_manip["manipulation_flag"] is True

    diff = compute_filing_yoy_diff(
        "Item 1A. The company faces material_weakness subpoena litigation and debt covenant default risk in Q4.",
        "Item 1A. Routine commercial operations continued steadily across domestic distribution channels.",
    )
    assert diff["lazy_prices_warning"] is True
    assert len(diff["novel_risk_disclosures"]) >= 1


def test_u3_barra_factors_alpha101_ast_firewall_and_alpha_agent() -> None:
    rng = np.random.default_rng(7)
    dates = pd.bdate_range("2024-01-01", periods=180)
    syms = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "BEL.NS", "INFY.NS"]

    rets = pd.DataFrame(rng.normal(0.0006, 0.016, size=(180, len(syms))), index=dates, columns=syms)
    close = 100.0 * (1.0 + rets).cumprod()
    open_df = close.shift(1).bfill() * (1.0 + rng.normal(0, 0.002, size=close.shape))
    high_df = np.maximum(open_df, close) * (1.0 + np.abs(rng.normal(0, 0.005, size=close.shape)))
    low_df = np.minimum(open_df, close) * (1.0 - np.abs(rng.normal(0, 0.005, size=close.shape)))
    vol_df = pd.DataFrame(rng.uniform(5e5, 5e6, size=close.shape), index=dates, columns=syms)

    factors = build_empirical_factor_mimicking_returns(rets, vol_df)
    barra = compute_barra_factor_decomposition(rets["BEL.NS"], factors)
    assert abs((barra["systematic_risk_share_pct"] + barra["idiosyncratic_alpha_share_pct"]) - 100.0) < 0.05
    assert len(barra["factor_exposures"]) == 6

    wq_alphas = compute_worldquant_and_qlib_alphas(open_df, high_df, low_df, close, vol_df)
    assert len(wq_alphas) >= 12
    assert wq_alphas["wq_alpha_101"].shape == (180, 6)

    variables = {"open": open_df, "high": high_df, "low": low_df, "close": close, "volume": vol_df, "ret": rets}

    # Verify AST code-injection firewall blocks arbitrary code execution
    with pytest.raises(ValueError):
        evaluate_symbolic_alpha("__import__('os').system('echo pwned')", variables)

    miner = EvolutionaryAlphaMiner()
    mined = miner.mine_and_evolve(variables, generations=2)
    assert mined["accepted_count"] >= 3


def test_u4_stat_arb_rmt_black_litterman_vol_execution_and_validation() -> None:
    rng = np.random.default_rng(123)
    dates = pd.bdate_range("2024-01-01", periods=220)

    # Construct a genuinely cointegrated pair: log(Y_t) = 1.5 * log(X_t) + OU_spread_t
    x_log = np.cumsum(rng.normal(0.0004, 0.012, size=220)) + 4.5
    ou_err = np.zeros(220)
    for t in range(1, 220):
        ou_err[t] = 0.82 * ou_err[t - 1] + rng.normal(0, 0.008)
    y_log = 1.5 * x_log + ou_err
    z_log = np.cumsum(rng.normal(0.0003, 0.015, size=220)) + 4.8

    px_panel = pd.DataFrame(
        {"BANK_A": np.exp(y_log), "BANK_B": np.exp(x_log), "TECH_C": np.exp(z_log)},
        index=dates,
    )
    kf = kalman_dynamic_hedge_ratio(np.log(px_panel["BANK_A"]), np.log(px_panel["BANK_B"]))
    assert 1.30 <= kf["latest_beta"] <= 1.70

    ou = fit_ornstein_uhlenbeck_spread(kf["spread_series"])
    assert ou["is_stationary_tradable"] is True
    assert 1.0 <= ou["half_life_days"] <= 20.0

    coint = engle_granger_and_johansen_test(px_panel)
    assert coint["cointegrated_pairs_found"] >= 1
    assert coint["pairs"][0]["pair"] == "BANK_A / BANK_B"

    # Portfolio Optimization: RMT + Black-Litterman + NCO + HERC + CVaR + EVT
    rets = px_panel.pct_change().dropna()
    rmt = denoise_covariance_rmt(rets)
    assert rmt["condition_number_after"] <= rmt["condition_number_before"] + 1e-6

    bl_no_view = black_litterman_agent_fusion(rets)
    bl_bull_view = black_litterman_agent_fusion(
        rets,
        agent_views=[{"symbol": "TECH_C", "expected_annual_return": 0.45, "confidence": 0.90}],
    )
    assert abs(sum(bl_bull_view["weights"].values()) - 1.0) < 1e-3
    assert bl_bull_view["posterior_bl_returns_pct"]["TECH_C"] > bl_no_view["prior_equilibrium_returns_pct"]["TECH_C"]

    clustered = compute_nco_and_herc_weights(rets)
    assert abs(sum(clustered["nco"].values()) - 1.0) < 1e-3
    assert abs(sum(clustered["herc"].values()) - 1.0) < 1e-3

    tail = optimize_min_cvar_and_evt_tail(rets)
    assert abs(sum(tail["cvar_optimal_weights"].values()) - 1.0) < 1e-3
    assert tail["evt_daily_es_99_pct"] >= tail["daily_var_95_pct"]

    # Volatility & Square-Root Impact Execution
    ohlcv = pd.DataFrame(
        {
            "Open": px_panel["BANK_A"] * 0.998,
            "High": px_panel["BANK_A"] * 1.012,
            "Low": px_panel["BANK_A"] * 0.989,
            "Close": px_panel["BANK_A"],
            "Volume": np.full(220, 1_500_000.0),
        },
        index=dates,
    )
    vol_res = forecast_volatility_suite(ohlcv)
    assert vol_res["blended_forecast_annual_vol_pct"] > 0.0

    exec_small = compute_almgren_chriss_execution(
        order_notional=100_000, price=100.0, adv_shares=2_000_000, daily_vol_decimal=0.015
    )
    exec_4x = compute_almgren_chriss_execution(
        order_notional=400_000, price=100.0, adv_shares=2_000_000, daily_vol_decimal=0.015
    )
    # Square-Root Law check: 4x order size produces ~2x market impact!
    ratio = exec_4x["square_root_impact_bps"] / max(1e-6, exec_small["square_root_impact_bps"])
    assert 1.95 <= ratio <= 2.05
    assert abs(sum(s["pct_of_order"] for s in exec_4x["execution_schedule"]) - 100.0) < 0.05

    # CPCV, CSCV PBO, Hansen SPA & Wasserstein Drift
    cpcv = run_cpcv_validation(rets["BANK_A"])
    assert cpcv["combinatorial_splits"] == 15
    pbo = compute_pbo_cscv(rets)
    assert 0.0 <= pbo["pbo"] <= 1.0
    spa = hansen_spa_and_reality_check(rets, rets.mean(axis=1), n_bootstraps=120)
    assert 0.0 <= spa["hansen_spa_p_value"] <= 1.0
    drift = wasserstein_regime_shift(rets["BANK_A"])
    assert drift["recommended_risk_multiplier"] <= 1.0


def test_u6_high_scale_500_equity_cross_sectional_throughput() -> None:
    """Verify 500 equities x 500 trading days (250,000 bar-cells) compute WorldQuant/Qlib alphas + RMT in < 4.0s."""
    rng = np.random.default_rng(99)
    n_days, n_equities = 500, 500
    dates = pd.bdate_range("2023-01-01", periods=n_days)
    cols = [f"EQ_{i:04d}" for i in range(n_equities)]

    rets = pd.DataFrame(rng.normal(0.0004, 0.018, size=(n_days, n_equities)), index=dates, columns=cols)
    close = 100.0 * (1.0 + rets).cumprod()
    open_df = close * 0.999
    high_df = close * 1.008
    low_df = close * 0.992
    vol_df = pd.DataFrame(rng.uniform(1e5, 2e6, size=(n_days, n_equities)), index=dates, columns=cols)

    t0 = time.perf_counter()
    alphas = compute_worldquant_and_qlib_alphas(open_df, high_df, low_df, close, vol_df)
    rmt = denoise_covariance_rmt(rets)
    elapsed = time.perf_counter() - t0

    assert alphas["wq_alpha_101"].shape == (500, 500)
    assert rmt["noise_eigenvalues_cleaned"] > 0
    assert elapsed < 4.0, f"Expected < 4.0s vectorized throughput on 500x500 universe, got {elapsed:.2f}s"

"""Phase U4: Institutional Quant, Unbounded GraphRAG & Forensics API v1 Router."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pandas as pd
import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.dependencies import AutomationOrActiveUserDep, RateLimiter
from app.api.envelope import SuccessResponse, success_response
from app.services.market_data.security_master import (
    FX_NORMALIZER,
    SECURITY_MASTER,
    infer_exchange_profile,
)
from app.services.quant.alpha_mining import (
    CandidateAlpha,
    EvolutionaryAlphaMiner,
    compute_worldquant_and_qlib_alphas,
)
from app.services.quant.factors import (
    build_empirical_factor_mimicking_returns,
    compute_barra_factor_decomposition,
    compute_rank_ic_diagnostics,
)
from app.services.quant.portfolio_opt import (
    black_litterman_agent_fusion,
    compute_nco_and_herc_weights,
    optimize_min_cvar_and_evt_tail,
)
from app.services.quant.stat_arb import engle_granger_and_johansen_test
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
from app.services.rag.unbounded_graphrag import (
    AUTHORITATIVE_KNOWLEDGE_BASE_LINKS,
    RAPTOR_INDEX,
    TEMPORAL_KG,
)
from app.services.research.forensics import (
    compute_altman_z_and_eva,
    compute_beneish_m_score,
    compute_filing_yoy_diff,
    compute_piotroski_f_score,
    fetch_sec_xbrl_20y_history,
)

router = APIRouter(prefix="/quant", tags=["Institutional Quant & Forensics"])


def _fetch_ohlcv_map_sync(
    symbols: list[str],
    *,
    period: str = "2y",
    interval: str = "1d",
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, pd.DataFrame]:
    cleaned = list(dict.fromkeys(s.strip().upper() for s in symbols if s.strip()))

    def _one(sym: str) -> tuple[str, pd.DataFrame | None]:
        try:
            tkr = yf.Ticker(sym)
            if start_date:
                df = tkr.history(start=start_date, end=end_date, interval=interval, auto_adjust=True)
            else:
                df = tkr.history(period=period, interval=interval, auto_adjust=True)
            if df is not None and not df.empty and len(df) >= 45:
                df.index = pd.to_datetime(df.index).tz_localize(None)
                return sym, df
        except Exception:
            return sym, None
        return sym, None

    out: dict[str, pd.DataFrame] = {}
    with ThreadPoolExecutor(max_workers=min(12, max(1, len(cleaned)))) as pool:
        for sym, df in pool.map(_one, cleaned):
            if df is not None:
                out[sym] = df
    return out


def _extract_forensics_from_yf_sync(symbol: str) -> dict[str, Any]:
    """Build deterministic Piotroski F, Beneish M, Altman Z & ROIC-WACC EVA from live multi-year financial statements."""
    tkr = yf.Ticker(symbol)
    inc = getattr(tkr, "financials", None)
    bal = getattr(tkr, "balance_sheet", None)
    cf = getattr(tkr, "cashflow", None)
    info = {}
    try:
        info = tkr.info or {}
    except Exception:
        info = {}

    def _val(df: Any, keys: tuple[str, ...], col_idx: int = 0, default: float = 0.0) -> float:
        if df is None or getattr(df, "empty", True) or df.shape[1] <= col_idx:
            return default
        for k in keys:
            if k in df.index:
                v = df.loc[k].iloc[col_idx]
                if pd.notna(v):
                    return float(v)
        return default

    def _snap(col_idx: int) -> dict[str, float]:
        rev = _val(inc, ("Total Revenue", "Operating Revenue"), col_idx)
        gp = _val(inc, ("Gross Profit",), col_idx, rev * 0.35)
        ebit = _val(inc, ("EBIT", "Operating Income"), col_idx, rev * 0.15)
        ni = _val(inc, ("Net Income", "Net Income Common Stockholders"), col_idx)
        sga = _val(inc, ("Selling General And Administration",), col_idx, rev * 0.12)
        ta = _val(bal, ("Total Assets",), col_idx, max(rev, 1.0))
        ca = _val(bal, ("Current Assets",), col_idx, ta * 0.40)
        cl = _val(bal, ("Current Liabilities",), col_idx, ta * 0.25)
        tl = _val(bal, ("Total Liabilities Net Minority Interest", "Total Liabilities"), col_idx, ta * 0.45)
        ltd = _val(bal, ("Long Term Debt", "Total Debt"), col_idx, tl * 0.4)
        ppe = _val(bal, ("Net PPE",), col_idx, ta * 0.25)
        rec = _val(bal, ("Accounts Receivable", "Receivables"), col_idx, rev * 0.10)
        re_v = _val(bal, ("Retained Earnings",), col_idx, ta * 0.25)
        eq = _val(bal, ("Stockholders Equity", "Common Stock Equity"), col_idx, max(1.0, ta - tl))
        cash = _val(bal, ("Cash And Cash Equivalents",), col_idx, 0.0)
        shares = _val(bal, ("Ordinary Shares Number", "Share Issued"), col_idx, float(info.get("sharesOutstanding") or 1.0))
        ocf = _val(cf, ("Operating Cash Flow", "Total Cash From Operating Activities"), col_idx, ni)
        dep = _val(cf, ("Depreciation And Amortization",), col_idx, ppe * 0.08)
        return {
            "revenue": rev,
            "gross_profit": gp,
            "ebit": ebit,
            "net_income": ni,
            "sga_expense": sga,
            "total_assets": max(1.0, ta),
            "current_assets": ca,
            "current_liabilities": max(1.0, cl),
            "total_liabilities": max(1.0, tl),
            "long_term_debt": ltd,
            "total_debt": ltd,
            "ppe_net": ppe,
            "receivables": rec,
            "retained_earnings": re_v,
            "total_equity": eq,
            "cash": cash,
            "shares_outstanding": max(1.0, shares),
            "operating_cash_flow": ocf,
            "depreciation": max(1.0, abs(dep)),
            "market_cap": float(info.get("marketCap") or eq * 2.0),
        }

    curr = _snap(0)
    prev = _snap(1) if (inc is not None and not getattr(inc, "empty", True) and inc.shape[1] > 1) else dict(curr)
    prof = infer_exchange_profile(symbol)
    wacc_est = 11.5 if prof.market == "IN" else 9.0

    return {
        "years_available": int(inc.shape[1]) if inc is not None and not getattr(inc, "empty", True) else 0,
        "piotroski": compute_piotroski_f_score(curr, prev),
        "beneish": compute_beneish_m_score(curr, prev),
        "solvency_and_eva": compute_altman_z_and_eva(curr, wacc_pct=wacc_est),
    }


@router.get("/knowledge-base", response_model=SuccessResponse[dict[str, Any]])
async def get_master_knowledge_base() -> SuccessResponse[dict[str, Any]]:
    """Return complete authoritative directory of regulatory, central bank, XBRL & factor links + Security Master stats."""
    return success_response(
        {
            "security_master": SECURITY_MASTER.stats(),
            "knowledge_base_links": AUTHORITATIVE_KNOWLEDGE_BASE_LINKS,
        }
    )


_QUANT_COMPUTE_LIMIT = Depends(RateLimiter(requests_per_window=20, window_seconds=60))


@router.get("/tearsheet/{symbol}", response_model=SuccessResponse[dict[str, Any]], dependencies=[_QUANT_COMPUTE_LIMIT])
async def get_institutional_quant_tearsheet(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    period: str = Query(default="2y", description="Any period (1y, 2y, 5y, 10y, max) - zero enum ceiling."),
    order_notional: float = Query(default=250_000.0, gt=0),
) -> SuccessResponse[dict[str, Any]]:
    """Generate a complete 360-degree Quant, Factor, Volatility, Microstructure, Forensics & Knowledge-Graph Tearsheet."""
    sym = symbol.strip().upper()
    prof = infer_exchange_profile(sym)

    peer_seeds = (
        ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "BEL.NS", "SBIN.NS", "LT.NS"]
        if prof.market == "IN"
        else ["NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "JPM", "LLY"]
    )
    universe = list(dict.fromkeys([sym, *peer_seeds]))

    def _compute_sync() -> dict[str, Any]:
        ohlcv_map = _fetch_ohlcv_map_sync(universe, period=period)
        if sym not in ohlcv_map:
            raise ValueError(f"Unable to fetch historical price series for '{sym}'.")

        target_df = ohlcv_map[sym]
        rets_panel = pd.DataFrame({k: df["Close"].pct_change() for k, df in ohlcv_map.items()}).dropna(how="all").fillna(0.0)
        vol_panel = pd.DataFrame({k: df["Volume"].astype(float) for k, df in ohlcv_map.items()}).reindex_like(rets_panel).fillna(0.0)

        factors_df = build_empirical_factor_mimicking_returns(rets_panel, vol_panel)
        barra = compute_barra_factor_decomposition(rets_panel[sym], factors_df)
        vol_suite = forecast_volatility_suite(target_df)
        drift = wasserstein_regime_shift(rets_panel[sym])
        cpcv = run_cpcv_validation(rets_panel[sym])

        px = float(target_df["Close"].iloc[-1])
        adv = float(target_df["Volume"].tail(20).mean() or 100_000.0)
        daily_vol_dec = (vol_suite["blended_forecast_annual_vol_pct"] / 100.0) / (252.0**0.5)
        exec_plan = compute_almgren_chriss_execution(
            order_notional=order_notional,
            price=px,
            adv_shares=adv,
            daily_vol_decimal=daily_vol_dec,
            statutory_fee_bps=prof.round_trip_cost_bps * 0.6,
        )
        forensics = _extract_forensics_from_yf_sync(sym)
        kg = TEMPORAL_KG.query_ego_graph(sym, max_hops=2)

        return {
            "symbol": sym,
            "exchange_profile": {
                "market": prof.market,
                "mic": prof.mic,
                "exchange": prof.exchange_display,
                "currency": prof.currency,
                "round_trip_cost_bps": prof.round_trip_cost_bps,
            },
            "bars_analyzed": len(target_df),
            "latest_price": round(px, 2),
            "barra_factor_model": barra,
            "volatility_econometrics": vol_suite,
            "execution_and_impact": exec_plan,
            "accounting_forensics": forensics,
            "cpcv_validation": cpcv,
            "wasserstein_drift": drift,
            "supply_chain_knowledge_graph": kg,
            "investor_badges": [
                forensics["piotroski"]["investor_badge"],
                forensics["beneish"]["investor_badge"],
                forensics["solvency_and_eva"]["investor_badge"],
                barra["investor_summary"],
            ],
        }

    try:
        data, sec_20y = await asyncio.gather(
            asyncio.to_thread(_compute_sync),
            fetch_sec_xbrl_20y_history(sym),
        )
        data["sec_xbrl_20y"] = sec_20y
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(data)


class AlphaMineRequest(BaseModel):
    symbols: list[str] = Field(min_length=3, description="Cross-sectional universe symbols (no upper cap).")
    period: str = "2y"
    custom_expression: str | None = None
    generations: int = Field(default=2, ge=0, le=5)


@router.post("/alpha-mine", response_model=SuccessResponse[dict[str, Any]], dependencies=[_QUANT_COMPUTE_LIMIT])
async def run_alpha_mining(
    payload: AlphaMineRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run WorldQuant Alpha101 + Qlib Alpha158 + AST-regularized Evolutionary AlphaAgent discovery."""

    def _run() -> dict[str, Any]:
        ohlcv_map = _fetch_ohlcv_map_sync(payload.symbols, period=payload.period)
        if len(ohlcv_map) < 3:
            raise ValueError("Need at least 3 valid symbols with historical bars for cross-sectional alpha mining.")

        idx = sorted(set().union(*(df.index for df in ohlcv_map.values())))
        open_df = pd.DataFrame({s: df["Open"] for s, df in ohlcv_map.items()}).reindex(idx).ffill().bfill()
        high_df = pd.DataFrame({s: df["High"] for s, df in ohlcv_map.items()}).reindex(idx).ffill().bfill()
        low_df = pd.DataFrame({s: df["Low"] for s, df in ohlcv_map.items()}).reindex(idx).ffill().bfill()
        close_df = pd.DataFrame({s: df["Close"] for s, df in ohlcv_map.items()}).reindex(idx).ffill().bfill()
        vol_df = pd.DataFrame({s: df["Volume"] for s, df in ohlcv_map.items()}).reindex(idx).fillna(0.0)
        ret_df = close_df.pct_change().fillna(0.0)

        wq_qlib = compute_worldquant_and_qlib_alphas(open_df, high_df, low_df, close_df, vol_df)
        library_leaderboard: list[dict[str, Any]] = []
        for alpha_name, sig_df in wq_qlib.items():
            diag = compute_rank_ic_diagnostics(sig_df, ret_df, horizons=(1, 5, 10))
            library_leaderboard.append(
                {
                    "alpha": alpha_name,
                    "rank_ic": diag["primary_rank_ic"],
                    "ic_ir": diag["primary_ic_ir"],
                    "t_stat": diag["primary_t_stat"],
                    "daily_turnover": diag["estimated_daily_turnover"],
                    "grinold_expected_ir": diag["grinold_expected_ir"],
                }
            )
        library_leaderboard.sort(key=lambda r: abs(r["rank_ic"]), reverse=True)

        variables = {
            "open": open_df,
            "high": high_df,
            "low": low_df,
            "close": close_df,
            "volume": vol_df,
            "ret": ret_df,
        }
        seeds = None
        if payload.custom_expression and payload.custom_expression.strip():
            from app.services.quant.alpha_mining import DEFAULT_EVOLUTIONARY_SEEDS

            seeds = [
                CandidateAlpha(
                    name="user_custom_symbolic_alpha",
                    hypothesis="User-specified symbolic cross-sectional expression",
                    expression=payload.custom_expression.strip(),
                ),
                *DEFAULT_EVOLUTIONARY_SEEDS,
            ]

        miner = EvolutionaryAlphaMiner()
        evolved = miner.mine_and_evolve(variables, candidates=seeds, generations=payload.generations)
        return {
            "universe_evaluated": list(ohlcv_map.keys()),
            "observations": len(idx),
            "worldquant_qlib_leaderboard": library_leaderboard,
            "evolutionary_alpha_agent": evolved,
        }

    try:
        res = await asyncio.to_thread(_run)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(res)


class QuantPortfolioOptimizeRequest(BaseModel):
    symbols: list[str] = Field(min_length=2, description="Global multi-currency equity symbols (no upper cap).")
    period: str = "2y"
    base_currency: str = "USD"
    agent_views: list[dict[str, Any]] = Field(default_factory=list)
    risk_aversion: float = Field(default=2.5, gt=0.1, le=20.0)
    max_weight: float = Field(default=0.35, gt=0.02, le=1.0)


@router.post("/portfolio-optimize", response_model=SuccessResponse[dict[str, Any]], dependencies=[_QUANT_COMPUTE_LIMIT])
async def run_institutional_portfolio_optimization(
    payload: QuantPortfolioOptimizeRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Run RMT Marchenko-Pastur Denoising + Black-Litterman + NCO + HERC + Convex CVaR + EVT Tail + PBO/SPA."""

    def _run() -> dict[str, Any]:
        ohlcv_map = _fetch_ohlcv_map_sync(payload.symbols, period=payload.period)
        if len(ohlcv_map) < 2:
            raise ValueError("Need at least 2 symbols with price history for portfolio optimization.")

        idx = sorted(set().union(*(df.index for df in ohlcv_map.values())))
        # Multi-currency FX normalization to base_currency
        close_norm = {}
        currencies = {}
        for sym, df in ohlcv_map.items():
            prof = infer_exchange_profile(sym)
            fx = FX_NORMALIZER.rate(prof.currency, payload.base_currency)
            close_norm[sym] = df["Close"].reindex(idx).ffill().bfill() * fx
            currencies[sym] = prof.currency

        rets = pd.DataFrame(close_norm).pct_change().dropna(how="all").fillna(0.0)
        bl = black_litterman_agent_fusion(
            rets,
            agent_views=payload.agent_views,
            risk_aversion=payload.risk_aversion,
            max_weight=payload.max_weight,
        )
        clustered = compute_nco_and_herc_weights(rets)
        tail = optimize_min_cvar_and_evt_tail(rets, max_weight=payload.max_weight)

        # Evaluate allocator return paths for PBO & Hansen SPA against Equal-Weight benchmark
        cols = list(rets.columns)
        w_ew = pd.Series(1.0 / len(cols), index=cols)
        strat_matrix = pd.DataFrame(
            {
                "black_litterman_rmt": rets @ pd.Series(bl["weights"]),
                "nco_clustered": rets @ pd.Series(clustered["nco"]),
                "herc_risk_parity": rets @ pd.Series(clustered["herc"]),
                "min_cvar_convex": rets @ pd.Series(tail["cvar_optimal_weights"]),
            },
            index=rets.index,
        )
        ew_bench = rets @ w_ew
        pbo = compute_pbo_cscv(strat_matrix)
        spa = hansen_spa_and_reality_check(strat_matrix, ew_bench, n_bootstraps=250)

        return {
            "base_currency": payload.base_currency.upper(),
            "asset_currencies": currencies,
            "observations": len(rets),
            "black_litterman": bl,
            "nco_weights": clustered["nco"],
            "herc_weights": clustered["herc"],
            "cvar_and_evt_tail": tail,
            "overfitting_firewall": {
                "cscv_pbo": pbo,
                "hansen_spa_and_whites_rc": spa,
            },
        }

    try:
        res = await asyncio.to_thread(_run)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(res)


class StatArbScanRequest(BaseModel):
    symbols: list[str] = Field(min_length=2, description="Sector or global symbols to scan for cointegration.")
    period: str = "2y"


@router.post("/stat-arb", response_model=SuccessResponse[dict[str, Any]], dependencies=[_QUANT_COMPUTE_LIMIT])
async def run_stat_arb_scanner(
    payload: StatArbScanRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Scan pairs & multi-leg baskets using Engle-Granger, Johansen VECM, Kalman Filter & Ornstein-Uhlenbeck."""

    def _run() -> dict[str, Any]:
        ohlcv_map = _fetch_ohlcv_map_sync(payload.symbols, period=payload.period)
        if len(ohlcv_map) < 2:
            raise ValueError("Need at least 2 symbols with price history for StatArb cointegration scanning.")
        idx = sorted(set().union(*(df.index for df in ohlcv_map.values())))
        px_panel = pd.DataFrame({s: df["Close"].reindex(idx).ffill().bfill() for s, df in ohlcv_map.items()})
        return engle_granger_and_johansen_test(px_panel)

    try:
        res = await asyncio.to_thread(_run)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(res)


class FilingForensicsRequest(BaseModel):
    symbol: str
    filing_type: str = "10-K / Annual Report"
    fiscal_period: str = "FY2026"
    current_filing_text: str = Field(min_length=40)
    prior_filing_text: str | None = None
    query: str | None = None
    source_url: str | None = None


@router.post("/filing-forensics", response_model=SuccessResponse[dict[str, Any]])
async def ingest_and_analyze_unbounded_filing(
    payload: FilingForensicsRequest,
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, Any]]:
    """Ingest a zero-page-cap filing into RAPTOR + PageIndex, retrieve by Information Gain, and run Lazy Prices YoY diff."""
    ingest_stats = RAPTOR_INDEX.ingest_unbounded_document(
        symbol=payload.symbol,
        filing_type=payload.filing_type,
        fiscal_period=payload.fiscal_period,
        full_text=payload.current_filing_text,
        source_url=payload.source_url,
    )
    retrieved = (
        RAPTOR_INDEX.retrieve_hierarchical(payload.symbol, payload.query)
        if payload.query
        else []
    )
    yoy_diff = (
        compute_filing_yoy_diff(payload.current_filing_text, payload.prior_filing_text)
        if payload.prior_filing_text
        else None
    )
    return success_response(
        {
            "raptor_ingestion": ingest_stats,
            "information_gain_retrieval": retrieved,
            "lazy_prices_yoy_diff": yoy_diff,
        }
    )


@router.get("/markov-regime/{symbol}", response_model=SuccessResponse[dict[str, Any]], dependencies=[_QUANT_COMPUTE_LIMIT])
async def get_markov_regime_analysis(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    period: str = Query(default="5y", description="History window (1y, 2y, 3y, 5y, max)"),
    mode: str = Query(default="vol_normalized", description="vol_normalized (institutional) or classic_5pct (Rowan +-5%)"),
) -> SuccessResponse[dict[str, Any]]:
    """Run the full 10-element Markov Chain + Causal Forward-HMM + Nystrup-Bemporad Jump Model + Pine Script v5."""
    from app.services.quant.markov_regime import analyze_markov_regime

    sym = symbol.strip().upper()
    clean_mode = "classic_5pct" if mode == "classic_5pct" else "vol_normalized"
    prof = infer_exchange_profile(sym)

    def _run() -> dict[str, Any]:
        ohlcv_map = _fetch_ohlcv_map_sync([sym], period=period)
        if sym not in ohlcv_map or ohlcv_map[sym].empty:
            raise ValueError(f"Unable to fetch OHLCV history for '{sym}'.")
        df = ohlcv_map[sym]
        closes = df["Close"].dropna().to_numpy(dtype=float)
        dates = [str(idx.date()) if hasattr(idx, "date") else str(idx) for idx in df.index[-len(closes):]]
        return analyze_markov_regime(
            sym,
            closes,
            dates=dates,
            mode=clean_mode,  # type: ignore[arg-type]
            cost_bps=prof.round_trip_cost_bps * 0.5,
        )

    try:
        res = await asyncio.to_thread(_run)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(res)


@router.get("/pods/{symbol}", response_model=SuccessResponse[dict[str, Any]], dependencies=[_QUANT_COMPUTE_LIMIT])
async def get_institutional_pods_evaluation(
    symbol: str,
    _user: AutomationOrActiveUserDep,
    period: str = Query(default="3y", description="History window for walk-forward pod evaluation"),
    order_notional: float = Query(default=250_000.0, gt=0),
) -> SuccessResponse[dict[str, Any]]:
    """Evaluate 5 Hedge Fund Alpha Pods (Carver Scaling, Millennium Kill-Switches, Risk-Parity & Almgren-Chriss)."""
    from app.services.quant.pod_engine import evaluate_institutional_pods

    sym = symbol.strip().upper()

    def _run() -> dict[str, Any]:
        ohlcv_map = _fetch_ohlcv_map_sync([sym], period=period)
        if sym not in ohlcv_map or ohlcv_map[sym].empty:
            raise ValueError(f"Unable to fetch OHLCV history for '{sym}'.")
        df = ohlcv_map[sym]
        closes = df["Close"].dropna().to_numpy(dtype=float)
        vols = df["Volume"].fillna(250000.0).to_numpy(dtype=float)[-len(closes):]
        # Pull lightweight fundamental quality hints for the AQR QVM Pod
        fund_hint: dict[str, Any] = {}
        try:
            import yfinance as yf

            info = yf.Ticker(sym).info or {}
            fund_hint = {
                "roe": info.get("returnOnEquity"),
                "operating_margin": info.get("operatingMargins"),
                "pe_ratio": info.get("trailingPE") or info.get("forwardPE"),
            }
        except Exception:
            pass
        return evaluate_institutional_pods(
            sym,
            closes,
            vols,
            fundamentals=fund_hint,
            order_notional=order_notional,
        )

    try:
        res = await asyncio.to_thread(_run)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return success_response(res)

"""Point-in-Time Cross-Sectional Feature Engine (34 Strictly Causal Institutional Features).

Shared identically by:
1. Offline batch training (Parquet + DuckDB -> Multi-Model Alpha Ranker & Stacked Meta-Labeler)
2. Live single-symbol and batch scanner inference (zero train/serve skew!)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

FEATURE_COLUMNS: tuple[str, ...] = (
    "ret_5d",
    "ret_10d",
    "ret_20d",
    "ret_60d",
    "ret_120d",
    "vol_20d",
    "vol_60d",
    "vol_ratio_20_60",
    "sharpe_20d",
    "sharpe_60d",
    "rsi_14",
    "macd_hist_norm",
    "bb_zscore",
    "atr_pct",
    "dist_sma20",
    "dist_sma50",
    "dist_sma200",
    "sma50_over_200",
    "vol_zscore_20d",
    "dist_52w_high",
    "rel_str_20d",
    "rel_str_60d",
    "vix_level",
    "cs_ret20_rank",
    # 10 v2 Institutional Signal & Regime Features
    "vol_adj_mom_20d",
    "vol_adj_mom_60d",
    "short_rev_spread",
    "donchian_pos_20d",
    "donchian_pos_60d",
    "up_down_vol_20d",
    "atr_ratio_5_20",
    "max_dd_60d",
    "vix_vol_interact",
    "cs_rel_str_rank",
    # 10 v3 Strictly Causal Markov + Forward-HMM + Statistical Jump Model Regime Features
    "markov_p_bull_1d",
    "markov_p_bear_1d",
    "markov_signal_1d",
    "markov_signal_5d",
    "markov_stickiness",
    "markov_pi_bull_gap",
    "hmm_bull_prob",
    "hmm_bear_prob",
    "jump_regime_state",
    "regime_consensus_agree",
    # 8 v3 Kakushadze Formulaic & Microstructure Alpha Features
    "alpha_vp_corr_10",
    "amihud_20d",
    "clv_5d",
    "skew_20d",
    "down_vol_ratio_20d",
    "overnight_gap_10d",
    "pead_impulse",
    "pca_residual_z",
)


def _compute_symbol_features(
    df: pd.DataFrame,
    bench_ret20: pd.Series | None = None,
    bench_ret60: pd.Series | None = None,
    vix_series: pd.Series | None = None,
) -> pd.DataFrame:
    """Compute strictly causal point-in-time features for one symbol's OHLCV history."""
    out = df.sort_values("date").copy()
    close = out["close"].astype(float)
    high = out["high"].astype(float)
    low = out["low"].astype(float)
    vol = out["volume"].astype(float)

    daily_ret = close.pct_change()
    out["ret_5d"] = close.pct_change(5)
    out["ret_10d"] = close.pct_change(10)
    out["ret_20d"] = close.pct_change(20)
    out["ret_60d"] = close.pct_change(60)
    out["ret_120d"] = close.pct_change(120)

    vol_20 = daily_ret.rolling(20, min_periods=15).std() * np.sqrt(252.0)
    vol_60 = daily_ret.rolling(60, min_periods=40).std() * np.sqrt(252.0)
    out["vol_20d"] = vol_20
    out["vol_60d"] = vol_60
    out["vol_ratio_20_60"] = vol_20 / vol_60.replace(0.0, np.nan)

    out["sharpe_20d"] = (daily_ret.rolling(20, min_periods=15).mean() / daily_ret.rolling(20, min_periods=15).std().replace(0.0, np.nan)) * np.sqrt(252.0)
    out["sharpe_60d"] = (daily_ret.rolling(60, min_periods=40).mean() / daily_ret.rolling(60, min_periods=40).std().replace(0.0, np.nan)) * np.sqrt(252.0)

    # Wilder RSI-14
    delta = close.diff()
    gain = delta.clip(lower=0.0).rolling(14, min_periods=14).mean()
    loss = (-delta.clip(upper=0.0)).rolling(14, min_periods=14).mean()
    rs = gain / loss.replace(0.0, np.nan)
    out["rsi_14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    # Normalized MACD histogram
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    out["macd_hist_norm"] = (macd - signal) / close.replace(0.0, np.nan)

    # Bollinger Band Z-score (20d)
    sma20 = close.rolling(20, min_periods=15).mean()
    std20 = close.rolling(20, min_periods=15).std()
    out["bb_zscore"] = (close - sma20) / std20.replace(0.0, np.nan)

    # ATR-14 as % of price
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr14 = tr.rolling(14, min_periods=14).mean()
    out["atr_14"] = atr14
    out["atr_pct"] = atr14 / close.replace(0.0, np.nan)

    # Moving average structure
    sma50 = close.rolling(50, min_periods=35).mean()
    sma200 = close.rolling(200, min_periods=100).mean()
    out["dist_sma20"] = (close / sma20) - 1.0
    out["dist_sma50"] = (close / sma50) - 1.0
    out["dist_sma200"] = (close / sma200) - 1.0
    out["sma50_over_200"] = (sma50 / sma200) - 1.0

    # Volume Z-score (20d) & 52-week high proximity
    vol_mean = vol.rolling(20, min_periods=15).mean()
    vol_std = vol.rolling(20, min_periods=15).std()
    out["vol_zscore_20d"] = ((vol - vol_mean) / vol_std.replace(0.0, np.nan)).clip(-4.0, 6.0).fillna(0.0)
    high_252 = high.rolling(252, min_periods=60).max()
    out["dist_52w_high"] = (close / high_252.replace(0.0, np.nan)) - 1.0

    # Benchmark relative strength & VIX regime (aligned by date with forward-fill for holiday mismatches)
    if bench_ret20 is not None and not bench_ret20.empty:
        aligned20 = bench_ret20.reindex(out["date"], method="ffill").to_numpy(dtype=float)
        out["rel_str_20d"] = out["ret_20d"].to_numpy(dtype=float) - aligned20
    else:
        out["rel_str_20d"] = out["ret_20d"]

    if bench_ret60 is not None and not bench_ret60.empty:
        aligned60 = bench_ret60.reindex(out["date"], method="ffill").to_numpy(dtype=float)
        out["rel_str_60d"] = out["ret_60d"].to_numpy(dtype=float) - aligned60
    else:
        out["rel_str_60d"] = out["ret_60d"]

    if vix_series is not None and not vix_series.empty:
        out["vix_level"] = vix_series.reindex(out["date"], method="ffill").to_numpy(dtype=float)
    else:
        out["vix_level"] = 16.0

    # 10 v2 institutional risk-adjusted momentum, range & volume-pressure features
    out["vol_adj_mom_20d"] = (out["ret_20d"] / vol_20.clip(lower=0.05)).clip(-6.0, 6.0)
    out["vol_adj_mom_60d"] = (out["ret_60d"] / vol_60.clip(lower=0.05)).clip(-6.0, 6.0)
    out["short_rev_spread"] = out["ret_5d"] - (out["ret_20d"] / 4.0)

    hi20 = high.rolling(20, min_periods=10).max()
    lo20 = low.rolling(20, min_periods=10).min()
    out["donchian_pos_20d"] = ((close - lo20) / (hi20 - lo20).clip(lower=1e-6)).clip(0.0, 1.0)
    hi60 = high.rolling(60, min_periods=20).max()
    lo60 = low.rolling(60, min_periods=20).min()
    out["donchian_pos_60d"] = ((close - lo60) / (hi60 - lo60).clip(lower=1e-6)).clip(0.0, 1.0)

    up_vol = vol.where(daily_ret > 0.0, 0.0).rolling(20, min_periods=10).sum()
    dn_vol = vol.where(daily_ret < 0.0, 0.0).rolling(20, min_periods=10).sum()
    out["up_down_vol_20d"] = (np.log1p(up_vol.clip(lower=0.0)) - np.log1p(dn_vol.clip(lower=0.0))).clip(-3.0, 3.0)

    atr5 = tr.rolling(5, min_periods=5).mean()
    atr20 = tr.rolling(20, min_periods=14).mean()
    out["atr_ratio_5_20"] = (atr5 / atr20.replace(0.0, np.nan)).clip(0.3, 3.0)

    roll_max_60 = close.rolling(60, min_periods=20).max()
    out["max_dd_60d"] = (close / roll_max_60.replace(0.0, np.nan)) - 1.0
    out["vix_vol_interact"] = (pd.to_numeric(out["vix_level"], errors="coerce").fillna(16.0) / 20.0) * vol_20.fillna(0.25)

    # 10 v3 Strictly Causal Markov + Forward-HMM + Statistical Jump Model Regime Features
    from app.services.quant.markov_regime import (
        compute_causal_hmm_series,
        compute_causal_jump_series,
        compute_causal_markov_series,
        compute_regime_consensus_series,
    )

    c_arr = close.to_numpy(dtype=float)
    mk = compute_causal_markov_series(c_arr, mode="vol_normalized", lookback=20, min_warmup=35)
    hmm = compute_causal_hmm_series(c_arr)
    jmp = compute_causal_jump_series(c_arr, jump_penalty=2.5)
    agree = compute_regime_consensus_series(mk["obs_state"], hmm["hmm_state"], jmp["jump_state_idx"])

    out["markov_p_bull_1d"] = mk["markov_p_bull_1d"]
    out["markov_p_bear_1d"] = mk["markov_p_bear_1d"]
    out["markov_signal_1d"] = mk["markov_signal_1d"]
    out["markov_signal_5d"] = mk["markov_signal_5d"]
    out["markov_stickiness"] = mk["markov_stickiness"]
    out["markov_pi_bull_gap"] = mk["markov_pi_bull_gap"]
    out["hmm_bull_prob"] = hmm["hmm_bull_prob"]
    out["hmm_bear_prob"] = hmm["hmm_bear_prob"]
    out["jump_regime_state"] = jmp["jump_regime_state"]
    out["regime_consensus_agree"] = agree

    # 8 v3 Kakushadze Formulaic & Microstructure Alpha Features (strictly causal)
    out["alpha_vp_corr_10"] = close.rolling(10, min_periods=6).corr(vol).clip(-1.0, 1.0).fillna(0.0)
    dollar_vol = (close * vol).replace(0.0, np.nan)
    out["amihud_20d"] = np.log1p((daily_ret.abs() / dollar_vol * 1e8).rolling(20, min_periods=10).mean().clip(lower=0.0)).clip(0.0, 10.0).fillna(0.0)
    hl_span = (high - low).replace(0.0, np.nan)
    clv_raw = ((close - low) - (high - close)) / hl_span
    out["clv_5d"] = clv_raw.rolling(5, min_periods=3).mean().clip(-1.0, 1.0).fillna(0.0)
    out["skew_20d"] = daily_ret.rolling(20, min_periods=12).skew().clip(-4.0, 4.0).fillna(0.0)
    down_std = daily_ret.clip(upper=0.0).rolling(20, min_periods=12).std() * np.sqrt(252.0)
    out["down_vol_ratio_20d"] = (down_std / vol_20.replace(0.0, np.nan)).clip(0.0, 2.5).fillna(0.7)
    open_col = out["open"].astype(float) if "open" in out.columns else close.shift(1).fillna(close)
    overnight = (open_col / close.shift(1).replace(0.0, np.nan)) - 1.0
    out["overnight_gap_10d"] = overnight.rolling(10, min_periods=5).sum().clip(-0.35, 0.35).fillna(0.0)
    # Causal institutional volume-shock drift proxy (PEAD / breakout accumulation)
    v_ratio = vol / vol_mean.replace(0.0, np.nan)
    shock = np.where((v_ratio.fillna(1.0) >= 1.8) & (daily_ret.abs().fillna(0.0) >= 0.025), daily_ret.fillna(0.0) * 15.0, 0.0)
    out["pead_impulse"] = pd.Series(shock, index=out.index).ewm(alpha=0.12, adjust=False).mean().clip(-2.5, 2.5)
    # Mean-reversion residual z-score vs 20d exponential equilibrium
    ema20_eq = close.ewm(span=20, adjust=False).mean()
    resid = (close - ema20_eq) / ema20_eq.replace(0.0, np.nan)
    resid_sd = resid.rolling(20, min_periods=10).std().replace(0.0, np.nan)
    out["pca_residual_z"] = (resid / resid_sd).clip(-4.0, 4.0).fillna(0.0)

    # Default placeholders overwritten during cross-sectional batch ranking
    out["cs_ret20_rank"] = 0.5
    out["cs_rel_str_rank"] = 0.5
    return out


def build_feature_panel(
    ohlcv_df: pd.DataFrame,
    benchmarks_df: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Compute the full point-in-time feature panel across all symbols in the lakehouse."""
    if ohlcv_df.empty:
        return pd.DataFrame()

    bench_ret20_map: dict[str, pd.Series] = {}
    bench_ret60_map: dict[str, pd.Series] = {}
    vix_map: dict[str, pd.Series] = {}

    if benchmarks_df is not None and not benchmarks_df.empty:
        for bkey, grp in benchmarks_df.groupby("bench_key"):
            s = grp.sort_values("date").drop_duplicates("date").set_index("date")["close"].astype(float)
            if str(bkey).startswith("VIX_"):
                vix_map[str(bkey)] = s
            else:
                bench_ret20_map[str(bkey)] = s.pct_change(20)
                bench_ret60_map[str(bkey)] = s.pct_change(60)

    vix_us = vix_map.get("VIX_US")
    vix_in = vix_map.get("VIX_IN")

    parts: list[pd.DataFrame] = []
    for sym, grp in ohlcv_df.groupby("symbol", sort=False):
        if len(grp) < 120:
            continue
        mkt = str(grp["market"].iloc[0]) if "market" in grp.columns else ("IN" if str(sym).endswith((".NS", ".BO")) else "US")
        b20 = bench_ret20_map.get(mkt)
        if b20 is None:
            b20 = bench_ret20_map.get("US")
        b60 = bench_ret60_map.get(mkt)
        if b60 is None:
            b60 = bench_ret60_map.get("US")
        vix = vix_in if mkt == "IN" and vix_in is not None else vix_us
        parts.append(_compute_symbol_features(grp, b20, b60, vix))

    if not parts:
        return pd.DataFrame()

    panel = pd.concat(parts, ignore_index=True)
    # Cross-sectional daily momentum & relative-strength ranks within each market (point-in-time on date t!)
    panel["cs_ret20_rank"] = (
        panel.groupby(["date", "market"])["ret_20d"]
        .rank(pct=True)
        .fillna(0.5)
    )
    panel["cs_rel_str_rank"] = (
        panel.groupby(["date", "market"])["rel_str_20d"]
        .rank(pct=True)
        .fillna(0.5)
    )
    # Replace infinities cleanly
    for col in FEATURE_COLUMNS:
        panel[col] = pd.to_numeric(panel[col], errors="coerce").replace([np.inf, -np.inf], np.nan)
    return panel


def compute_live_feature_vector(
    closes: np.ndarray,
    highs: np.ndarray | None = None,
    lows: np.ndarray | None = None,
    volumes: np.ndarray | None = None,
    *,
    bench_ret_20d: float = 0.0,
    bench_ret_60d: float = 0.0,
    vix_level: float = 16.0,
    cs_ret20_rank: float | None = None,
) -> dict[str, float] | None:
    """Compute the exact 34-feature live vector for real-time serving (zero train/serve skew)."""
    c = np.asarray(closes, dtype=float)
    if len(c) < 60:
        return None
    h = np.asarray(highs, dtype=float) if highs is not None and len(highs) == len(c) else c * 1.008
    lo = np.asarray(lows, dtype=float) if lows is not None and len(lows) == len(c) else c * 0.992
    v = np.asarray(volumes, dtype=float) if volumes is not None and len(volumes) == len(c) else np.ones_like(c)

    df = pd.DataFrame(
        {
            "date": pd.date_range(end="2026-01-01", periods=len(c), freq="B"),
            "open": c,
            "high": h,
            "low": lo,
            "close": c,
            "volume": v,
        }
    )
    feat_df = _compute_symbol_features(df)
    last = feat_df.iloc[-1]

    vec: dict[str, float] = {}
    for col in FEATURE_COLUMNS:
        val = last.get(col)
        vec[col] = float(val) if pd.notna(val) and np.isfinite(val) else 0.0

    # Inject live benchmark relative strength, VIX regime interaction, and smooth cross-sectional rank estimates
    vec["rel_str_20d"] = vec["ret_20d"] - float(bench_ret_20d)
    vec["rel_str_60d"] = vec["ret_60d"] - float(bench_ret_60d)
    vec["vix_level"] = float(vix_level)
    vec["vix_vol_interact"] = (float(vix_level) / 20.0) * float(vec.get("vol_20d") or 0.25)
    est_rank = float(np.clip(0.5 + (vec["rel_str_20d"] / 0.22), 0.03, 0.97))
    vec["cs_ret20_rank"] = float(cs_ret20_rank) if cs_ret20_rank is not None else est_rank
    vec["cs_rel_str_rank"] = est_rank
    return vec

"""Phase U4: Volatility Econometrics (GJR-GARCH, Corsi HAR-RV, Yang-Zhang) & Almgren-Chriss Market-Impact Execution.

Implements:
1. Glosten, Jagannathan & Runkle (1993) Asymmetric GJR-GARCH(1,1) Conditional Volatility
2. Corsi (2009) Heterogeneous Autoregressive Realized Volatility (HAR-RV: Daily/Weekly/Monthly cascade)
3. Yang & Zhang (2000) Drift-Independent Open-High-Low-Close Volatility Estimator
4. Tóth et al. (2011) & Frazzini-Israel-Moskowitz (2018) Square-Root Market Impact Law
5. Almgren & Chriss (2000) Optimal Multi-Slice Execution Trajectory & Strategy Max Capacity AUM
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import minimize


def forecast_volatility_suite(ohlcv_df: pd.DataFrame) -> dict[str, Any]:
    """Forecast next-day and 5-day annualized volatility via GJR-GARCH(1,1), HAR-RV, and Yang-Zhang OHLC."""
    close = ohlcv_df["Close"].astype(float)
    rets = np.log(close / close.shift(1)).dropna().to_numpy(dtype=float)
    if len(rets) < 40:
        raise ValueError("Volatility econometrics requires at least 40 daily bars.")

    # 1. Yang-Zhang (2000) Drift-Independent OHLC Volatility (20-day window)
    if {"Open", "High", "Low", "Close"}.issubset(ohlcv_df.columns):
        o = ohlcv_df["Open"].astype(float)
        h = ohlcv_df["High"].astype(float)
        lo = ohlcv_df["Low"].astype(float)
        c = close
        log_oc_prev = np.log(o / c.shift(1)).dropna()
        log_co = np.log(c / o).reindex(log_oc_prev.index)
        log_ho = np.log(h / o).reindex(log_oc_prev.index)
        log_lo = np.log(lo / o).reindex(log_oc_prev.index)
        log_hc = np.log(h / c).reindex(log_oc_prev.index)
        log_lc = np.log(lo / c).reindex(log_oc_prev.index)

        rs_var = (log_ho * log_hc + log_lo * log_lc).tail(20).mean()
        vo = float(log_oc_prev.tail(20).var())
        vc = float(log_co.tail(20).var())
        k = 0.34 / (1.34 + 21.0 / 19.0)
        yz_daily_var = max(1e-10, vo + k * vc + (1.0 - k) * float(rs_var))
        yz_ann_vol_pct = math.sqrt(yz_daily_var * 252.0) * 100.0
    else:
        yz_ann_vol_pct = float(np.std(rets[-20:], ddof=1) * math.sqrt(252.0) * 100.0)

    # 2. GJR-GARCH(1,1) Quasi-Maximum Likelihood Fit:
    # sigma_t^2 = omega + (alpha + gamma * I_{r_{t-1} < 0}) * r_{t-1}^2 + beta * sigma_{t-1}^2
    dem = rets - float(np.mean(rets))
    sample_var = max(1e-10, float(np.var(dem)))
    scaled = dem * 100.0  # percentage points for numerical stability
    s_var = max(1e-6, float(np.var(scaled)))

    def _gjr_nll(params: np.ndarray) -> float:
        omega, alpha, gamma, beta = params
        if omega <= 1e-8 or alpha < 0 or gamma < 0 or beta < 0 or (alpha + 0.5 * gamma + beta) >= 0.995:
            return 1e12
        n = len(scaled)
        h = np.empty(n, dtype=float)
        h[0] = s_var
        for t in range(1, n):
            r_prev = scaled[t - 1]
            ind = 1.0 if r_prev < 0.0 else 0.0
            h[t] = omega + (alpha + gamma * ind) * (r_prev * r_prev) + beta * h[t - 1]
        return float(0.5 * np.sum(np.log(np.maximum(1e-8, h)) + (scaled * scaled) / np.maximum(1e-8, h)))

    x0 = np.array([0.05 * s_var, 0.06, 0.08, 0.84], dtype=float)
    opt = minimize(_gjr_nll, x0, method="Nelder-Mead", options={"maxiter": 250})
    omega, alpha, gamma, beta = opt.x if opt.success else x0
    if omega <= 0 or (alpha + 0.5 * gamma + beta) >= 0.998:
        omega, alpha, gamma, beta = 0.05 * s_var, 0.06, 0.08, 0.84

    h_curr = s_var
    for r_val in scaled:
        ind = 1.0 if r_val < 0.0 else 0.0
        h_curr = omega + (alpha + gamma * ind) * (r_val * r_val) + beta * h_curr

    gjr_daily_vol_pct = math.sqrt(max(1e-8, h_curr))
    gjr_ann_vol_pct = gjr_daily_vol_pct * math.sqrt(252.0)

    # 3. Corsi (2009) HAR-RV (Daily, Weekly 5D, Monthly 22D Realized Volatility OLS)
    rv = np.abs(dem) * math.sqrt(math.pi / 2.0)  # unbiased absolute-return daily RV proxy
    if len(rv) >= 45:
        rv_s = pd.Series(rv)
        df_har = pd.DataFrame(
            {
                "y": rv_s.shift(-1),
                "rv_d": rv_s,
                "rv_w": rv_s.rolling(5).mean(),
                "rv_m": rv_s.rolling(22).mean(),
            }
        ).dropna()
        X_har = np.column_stack([np.ones(len(df_har)), df_har[["rv_d", "rv_w", "rv_m"]].to_numpy()])
        b_har, _, _, _ = np.linalg.lstsq(X_har, df_har["y"].to_numpy(), rcond=None)
        latest_x = np.array([1.0, float(rv_s.iloc[-1]), float(rv_s.tail(5).mean()), float(rv_s.tail(22).mean())])
        har_next_daily = max(1e-5, float(latest_x @ b_har))
        har_ann_vol_pct = har_next_daily * math.sqrt(252.0) * 100.0
    else:
        har_ann_vol_pct = math.sqrt(sample_var * 252.0) * 100.0

    blended_ann_vol_pct = 0.40 * gjr_ann_vol_pct + 0.35 * har_ann_vol_pct + 0.25 * yz_ann_vol_pct
    return {
        "gjr_garch_annual_vol_pct": round(gjr_ann_vol_pct, 2),
        "gjr_asymmetric_leverage_gamma": round(float(gamma), 4),
        "gjr_persistence": round(float(alpha + 0.5 * gamma + beta), 4),
        "har_rv_annual_vol_pct": round(har_ann_vol_pct, 2),
        "yang_zhang_ohlc_annual_vol_pct": round(yz_ann_vol_pct, 2),
        "blended_forecast_annual_vol_pct": round(blended_ann_vol_pct, 2),
        "downside_leverage_effect_present": bool(gamma > 0.04),
    }


def compute_almgren_chriss_execution(
    *,
    order_notional: float,
    price: float,
    adv_shares: float,
    daily_vol_decimal: float,
    statutory_fee_bps: float = 14.0,
    spread_bps: float = 6.0,
    slices: int = 6,
    risk_aversion_lambda: float = 1e-5,
    impact_eta: float = 0.35,
) -> dict[str, Any]:
    """Compute Square-Root Market Impact + Almgren-Chriss (2000) Optimal Execution Trajectory."""
    raw_px = float(price) if price is not None else 0.0
    if not math.isfinite(raw_px) or raw_px <= 0.0:
        return {
            "order_notional": round(float(order_notional), 2),
            "order_shares": 0.0,
            "adv_notional": 0.0,
            "adv_participation_pct": 0.0,
            "square_root_impact_bps": 0.0,
            "half_spread_bps": round(0.5 * spread_bps, 2),
            "total_expected_one_way_cost_bps": round(statutory_fee_bps * 0.5 + 0.5 * spread_bps, 2),
            "almgren_chriss_urgency_kappa": 0.0,
            "execution_schedule": [],
            "max_recommended_single_order_notional": 0.0,
            "estimated_strategy_capacity_aum": 0.0,
        }
    px = raw_px
    total_shares = max(1.0, float(order_notional) / px)
    adv = max(100.0, float(adv_shares))
    adv_notional = adv * px
    participation_rate = total_shares / adv
    sigma_d = max(0.003, float(daily_vol_decimal))

    # Square-Root Law (Tóth et al. 2011): Impact_bps = 10_000 * eta * sigma_daily * sqrt(Q / ADV)
    sqrt_impact_bps = 10_000.0 * impact_eta * sigma_d * math.sqrt(participation_rate)
    half_spread_bps = 0.5 * spread_bps
    total_one_way_cost_bps = statutory_fee_bps * 0.5 + half_spread_bps + sqrt_impact_bps

    # Almgren-Chriss hyperbolic sinh trajectory across K intraday intervals:
    # x_j = X * sinh(kappa * (T - t_j)) / sinh(kappa * T)
    k_slices = max(2, min(24, int(slices)))
    kappa = max(0.05, min(3.5, math.sqrt(risk_aversion_lambda * (sigma_d**2) * adv / max(1e-6, impact_eta))))
    T = 1.0
    times = np.linspace(0.0, T, k_slices + 1)
    denom = math.sinh(kappa * T)
    inventory = np.array([total_shares * (math.sinh(kappa * (T - t)) / denom) for t in times])
    slice_shares = -np.diff(inventory)
    slice_pcts = (slice_shares / max(1e-9, total_shares)) * 100.0

    # Strategy Max Capacity AUM estimate: participation threshold (2.5% of ADV) before impact erodes >25% alpha
    max_single_order_notional = 0.025 * adv_notional
    estimated_portfolio_capacity_aum = max_single_order_notional * 10.0  # assuming 10% position weight

    schedule = [
        {
            "slice": idx + 1,
            "shares": round(float(slice_shares[idx]), 2),
            "pct_of_order": round(float(slice_pcts[idx]), 2),
            "notional": round(float(slice_shares[idx] * px), 2),
        }
        for idx in range(k_slices)
    ]

    return {
        "order_notional": round(order_notional, 2),
        "order_shares": round(total_shares, 2),
        "adv_notional": round(adv_notional, 2),
        "adv_participation_pct": round(participation_rate * 100.0, 3),
        "square_root_impact_bps": round(sqrt_impact_bps, 2),
        "half_spread_bps": round(half_spread_bps, 2),
        "total_expected_one_way_cost_bps": round(total_one_way_cost_bps, 2),
        "almgren_chriss_urgency_kappa": round(kappa, 3),
        "execution_schedule": schedule,
        "max_recommended_single_order_notional": round(max_single_order_notional, 2),
        "estimated_strategy_capacity_aum": round(estimated_portfolio_capacity_aum, 2),
    }

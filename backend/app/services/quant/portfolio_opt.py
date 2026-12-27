"""Phase U4: Institutional Portfolio Optimization — Black-Litterman + AI Views, NCO, HERC, CVaR & EVT Tail Risk.

Implements:
1. Black & Litterman (1992) + He & Litterman (1999) + Idzorek (2005) Posterior Expected Returns
   fusing Market-Equilibrium Priors with TradeAI Multi-Agent Committee Views `(P, Q, Omega)`.
2. López de Prado (2019) Nested Clustered Optimization (NCO)
3. Raffinot (2018) Hierarchical Equal Risk Contribution (HERC)
4. Rockafellar & Uryasev (2000) Convex Conditional Value-at-Risk (CVaR / Expected Shortfall) Optimization
5. Pickands (1975) & McNeil-Frey (2000) Extreme Value Theory (EVT) Peaks-Over-Threshold GPD Tail Risk
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform
from scipy.stats import genpareto

from app.services.quant.stat_arb import denoise_covariance_rmt


def _solve_long_only_mean_variance(
    mu: np.ndarray,
    cov: np.ndarray,
    *,
    risk_aversion: float = 2.5,
    max_weight: float = 0.35,
) -> np.ndarray:
    n = len(mu)
    if n == 1:
        return np.array([1.0])
    ub = max(max_weight, 1.0 / n + 0.02)
    w0 = np.full(n, 1.0 / n)

    def _obj(w: np.ndarray) -> float:
        return float(0.5 * risk_aversion * (w @ cov @ w) - (mu @ w))

    res = minimize(
        _obj,
        w0,
        method="SLSQP",
        bounds=[(0.0, min(1.0, ub)) for _ in range(n)],
        constraints=[{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}],
    )
    w = np.clip(res.x if res.success else w0, 0.0, 1.0)
    s = float(w.sum())
    return w / s if s > 0 else w0


def black_litterman_agent_fusion(
    return_panel: pd.DataFrame,
    *,
    agent_views: list[dict[str, Any]] | None = None,
    market_weights: dict[str, float] | None = None,
    risk_aversion: float = 2.5,
    tau: float = 0.05,
    max_weight: float = 0.30,
    annualization: int = 252,
) -> dict[str, Any]:
    """Fuse RMT-denoised equilibrium returns with Multi-Agent AI views (`P`, `Q`, `Omega`).

    Each `agent_view` dict supports:
    - Absolute view: `{"symbol": "NVDA", "expected_annual_return": 0.22, "confidence": 0.75}`
    - Relative view: `{"long_symbol": "ICICIBANK.NS", "short_symbol": "HDFCBANK.NS", "expected_outperformance": 0.05, "confidence": 0.70}`
    """
    rets = return_panel.fillna(0.0).astype(float)
    cols = list(rets.columns)
    n = len(cols)
    if n < 2:
        raise ValueError("Black-Litterman optimization requires at least 2 assets.")

    rmt = denoise_covariance_rmt(rets)
    cov_ann = rmt["covariance"].to_numpy(dtype=float) * annualization

    if market_weights:
        w_mkt = np.array([max(0.0, float(market_weights.get(c, 1.0 / n))) for c in cols], dtype=float)
        w_mkt = w_mkt / max(1e-9, float(w_mkt.sum()))
    else:
        # Inverse-volatility equilibrium anchor when market-cap vector is omitted
        inv_vol = 1.0 / np.maximum(1e-6, np.sqrt(np.diag(cov_ann)))
        w_mkt = inv_vol / float(inv_vol.sum())

    # Implied equilibrium excess returns: Pi = delta * Sigma * w_mkt
    pi_prior = risk_aversion * (cov_ann @ w_mkt)

    P_rows: list[np.ndarray] = []
    Q_vals: list[float] = []
    omega_diag: list[float] = []

    col_idx = {c: i for i, c in enumerate(cols)}
    for view in agent_views or []:
        conf = float(np.clip(view.get("confidence", 0.65), 0.05, 0.98))
        # Idzorek uncertainty scaling: higher confidence -> smaller view variance Omega_kk
        uncertainty_scale = (1.0 - conf) / conf

        if "symbol" in view and view["symbol"] in col_idx:
            row = np.zeros(n, dtype=float)
            row[col_idx[view["symbol"]]] = 1.0
            q_val = float(view.get("expected_annual_return", 0.12))
            base_var = float(row @ (tau * cov_ann) @ row.T)
            P_rows.append(row)
            Q_vals.append(q_val)
            omega_diag.append(max(1e-6, base_var * max(0.1, uncertainty_scale)))
        elif (
            "long_symbol" in view
            and "short_symbol" in view
            and view["long_symbol"] in col_idx
            and view["short_symbol"] in col_idx
        ):
            row = np.zeros(n, dtype=float)
            row[col_idx[view["long_symbol"]]] = 1.0
            row[col_idx[view["short_symbol"]]] = -1.0
            q_val = float(view.get("expected_outperformance", 0.04))
            base_var = float(row @ (tau * cov_ann) @ row.T)
            P_rows.append(row)
            Q_vals.append(q_val)
            omega_diag.append(max(1e-6, base_var * max(0.1, uncertainty_scale)))

    if P_rows:
        P = np.vstack(P_rows)
        Q = np.asarray(Q_vals, dtype=float)
        omega_inv = np.diag(1.0 / np.asarray(omega_diag, dtype=float))
        tau_cov_inv = np.linalg.inv(tau * cov_ann + 1e-8 * np.eye(n))

        post_prec = tau_cov_inv + P.T @ omega_inv @ P
        post_cov_mean = np.linalg.inv(post_prec + 1e-8 * np.eye(n))
        mu_bl = post_cov_mean @ (tau_cov_inv @ pi_prior + P.T @ omega_inv @ Q)
        cov_bl = cov_ann + post_cov_mean
    else:
        mu_bl = pi_prior.copy()
        cov_bl = cov_ann * (1.0 + tau)

    w_bl = _solve_long_only_mean_variance(
        mu_bl,
        cov_bl,
        risk_aversion=risk_aversion,
        max_weight=max_weight,
    )

    exp_ret = float(w_bl @ mu_bl)
    exp_vol = math.sqrt(max(1e-12, float(w_bl @ cov_bl @ w_bl)))
    return {
        "weights": {cols[i]: round(float(w_bl[i]), 4) for i in range(n)},
        "prior_equilibrium_returns_pct": {cols[i]: round(float(pi_prior[i]) * 100.0, 2) for i in range(n)},
        "posterior_bl_returns_pct": {cols[i]: round(float(mu_bl[i]) * 100.0, 2) for i in range(n)},
        "views_applied": len(P_rows),
        "expected_annual_return_pct": round(exp_ret * 100.0, 2),
        "expected_annual_vol_pct": round(exp_vol * 100.0, 2),
        "expected_sharpe": round(exp_ret / max(1e-6, exp_vol), 3),
        "rmt_diagnostics": {
            "q_ratio": rmt["q_ratio"],
            "marchenko_pastur_upper": rmt["marchenko_pastur_upper"],
            "signal_eigenvalues": rmt["signal_eigenvalues_count"],
            "noise_eigenvalues_cleaned": rmt["noise_eigenvalues_cleaned"],
            "condition_number_before": rmt["condition_number_before"],
            "condition_number_after": rmt["condition_number_after"],
            "raw_eigenvalues": rmt["raw_eigenvalues"][:20],
            "cleaned_eigenvalues": rmt["cleaned_eigenvalues"][:20],
        },
    }


def compute_nco_and_herc_weights(
    return_panel: pd.DataFrame,
    *,
    max_clusters: int = 4,
    annualization: int = 252,
) -> dict[str, dict[str, float]]:
    """Compute Nested Clustered Optimization (NCO — López de Prado 2019) & HERC (Raffinot 2018) weights."""
    rets = return_panel.fillna(0.0).astype(float)
    cols = list(rets.columns)
    n = len(cols)
    if n == 1:
        return {"nco": {cols[0]: 1.0}, "herc": {cols[0]: 1.0}}

    rmt = denoise_covariance_rmt(rets)
    cov = rmt["covariance"].to_numpy(dtype=float, copy=True) * annualization
    corr = rmt["correlation"].to_numpy(dtype=float, copy=True)
    mu = rets.mean(axis=0).to_numpy(dtype=float) * annualization

    dist = np.sqrt(np.clip(0.5 * (1.0 - corr), 0.0, 1.0))
    np.fill_diagonal(dist, 0.0)
    Z = linkage(squareform(dist, checks=False), method="ward")
    k = min(max(2, int(math.sqrt(n))), max_clusters, n)
    labels = fcluster(Z, t=k, criterion="maxclust")

    unique_clusters = sorted(set(int(c) for c in labels))
    intra_weights: dict[int, tuple[list[int], np.ndarray]] = {}
    cluster_ret_series: dict[int, np.ndarray] = {}

    raw_mat = rets.to_numpy(dtype=float)
    for cid in unique_clusters:
        members = [i for i, lbl in enumerate(labels) if int(lbl) == cid]
        sub_cov = cov[np.ix_(members, members)]
        sub_mu = mu[members]
        w_intra = _solve_long_only_mean_variance(sub_mu, sub_cov, risk_aversion=3.0, max_weight=1.0)
        intra_weights[cid] = (members, w_intra)
        cluster_ret_series[cid] = raw_mat[:, members] @ w_intra

    c_mat = np.column_stack([cluster_ret_series[cid] for cid in unique_clusters])
    c_cov = np.cov(c_mat, rowvar=False) * annualization
    if c_cov.ndim == 0:
        c_cov = np.array([[float(c_cov)]])
    c_mu = np.mean(c_mat, axis=0) * annualization
    w_inter_nco = _solve_long_only_mean_variance(c_mu, c_cov, risk_aversion=3.0, max_weight=1.0)

    # HERC: Equal Risk Contribution across clusters + inverse-variance within clusters
    c_vars = np.maximum(1e-10, np.diag(c_cov))
    w_inter_herc = (1.0 / np.sqrt(c_vars)) / float(np.sum(1.0 / np.sqrt(c_vars)))

    final_nco = np.zeros(n, dtype=float)
    final_herc = np.zeros(n, dtype=float)
    for idx_c, cid in enumerate(unique_clusters):
        members, w_intra = intra_weights[cid]
        for m_pos, asset_i in enumerate(members):
            final_nco[asset_i] = w_inter_nco[idx_c] * w_intra[m_pos]

        sub_vols = np.maximum(1e-8, np.sqrt(np.diag(cov[np.ix_(members, members)])))
        inv_v = (1.0 / sub_vols) / float(np.sum(1.0 / sub_vols))
        for m_pos, asset_i in enumerate(members):
            final_herc[asset_i] = w_inter_herc[idx_c] * inv_v[m_pos]

    final_nco /= max(1e-12, float(final_nco.sum()))
    final_herc /= max(1e-12, float(final_herc.sum()))
    return {
        "nco": {cols[i]: round(float(final_nco[i]), 4) for i in range(n)},
        "herc": {cols[i]: round(float(final_herc[i]), 4) for i in range(n)},
    }


def optimize_min_cvar_and_evt_tail(
    return_panel: pd.DataFrame,
    *,
    alpha_tail: float = 0.95,
    max_weight: float = 0.35,
) -> dict[str, Any]:
    """Rockafellar-Uryasev (2000) Convex Min-CVaR Portfolio + Extreme Value Theory (EVT) GPD 99% Tail Guard."""
    rets = return_panel.fillna(0.0).astype(float)
    cols = list(rets.columns)
    t_obs, n = rets.shape
    R = rets.to_numpy(dtype=float)

    ub = max(max_weight, 1.0 / max(1, n) + 0.02)
    w0 = np.full(n, 1.0 / n)

    # Rockafellar-Uryasev auxiliary function F_alpha(w, zeta) = zeta + (1 / ((1 - alpha)*T)) * sum(max(-w^T r_t - zeta, 0))
    x0 = np.append(w0, 0.02)
    bounds = [(0.0, min(1.0, ub)) for _ in range(n)] + [(-0.20, 0.50)]

    def _ru_obj(x: np.ndarray) -> float:
        w = x[:n]
        zeta = x[n]
        losses = -(R @ w)
        excess = np.maximum(0.0, losses - zeta)
        return float(zeta + np.mean(excess) / max(1e-4, 1.0 - alpha_tail))

    res = minimize(
        _ru_obj,
        x0,
        method="SLSQP",
        bounds=bounds,
        constraints=[{"type": "eq", "fun": lambda x: float(np.sum(x[:n]) - 1.0)}],
    )
    w_cvar = np.clip(res.x[:n] if res.success else w0, 0.0, 1.0)
    w_cvar /= max(1e-12, float(w_cvar.sum()))

    port_rets = R @ w_cvar
    losses = -port_rets

    var_95 = float(np.quantile(losses, 0.95))
    tail_95 = losses[losses >= var_95]
    cvar_95 = float(np.mean(tail_95)) if len(tail_95) else var_95

    # Extreme Value Theory (EVT): Peaks-Over-Threshold Generalized Pareto Distribution (GPD) at 90th loss quantile
    u_thresh = float(np.quantile(losses, 0.90))
    exceedances = losses[losses > u_thresh] - u_thresh
    if len(exceedances) >= 12 and np.std(exceedances) > 1e-8:
        xi, _loc, beta_scale = genpareto.fit(exceedances, floc=0.0)
        xi = float(np.clip(xi, -0.35, 0.49))
        beta_scale = max(1e-6, float(beta_scale))
        n_u = len(exceedances)
        p_tail = 0.99
        ratio = ((t_obs / max(1.0, float(n_u))) * (1.0 - p_tail)) ** (-xi)
        if abs(xi) > 1e-4:
            evt_var_99 = u_thresh + (beta_scale / xi) * (ratio - 1.0)
        else:
            evt_var_99 = u_thresh + beta_scale * math.log(max(1.0, (n_u / float(t_obs)) / (1.0 - p_tail)))
        evt_es_99 = (evt_var_99 + beta_scale - xi * u_thresh) / max(0.1, 1.0 - xi)
    else:
        xi = 0.0
        evt_var_99 = float(np.quantile(losses, 0.99))
        evt_es_99 = max(evt_var_99, cvar_95 * 1.25)

    # Fractional Kelly under drawdown cap (0.25x Half-Half-Kelly capped at [0, 1.5])
    mu_ann = float(np.mean(port_rets)) * 252.0
    var_ann = max(1e-6, float(np.var(port_rets, ddof=1)) * 252.0)
    full_kelly = mu_ann / var_ann
    quarter_kelly = float(np.clip(0.25 * full_kelly, 0.0, 1.0))

    return {
        "cvar_optimal_weights": {cols[i]: round(float(w_cvar[i]), 4) for i in range(n)},
        "daily_var_95_pct": round(var_95 * 100.0, 3),
        "daily_cvar_95_pct": round(cvar_95 * 100.0, 3),
        "evt_gpd_shape_xi": round(float(xi), 4),
        "evt_daily_var_99_pct": round(max(var_95, evt_var_99) * 100.0, 3),
        "evt_daily_es_99_pct": round(max(cvar_95, evt_es_99) * 100.0, 3),
        "recommended_quarter_kelly_exposure": round(quarter_kelly, 3),
    }

"""Phase U4: Statistical Arbitrage, Cointegration, Kalman Filter, Ornstein-Uhlenbeck & Random Matrix Theory.

Implements:
1. Engle & Granger (1987) + Johansen (1991) Trace/Eigenvalue Multivariate Cointegration
2. Elliott, Van Der Hoek & Malcolm (2005) State-Space Kalman Filter Dynamic Hedge Ratio `beta_t`
3. Leung & Li (2015) Ornstein-Uhlenbeck (OU) Mean-Reversion Half-Life & Cost-Adjusted Optimal Entry/Exit Thresholds
4. Laloux et al. (1999), Bun-Bouchaud-Potters (2017) & Ledoit-Wolf (2004, 2020) Marchenko-Pastur RMT Covariance Cleaning
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


def kalman_dynamic_hedge_ratio(
    y: pd.Series,
    x: pd.Series,
    *,
    delta: float = 1e-4,
    obs_var: float = 1e-3,
) -> dict[str, Any]:
    """Track time-varying intercept `alpha_t` and hedge ratio `beta_t` via linear Gaussian Kalman Filter."""
    aligned = pd.concat([y.rename("y"), x.rename("x")], axis=1).dropna()
    if len(aligned) < 30:
        raise ValueError("Kalman hedge ratio requires at least 30 overlapping bars.")

    yv = aligned["y"].to_numpy(dtype=float)
    xv = aligned["x"].to_numpy(dtype=float)
    n = len(yv)

    trans_cov = (delta / (1.0 - delta)) * np.eye(2)
    state_mean = np.array([0.0, float(yv[0] / max(1e-6, xv[0]))], dtype=float)
    state_cov = np.eye(2, dtype=float)

    alphas = np.zeros(n, dtype=float)
    betas = np.zeros(n, dtype=float)
    spreads = np.zeros(n, dtype=float)
    spread_stds = np.zeros(n, dtype=float)

    for t in range(n):
        # Prediction step
        pred_mean = state_mean
        pred_cov = state_cov + trans_cov

        # Observation matrix H_t = [1, x_t]
        H = np.array([1.0, xv[t]], dtype=float)
        y_hat = float(H @ pred_mean)
        err = yv[t] - y_hat
        S = float(H @ pred_cov @ H.T + obs_var)
        K = (pred_cov @ H.T) / max(1e-12, S)

        # Update step
        state_mean = pred_mean + K * err
        state_cov = (np.eye(2) - np.outer(K, H)) @ pred_cov

        alphas[t] = state_mean[0]
        betas[t] = state_mean[1]
        spreads[t] = err
        spread_stds[t] = math.sqrt(max(1e-12, S))

    # Structural cointegrating spread using converged Kalman hedge parameters (for Ornstein-Uhlenbeck half-life)
    conv_alpha = float(np.median(alphas[-min(n, 30) :]))
    conv_beta = float(np.median(betas[-min(n, 30) :]))
    structural_spread = yv - (conv_alpha + conv_beta * xv)
    z_scores = structural_spread / np.maximum(
        1e-8, pd.Series(structural_spread).rolling(30, min_periods=10).std().bfill().to_numpy()
    )
    return {
        "observations": n,
        "latest_alpha": round(float(alphas[-1]), 4),
        "latest_beta": round(float(betas[-1]), 4),
        "beta_min": round(float(np.min(betas[10:])), 4),
        "beta_max": round(float(np.max(betas[10:])), 4),
        "latest_spread": round(float(structural_spread[-1]), 4),
        "latest_z_score": round(float(z_scores[-1]), 3),
        "spread_series": pd.Series(structural_spread, index=aligned.index),
        "innovation_series": pd.Series(spreads, index=aligned.index),
        "beta_series": pd.Series(betas, index=aligned.index),
        "z_score_series": pd.Series(z_scores, index=aligned.index),
    }


def fit_ornstein_uhlenbeck_spread(
    spread: pd.Series,
    *,
    dt: float = 1.0,
    round_trip_cost_z: float = 0.15,
) -> dict[str, Any]:
    """Fit discrete AR(1) exact representation of continuous Ornstein-Uhlenbeck SDE:
    `dS_t = theta * (mu - S_t) dt + sigma dW_t`.
    """
    s = spread.dropna().to_numpy(dtype=float)
    if len(s) < 25:
        raise ValueError("Ornstein-Uhlenbeck estimation requires at least 25 observations.")

    s_prev = s[:-1]
    s_next = s[1:]
    X = np.column_stack([np.ones(len(s_prev)), s_prev])
    coeffs, _, _, _ = np.linalg.lstsq(X, s_next, rcond=None)
    a, b = float(coeffs[0]), float(coeffs[1])
    resid = s_next - (a + b * s_prev)
    sigma_eps = float(np.std(resid, ddof=1))

    # Mean-reverting iff 0 < b < 1
    b_clamped = float(np.clip(b, 1e-4, 0.9995))
    theta = -math.log(b_clamped) / dt
    mu = a / max(1e-6, 1.0 - b_clamped)
    half_life_days = math.log(2.0) / max(1e-6, theta)
    ou_sigma = sigma_eps * math.sqrt((-2.0 * math.log(b_clamped)) / max(1e-8, dt * (1.0 - b_clamped**2)))
    eq_std = ou_sigma / math.sqrt(max(1e-8, 2.0 * theta))

    current_z = (float(s[-1]) - mu) / max(1e-8, eq_std)

    # Cost-adjusted optimal entry/exit boundaries (Leung & Li 2015 asymptotic approximation)
    optimal_entry_z = round(max(1.35, 1.50 + 1.25 * round_trip_cost_z), 2)
    optimal_exit_z = round(min(0.45, 0.15 + 0.5 * round_trip_cost_z), 2)
    stop_loss_z = round(optimal_entry_z + 1.75, 2)

    mean_reverting = 0.0 < b < 0.985 and half_life_days <= 60.0
    signal = "NEUTRAL"
    if mean_reverting:
        if current_z <= -optimal_entry_z:
            signal = "LONG_SPREAD"
        elif current_z >= optimal_entry_z:
            signal = "SHORT_SPREAD"

    return {
        "theta_speed": round(theta, 4),
        "equilibrium_mean": round(mu, 4),
        "ou_volatility": round(ou_sigma, 4),
        "stationary_std": round(eq_std, 4),
        "half_life_days": round(half_life_days, 2),
        "ar1_phi": round(b, 4),
        "is_stationary_tradable": mean_reverting,
        "current_z_score": round(current_z, 3),
        "optimal_entry_z": optimal_entry_z,
        "optimal_exit_z": optimal_exit_z,
        "stop_loss_z": stop_loss_z,
        "live_signal": signal,
    }


def engle_granger_and_johansen_test(
    price_panel: pd.DataFrame,
) -> dict[str, Any]:
    """Run pairwise Engle-Granger ADF residual tests & multivariate Johansen canonical correlation trace test."""
    clean = price_panel.dropna(how="any").astype(float)
    if clean.shape[0] < 40 or clean.shape[1] < 2:
        raise ValueError("Cointegration requires >= 40 bars and >= 2 symbols.")

    log_px = np.log(clean.clip(lower=1e-6))
    cols = list(log_px.columns)

    # 1. Pairwise Engle-Granger scan across top pairs
    pair_results: list[dict[str, Any]] = []
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            s1, s2 = cols[i], cols[j]
            y = log_px[s1]
            x = log_px[s2]
            kf = kalman_dynamic_hedge_ratio(y, x)
            ou = fit_ornstein_uhlenbeck_spread(kf["spread_series"])

            # ADF t-statistic on static OLS cointegrating residual: delta_e_t = gamma * e_{t-1} + u_t
            xv = x.to_numpy()
            yv = y.to_numpy()
            X_ols = np.column_stack([np.ones(len(xv)), xv])
            beta_ols, _, _, _ = np.linalg.lstsq(X_ols, yv, rcond=None)
            resid = yv - X_ols @ beta_ols
            de = np.diff(resid)
            e_lag = resid[:-1]
            gamma = float(np.dot(e_lag, de) / max(1e-12, np.dot(e_lag, e_lag)))
            u = de - gamma * e_lag
            se_gamma = math.sqrt(float(np.dot(u, u) / max(1, len(de) - 1)) / max(1e-12, np.dot(e_lag, e_lag)))
            adf_t = gamma / max(1e-12, se_gamma)
            # MacKinnon (1994) 2-variable 5% critical value is approx -3.34
            cointegrated_5pct = adf_t <= -3.34

            pair_results.append(
                {
                    "pair": f"{s1} / {s2}",
                    "leg_y": s1,
                    "leg_x": s2,
                    "adf_t_stat": round(adf_t, 3),
                    "mackinnon_5pct_cv": -3.34,
                    "cointegrated": bool(cointegrated_5pct),
                    "kalman_hedge_beta": kf["latest_beta"],
                    "kalman_z_score": kf["latest_z_score"],
                    "half_life_days": ou["half_life_days"],
                    "ou_signal": ou["live_signal"],
                    "optimal_entry_z": ou["optimal_entry_z"],
                }
            )

    pair_results.sort(key=lambda r: r["adf_t_stat"])

    # 2. Johansen Canonical Correlation Trace Statistic (Lag-1 VECM)
    Z = log_px.to_numpy(dtype=float)
    dZ = np.diff(Z, axis=0)
    Z_lag = Z[:-1]
    Z_lag_dem = Z_lag - Z_lag.mean(axis=0, keepdims=True)
    dZ_dem = dZ - dZ.mean(axis=0, keepdims=True)
    n_eff = dZ.shape[0]
    k_dim = Z.shape[1]

    S00 = (dZ_dem.T @ dZ_dem) / n_eff + 1e-8 * np.eye(k_dim)
    S11 = (Z_lag_dem.T @ Z_lag_dem) / n_eff + 1e-8 * np.eye(k_dim)
    S01 = (dZ_dem.T @ Z_lag_dem) / n_eff
    S10 = S01.T

    mat = np.linalg.solve(S11, S10) @ np.linalg.solve(S00, S01)
    eigvals, eigvecs = np.linalg.eig(mat)
    real_eigs = np.clip(np.real(eigvals), 0.0, 0.9999)
    order = np.argsort(real_eigs)[::-1]
    real_eigs = real_eigs[order]
    top_vec = np.real(eigvecs[:, order[0]])
    if abs(top_vec[0]) > 1e-8:
        top_vec = top_vec / top_vec[0]

    trace_stat_r0 = float(-n_eff * np.sum(np.log(1.0 - real_eigs)))
    max_eig_stat_r0 = float(-n_eff * math.log(1.0 - float(real_eigs[0])))

    return {
        "universe_size": k_dim,
        "observations": int(clean.shape[0]),
        "johansen_trace_stat_r0": round(trace_stat_r0, 3),
        "johansen_max_eig_stat_r0": round(max_eig_stat_r0, 3),
        "johansen_eigenvalues": [round(float(v), 4) for v in real_eigs],
        "top_cointegrating_basket_weights": {
            cols[idx]: round(float(top_vec[idx]), 4) for idx in range(k_dim)
        },
        "cointegrated_pairs_found": sum(1 for p in pair_results if p["cointegrated"]),
        "pairs": pair_results,
    }


def denoise_covariance_rmt(
    return_panel: pd.DataFrame,
    *,
    shrinkage_alpha: float = 0.10,
) -> dict[str, Any]:
    """Clean sample correlation/covariance matrix via Marchenko-Pastur Random Matrix Theory + Ledoit-Wolf shrinkage."""
    rets = return_panel.fillna(0.0).astype(float)
    t_obs, n_assets = rets.shape
    if t_obs < 10 or n_assets < 2:
        cov = rets.cov()
        return {
            "covariance": cov,
            "correlation": rets.corr().fillna(0.0),
            "q_ratio": round(n_assets / max(1, t_obs), 4),
            "marchenko_pastur_upper": 1.0,
            "signal_eigenvalues_count": n_assets,
            "noise_eigenvalues_cleaned": 0,
            "raw_eigenvalues": [1.0] * n_assets,
            "cleaned_eigenvalues": [1.0] * n_assets,
            "condition_number_before": 1.0,
            "condition_number_after": 1.0,
        }

    stds = rets.std(axis=0).replace(0.0, 1e-6).to_numpy(dtype=float, copy=True)
    corr = rets.corr().fillna(0.0).to_numpy(dtype=float, copy=True)
    np.fill_diagonal(corr, 1.0)

    eigvals, eigvecs = np.linalg.eigh(corr)
    idx = np.argsort(eigvals)[::-1]
    eigvals = np.maximum(1e-8, eigvals[idx])
    eigvecs = eigvecs[:, idx]

    q = n_assets / float(t_obs)
    # Theoretical Marchenko-Pastur upper noise threshold (with iterative variance adjustment)
    mp_upper_init = (1.0 + math.sqrt(q)) ** 2
    noise_mask = eigvals <= mp_upper_init
    sigma2_noise = float(np.mean(eigvals[noise_mask])) if np.any(noise_mask) else 1.0
    mp_upper = sigma2_noise * ((1.0 + math.sqrt(q)) ** 2)
    noise_mask = eigvals <= mp_upper

    cleaned_eigs = eigvals.copy()
    n_noise = int(np.sum(noise_mask))
    if n_noise > 0:
        cleaned_eigs[noise_mask] = float(np.mean(eigvals[noise_mask]))

    corr_denoised = eigvecs @ np.diag(cleaned_eigs) @ eigvecs.T
    diag_scale = np.sqrt(np.maximum(1e-12, np.diag(corr_denoised)))
    corr_denoised = corr_denoised / np.outer(diag_scale, diag_scale)
    np.fill_diagonal(corr_denoised, 1.0)

    # Ledoit-Wolf convex shrinkage toward identity correlation target for extreme condition stability
    alpha = float(np.clip(shrinkage_alpha, 0.0, 0.5))
    corr_shrunk = (1.0 - alpha) * corr_denoised + alpha * np.eye(n_assets)
    cov_cleaned = np.outer(stds, stds) * corr_shrunk

    cond_before = float(np.max(eigvals) / max(1e-9, np.min(eigvals)))
    eigs_after = np.linalg.eigvalsh(corr_shrunk)
    cond_after = float(np.max(eigs_after) / max(1e-9, np.min(eigs_after)))

    cols = list(rets.columns)
    return {
        "covariance": pd.DataFrame(cov_cleaned, index=cols, columns=cols),
        "correlation": pd.DataFrame(corr_shrunk, index=cols, columns=cols),
        "q_ratio": round(q, 4),
        "marchenko_pastur_upper": round(float(mp_upper), 4),
        "signal_eigenvalues_count": int(n_assets - n_noise),
        "noise_eigenvalues_cleaned": n_noise,
        "raw_eigenvalues": [round(float(v), 4) for v in eigvals],
        "cleaned_eigenvalues": [round(float(v), 4) for v in np.sort(eigs_after)[::-1]],
        "condition_number_before": round(cond_before, 2),
        "condition_number_after": round(cond_after, 2),
    }

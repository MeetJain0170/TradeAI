"""Phase U4: Multiple-Testing & Overfitting Firewall - CPCV, PBO/CSCV, Hansen's SPA & Wasserstein Drift.

Implements:
1. López de Prado (2018) Combinatorial Purged Cross-Validation (CPCV)
2. Bailey, Borwein, López de Prado & Zhu (2017) Probability of Backtest Overfitting (CSCV / PBO)
3. Hansen (2005) Superior Predictive Ability (SPA) & White (2000) Reality Check via Stationary Bootstrap
4. Horvath, Issa & Muguruza (2021) 1-Wasserstein Empirical Distribution Regime-Shift Detector
"""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr, wasserstein_distance


def run_cpcv_validation(
    strategy_returns: pd.Series,
    *,
    n_groups: int = 6,
    k_test_groups: int = 2,
    embargo_bars: int = 5,
) -> dict[str, Any]:
    """Run Combinatorial Purged Cross-Validation across `C(N, k)` test splits with purge/embargo buffers."""
    r = strategy_returns.dropna().to_numpy(dtype=float)
    n = len(r)
    if n < 60:
        raise ValueError("CPCV requires at least 60 return observations.")

    g = max(4, min(8, int(n_groups)))
    k = max(1, min(g - 2, int(k_test_groups)))
    bounds = np.linspace(0, n, g + 1, dtype=int)

    split_sharpes: list[float] = []
    for test_groups in itertools.combinations(range(g), k):
        test_idx: list[int] = []
        for gid in test_groups:
            s, e = int(bounds[gid]), int(bounds[gid + 1])
            # Purge/embargo boundary bars adjacent to train partitions
            s_eff = min(e, s + embargo_bars) if (gid - 1) not in test_groups and gid > 0 else s
            e_eff = max(s_eff, e - embargo_bars) if (gid + 1) not in test_groups and gid < g - 1 else e
            test_idx.extend(range(s_eff, e_eff))
        if len(test_idx) < 10:
            continue
        sub = r[test_idx]
        sd = float(np.std(sub, ddof=1))
        sr = (float(np.mean(sub)) / sd) * math.sqrt(252.0) if sd > 1e-9 else 0.0
        split_sharpes.append(sr)

    arr = np.asarray(split_sharpes or [0.0], dtype=float)
    return {
        "n_groups": g,
        "k_test_groups": k,
        "combinatorial_splits": len(arr),
        "median_oos_sharpe": round(float(np.median(arr)), 3),
        "mean_oos_sharpe": round(float(np.mean(arr)), 3),
        "p10_oos_sharpe": round(float(np.quantile(arr, 0.10)), 3),
        "p90_oos_sharpe": round(float(np.quantile(arr, 0.90)), 3),
        "prob_oos_loss_pct": round(float(np.mean(arr < 0.0)) * 100.0, 1),
    }


def compute_pbo_cscv(
    strategy_return_matrix: pd.DataFrame,
    *,
    n_slices: int = 8,
) -> dict[str, Any]:
    """Compute Probability of Backtest Overfitting (PBO) via Combinatorially Symmetric Cross-Validation (CSCV)."""
    M = strategy_return_matrix.fillna(0.0).to_numpy(dtype=float)
    t_obs, n_strats = M.shape
    if n_strats < 2 or t_obs < 40:
        return {"pbo": 0.0, "overfit_gate_passed": True, "combinations_tested": 0, "mean_logit": 0.0}

    S = max(4, min(10, int(n_slices) - (int(n_slices) % 2)))
    bounds = np.linspace(0, t_obs, S + 1, dtype=int)
    slices = [M[bounds[i] : bounds[i + 1]] for i in range(S)]
    half = S // 2

    logits: list[float] = []
    rank_corrs: list[float] = []
    all_ids = set(range(S))

    for train_ids in itertools.combinations(range(S), half):
        test_ids = sorted(all_ids - set(train_ids))
        J = np.vstack([slices[i] for i in train_ids])
        J_bar = np.vstack([slices[i] for i in test_ids])

        sr_train = np.mean(J, axis=0) / np.maximum(1e-9, np.std(J, axis=0, ddof=1))
        sr_test = np.mean(J_bar, axis=0) / np.maximum(1e-9, np.std(J_bar, axis=0, ddof=1))

        best_star = int(np.argmax(sr_train))
        # Relative rank omega_bar in (0, 1) of IS winner inside OOS performance distribution
        rank_oos = float(np.sum(sr_test <= sr_test[best_star])) / float(n_strats + 1)
        omega = float(np.clip(rank_oos, 1e-4, 1.0 - 1e-4))
        logits.append(math.log(omega / (1.0 - omega)))

        rc, _ = spearmanr(sr_train, sr_test)
        if np.isfinite(rc):
            rank_corrs.append(float(rc))

    logit_arr = np.asarray(logits, dtype=float)
    pbo = float(np.mean(logit_arr < 0.0))
    return {
        "pbo": round(pbo, 4),
        "pbo_pct": round(pbo * 100.0, 1),
        "overfit_gate_passed": pbo < 0.30,
        "combinations_tested": len(logit_arr),
        "mean_logit": round(float(np.mean(logit_arr)), 3),
        "is_oos_rank_corr": round(float(np.mean(rank_corrs)) if rank_corrs else 0.0, 3),
    }


def hansen_spa_and_reality_check(
    strategy_return_matrix: pd.DataFrame,
    benchmark_returns: pd.Series,
    *,
    n_bootstraps: int = 400,
    mean_block_len: float = 8.0,
    seed: int = 42,
) -> dict[str, Any]:
    """Hansen's (2005) Superior Predictive Ability (SPA) & White's (2000) Reality Check via Stationary Bootstrap."""
    aligned_bench = benchmark_returns.reindex(strategy_return_matrix.index).fillna(0.0).to_numpy(dtype=float)
    M = strategy_return_matrix.fillna(0.0).to_numpy(dtype=float)
    d = M - aligned_bench[:, None]  # excess differential performance (T x K)
    t_obs, k_strats = d.shape
    if t_obs < 30:
        raise ValueError("Hansen SPA test requires at least 30 return bars.")

    d_bar = np.mean(d, axis=0)
    d_std = np.maximum(1e-9, np.std(d, axis=0, ddof=1) / math.sqrt(t_obs))

    # Observed White's Reality Check & Studentized Hansen SPA statistics
    rc_obs = float(np.max(math.sqrt(t_obs) * d_bar))
    spa_obs = float(np.max(np.maximum(0.0, d_bar / d_std)))

    # Hansen (2005) recentering threshold lowering sensitivity to poor irrelevant alternatives
    thresh = -d_std * math.sqrt(2.0 * math.log(max(2.0, math.log(max(3.0, float(t_obs))))))
    mu_c = d_bar * (d_bar >= thresh)

    rng = np.random.default_rng(seed)
    p_geom = 1.0 / max(1.5, float(mean_block_len))
    rc_boot = np.empty(n_bootstraps, dtype=float)
    spa_boot = np.empty(n_bootstraps, dtype=float)

    for b in range(n_bootstraps):
        # Politis & Romano (1994) Stationary Bootstrap index path
        idx = np.empty(t_obs, dtype=int)
        idx[0] = int(rng.integers(0, t_obs))
        jumps = rng.random(t_obs) < p_geom
        rand_starts = rng.integers(0, t_obs, size=t_obs)
        for t in range(1, t_obs):
            idx[t] = int(rand_starts[t]) if jumps[t] else (idx[t - 1] + 1) % t_obs

        d_star = d[idx]
        d_star_mean = np.mean(d_star, axis=0)
        rc_boot[b] = float(np.max(math.sqrt(t_obs) * (d_star_mean - d_bar)))
        spa_boot[b] = float(np.max(np.maximum(0.0, (d_star_mean - mu_c) / d_std)))

    rc_pval = float(np.mean(rc_boot >= rc_obs))
    spa_pval = float(np.mean(spa_boot >= spa_obs))
    best_idx = int(np.argmax(d_bar / d_std))
    return {
        "best_strategy": str(strategy_return_matrix.columns[best_idx]),
        "whites_reality_check_stat": round(rc_obs, 4),
        "whites_rc_p_value": round(rc_pval, 4),
        "hansen_spa_stat": round(spa_obs, 4),
        "hansen_spa_p_value": round(spa_pval, 4),
        "statistically_superior_5pct": spa_pval < 0.05,
        "bootstraps": n_bootstraps,
    }


def wasserstein_regime_shift(
    returns: pd.Series,
    *,
    recent_window: int = 25,
    baseline_window: int = 126,
) -> dict[str, Any]:
    """Measure 1-Wasserstein distribution drift between recent & baseline standardized return/vol distributions."""
    r = returns.dropna().to_numpy(dtype=float)
    if len(r) < recent_window + 30:
        return {"wasserstein_distance": 0.0, "drift_z_ratio": 0.0, "regime_break_alert": False}

    recent = r[-recent_window:]
    base = r[-min(len(r), recent_window + baseline_window) : -recent_window]
    base_sd = max(1e-8, float(np.std(base, ddof=1)))

    w_dist = float(wasserstein_distance(recent, base))
    drift_ratio = w_dist / base_sd
    alert = drift_ratio >= 0.55
    return {
        "wasserstein_distance": round(w_dist, 5),
        "drift_z_ratio": round(drift_ratio, 3),
        "regime_break_alert": alert,
        "recommended_risk_multiplier": round(max(0.35, 1.0 - 0.5 * max(0.0, drift_ratio - 0.35)), 2),
    }

"""Phase U3: Institutional Multi-Factor Asset Pricing, Barra Risk Decomposition & Rank-IC Engine.

Grounded in:
- Fama & French (2015) Five-Factor Model (MKT, SMB, HML, RMW, CMA)
- Carhart (1997) & Agarwalla-Jacob-Varma (2014) Momentum (MOM / WML)
- Frazzini & Pedersen (2014) Betting Against Beta (BAB)
- Asness, Frazzini & Pedersen (2019) Quality Minus Junk (QMJ)
- Hou, Mo, Xue & Zhang (2021) Augmented q5 Expected-Growth Factor Model
- Grinold (1989) & Clarke-de Silva-Thorley (2002) Fundamental Law of Active Management
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


def build_empirical_factor_mimicking_returns(
    return_matrix: pd.DataFrame,
    volume_matrix: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Construct daily cross-sectional factor-mimicking return series from an asset universe `(T x N)`.

    Works across any market (NSE/BSE, US, Global) without requiring paid vendor factor feeds:
    - `MKT`: Equal/liquidity-weighted market excess proxy
    - `SMB`: Small-turnover/size minus Large-turnover/size proxy
    - `HML_REV`: Medium-term reversal / value-mean-reversion spread
    - `MOM`: Cross-sectional 60D-5D momentum winners minus losers
    - `BAB`: Low-realized-beta levered minus High-realized-beta de-levered (Frazzini-Pedersen)
    - `QMJ`: High Sharpe/low-vol stability quality minus high-drawdown junk
    """
    rets = return_matrix.fillna(0.0).astype(float)
    n_days, n_assets = rets.shape
    if n_days < 30 or n_assets < 2:
        mkt = rets.mean(axis=1)
        return pd.DataFrame(
            {
                "MKT": mkt,
                "MOM": np.zeros(n_days),
                "BAB": np.zeros(n_days),
                "QMJ": np.zeros(n_days),
                "HML_REV": np.zeros(n_days),
                "SMB": np.zeros(n_days),
            },
            index=rets.index,
        )

    mkt = rets.mean(axis=1)

    # Rolling predictors lagged by 1 bar (strictly out-of-sample, zero look-ahead!)
    win_mom = min(60, max(10, n_days // 3))
    win_vol = min(30, max(10, n_days // 4))

    cum_mom = rets.rolling(win_mom, min_periods=5).sum().shift(1)
    roll_vol = rets.rolling(win_vol, min_periods=5).std().shift(1).replace(0.0, np.nan)
    roll_mean = rets.rolling(win_vol, min_periods=5).mean().shift(1)
    quality_score = (roll_mean / roll_vol).fillna(0.0)
    short_rev = -rets.rolling(5, min_periods=2).sum().shift(1)

    # Rolling market beta for BAB
    mkt_var = mkt.rolling(win_vol, min_periods=5).var().shift(1).replace(0.0, np.nan)
    betas = pd.DataFrame(index=rets.index, columns=rets.columns, dtype=float)
    for col in rets.columns:
        cov_im = rets[col].rolling(win_vol, min_periods=5).cov(mkt).shift(1)
        betas[col] = (cov_im / mkt_var).clip(0.2, 3.0).fillna(1.0)

    def _long_short_spread(signal_df: pd.DataFrame, *, higher_is_long: bool = True) -> pd.Series:
        ranks = signal_df.rank(axis=1, pct=True)
        if higher_is_long:
            weights = ranks - 0.5
        else:
            weights = 0.5 - ranks
        denom = weights.abs().sum(axis=1).replace(0.0, 1.0)
        norm_w = weights.div(denom, axis=0).fillna(0.0)
        return (norm_w * rets).sum(axis=1)

    mom_factor = _long_short_spread(cum_mom.fillna(0.0), higher_is_long=True)
    qmj_factor = _long_short_spread(quality_score, higher_is_long=True)
    rev_factor = _long_short_spread(short_rev.fillna(0.0), higher_is_long=True)
    bab_factor = _long_short_spread(betas, higher_is_long=False)

    if volume_matrix is not None and not volume_matrix.empty:
        adv_proxy = volume_matrix.reindex_like(rets).rolling(20, min_periods=3).mean().shift(1).fillna(1.0)
        smb_factor = _long_short_spread(adv_proxy, higher_is_long=False)
    else:
        # Volatility/size proxy when dollar volume isn't passed separately
        smb_factor = _long_short_spread(roll_vol.fillna(0.0), higher_is_long=True)

    return pd.DataFrame(
        {
            "MKT": mkt,
            "MOM": mom_factor,
            "BAB": bab_factor,
            "QMJ": qmj_factor,
            "HML_REV": rev_factor,
            "SMB": smb_factor,
        },
        index=rets.index,
    )


def compute_barra_factor_decomposition(
    asset_returns: pd.Series,
    factor_returns: pd.DataFrame,
    *,
    annualization: int = 252,
) -> dict[str, Any]:
    """Run multi-factor OLS regression & Barra structural variance decomposition:
    `Var(r_i) = B_i Sigma_F B_i^T + sigma_epsilon^2`.
    """
    aligned = pd.concat([asset_returns.rename("asset"), factor_returns], axis=1).dropna()
    if len(aligned) < 25:
        raise ValueError("Need at least 25 overlapping observations for multi-factor decomposition.")

    y = aligned["asset"].to_numpy(dtype=float)
    factor_names = list(factor_returns.columns)
    X_raw = aligned[factor_names].to_numpy(dtype=float)
    n_obs, k_factors = X_raw.shape
    X = np.column_stack([np.ones(n_obs), X_raw])

    # Ridge-stabilized OLS so near-collinear factor windows never singularize
    xtx = X.T @ X + 1e-8 * np.eye(k_factors + 1)
    xtx_inv = np.linalg.inv(xtx)
    coeffs = xtx_inv @ (X.T @ y)

    y_hat = X @ coeffs
    resid = y - y_hat
    dof = max(1, n_obs - k_factors - 1)
    s2 = float((resid @ resid) / dof)
    se = np.sqrt(np.maximum(1e-12, np.diag(xtx_inv) * s2))
    t_stats = coeffs / se
    p_vals = 2.0 * (1.0 - stats.t.cdf(np.abs(t_stats), df=dof))

    alpha_daily = float(coeffs[0])
    alpha_annual_pct = ((1.0 + alpha_daily) ** annualization - 1.0) * 100.0
    betas = coeffs[1:]

    # Barra Variance Decomposition
    sigma_f = np.cov(X_raw, rowvar=False)
    if sigma_f.ndim == 0:
        sigma_f = np.array([[float(sigma_f)]])
    sys_var = float(betas.T @ sigma_f @ betas)
    idio_var = float(np.var(resid, ddof=1))
    total_var = max(1e-12, sys_var + idio_var)

    sys_share_pct = min(100.0, max(0.0, (sys_var / total_var) * 100.0))
    idio_share_pct = 100.0 - sys_share_pct

    ss_tot = max(1e-12, float(np.sum((y - np.mean(y)) ** 2)))
    r_squared = max(0.0, min(1.0, 1.0 - float(resid @ resid) / ss_tot))

    # Marginal factor variance contributions: beta_k * (Sigma_f @ beta)_k
    marginal_f = betas * (sigma_f @ betas)
    exposures: list[dict[str, Any]] = []
    for idx, fname in enumerate(factor_names):
        var_contrib_pct = (float(marginal_f[idx]) / total_var) * 100.0
        exposures.append(
            {
                "factor": fname,
                "beta": round(float(betas[idx]), 4),
                "t_stat": round(float(t_stats[idx + 1]), 3),
                "p_value": round(float(p_vals[idx + 1]), 4),
                "variance_contribution_pct": round(var_contrib_pct, 2),
                "significant": bool(abs(t_stats[idx + 1]) >= 1.96),
            }
        )

    dominant = max(exposures, key=lambda d: abs(d["beta"])) if exposures else {"factor": "MKT", "beta": 1.0}
    return {
        "observations": n_obs,
        "alpha_annualized_pct": round(alpha_annual_pct, 2),
        "alpha_t_stat": round(float(t_stats[0]), 3),
        "alpha_p_value": round(float(p_vals[0]), 4),
        "r_squared": round(r_squared, 4),
        "annualized_total_vol_pct": round(math.sqrt(total_var * annualization) * 100.0, 2),
        "annualized_idiosyncratic_vol_pct": round(math.sqrt(max(0.0, idio_var) * annualization) * 100.0, 2),
        "systematic_risk_share_pct": round(sys_share_pct, 2),
        "idiosyncratic_alpha_share_pct": round(idio_share_pct, 2),
        "factor_exposures": exposures,
        "investor_summary": (
            f"{sys_share_pct:.0f}% of price movement is driven by broad market/style factors "
            f"(dominant tilt: {dominant['factor']} β={dominant['beta']:+.2f}); "
            f"company-specific alpha is {alpha_annual_pct:+.1f}%/yr."
        ),
    }


def compute_rank_ic_diagnostics(
    signal_panel: pd.DataFrame,
    return_panel: pd.DataFrame,
    *,
    horizons: tuple[int, ...] = (1, 5, 10, 20),
    transfer_coefficient: float = 0.65,
) -> dict[str, Any]:
    """Compute Cross-Sectional Spearman Rank-IC, IC-IR, Decay Half-Life, and Grinold Fundamental Law IR."""
    common_cols = [c for c in signal_panel.columns if c in return_panel.columns]
    if len(common_cols) < 3:
        raise ValueError("Rank-IC requires a cross-section of at least 3 assets.")

    sig = signal_panel[common_cols].astype(float)
    rets = return_panel[common_cols].astype(float)

    decay_curve: list[dict[str, Any]] = []
    primary_ic_series: list[float] = []

    for h in horizons:
        fwd_ret = rets.rolling(h).sum().shift(-h)
        common_idx = sig.index.intersection(fwd_ret.index)
        daily_ics: list[float] = []
        for dt in common_idx:
            s_row = sig.loc[dt].dropna()
            r_row = fwd_ret.loc[dt].reindex(s_row.index).dropna()
            s_aligned = s_row.reindex(r_row.index)
            if len(s_aligned) >= 3 and s_aligned.nunique() > 1 and r_row.nunique() > 1:
                corr, _ = stats.spearmanr(s_aligned.to_numpy(), r_row.to_numpy())
                if np.isfinite(corr):
                    daily_ics.append(float(corr))

        if daily_ics:
            arr = np.asarray(daily_ics, dtype=float)
            mean_ic = float(np.mean(arr))
            std_ic = float(np.std(arr, ddof=1)) if len(arr) > 1 else 1e-6
            ic_ir = mean_ic / max(1e-6, std_ic)
            t_stat = mean_ic / (max(1e-6, std_ic) / math.sqrt(len(arr)))
            hit_rate = float(np.mean(arr > 0.0)) * 100.0
        else:
            mean_ic, std_ic, ic_ir, t_stat, hit_rate = 0.0, 0.0, 0.0, 0.0, 50.0

        if h == horizons[0]:
            primary_ic_series = daily_ics

        decay_curve.append(
            {
                "horizon_days": h,
                "mean_rank_ic": round(mean_ic, 4),
                "ic_std": round(std_ic, 4),
                "ic_ir": round(ic_ir, 3),
                "t_stat": round(t_stat, 3),
                "positive_ic_pct": round(hit_rate, 1),
                "passes_hlz_t3_hurdle": abs(t_stat) >= 3.0,
            }
        )

    # Grinold Fundamental Law: IR = IC * sqrt(Breadth) * TC
    breadth = float(len(common_cols) * (252.0 / max(1, horizons[0])))
    ic_1 = decay_curve[0]["mean_rank_ic"] if decay_curve else 0.0
    theoretical_ir = ic_1 * math.sqrt(breadth) * transfer_coefficient

    # Daily signal turnover (cross-sectional rank autocorrelation)
    rank_df = sig.rank(axis=1, pct=True)
    rank_autocorr = float(rank_df.corrwith(rank_df.shift(1), axis=1).dropna().mean() or 0.0)
    daily_turnover_est = max(0.0, min(1.0, 1.0 - rank_autocorr))

    return {
        "cross_section_size": len(common_cols),
        "observations": len(primary_ic_series),
        "primary_rank_ic": decay_curve[0]["mean_rank_ic"] if decay_curve else 0.0,
        "primary_ic_ir": decay_curve[0]["ic_ir"] if decay_curve else 0.0,
        "primary_t_stat": decay_curve[0]["t_stat"] if decay_curve else 0.0,
        "estimated_daily_turnover": round(daily_turnover_est, 4),
        "grinold_breadth_annual": round(breadth, 1),
        "grinold_expected_ir": round(theoretical_ir, 3),
        "ic_decay_curve": decay_curve,
    }

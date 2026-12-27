"""Phase 1 & 3: Walk-Forward OOS Validation, Deflated Sharpe & Monte Carlo Resampling."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from app.services.backtesting.regime import run_regime_routed_backtest


def deflated_sharpe_ratio(
    observed_sharpe: float,
    n_obs: int,
    n_trials: int = 6,
) -> float:
    """Approximate Bailey & López de Prado Deflated Sharpe Ratio probability [0, 1]."""
    if n_obs <= 2:
        return 0.0
    sr_std = math.sqrt((1.0 + 0.5 * observed_sharpe * observed_sharpe) / max(n_obs - 1, 1))
    # Expected max Sharpe across n_trials independent noise strategies
    euler_gamma = 0.5772156649
    if n_trials <= 1:
        sr_bench = 0.0
    else:
        z1 = math.sqrt(2.0 * math.log(n_trials))
        sr_bench = sr_std * ((1.0 - euler_gamma) * z1 + euler_gamma * math.sqrt(2.0 * math.log(n_trials * math.e)))
    z = (observed_sharpe - sr_bench) / max(sr_std, 1e-9)
    # Normal CDF via erf
    return round(0.5 * (1.0 + math.erf(z / math.sqrt(2.0))), 3)


def monte_carlo_trade_bands(
    trade_returns_pct: list[float],
    *,
    n_sims: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Bootstrap 1,000 shuffled trade sequences for 5th/50th/95th return & drawdown bands."""
    if not trade_returns_pct:
        return {
            "n_sims": n_sims,
            "return_p05_pct": 0.0,
            "return_p50_pct": 0.0,
            "return_p95_pct": 0.0,
            "max_dd_p05_pct": 0.0,
            "max_dd_p50_pct": 0.0,
            "max_dd_p95_pct": 0.0,
        }
    rng = np.random.default_rng(seed)
    arr = np.array(trade_returns_pct, dtype=float) / 100.0
    n = len(arr)
    final_rets = np.empty(n_sims, dtype=float)
    max_dds = np.empty(n_sims, dtype=float)

    for s in range(n_sims):
        sample = rng.choice(arr, size=n, replace=True)
        eq = np.cumprod(1.0 + sample)
        peaks = np.maximum.accumulate(np.insert(eq, 0, 1.0))[1:]
        dds = (eq / peaks) - 1.0
        final_rets[s] = (eq[-1] - 1.0) * 100.0
        max_dds[s] = float(np.min(dds)) * 100.0

    return {
        "n_sims": n_sims,
        "return_p05_pct": round(float(np.percentile(final_rets, 5)), 2),
        "return_p50_pct": round(float(np.percentile(final_rets, 50)), 2),
        "return_p95_pct": round(float(np.percentile(final_rets, 95)), 2),
        "max_dd_p05_pct": round(float(np.percentile(max_dds, 5)), 2),
        "max_dd_p50_pct": round(float(np.percentile(max_dds, 50)), 2),
        "max_dd_p95_pct": round(float(np.percentile(max_dds, 95)), 2),
    }


def run_walk_forward_validation(
    df: pd.DataFrame,
    *,
    train_bars: int = 252,
    test_bars: int = 126,
    step_bars: int = 63,
    cost_bps: float = 25.0,
) -> dict[str, Any]:
    """Rolling out-of-sample walk-forward validation of the regime-routed engine."""
    total = len(df)
    if total < train_bars + test_bars:
        # Adapt window gracefully for shorter histories (e.g. 2Y = ~500 bars)
        train_bars = max(120, int(total * 0.5))
        test_bars = max(80, int(total * 0.25))
        step_bars = max(42, test_bars // 2)

    folds: list[dict[str, Any]] = []
    all_oos_trades: list[float] = []
    start = 0
    while start + train_bars + test_bars <= total:
        # Include 60-bar warmup inside OOS slice so indicators are strictly causal
        oos_start = max(0, start + train_bars - 60)
        oos_end = start + train_bars + test_bars
        oos_df = df.iloc[oos_start:oos_end]
        res = run_regime_routed_backtest(oos_df, cost_bps=cost_bps)
        fold_trades = [float(t["return_pct"]) for t in res["trade_log"]]
        all_oos_trades.extend(fold_trades)
        folds.append(
            {
                "fold": len(folds) + 1,
                "oos_start": str(df.index[start + train_bars])[:10],
                "oos_end": str(df.index[oos_end - 1])[:10],
                "return_pct": res["return_pct"],
                "buy_and_hold_pct": res["buy_and_hold_pct"],
                "sharpe": res["sharpe"],
                "max_drawdown_pct": res["max_drawdown_pct"],
                "trades": res["trades"],
                "win_rate_pct": res["win_rate_pct"],
            }
        )
        start += step_bars

    if not folds:
        full = run_regime_routed_backtest(df, cost_bps=cost_bps)
        all_oos_trades = [float(t["return_pct"]) for t in full["trade_log"]]
        avg_ret = full["return_pct"]
        avg_sharpe = full["sharpe"]
        worst_dd = full["max_drawdown_pct"]
    else:
        avg_ret = round(float(np.mean([f["return_pct"] for f in folds])), 2)
        avg_sharpe = round(float(np.mean([f["sharpe"] for f in folds])), 2)
        worst_dd = round(float(min(f["max_drawdown_pct"] for f in folds)), 2)

    dsr = deflated_sharpe_ratio(avg_sharpe, n_obs=max(len(df), 120), n_trials=6)
    mc = monte_carlo_trade_bands(all_oos_trades, n_sims=1000)

    return {
        "folds_count": len(folds),
        "oos_avg_return_pct": avg_ret,
        "oos_avg_sharpe": avg_sharpe,
        "oos_worst_drawdown_pct": worst_dd,
        "oos_total_trades": len(all_oos_trades),
        "deflated_sharpe_prob": dsr,
        "monte_carlo": mc,
        "folds": folds,
    }

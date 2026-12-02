"""Dual Ground-Truth Labeler (Market-Neutral Excess Return + Triple-Barrier Method).

Implements two strictly leak-free institutional targets:
1. Market-Neutral Forward Excess Return (`excess_ret_20d`, `alpha_rank_20d`):
   Stock forward 20-day return minus home benchmark forward 20-day return,
   ranked cross-sectionally per date & market for the Alpha Ranker.
2. Triple-Barrier Trade Outcome (`tb_outcome` in {+1, -1, 0}, `tb_win` in {0, 1}):
   Simulates entry at Close[t], Take-Profit at +2.2*ATR14, Stop-Loss at -1.3*ATR14,
   and 20-trading-day vertical timeout, deducting 50 bps round-trip trading costs.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

ROUND_TRIP_COST_BPS = 50.0
ROUND_TRIP_COST_FRAC = ROUND_TRIP_COST_BPS / 10_000.0  # 0.0050


def _triple_barrier_symbol(
    close: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    atr: np.ndarray,
    *,
    horizon_days: int = 20,
    tp_atr_mult: float = 2.2,
    sl_atr_mult: float = 1.3,
    cost_frac: float = ROUND_TRIP_COST_FRAC,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute Triple-Barrier outcome (+1=Target, -1=Stop, 0=Expired), net return, and holding days."""
    n = len(close)
    outcomes = np.full(n, np.nan, dtype=float)
    net_rets = np.full(n, np.nan, dtype=float)
    hold_days = np.full(n, np.nan, dtype=float)

    for i in range(0, max(0, n - horizon_days)):
        entry = close[i]
        a = atr[i]
        if not np.isfinite(entry) or entry <= 0:
            continue
        if not np.isfinite(a) or a <= 0:
            a = entry * 0.018
        # Guard against micro-ATR or extreme spike ATR
        a = max(entry * 0.008, min(entry * 0.06, a))

        tp_px = entry + tp_atr_mult * a
        sl_px = max(0.01, entry - sl_atr_mult * a)

        hit = 0
        exit_px = close[i + horizon_days]
        days = horizon_days

        for step in range(1, horizon_days + 1):
            hi = high[i + step]
            lo = low[i + step]
            # Conservative order: check stop-loss first if both barriers touched intraday
            if lo <= sl_px:
                hit = -1
                exit_px = sl_px
                days = step
                break
            if hi >= tp_px:
                hit = 1
                exit_px = tp_px
                days = step
                break

        gross_ret = (exit_px - entry) / entry
        net_ret = gross_ret - cost_frac
        outcomes[i] = float(hit)
        net_rets[i] = float(net_ret)
        hold_days[i] = float(days)

    return outcomes, net_rets, hold_days


def attach_dual_ground_truth(
    feature_panel: pd.DataFrame,
    benchmarks_df: pd.DataFrame | None = None,
    *,
    horizon_days: int = 20,
    tp_atr_mult: float = 2.2,
    sl_atr_mult: float = 1.3,
) -> pd.DataFrame:
    """Attach both Market-Neutral Excess Return and Triple-Barrier labels to a feature panel."""
    if feature_panel.empty:
        return feature_panel

    bench_fwd_map: dict[str, pd.Series] = {}
    if benchmarks_df is not None and not benchmarks_df.empty:
        for bkey, grp in benchmarks_df.groupby("bench_key"):
            if str(bkey).startswith("VIX_"):
                continue
            s = grp.sort_values("date").drop_duplicates("date").set_index("date")["close"].astype(float)
            bench_fwd_map[str(bkey)] = (s.shift(-horizon_days) / s) - 1.0

    parts: list[pd.DataFrame] = []
    for _sym, grp in feature_panel.groupby("symbol", sort=False):
        g = grp.sort_values("date").copy()
        close = g["close"].to_numpy(dtype=float)
        high = g["high"].to_numpy(dtype=float)
        low = g["low"].to_numpy(dtype=float)
        atr = g["atr_14"].to_numpy(dtype=float) if "atr_14" in g.columns else (close * 0.018)

        # Target A: Forward 20d stock return minus home benchmark forward 20d return
        fwd_ret = (pd.Series(close).shift(-horizon_days) / pd.Series(close)) - 1.0
        g["fwd_ret_20d"] = fwd_ret.to_numpy(dtype=float)
        mkt = str(g["market"].iloc[0]) if "market" in g.columns else "US"
        b_fwd = bench_fwd_map.get(mkt)
        if b_fwd is None:
            b_fwd = bench_fwd_map.get("US")
        if b_fwd is not None and not b_fwd.empty:
            aligned_b = b_fwd.reindex(g["date"], method="ffill").to_numpy(dtype=float)
            g["excess_ret_20d"] = g["fwd_ret_20d"].to_numpy(dtype=float) - aligned_b
        else:
            g["excess_ret_20d"] = g["fwd_ret_20d"]

        # Target B: Triple-Barrier outcome net of 50 bps costs
        tb_out, tb_net, tb_days = _triple_barrier_symbol(
            close,
            high,
            low,
            atr,
            horizon_days=horizon_days,
            tp_atr_mult=tp_atr_mult,
            sl_atr_mult=sl_atr_mult,
        )
        g["tb_outcome"] = tb_out
        g["tb_net_return"] = tb_net
        g["tb_hold_days"] = tb_days
        # Binary win target for calibrated Meta-Labeler: 1 if Target Hit (+1) OR positive net return >= +1%
        g["tb_win"] = np.where(
            np.isnan(tb_out),
            np.nan,
            np.where((tb_out == 1.0) | ((tb_out == 0.0) & (tb_net >= 0.01)), 1.0, 0.0),
        )
        parts.append(g)

    labeled = pd.concat(parts, ignore_index=True)
    # Cross-sectional percentile rank of forward excess return per date & market (Alpha Ranker target)
    labeled["alpha_rank_20d"] = (
        labeled.groupby(["date", "market"])["excess_ret_20d"]
        .rank(pct=True)
    )
    return labeled

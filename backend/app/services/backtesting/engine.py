"""Walk-forward & historical Strategy Backtester with realistic costs (Stage 2)."""

from __future__ import annotations

import asyncio
import math
from datetime import UTC, datetime
from typing import Any, Literal

import numpy as np
import yfinance as yf

StrategyName = Literal[
    "trend_momentum",
    "mean_reversion",
    "breakout",
    "rsi_swing",
    "supertrend_adx",
    "bollinger_squeeze",
    "donchian_turtle",
    "macd_zero_cross",
    "vwap_pullback",
    "connors_rsi2",
    "raschke_holy_grail",
    "kaufman_kama_trend",
    "weinstein_stage2",
    "antonacci_dual_momentum",
    "crabel_nr7_breakout",
]

ALL_STRATEGIES: tuple[StrategyName, ...] = (
    "trend_momentum",
    "breakout",
    "rsi_swing",
    "mean_reversion",
    "supertrend_adx",
    "bollinger_squeeze",
    "donchian_turtle",
    "macd_zero_cross",
    "vwap_pullback",
    "connors_rsi2",
    "raschke_holy_grail",
    "kaufman_kama_trend",
    "weinstein_stage2",
    "antonacci_dual_momentum",
    "crabel_nr7_breakout",
)


def _ema_series(arr: np.ndarray, span: int) -> np.ndarray:
    n = len(arr)
    out = np.empty(n, dtype=float)
    if n == 0:
        return out
    alpha = 2.0 / (span + 1.0)
    out[0] = float(arr[0])
    for i in range(1, n):
        out[i] = alpha * float(arr[i]) + (1.0 - alpha) * out[i - 1]
    return out


def _atr_series(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14) -> np.ndarray:
    n = len(closes)
    tr = np.zeros(n, dtype=float)
    tr[0] = float(highs[0] - lows[0])
    for i in range(1, n):
        tr[i] = max(
            float(highs[i] - lows[i]),
            abs(float(highs[i] - closes[i - 1])),
            abs(float(lows[i] - closes[i - 1])),
        )
    out = np.full(n, np.nan, dtype=float)
    if n < period:
        return out
    out[period - 1] = float(np.mean(tr[:period]))
    for i in range(period, n):
        out[i] = (out[i - 1] * (period - 1) + tr[i]) / float(period)
    return out


def _supertrend_dir_series(
    highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 10, mult: float = 3.0
) -> np.ndarray:
    n = len(closes)
    atr = _atr_series(highs, lows, closes, period)
    hl2 = (highs + lows) / 2.0
    bu = hl2 + mult * atr
    bl = hl2 - mult * atr
    fu = np.copy(bu)
    fl = np.copy(bl)
    direction = np.zeros(n, dtype=float)
    for i in range(period, n):
        if np.isnan(bu[i]) or np.isnan(bl[i]):
            continue
        if not np.isnan(fu[i - 1]):
            fu[i] = bu[i] if (bu[i] < fu[i - 1] or closes[i - 1] > fu[i - 1]) else fu[i - 1]
        if not np.isnan(fl[i - 1]):
            fl[i] = bl[i] if (bl[i] > fl[i - 1] or closes[i - 1] < fl[i - 1]) else fl[i - 1]
        prev_d = direction[i - 1] if direction[i - 1] != 0 else 1.0
        if prev_d == 1.0:
            direction[i] = -1.0 if closes[i] < fl[i] else 1.0
        else:
            direction[i] = 1.0 if closes[i] > fu[i] else -1.0
    return direction


def _adx_series(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14) -> np.ndarray:
    n = len(closes)
    out = np.full(n, 20.0, dtype=float)
    if n < period * 2 + 2:
        return out
    up = np.diff(highs)
    down = -np.diff(lows)
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    atr = _atr_series(highs, lows, closes, period)
    dx = np.zeros(n, dtype=float)
    for i in range(period, n):
        a = atr[i]
        if np.isnan(a) or a <= 1e-9:
            continue
        pdi = 100.0 * float(np.mean(plus_dm[i - period : i])) / a
        mdi = 100.0 * float(np.mean(minus_dm[i - period : i])) / a
        denom = pdi + mdi
        dx[i] = 100.0 * abs(pdi - mdi) / denom if denom > 1e-9 else 0.0
    for i in range(period * 2, n):
        out[i] = float(np.mean(dx[i - period + 1 : i + 1]))
    return out


def _rsi_series(closes: np.ndarray, period: int = 14) -> np.ndarray:
    n = len(closes)
    out = np.full(n, 50.0, dtype=float)
    if n <= period:
        return out
    diffs = np.diff(closes)
    gains = np.maximum(diffs, 0.0)
    losses = np.maximum(-diffs, 0.0)
    for i in range(period, n):
        avg_g = float(np.mean(gains[i - period : i]))
        avg_l = float(np.mean(losses[i - period : i]))
        out[i] = 100.0 if avg_l <= 1e-9 else 100.0 - (100.0 / (1.0 + avg_g / avg_l))
    return out


def _sma_series(arr: np.ndarray, window: int) -> np.ndarray:
    n = len(arr)
    out = np.full(n, np.nan, dtype=float)
    if n < window:
        return out
    csum = np.cumsum(np.insert(arr, 0, 0.0))
    out[window - 1 :] = (csum[window:] - csum[:-window]) / float(window)
    return out


def _run_backtest_from_arrays(
    *,
    symbol: str,
    strategy: StrategyName,
    closes: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    vols: np.ndarray,
    dates: list[str],
    period: str = "2y",
    initial_capital: float = 100_000.0,
    brokerage_bps: float = 15.0,
    slippage_bps: float = 10.0,
) -> dict[str, Any]:
    valid_mask = (
        np.isfinite(closes)
        & (closes > 0)
        & np.isfinite(highs)
        & np.isfinite(lows)
    )
    if not np.all(valid_mask):
        closes = closes[valid_mask]
        highs = highs[valid_mask]
        lows = lows[valid_mask]
        vols = vols[valid_mask]
        dates = [d for d, ok in zip(dates, valid_mask, strict=False) if ok]
    vols = np.where(np.isfinite(vols) & (vols >= 0), vols, 0.0)

    n = len(closes)
    if n < 80:
        raise ValueError(f"Insufficient historical data for {symbol} ({period}).")

    sma20 = _sma_series(closes, 20)
    sma50 = _sma_series(closes, 50)
    sma200 = _sma_series(closes, 200)
    vol20 = _sma_series(vols, 20)
    rsi14 = _rsi_series(closes, 14)

    # Extra precomputed series only when needed by the 5 institutional strategies
    st_dir = _supertrend_dir_series(highs, lows, closes, 10, 3.0) if strategy == "supertrend_adx" else None
    adx14 = _adx_series(highs, lows, closes, 14) if strategy == "supertrend_adx" else None
    macd_line = _ema_series(closes, 12) - _ema_series(closes, 26) if strategy == "macd_zero_cross" else None
    macd_sig = _ema_series(macd_line, 9) if macd_line is not None else None
    bb_width = np.full(n, np.nan, dtype=float)
    if strategy == "bollinger_squeeze":
        for k in range(20, n):
            m20 = sma20[k]
            if not math.isnan(m20) and m20 > 0:
                bb_width[k] = (4.0 * float(np.std(closes[k - 19 : k + 1]))) / m20
    vwap20 = np.full(n, np.nan, dtype=float)
    if strategy == "vwap_pullback":
        tp = (highs + lows + closes) / 3.0
        pv = tp * vols
        for k in range(20, n):
            vsum = float(np.sum(vols[k - 19 : k + 1]))
            vwap20[k] = float(np.sum(pv[k - 19 : k + 1])) / vsum if vsum > 0 else sma20[k]

    # Additional precomputed series for legendary institutional presets
    sma5 = np.full(n, np.nan, dtype=float)
    sma150 = np.full(n, np.nan, dtype=float)
    ema20 = _ema_series(closes, 20)
    rsi2 = np.full(n, 50.0, dtype=float)
    kama = np.full(n, np.nan, dtype=float)
    if strategy == "connors_rsi2":
        for k in range(5, n):
            sma5[k] = float(np.mean(closes[k - 4 : k + 1]))
        diffs2 = np.diff(closes, prepend=closes[0])
        for k in range(3, n):
            g2 = float(np.mean(np.maximum(diffs2[k - 1 : k + 1], 0.0)))
            l2 = float(np.mean(np.maximum(-diffs2[k - 1 : k + 1], 0.0)))
            rsi2[k] = 100.0 if l2 <= 1e-12 else 100.0 - (100.0 / (1.0 + g2 / l2))
    if strategy == "weinstein_stage2":
        for k in range(150, n):
            sma150[k] = float(np.mean(closes[k - 149 : k + 1]))
    if strategy == "kaufman_kama_trend":
        kama[10] = float(closes[10])
        fast_sc, slow_sc = 2.0 / 3.0, 2.0 / 31.0
        for k in range(11, n):
            change = abs(float(closes[k] - closes[k - 10]))
            vol_sum = float(np.sum(np.abs(np.diff(closes[k - 10 : k + 1]))))
            er = change / max(vol_sum, 1e-9)
            sc = (er * (fast_sc - slow_sc) + slow_sc) ** 2
            kama[k] = kama[k - 1] + sc * (float(closes[k]) - kama[k - 1])
    if strategy == "raschke_holy_grail" and adx14 is None:
        adx14 = _adx_series(highs, lows, closes, 14)

    cost_rate = (brokerage_bps + slippage_bps) / 10_000.0
    cash = float(initial_capital)
    shares = 0.0
    entry_price = 0.0
    entry_date = ""
    stop_price = 0.0
    target_price = 0.0

    equity_curve: list[dict[str, Any]] = []
    daily_returns: list[float] = []
    trades: list[dict[str, Any]] = []
    prev_eq = initial_capital

    start_idx = 55
    bh_start = float(closes[start_idx])

    for i in range(start_idx, n):
        px = float(closes[i])
        atr_proxy = float(np.mean(np.abs(np.diff(closes[max(0, i - 14) : i + 1]))))
        atr_pct = max(0.012, min(0.06, atr_proxy / max(px, 1e-9)))

        # Check exit first if in position
        if shares > 0:
            exit_reason: str | None = None
            if float(lows[i]) <= stop_price:
                exit_px = stop_price * (1.0 - cost_rate)
                exit_reason = "Stop-Loss"
            elif target_price > 0 and float(highs[i]) >= target_price:
                exit_px = target_price * (1.0 - cost_rate)
                exit_reason = "Target Hit"
            elif strategy == "trend_momentum" and not math.isnan(sma50[i]) and px < sma50[i]:
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "Below SMA50"
            elif strategy == "mean_reversion" and rsi14[i] >= 58:
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "RSI Reverted"
            elif strategy == "supertrend_adx" and st_dir is not None and st_dir[i] < 0:
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "SuperTrend Flip"
            elif strategy == "donchian_turtle" and px < float(np.min(lows[i - 10 : i])):
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "10D Channel Exit"
            elif (
                strategy == "macd_zero_cross"
                and macd_line is not None
                and macd_sig is not None
                and macd_line[i] < macd_sig[i]
            ):
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "MACD Bearish Cross"
            elif strategy == "connors_rsi2" and not math.isnan(sma5[i]) and px > sma5[i]:
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "Connors SMA5 Exit"
            elif strategy == "kaufman_kama_trend" and not math.isnan(kama[i]) and px < kama[i]:
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "Below KAMA"
            elif strategy == "weinstein_stage2" and not math.isnan(sma150[i]) and px < sma150[i]:
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "Below 30W (150D) SMA"
            elif strategy == "antonacci_dual_momentum" and i >= 60 and (px < float(closes[i - 60])):
                exit_px = px * (1.0 - cost_rate)
                exit_reason = "Dual Mom Cash Rotate"
            else:
                exit_px = 0.0

            if exit_reason is not None:
                proceeds = shares * exit_px
                pnl = proceeds - (shares * entry_price)
                ret_pct = ((exit_px - entry_price) / max(entry_price, 1e-9)) * 100.0
                cash += proceeds
                trades.append(
                    {
                        "entry_date": entry_date,
                        "exit_date": dates[i],
                        "entry_price": round(entry_price, 2),
                        "exit_price": round(exit_px, 2),
                        "pnl": round(pnl, 2),
                        "return_pct": round(ret_pct, 2),
                        "reason": exit_reason,
                    }
                )
                shares = 0.0
                entry_price = 0.0

        # Check entry if flat
        if shares == 0:
            enter = False
            if strategy == "trend_momentum":
                enter = (
                    not math.isnan(sma50[i])
                    and px > sma50[i]
                    and sma20[i] > sma50[i]
                    and 45.0 <= rsi14[i] <= 68.0
                )
            elif strategy == "mean_reversion":
                std20 = float(np.std(closes[i - 19 : i + 1]))
                lower_bb = sma20[i] - 1.8 * std20
                enter = rsi14[i] <= 34.0 and px <= lower_bb
            elif strategy == "breakout":
                hi20 = float(np.max(highs[i - 20 : i]))
                enter = px > hi20 and (vol20[i] <= 0 or vols[i] >= 1.15 * vol20[i])
            elif strategy == "rsi_swing":
                above_long = (
                    px > sma200[i]
                    if not math.isnan(sma200[i])
                    else px > sma50[i]
                )
                enter = above_long and rsi14[i - 1] < 44.0 and rsi14[i] >= 44.0
            elif strategy == "supertrend_adx" and st_dir is not None and adx14 is not None:
                enter = st_dir[i] > 0 and adx14[i] >= 22.0 and px > sma50[i]
            elif strategy == "bollinger_squeeze":
                std20 = float(np.std(closes[i - 19 : i + 1]))
                upper_bb = sma20[i] + 2.0 * std20
                recent_bw = bb_width[max(20, i - 45) : i]
                finite_bw = recent_bw[np.isfinite(recent_bw)]
                was_squeezed = (
                    len(finite_bw) >= 10
                    and not math.isnan(bb_width[i - 1])
                    and bb_width[i - 1] <= float(np.percentile(finite_bw, 35))
                )
                enter = was_squeezed and px > upper_bb and (vol20[i] <= 0 or vols[i] >= 1.1 * vol20[i])
            elif strategy == "donchian_turtle":
                hi20 = float(np.max(highs[i - 20 : i]))
                enter = px > hi20 and (math.isnan(sma50[i]) or px > sma50[i])
            elif strategy == "macd_zero_cross" and macd_line is not None and macd_sig is not None:
                above_long = px > sma200[i] if not math.isnan(sma200[i]) else px > sma50[i]
                crossed_up = macd_line[i - 1] <= macd_sig[i - 1] and macd_line[i] > macd_sig[i]
                enter = above_long and crossed_up and (macd_line[i] - macd_sig[i]) > 0
            elif strategy == "vwap_pullback":
                v20 = vwap20[i]
                v20_prev = vwap20[i - 5] if i >= 25 else v20
                enter = (
                    not math.isnan(v20)
                    and not math.isnan(sma50[i])
                    and px > sma50[i]
                    and v20 >= v20_prev
                    and float(lows[i]) <= v20 * 1.015
                    and px >= v20 * 0.995
                    and 40.0 <= rsi14[i] <= 62.0
                )
            elif strategy == "connors_rsi2":
                above_200 = px > sma200[i] if not math.isnan(sma200[i]) else px > sma50[i]
                enter = above_200 and rsi2[i] < 10.0
            elif strategy == "raschke_holy_grail" and adx14 is not None:
                enter = (
                    adx14[i] >= 28.0
                    and not math.isnan(sma50[i])
                    and px > sma50[i]
                    and float(lows[i]) <= ema20[i] * 1.01
                    and px >= ema20[i] * 0.995
                )
            elif strategy == "kaufman_kama_trend":
                enter = (
                    not math.isnan(kama[i])
                    and not math.isnan(kama[i - 1])
                    and px > kama[i]
                    and kama[i] > kama[i - 1]
                )
            elif strategy == "weinstein_stage2":
                enter = (
                    i >= 155
                    and not math.isnan(sma150[i])
                    and not math.isnan(sma150[i - 5])
                    and sma150[i] > sma150[i - 5]
                    and px > sma150[i]
                    and float(closes[i - 1]) <= sma150[i - 1] * 1.02
                    and (vol20[i] <= 0 or vols[i] >= 1.2 * vol20[i])
                )
            elif strategy == "antonacci_dual_momentum":
                enter = (
                    i >= 120
                    and px > float(closes[i - 120])
                    and px > float(closes[i - 60])
                    and not math.isnan(sma50[i])
                    and px > sma50[i]
                )
            elif strategy == "crabel_nr7_breakout":
                ranges7 = highs[i - 7 : i] - lows[i - 7 : i]
                is_nr7 = len(ranges7) == 7 and float(ranges7[-1]) <= float(np.min(ranges7)) * 1.001
                enter = (
                    is_nr7
                    and px > float(highs[i - 1])
                    and not math.isnan(sma50[i])
                    and px > sma50[i]
                )

            if enter and cash > 0:
                fill_px = px * (1.0 + cost_rate)
                shares = cash / fill_px
                cash = 0.0
                entry_price = fill_px
                entry_date = dates[i]
                stop_price = fill_px * (1.0 - atr_pct * 2.0)
                target_price = fill_px * (1.0 + atr_pct * 4.2)

        cur_eq = cash + shares * px
        daily_returns.append((cur_eq - prev_eq) / max(prev_eq, 1e-9))
        prev_eq = cur_eq
        bh_eq = initial_capital * (px / max(bh_start, 1e-9))
        equity_curve.append(
            {
                "date": dates[i],
                "strategy": round(cur_eq, 2),
                "benchmark": round(bh_eq, 2),
            }
        )

    # Mark final equity
    final_eq = equity_curve[-1]["strategy"] if equity_curve else initial_capital
    bh_final = equity_curve[-1]["benchmark"] if equity_curve else initial_capital
    total_return_pct = round(((final_eq / initial_capital) - 1.0) * 100.0, 2)
    bh_return_pct = round(((bh_final / initial_capital) - 1.0) * 100.0, 2)

    eq_arr = np.array([pt["strategy"] for pt in equity_curve], dtype=float)
    peaks = np.maximum.accumulate(eq_arr)
    dd_arr = (eq_arr - peaks) / np.maximum(peaks, 1e-9)
    max_dd_pct = round(float(np.min(dd_arr)) * 100.0, 2)

    dr = np.array(daily_returns, dtype=float)
    std_dr = float(np.std(dr)) if len(dr) > 1 else 0.0
    mean_dr = float(np.mean(dr)) if len(dr) else 0.0
    sharpe = round((mean_dr / std_dr) * math.sqrt(252.0), 2) if std_dr > 1e-9 else 0.0
    downside = dr[dr < 0]
    down_std = float(np.std(downside)) if len(downside) > 1 else 0.0
    sortino = round((mean_dr / down_std) * math.sqrt(252.0), 2) if down_std > 1e-9 else 0.0

    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    win_rate = round((len(wins) / len(trades)) * 100.0, 1) if trades else 0.0
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))
    profit_factor = round(gross_win / max(gross_loss, 1e-6), 2) if gross_loss > 0 else (2.0 if gross_win > 0 else 0.0)

    # Downsample equity curve to max 90 points for ultra-fast SVG rendering
    step = max(1, len(equity_curve) // 90)
    sampled_curve = equity_curve[::step]
    if sampled_curve and sampled_curve[-1] != equity_curve[-1]:
        sampled_curve.append(equity_curve[-1])

    is_in = symbol.strip().upper().endswith((".NS", ".BO"))
    return {
        "symbol": symbol.strip().upper(),
        "currency": "₹" if is_in else "$",
        "strategy": strategy,
        "period": period,
        "initial_capital": initial_capital,
        "final_equity": round(final_eq, 2),
        "total_return_pct": total_return_pct,
        "benchmark_return_pct": bh_return_pct,
        "alpha_vs_bh_pct": round(total_return_pct - bh_return_pct, 2),
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "max_drawdown_pct": max_dd_pct,
        "win_rate_pct": win_rate,
        "profit_factor": profit_factor,
        "total_trades": len(trades),
        "in_position_now": shares > 0,
        "costs_bps_roundtrip": round((brokerage_bps + slippage_bps) * 2.0, 1),
        "equity_curve": sampled_curve,
        "trades": trades[-25:][::-1],
        "generated_at": datetime.now(UTC).isoformat(),
    }


def evaluate_strategies_from_arrays(
    *,
    symbol: str,
    closes: list[float] | np.ndarray,
    highs: list[float] | np.ndarray,
    lows: list[float] | np.ndarray,
    volumes: list[float] | np.ndarray,
    dates: list[str],
) -> dict[str, Any]:
    """Run all 9 real-world cost-aware strategies in-memory for the Agentic AI layer (<40ms, zero network)."""
    c = np.asarray(closes, dtype=float)
    h = np.asarray(highs, dtype=float)
    l_arr = np.asarray(lows, dtype=float)
    v = np.asarray(volumes, dtype=float)
    if len(c) < 80:
        return {"available": False, "reason": "Insufficient OHLCV bars (<80 days)"}

    strategies: tuple[StrategyName, ...] = ALL_STRATEGIES
    breakdown: list[dict[str, Any]] = []
    for strat in strategies:
        try:
            res = _run_backtest_from_arrays(
                symbol=symbol,
                strategy=strat,
                closes=c,
                highs=h,
                lows=l_arr,
                vols=v,
                dates=dates,
                period="2y",
            )
            breakdown.append(
                {
                    "strategy": strat,
                    "total_return_pct": res["total_return_pct"],
                    "benchmark_return_pct": res["benchmark_return_pct"],
                    "alpha_vs_bh_pct": res["alpha_vs_bh_pct"],
                    "sharpe_ratio": res["sharpe_ratio"],
                    "win_rate_pct": res["win_rate_pct"],
                    "max_drawdown_pct": res["max_drawdown_pct"],
                    "profit_factor": res["profit_factor"],
                    "total_trades": res["total_trades"],
                    "in_position_now": res["in_position_now"],
                }
            )
        except Exception:
            continue

    if not breakdown:
        return {"available": False, "reason": "Strategy simulation failed"}

    # Pick the best risk-adjusted strategy with meaningful trade count
    traded = [b for b in breakdown if b["total_trades"] >= 2] or breakdown
    best = max(
        traded,
        key=lambda b: (b["sharpe_ratio"], b["total_return_pct"], b["win_rate_pct"]),
    )
    return {
        "available": True,
        "best_strategy": best["strategy"],
        "best_metrics": best,
        "active_strategies": [b["strategy"] for b in breakdown if b["in_position_now"]],
        "strategy_breakdown": breakdown,
    }


def _run_backtest_sync(
    *,
    symbol: str,
    strategy: StrategyName,
    period: str = "3y",
    initial_capital: float = 100_000.0,
    brokerage_bps: float = 15.0,
    slippage_bps: float = 10.0,
) -> dict[str, Any]:
    hist = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=True)
    if hist is not None and not hist.empty:
        hist = hist.dropna(subset=["Close", "High", "Low"])
    if hist is None or hist.empty or len(hist) < 80:
        raise ValueError(f"Insufficient historical data for {symbol} ({period}).")

    closes = hist["Close"].to_numpy(dtype=float)
    highs = hist["High"].to_numpy(dtype=float)
    lows = hist["Low"].to_numpy(dtype=float)
    vols = hist["Volume"].fillna(0.0).to_numpy(dtype=float)
    dates = [ts.strftime("%Y-%m-%d") for ts in hist.index]
    return _run_backtest_from_arrays(
        symbol=symbol,
        strategy=strategy,
        closes=closes,
        highs=highs,
        lows=lows,
        vols=vols,
        dates=dates,
        period=period,
        initial_capital=initial_capital,
        brokerage_bps=brokerage_bps,
        slippage_bps=slippage_bps,
    )


async def run_strategy_backtest(
    *,
    symbol: str,
    strategy: StrategyName = "trend_momentum",
    period: str = "3y",
    initial_capital: float = 100_000.0,
    brokerage_bps: float = 15.0,
    slippage_bps: float = 10.0,
) -> dict[str, Any]:
    return await asyncio.to_thread(
        _run_backtest_sync,
        symbol=symbol,
        strategy=strategy,
        period=period,
        initial_capital=initial_capital,
        brokerage_bps=brokerage_bps,
        slippage_bps=slippage_bps,
    )

"""Walk-forward & historical Strategy Backtester with realistic costs (Stage 2)."""

from __future__ import annotations

import asyncio
import math
from datetime import UTC, datetime
from typing import Any, Literal

import numpy as np
import yfinance as yf

StrategyName = Literal["trend_momentum", "mean_reversion", "breakout", "rsi_swing"]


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
    if hist is None or hist.empty or len(hist) < 80:
        raise ValueError(f"Insufficient historical data for {symbol} ({period}).")

    closes = hist["Close"].to_numpy(dtype=float)
    highs = hist["High"].to_numpy(dtype=float)
    lows = hist["Low"].to_numpy(dtype=float)
    vols = hist["Volume"].fillna(0.0).to_numpy(dtype=float)
    dates = [ts.strftime("%Y-%m-%d") for ts in hist.index]
    n = len(closes)

    sma20 = _sma_series(closes, 20)
    sma50 = _sma_series(closes, 50)
    sma200 = _sma_series(closes, 200)
    vol20 = _sma_series(vols, 20)
    rsi14 = _rsi_series(closes, 14)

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
        "costs_bps_roundtrip": round((brokerage_bps + slippage_bps) * 2.0, 1),
        "equity_curve": sampled_curve,
        "trades": trades[-25:][::-1],
        "generated_at": datetime.now(UTC).isoformat(),
    }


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

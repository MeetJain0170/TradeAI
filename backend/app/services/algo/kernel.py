"""Unified Event-Driven Algorithmic Kernel (Backtest == Live 1:1 Parity)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from app.services.algo.ems_slicer import estimate_market_dump_bps, estimate_statutory_bps, plan_child_slices
from app.services.algo.intraday_feed import fetch_bars_batch_sync
from app.services.algo.schema import AlgoStrategyAST, ConditionBlock


def compute_indicators_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal rolling technical indicators used identically by Backtest and Live Loop."""
    out = df.copy()
    close = out["close"].astype(float)
    high = out["high"].astype(float)
    low = out["low"].astype(float)
    vol = out["volume"].astype(float)

    out["sma20"] = close.rolling(20, min_periods=5).mean()
    out["sma50"] = close.rolling(50, min_periods=10).mean()
    out["sma200"] = close.rolling(200, min_periods=20).mean()
    out["ema20"] = close.ewm(span=20, adjust=False).mean()
    out["ema50"] = close.ewm(span=50, adjust=False).mean()

    # RSI 14 (Wilder)
    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    rs = gain / loss.replace(0.0, np.nan)
    out["rsi14"] = 100.0 - (100.0 / (1.0 + rs))
    out["rsi14"] = out["rsi14"].fillna(50.0)

    # MACD (12,26,9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    out["macd"] = macd
    out["macd_signal"] = macd.ewm(span=9, adjust=False).mean()

    # Bollinger Bands (20, 2)
    bb_std = close.rolling(20, min_periods=10).std(ddof=0).fillna(0.0)
    out["bb_low"] = out["sma20"] - 2.0 * bb_std
    out["bb_high"] = out["sma20"] + 2.0 * bb_std
    bb_width = (out["bb_high"] - out["bb_low"]) / out["sma20"].replace(0.0, np.nan)
    out["bb_width_pct"] = bb_width.rolling(60, min_periods=10).rank(pct=True).fillna(0.5)

    # ATR 14
    prev_close = close.shift(1).fillna(close)
    tr = np.maximum.reduce([
        (high - low).to_numpy(),
        (high - prev_close).abs().to_numpy(),
        (low - prev_close).abs().to_numpy(),
    ])
    out["atr14"] = pd.Series(tr, index=out.index).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    out["daily_vol"] = close.pct_change().rolling(20, min_periods=5).std().fillna(0.02).clip(0.005, 0.12)

    # SuperTrend proxy (causal ATR envelope around EMA20)
    mid = (high + low) / 2.0
    st_upper = mid + 2.5 * out["atr14"]
    st_lower = mid - 2.5 * out["atr14"]
    out["supertrend_bull"] = (close > out["ema20"]) & (close > st_lower.shift(1).fillna(st_lower))
    out["supertrend_bear"] = (close < out["ema20"]) & (close < st_upper.shift(1).fillna(st_upper))

    # Breakout high (shifted by 1 to stay strictly causal!)
    out["high20_prev"] = high.rolling(20, min_periods=5).max().shift(1)
    out["vol20_avg"] = vol.rolling(20, min_periods=5).mean().replace(0.0, np.nan)
    out["vol_ratio"] = (vol / out["vol20_avg"]).fillna(1.0)
    out["adv20"] = vol.rolling(20, min_periods=5).mean().fillna(250_000.0)

    # Fast causal regime classification
    ret20 = close.pct_change(20).fillna(0.0)
    regime_vals: list[str] = []
    for c, s50, bbw, r20 in zip(close, out["sma50"], out["bb_width_pct"], ret20, strict=False):
        if bbw < 0.25:
            regime_vals.append("BREAKOUT_COIL")
        elif c > s50 and r20 > 0.03:
            regime_vals.append("TRENDING_UP")
        elif c < s50 and r20 < -0.05:
            regime_vals.append("TRENDING_DOWN")
        else:
            regime_vals.append("RANGE")
    out["regime"] = regime_vals
    return out


def _eval_numeric(lhs: float, operator: str, rhs: float) -> bool:
    if not (math.isfinite(lhs) and math.isfinite(rhs)):
        return False
    if operator == "<":
        return lhs < rhs
    if operator == "<=":
        return lhs <= rhs
    if operator == ">":
        return lhs > rhs
    if operator == ">=":
        return lhs >= rhs
    return False


def evaluate_condition_row(cond: ConditionBlock, row: pd.Series) -> bool:
    """Evaluate a single visual strategy block against a single causal bar row."""
    ind = cond.indicator
    op = cond.operator
    val = float(cond.value) if cond.value is not None else 0.0
    c = float(row["close"])

    if ind == "RSI_14":
        rsi = float(row["rsi14"])
        if op == "BULLISH":
            return rsi < 42.0
        if op == "BEARISH":
            return rsi > 68.0
        return _eval_numeric(rsi, op, val)

    if ind == "EMA_CROSS":
        bull = float(row["ema20"]) > float(row["ema50"])
        return bull if op != "BEARISH" else not bull

    if ind == "SMA_TREND":
        bull = c > float(row["sma50"]) and float(row["sma50"]) >= float(row["sma200"]) * 0.98
        return bull if op != "BEARISH" else (c < float(row["sma50"]))

    if ind == "BREAKOUT_20":
        h_prev = float(row["high20_prev"]) if math.isfinite(float(row["high20_prev"])) else c * 1.1
        bull = c >= h_prev
        return bull if op != "BEARISH" else not bull

    if ind == "MEAN_REVERSION":
        bull = c <= float(row["bb_low"]) * 1.015 or float(row["rsi14"]) < 36.0
        return bull if op != "BEARISH" else c >= float(row["bb_high"])

    if ind == "SUPERTREND":
        return bool(row["supertrend_bull"]) if op != "BEARISH" else bool(row["supertrend_bear"])

    if ind == "MACD_CROSS":
        bull = float(row["macd"]) > float(row["macd_signal"])
        return bull if op != "BEARISH" else not bull

    if ind == "VOLUME_RATIO":
        vr = float(row["vol_ratio"])
        if op == "BULLISH":
            return vr >= 1.25
        if op == "BEARISH":
            return vr < 0.8
        return _eval_numeric(vr, op, val)

    if ind == "PRICE_VS_SMA":
        sma = float(row["sma50"])
        ratio_pct = ((c / max(sma, 1e-9)) - 1.0) * 100.0
        if op == "BULLISH":
            return c > sma
        if op == "BEARISH":
            return c < sma
        return _eval_numeric(ratio_pct, op, val)

    return False


def evaluate_entry_signal(ast: AlgoStrategyAST, row: pd.Series) -> dict[str, Any]:
    """Check Regime Gate + Condition Blocks identically for Backtest and Live Paper Loop."""
    regime = str(row.get("regime", "RANGE"))
    if ast.regime_gate.enabled and regime not in ast.regime_gate.allowed_regimes:
        return {"enter": False, "regime": regime, "reason": f"Regime {regime} blocked by gate."}

    hits = [evaluate_condition_row(cond, row) for cond in ast.conditions]
    matched = all(hits) if ast.logic == "ALL" else any(hits)
    return {
        "enter": matched,
        "regime": regime,
        "conditions_matched": sum(1 for h in hits if h),
        "conditions_total": len(hits),
        "reason": "All rules triggered." if matched else "Conditions not met.",
    }


def _compute_metrics(equity_curve: list[float], trades: list[dict[str, Any]], interval: str) -> dict[str, float]:
    if len(equity_curve) < 2:
        return {
            "total_return_pct": 0.0,
            "cagr_pct": 0.0,
            "sharpe": 0.0,
            "sortino": 0.0,
            "max_drawdown_pct": 0.0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "avg_trade_pct": 0.0,
            "std_trade_pct": 2.5,
        }
    arr = np.asarray(equity_curve, dtype=float)
    total_ret = ((arr[-1] / max(arr[0], 1e-9)) - 1.0) * 100.0
    rets = np.diff(arr) / np.maximum(arr[:-1], 1e-9)

    bars_per_year = {"1m": 252 * 375, "5m": 252 * 75, "15m": 252 * 25, "1h": 252 * 6.5, "1d": 252.0}.get(interval, 252.0)
    years = max(len(rets) / bars_per_year, 0.05)
    cagr = (((arr[-1] / max(arr[0], 1e-9)) ** (1.0 / years)) - 1.0) * 100.0
    cagr = max(-99.0, min(500.0, cagr))

    std = float(np.std(rets))
    sharpe = (float(np.mean(rets)) / std) * math.sqrt(bars_per_year) if std > 1e-12 else 0.0
    downside = rets[rets < 0.0]
    down_std = float(np.std(downside)) if len(downside) > 1 else std
    sortino = (float(np.mean(rets)) / down_std) * math.sqrt(bars_per_year) if down_std > 1e-12 else 0.0

    peaks = np.maximum.accumulate(arr)
    dd = ((arr - peaks) / np.maximum(peaks, 1e-9)) * 100.0
    max_dd = float(np.min(dd))

    trade_rets = [float(t["return_pct"]) for t in trades]
    wins = [r for r in trade_rets if r > 0]
    losses = [abs(r) for r in trade_rets if r < 0]
    win_rate = (len(wins) / len(trade_rets)) * 100.0 if trade_rets else 0.0
    pf = (sum(wins) / max(sum(losses), 1e-9)) if losses else (2.5 if wins else 0.0)
    avg_tr = float(np.mean(trade_rets)) if trade_rets else 0.0
    std_tr = max(0.5, float(np.std(trade_rets))) if len(trade_rets) > 1 else 2.5

    return {
        "total_return_pct": round(total_ret, 2),
        "cagr_pct": round(cagr, 2),
        "sharpe": round(max(-5.0, min(8.0, sharpe)), 2),
        "sortino": round(max(-5.0, min(12.0, sortino)), 2),
        "max_drawdown_pct": round(max_dd, 2),
        "win_rate_pct": round(win_rate, 1),
        "profit_factor": round(min(15.0, pf), 2),
        "avg_trade_pct": round(avg_tr, 2),
        "std_trade_pct": round(std_tr, 2),
    }


def run_ast_backtest_sync(
    ast: AlgoStrategyAST,
    *,
    initial_capital: float = 250_000.0,
) -> dict[str, Any]:
    """Run deterministic bar-by-bar event-driven simulation on real market bars."""
    interval = ast.timeframe.interval
    raw_map = fetch_bars_batch_sync(ast.universe.symbols, interval=interval)
    if not raw_map:
        return {
            "ok": False,
            "error": "No real market bars returned for selected symbols/timeframe. Check tickers or try 1d/1h.",
        }

    frames = {sym: compute_indicators_frame(df) for sym, df in raw_map.items() if len(df) >= 25}
    if not frames:
        return {"ok": False, "error": "Insufficient bar history (need >= 25 bars per ticker)."}

    # Build unified chronological clock
    all_ts = sorted({ts for df in frames.values() for ts in df.index})
    if len(all_ts) < 25:
        return {"ok": False, "error": "Insufficient aligned bars across basket."}

    market_tag = "IN" if ast.universe.market == "IN" else ("US" if ast.universe.market == "US" else "IN")
    statutory_bps, _ = estimate_statutory_bps(market_tag)

    cash = float(initial_capital)
    positions: dict[str, dict[str, Any]] = {}
    trades: list[dict[str, Any]] = []
    equity_curve: list[float] = []
    curve_dates: list[str] = []
    total_saved_vs_dump = 0.0
    total_fees_paid = 0.0

    # Fast index lookup maps
    row_maps = {sym: df.to_dict("index") for sym, df in frames.items()}
    last_close: dict[str, float] = {}

    warmup = min(30, max(5, len(all_ts) // 6))
    for i, ts in enumerate(all_ts):
        ts_str = ts.strftime("%Y-%m-%d %H:%M") if interval != "1d" else ts.strftime("%Y-%m-%d")
        for sym, rmap in row_maps.items():
            row = rmap.get(ts)
            if row is not None:
                last_close[sym] = float(row["close"])

        # Mark-to-market equity
        pos_val = sum(p["qty"] * last_close.get(s, p["entry_price"]) for s, p in positions.items())
        equity = cash + pos_val
        if i >= warmup:
            equity_curve.append(round(equity, 2))
            curve_dates.append(ts_str)
        if i < warmup:
            continue

        # 1. Process Exits (Stop-Loss, Take-Profit, Trailing Stop, Max Hold)
        for sym in list(positions.keys()):
            row = row_maps[sym].get(ts)
            if row is None:
                continue
            p = positions[sym]
            px = float(row["close"])
            hi = float(row["high"])
            lo = float(row["low"])
            p["bars_held"] += 1
            p["peak_price"] = max(p["peak_price"], hi)

            sl_px = p["entry_price"] * (1.0 - ast.exit_risk.stop_loss_pct / 100.0)
            tp_px = p["entry_price"] * (1.0 + ast.exit_risk.take_profit_pct / 100.0)
            trail_px = (
                p["peak_price"] * (1.0 - ast.exit_risk.trailing_stop_pct / 100.0)
                if ast.exit_risk.trailing_stop_pct
                else 0.0
            )

            exit_reason = None
            exit_px = px
            if lo <= max(sl_px, trail_px):
                exit_px = max(sl_px, trail_px)
                exit_reason = "TRAILING_STOP" if trail_px > sl_px else "STOP_LOSS"
            elif hi >= tp_px:
                exit_px = tp_px
                exit_reason = "TAKE_PROFIT"
            elif p["bars_held"] >= ast.exit_risk.max_hold_bars:
                exit_reason = "TIME_STOP"

            if exit_reason:
                ems = plan_child_slices(
                    symbol=sym,
                    side="SELL",
                    total_quantity=p["qty"],
                    arrival_price=exit_px,
                    algo=ast.execution.algo,
                    slices=ast.execution.slices,
                    adv_shares=float(row.get("adv20") or 300_000.0),
                    daily_vol=float(row.get("daily_vol") or 0.02),
                    market=market_tag,
                )
                proceeds = p["qty"] * ems["avg_fill_price"] - ems["statutory_fees_amount"]
                cash += proceeds
                total_fees_paid += ems["statutory_fees_amount"]
                total_saved_vs_dump += ems["slippage_saved_amount"]
                pnl_pct = ((ems["avg_fill_price"] / p["entry_price"]) - 1.0) * 100.0 - (statutory_bps * 2.0 / 100.0)
                trades.append(
                    {
                        "symbol": sym,
                        "entry_date": p["entry_date"],
                        "exit_date": ts_str,
                        "entry_price": round(p["entry_price"], 2),
                        "exit_price": round(ems["avg_fill_price"], 2),
                        "qty": p["qty"],
                        "return_pct": round(pnl_pct, 2),
                        "exit_reason": exit_reason,
                        "regime": p["regime"],
                        "exec_algo": ast.execution.algo,
                    }
                )
                del positions[sym]

        # 2. Process Entries on Rebalance Cadence
        if (i % max(1, ast.allocation.rebalance_bars)) != 0:
            continue
        if len(positions) >= ast.allocation.max_positions:
            continue

        candidates: list[tuple[str, dict[str, Any], float]] = []
        for sym, rmap in row_maps.items():
            if sym in positions:
                continue
            row = rmap.get(ts)
            if row is None:
                continue
            sig = evaluate_entry_signal(ast, pd.Series(row))
            if sig["enter"]:
                dvol = max(0.008, float(row.get("daily_vol") or 0.02))
                candidates.append((sym, row, dvol))

        if not candidates:
            continue

        slots = max(1, ast.allocation.max_positions - len(positions))
        chosen = candidates[:slots]

        if ast.allocation.method in ("INVERSE_VOLATILITY", "RISK_PARITY"):
            inv = [1.0 / d for _, _, d in chosen]
            inv_sum = sum(inv)
            raw_weights = [x / max(inv_sum, 1e-9) for x in inv]
        else:
            raw_weights = [1.0 / len(chosen)] * len(chosen)

        cap_frac = ast.allocation.max_single_stock_pct / 100.0
        for (sym, row, dvol), w in zip(chosen, raw_weights, strict=False):
            alloc_notional = min(cash * 0.96, equity * min(w, cap_frac))
            px = float(row["close"])
            qty = math.floor(alloc_notional / max(px, 1e-6))
            if qty < 1:
                continue
            ems = plan_child_slices(
                symbol=sym,
                side="BUY",
                total_quantity=qty,
                arrival_price=px,
                algo=ast.execution.algo,
                slices=ast.execution.slices,
                adv_shares=float(row.get("adv20") or 300_000.0),
                daily_vol=dvol,
                market=market_tag,
            )
            cost = qty * ems["avg_fill_price"] + ems["statutory_fees_amount"]
            if cost > cash:
                continue
            cash -= cost
            total_fees_paid += ems["statutory_fees_amount"]
            total_saved_vs_dump += ems["slippage_saved_amount"]
            positions[sym] = {
                "qty": float(qty),
                "entry_price": float(ems["avg_fill_price"]),
                "peak_price": float(ems["avg_fill_price"]),
                "entry_date": ts_str,
                "bars_held": 0,
                "regime": str(row.get("regime", "RANGE")),
            }

    metrics = _compute_metrics(equity_curve, trades, interval)

    # Downsample equity curve to <= 80 points for ultra-fast frontend rendering
    step = max(1, len(equity_curve) // 80)
    sampled_curve = [
        {"date": curve_dates[idx], "equity": equity_curve[idx]}
        for idx in range(0, len(equity_curve), step)
    ]
    if sampled_curve and sampled_curve[-1]["date"] != curve_dates[-1]:
        sampled_curve.append({"date": curve_dates[-1], "equity": equity_curve[-1]})

    # Estimate what 1-shot market dump would have cost on same notional
    dump_sample = estimate_market_dump_bps(initial_capital * 0.25, 100.0, 250_000.0, 0.02, market_tag)

    return {
        "ok": True,
        "name": ast.name,
        "interval": interval,
        "symbols_loaded": list(frames.keys()),
        "bars_simulated": len(equity_curve),
        "initial_capital": round(initial_capital, 2),
        "final_equity": round(equity_curve[-1] if equity_curve else initial_capital, 2),
        "total_trades": len(trades),
        "exec_algo": ast.execution.algo,
        "slices": ast.execution.slices,
        "total_fees_paid": round(total_fees_paid, 2),
        "estimated_slippage_saved": round(total_saved_vs_dump, 2),
        "market_dump_baseline_bps": dump_sample["total_dump_bps"],
        "white_box_rules": ast.white_box_rules(),
        "metrics": metrics,
        "equity_curve": sampled_curve,
        "recent_trades": trades[-25:][::-1],
    }

"""Phase 2: Multi-Stock Portfolio Backtester with Volatility Sizing, Correlation Caps & Realistic Costs."""

from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
import pandas as pd

from app.services.backtesting.conformal_hrp import (
    compute_hrp_weights,
    conformal_return_interval,
)
from app.services.backtesting.regime import (
    _compute_adx,
    compute_regime_series,
    dynamic_atr_multipliers,
)
from app.services.backtesting.walk_forward import deflated_sharpe_ratio, monte_carlo_trade_bands
from app.services.market_data.security_master import (
    FX_NORMALIZER,
    global_round_trip_cost_bps,
    infer_exchange_profile,
)


def round_trip_cost_bps(market: str = "IN") -> float:
    """Realistic all-in round-trip transaction cost + slippage in basis points across global markets."""
    return global_round_trip_cost_bps(market)


def _prepare_frame(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    c = work["Close"].astype(float)
    work["ret"] = c.pct_change().fillna(0.0)
    work["sma20"] = c.rolling(20).mean()
    work["sma50"] = c.rolling(50).mean()
    work["sma200"] = c.rolling(200).mean()
    work["adx14"] = _compute_adx(work, 14)
    delta = c.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1 / 14, adjust=False).mean()
    work["rsi14"] = 100.0 - (100.0 / (1.0 + gain / loss.replace(0.0, np.nan)))
    work["high20"] = work["High"].rolling(20).max().shift(1)
    work["low10"] = work["Low"].rolling(10).min().shift(1)
    work["vol_sma20"] = work["Volume"].rolling(20).mean()
    std20 = c.rolling(20).std()
    work["bb_lower"] = work["sma20"] - 2.0 * std20
    tr = pd.concat(
        [
            work["High"] - work["Low"],
            (work["High"] - c.shift(1)).abs(),
            (work["Low"] - c.shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    work["atr14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    work["regime"] = compute_regime_series(work)
    return work


def run_portfolio_backtest(
    price_map: dict[str, pd.DataFrame],
    *,
    market: str = "IN",
    base_currency: str | None = None,
    initial_capital: float = 1_000_000.0,
    max_positions: int = 8,
    risk_per_trade_pct: float = 0.01,
    max_position_weight: float = 0.20,
    max_corr: float = 0.75,
    cash_floor_pct: float = 0.05,
) -> dict[str, Any]:
    """Run a multi-stock, multi-currency regime-routed portfolio simulation with ATR sizing & correlation caps."""
    target_ccy = (base_currency or ("INR" if market.upper() == "IN" else "USD")).upper()
    fx_adjusted_map: dict[str, pd.DataFrame] = {}
    for sym, df in price_map.items():
        if len(df) < 80:
            continue
        prof = infer_exchange_profile(sym)
        fx_rate = FX_NORMALIZER.rate(prof.currency, target_ccy)
        work_df = df.copy()
        work_df.index = pd.to_datetime(work_df.index).tz_localize(None)
        if abs(fx_rate - 1.0) > 1e-6:
            for col in ("Open", "High", "Low", "Close"):
                if col in work_df.columns:
                    work_df[col] = work_df[col].astype(float) * fx_rate
        fx_adjusted_map[sym] = work_df

    prepared = {sym: _prepare_frame(df) for sym, df in fx_adjusted_map.items()}
    if not prepared:
        raise ValueError("Need at least one symbol with >= 80 daily bars.")

    all_dates = sorted(set().union(*(df.index for df in prepared.values())))
    if len(all_dates) < 70:
        raise ValueError("Insufficient overlapping trading dates for portfolio backtest.")

    cost_rate = (round_trip_cost_bps(market) / 2.0) / 10_000.0
    ret_matrix = pd.DataFrame({sym: df["ret"] for sym, df in prepared.items()}).reindex(all_dates).fillna(0.0)

    cash = initial_capital
    positions: dict[str, dict[str, Any]] = {}
    equity_curve: list[dict[str, Any]] = []
    daily_rets: list[float] = []
    closed_trades: list[dict[str, Any]] = []
    prev_equity = initial_capital
    total_notional_traded = 0.0

    for idx in range(60, len(all_dates)):
        dt = all_dates[idx]

        # 1. Mark-to-market and check exits
        for sym in list(positions.keys()):
            df = prepared[sym]
            if dt not in df.index:
                continue
            row = df.loc[dt]
            px = float(row["Close"])
            pos = positions[sym]
            reg = str(row["regime"])
            exit_reason = ""
            if px <= pos["stop_px"]:
                exit_reason = "STOP_HIT"
            elif px >= pos["target_px"]:
                exit_reason = "TARGET_HIT"
            elif pos["strategy"] == "mean_reversion" and px >= float(row["sma20"]):
                exit_reason = "MEAN_REVERTED"
            elif pos["strategy"] == "rsi_swing" and float(row["rsi14"]) >= 62:
                exit_reason = "RSI_REBOUND"
            elif pos["strategy"] == "donchian_turtle" and px < float(row["sma50"]):
                exit_reason = "TREND_BROKEN"

            if exit_reason:
                fill_px = px * (1.0 - cost_rate)
                proceeds = pos["shares"] * fill_px
                cash += proceeds
                total_notional_traded += proceeds
                ret_pct = ((fill_px / pos["entry_px"]) - 1.0) * 100.0
                closed_trades.append(
                    {
                        "symbol": sym,
                        "strategy": pos["strategy"],
                        "regime": pos["entry_regime"],
                        "return_pct": round(ret_pct, 2),
                        "exit_reason": exit_reason,
                        "exit_date": str(dt)[:10],
                    }
                )
                del positions[sym]

        # Current equity
        invested = sum(
            pos["shares"] * float(prepared[sym].loc[dt, "Close"])
            for sym, pos in positions.items()
            if dt in prepared[sym].index
        )
        equity = cash + invested

        # 2. Check new entries with correlation cap & ATR volatility sizing
        if len(positions) < max_positions and cash > equity * cash_floor_pct:
            corr_win = ret_matrix.iloc[max(0, idx - 60) : idx].corr()
            for sym, df in prepared.items():
                if sym in positions or len(positions) >= max_positions or dt not in df.index:
                    continue
                row = df.loc[dt]
                px = float(row["Close"])
                atr = float(row["atr14"]) if not math.isnan(float(row["atr14"])) else px * 0.02
                reg = str(row["regime"])

                buy = False
                chosen = ""
                sma200_val = float(row["sma200"]) if not math.isnan(float(row["sma200"])) else float(row["sma50"])
                above_200 = px > sma200_val
                if reg in {"RANGE", "BREAKOUT_COIL", "TRENDING_UP"} and px < float(row["bb_lower"]) and float(row["rsi14"]) < 36:
                    buy, chosen = True, "mean_reversion"
                elif reg in {"RANGE", "TRENDING_UP"} and above_200 and float(row["rsi14"]) < 38:
                    buy, chosen = True, "rsi_swing"
                elif (
                    reg == "TRENDING_UP"
                    and above_200
                    and float(row["adx14"]) >= 26.0
                    and px > float(row["high20"])
                    and float(row["Volume"]) > 1.15 * float(row["vol_sma20"])
                ):
                    buy, chosen = True, "donchian_turtle"

                if not buy:
                    continue

                # Enforce 60-day correlation cap against open holdings
                if positions and sym in corr_win.columns:
                    max_c = max(
                        abs(float(corr_win.loc[sym, held]))
                        for held in positions
                        if held in corr_win.index and not math.isnan(float(corr_win.loc[sym, held]))
                    ) if any(h in corr_win.index for h in positions) else 0.0
                    if max_c > max_corr:
                        continue

                sl_m, tp_m = dynamic_atr_multipliers(reg, 1.0)  # type: ignore[arg-type]
                risk_per_share = max(sl_m * atr, px * 0.01)
                risk_budget = equity * risk_per_trade_pct
                raw_shares = int(risk_budget / risk_per_share)
                max_notional = min(equity * max_position_weight, max(0.0, cash - equity * cash_floor_pct))
                cap_shares = int(max_notional / (px * (1.0 + cost_rate)))
                shares = min(raw_shares, cap_shares)
                if shares <= 0:
                    continue

                fill_px = px * (1.0 + cost_rate)
                cost = shares * fill_px
                cash -= cost
                total_notional_traded += cost
                positions[sym] = {
                    "shares": shares,
                    "entry_px": fill_px,
                    "stop_px": fill_px - sl_m * atr,
                    "target_px": fill_px + tp_m * atr,
                    "strategy": chosen,
                    "entry_regime": reg,
                }

        invested = sum(
            pos["shares"] * float(prepared[sym].loc[dt, "Close"])
            for sym, pos in positions.items()
            if dt in prepared[sym].index
        )
        equity = cash + invested
        day_ret = (equity / prev_equity) - 1.0 if prev_equity > 0 else 0.0
        daily_rets.append(day_ret)
        prev_equity = equity
        equity_curve.append({"date": str(dt)[:10], "equity": round(equity, 2)})

    arr_eq = np.array([e["equity"] for e in equity_curve], dtype=float)
    peaks = np.maximum.accumulate(arr_eq)
    dds = (arr_eq / peaks) - 1.0
    max_dd_pct = float(np.min(dds)) * 100.0 if len(dds) else 0.0
    total_ret_pct = ((arr_eq[-1] / initial_capital) - 1.0) * 100.0 if len(arr_eq) else 0.0
    years = max(len(daily_rets) / 252.0, 1 / 12)
    cagr_pct = ((arr_eq[-1] / initial_capital) ** (1.0 / years) - 1.0) * 100.0 if len(arr_eq) and arr_eq[-1] > 0 else 0.0

    r_arr = np.array(daily_rets, dtype=float)
    std = float(np.std(r_arr)) if len(r_arr) else 0.0
    sharpe = (float(np.mean(r_arr)) / std) * math.sqrt(252) if std > 0 else 0.0
    down = r_arr[r_arr < 0]
    down_std = float(np.std(down)) if len(down) > 1 else std
    sortino = (float(np.mean(r_arr)) / down_std) * math.sqrt(252) if down_std > 0 else 0.0
    calmar = cagr_pct / abs(max_dd_pct) if max_dd_pct < -0.01 else 0.0

    wins = sum(1 for t in closed_trades if t["return_pct"] > 0)
    win_rate = (wins / len(closed_trades)) * 100.0 if closed_trades else 0.0
    gross_win = sum(t["return_pct"] for t in closed_trades if t["return_pct"] > 0)
    gross_loss = abs(sum(t["return_pct"] for t in closed_trades if t["return_pct"] < 0))
    profit_factor = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.0 if gross_win > 0 else 0.0)
    turnover = round(total_notional_traded / max(initial_capital, 1.0), 2)

    mc = monte_carlo_trade_bands([float(t["return_pct"]) for t in closed_trades], n_sims=1000)
    dsr = deflated_sharpe_ratio(sharpe, n_obs=max(len(daily_rets), 60), n_trials=6)
    hrp_weights = compute_hrp_weights(ret_matrix.tail(120))
    trade_rets = [float(t["return_pct"]) for t in closed_trades]
    mean_tr = float(np.mean(trade_rets)) if trade_rets else 0.0
    residuals = [r - mean_tr for r in trade_rets[-40:]]
    conformal = conformal_return_interval(residuals, point_forecast_pct=round(mean_tr, 2), alpha=0.10)

    return {
        "symbols": list(prepared.keys()),
        "market": market,
        "cost_bps": round_trip_cost_bps(market),
        "initial_capital": initial_capital,
        "final_equity": round(float(arr_eq[-1]), 2) if len(arr_eq) else initial_capital,
        "total_return_pct": round(total_ret_pct, 2),
        "cagr_pct": round(cagr_pct, 2),
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "calmar": round(calmar, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "trades": len(closed_trades),
        "win_rate_pct": round(win_rate, 1),
        "profit_factor": profit_factor,
        "turnover": turnover,
        "deflated_sharpe_prob": dsr,
        "hrp_weights": hrp_weights,
        "conformal_risk": conformal,
        "monte_carlo": mc,
        "equity_curve": equity_curve[:: max(1, len(equity_curve) // 120)],
        "recent_trades": closed_trades[-20:],
    }

"""Phase 1: Market Regime Classifier, Adaptive Strategy Router & Dynamic ATR Engine."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

RegimeLabel = Literal[
    "TRENDING_UP",
    "TRENDING_DOWN",
    "RANGE",
    "HIGH_VOL_CHOP",
    "BREAKOUT_COIL",
]

REGIME_STRATEGY_MAP: dict[RegimeLabel, tuple[str, ...]] = {
    "TRENDING_UP": ("donchian_turtle", "trend_momentum", "supertrend_adx"),
    "TRENDING_DOWN": (),
    "RANGE": ("mean_reversion", "rsi_swing"),
    "BREAKOUT_COIL": ("bollinger_squeeze", "breakout"),
    "HIGH_VOL_CHOP": (),
}

REGIME_EXPLANATIONS: dict[RegimeLabel, str] = {
    "TRENDING_UP": "Confirmed uptrend — trend-following & channel breakouts work best here.",
    "TRENDING_DOWN": "Downtrending market — staying in cash or tightening stops protects capital.",
    "RANGE": "Range-bound market — dip-buying and mean reversion outperform trend rules here.",
    "BREAKOUT_COIL": "Tight volatility squeeze — coiled for a volume-confirmed breakout.",
    "HIGH_VOL_CHOP": "High-volatility chop — high whipsaw risk; best to wait in cash.",
}


@dataclass(frozen=True)
class RegimeSnapshot:
    regime: RegimeLabel
    confidence: float
    adx14: float
    bb_width_pctile: float
    hurst: float
    vol_ratio: float
    efficiency_ratio: float
    sma50_slope_pct: float
    allowed_strategies: tuple[str, ...]
    stop_atr_mult: float
    target_atr_mult: float
    reward_risk_ratio: float
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "regime": self.regime,
            "confidence": round(self.confidence, 3),
            "adx14": round(self.adx14, 2),
            "bb_width_pctile": round(self.bb_width_pctile, 1),
            "hurst": round(self.hurst, 3),
            "vol_ratio": round(self.vol_ratio, 2),
            "efficiency_ratio": round(self.efficiency_ratio, 3),
            "sma50_slope_pct": round(self.sma50_slope_pct, 2),
            "allowed_strategies": list(self.allowed_strategies),
            "stop_atr_mult": round(self.stop_atr_mult, 2),
            "target_atr_mult": round(self.target_atr_mult, 2),
            "reward_risk_ratio": round(self.reward_risk_ratio, 2),
            "explanation": self.explanation,
        }


def _hurst_rs(prices: np.ndarray) -> float:
    """Fast rescaled-range (R/S) Hurst exponent estimate on log returns."""
    if len(prices) < 40:
        return 0.5
    rets = np.diff(np.log(np.maximum(prices, 1e-9)))
    lags = [8, 16, 32, min(64, len(rets) // 2)]
    rs_vals = []
    valid_lags = []
    for lag in lags:
        if lag < 4 or lag >= len(rets):
            continue
        chunks = len(rets) // lag
        if chunks < 1:
            continue
        rs_chunk = []
        for i in range(chunks):
            seg = rets[i * lag : (i + 1) * lag]
            mean_adj = seg - np.mean(seg)
            cum = np.cumsum(mean_adj)
            r = float(np.max(cum) - np.min(cum))
            s = float(np.std(seg, ddof=1)) if len(seg) > 1 else 0.0
            if s > 1e-12:
                rs_chunk.append(r / s)
        if rs_chunk:
            rs_vals.append(math.log(float(np.mean(rs_chunk))))
            valid_lags.append(math.log(lag))
    if len(valid_lags) < 2:
        return 0.5
    slope = float(np.polyfit(valid_lags, rs_vals, 1)[0])
    return max(0.15, min(0.85, slope))


def _compute_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    close = df["Close"].astype(float)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    tr = pd.concat(
        [
            high - low,
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean().replace(0.0, np.nan)
    plus_di = 100.0 * pd.Series(plus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr
    minus_di = 100.0 * pd.Series(minus_dm, index=df.index).ewm(alpha=1 / period, adjust=False).mean() / atr
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)
    return dx.ewm(alpha=1 / period, adjust=False).mean().fillna(20.0)


def dynamic_atr_multipliers(regime: RegimeLabel, vol_ratio: float) -> tuple[float, float]:
    """Scale stop-loss and target ATR multiples by regime and relative volatility."""
    vol_adj = max(0.85, min(1.35, vol_ratio))
    if regime == "TRENDING_UP":
        sl = 2.0 * vol_adj
        tp = 4.6 * vol_adj
    elif regime == "BREAKOUT_COIL":
        sl = 1.6 * vol_adj
        tp = 4.0 * vol_adj
    elif regime == "RANGE":
        sl = 1.5 * vol_adj
        tp = 2.6 * vol_adj
    else:
        sl = 1.4 * vol_adj
        tp = 2.2 * vol_adj
    return round(sl, 2), round(tp, 2)


def classify_regime(df: pd.DataFrame) -> RegimeSnapshot:
    """Classify the latest bar's market regime using ADX, BB squeeze, Hurst, vol & ER."""
    close = df["Close"].astype(float)
    adx_series = _compute_adx(df, 14)
    adx14 = float(adx_series.iloc[-1])

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    bb_width = (4.0 * std20 / sma20.replace(0.0, np.nan)).dropna()
    if len(bb_width) >= 20:
        cur_bbw = float(bb_width.iloc[-1])
        bb_pctile = float((bb_width.tail(120) <= cur_bbw).mean() * 100.0)
    else:
        bb_pctile = 50.0

    rets = close.pct_change().dropna()
    vol20 = float(rets.tail(20).std() * math.sqrt(252)) if len(rets) >= 20 else 0.25
    rolling_vol = rets.rolling(20).std() * math.sqrt(252)
    med_vol = float(rolling_vol.tail(252).median()) if len(rolling_vol.dropna()) >= 20 else vol20
    vol_ratio = vol20 / max(med_vol, 1e-6)

    # Kaufman Efficiency Ratio over 20 bars
    if len(close) >= 21:
        net_chg = abs(float(close.iloc[-1] - close.iloc[-21]))
        path = float(close.diff().abs().tail(20).sum())
        er = net_chg / max(path, 1e-9)
    else:
        er = 0.3

    sma50 = close.rolling(50).mean()
    if len(sma50.dropna()) >= 11:
        sma50_slope_pct = ((float(sma50.iloc[-1]) / float(sma50.iloc[-11])) - 1.0) * 100.0
    else:
        sma50_slope_pct = 0.0

    hurst = _hurst_rs(close.tail(100).to_numpy(dtype=float))
    price_above_50 = float(close.iloc[-1]) >= float(sma50.iloc[-1]) if not math.isnan(float(sma50.iloc[-1])) else True

    if vol_ratio >= 1.55 and er < 0.30:
        regime: RegimeLabel = "HIGH_VOL_CHOP"
        conf = min(0.92, 0.60 + 0.2 * (vol_ratio - 1.4))
    elif bb_pctile <= 22.0 and vol_ratio < 1.15:
        regime = "BREAKOUT_COIL"
        conf = min(0.90, 0.62 + (25.0 - bb_pctile) / 80.0)
    elif adx14 >= 22.0 and (er >= 0.30 or hurst >= 0.54):
        if price_above_50 and sma50_slope_pct >= -0.3:
            regime = "TRENDING_UP"
        else:
            regime = "TRENDING_DOWN"
        conf = min(0.94, 0.58 + (adx14 - 20.0) / 50.0)
    else:
        regime = "RANGE"
        conf = min(0.88, 0.55 + max(0.0, 24.0 - adx14) / 40.0)

    sl_m, tp_m = dynamic_atr_multipliers(regime, vol_ratio)
    rr = round(tp_m / max(sl_m, 1e-6), 2)

    return RegimeSnapshot(
        regime=regime,
        confidence=conf,
        adx14=adx14,
        bb_width_pctile=bb_pctile,
        hurst=hurst,
        vol_ratio=vol_ratio,
        efficiency_ratio=er,
        sma50_slope_pct=sma50_slope_pct,
        allowed_strategies=REGIME_STRATEGY_MAP[regime],
        stop_atr_mult=sl_m,
        target_atr_mult=tp_m,
        reward_risk_ratio=rr,
        explanation=REGIME_EXPLANATIONS[regime],
    )


def compute_regime_series(df: pd.DataFrame) -> pd.Series:
    """Vectorized bar-by-bar regime labels for fast regime-routed backtesting."""
    close = df["Close"].astype(float)
    adx = _compute_adx(df, 14)
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    std20 = close.rolling(20).std()
    bbw = 4.0 * std20 / sma20.replace(0.0, np.nan)
    bbw_q22 = bbw.rolling(120, min_periods=30).quantile(0.22)
    rets = close.pct_change()
    vol20 = rets.rolling(20).std() * math.sqrt(252)
    vol_med = vol20.rolling(252, min_periods=40).median().replace(0.0, np.nan)
    vol_ratio = (vol20 / vol_med).fillna(1.0)
    net20 = (close - close.shift(20)).abs()
    path20 = close.diff().abs().rolling(20).sum().replace(0.0, np.nan)
    er = (net20 / path20).fillna(0.3)

    labels = pd.Series("RANGE", index=df.index, dtype="object")
    labels[(bbw <= bbw_q22) & (vol_ratio < 1.15)] = "BREAKOUT_COIL"
    trending = (adx >= 22.0) & (er >= 0.28)
    labels[trending & (close >= sma50)] = "TRENDING_UP"
    labels[trending & (close < sma50)] = "TRENDING_DOWN"
    labels[(vol_ratio >= 1.55) & (er < 0.30)] = "HIGH_VOL_CHOP"
    return labels


def run_regime_routed_backtest(
    df: pd.DataFrame,
    *,
    cost_bps: float = 25.0,
) -> dict[str, Any]:
    """Run a bar-by-bar regime-adaptive backtest with dynamic ATR stops/targets."""
    if len(df) < 80:
        raise ValueError("Need at least 80 daily bars for regime-routed backtest.")

    work = df.copy()
    c = work["Close"].astype(float)
    work["sma20"] = c.rolling(20).mean()
    work["sma50"] = c.rolling(50).mean()
    work["sma200"] = c.rolling(200).mean()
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
    work["adx14"] = _compute_adx(work, 14)
    work["regime"] = compute_regime_series(work)

    in_pos = False
    entry_px = 0.0
    stop_px = 0.0
    target_px = 0.0
    active_strat = ""
    equity = 1.0
    peak = 1.0
    max_dd = 0.0
    trades: list[dict[str, Any]] = []
    daily_rets: list[float] = []

    for i in range(60, len(work)):
        row = work.iloc[i]
        prev = work.iloc[i - 1]
        px = float(row["Close"])
        atr = float(row["atr14"]) if not math.isnan(float(row["atr14"])) else px * 0.02
        reg: RegimeLabel = row["regime"]  # type: ignore[assignment]

        if not in_pos:
            buy = False
            chosen = ""
            sma200_val = float(row["sma200"]) if not math.isnan(float(row["sma200"])) else float(row["sma50"])
            above_200 = px > sma200_val
            adx_val = float(row["adx14"])

            # High-win-rate mean-reversion / pullback entries across non-crash regimes
            if reg in {"RANGE", "BREAKOUT_COIL", "TRENDING_UP"} and px < float(row["bb_lower"]) and float(row["rsi14"]) < 36:
                buy, chosen = True, "mean_reversion"
            elif reg in {"RANGE", "TRENDING_UP"} and above_200 and float(row["rsi14"]) < 38:
                buy, chosen = True, "rsi_swing"
            # Strict high-conviction trend breakouts only in confirmed primary uptrends (ADX >= 26 & > SMA200)
            elif (
                reg == "TRENDING_UP"
                and above_200
                and adx_val >= 26.0
                and px > float(row["high20"])
                and float(row["Volume"]) > 1.15 * float(row["vol_sma20"])
            ):
                buy, chosen = True, "donchian_turtle"

            if buy:
                in_pos = True
                active_strat = chosen
                entry_px = px * (1.0 + (cost_bps / 2.0) / 10_000.0)
                sl_m, tp_m = dynamic_atr_multipliers(reg, 1.0)
                stop_px = entry_px - sl_m * atr
                target_px = entry_px + tp_m * atr
        else:
            exit_reason = ""
            if px <= stop_px:
                exit_reason = "STOP_HIT"
            elif px >= target_px:
                exit_reason = "TARGET_HIT"
            elif active_strat == "mean_reversion" and px >= float(row["sma20"]):
                exit_reason = "MEAN_REVERTED"
            elif active_strat == "rsi_swing" and float(row["rsi14"]) >= 62:
                exit_reason = "RSI_REBOUND"
            elif active_strat == "donchian_turtle" and px < float(row["sma50"]):
                exit_reason = "TREND_BROKEN"

            if exit_reason:
                exit_px = px * (1.0 - (cost_bps / 2.0) / 10_000.0)
                ret = (exit_px / entry_px) - 1.0
                equity *= 1.0 + ret
                trades.append(
                    {
                        "strategy": active_strat,
                        "regime": reg,
                        "return_pct": round(ret * 100.0, 2),
                        "exit_reason": exit_reason,
                    }
                )
                in_pos = False

        if in_pos:
            daily_rets.append((px / float(prev["Close"])) - 1.0)
        else:
            daily_rets.append(0.0)

        peak = max(peak, equity)
        max_dd = min(max_dd, (equity / peak) - 1.0)

    if in_pos:
        last_px = float(work["Close"].iloc[-1]) * (1.0 - (cost_bps / 2.0) / 10_000.0)
        ret = (last_px / entry_px) - 1.0
        equity *= 1.0 + ret
        trades.append(
            {
                "strategy": active_strat,
                "regime": str(work["regime"].iloc[-1]),
                "return_pct": round(ret * 100.0, 2),
                "exit_reason": "MARK_TO_MARKET",
            }
        )

    bnh = ((float(work["Close"].iloc[-1]) / float(work["Close"].iloc[60])) - 1.0) * 100.0
    wins = sum(1 for t in trades if t["return_pct"] > 0)
    win_rate = (wins / len(trades)) * 100.0 if trades else 0.0
    std = float(np.std(daily_rets)) if daily_rets else 0.0
    sharpe = (float(np.mean(daily_rets)) / std) * math.sqrt(252) if std > 0 else 0.0
    latest_regime = classify_regime(df)

    return {
        "strategy": "regime_routed",
        "return_pct": round((equity - 1.0) * 100.0, 2),
        "buy_and_hold_pct": round(bnh, 2),
        "trades": len(trades),
        "win_rate_pct": round(win_rate, 1),
        "sharpe": round(sharpe, 2),
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "current_regime": latest_regime.to_dict(),
        "trade_log": trades[-25:],
    }

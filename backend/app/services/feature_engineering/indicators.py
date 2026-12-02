"""Technical indicator and feature calculations for TradeAI."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from ta.momentum import (
    ROCIndicator,
    RSIIndicator,
    StochasticOscillator,
    WilliamsRIndicator,
)
from ta.trend import (
    MACD,
    ADXIndicator,
    CCIIndicator,
    EMAIndicator,
    IchimokuIndicator,
    SMAIndicator,
)
from ta.volatility import AverageTrueRange, BollingerBands
from ta.volume import MFIIndicator, OnBalanceVolumeIndicator


def build_dataframe(bars: list[Any]) -> pd.DataFrame:
    """Convert OHLCV schema objects into a sorted DataFrame."""
    columns = ["timestamp", "open", "high", "low", "close", "volume"]
    if not bars:
        return pd.DataFrame(columns=columns)

    rows = []
    for bar in bars:
        try:
            values = [
                float(bar.open),
                float(bar.high),
                float(bar.low),
                float(bar.close),
            ]
            if not all(np.isfinite(value) for value in values):
                continue
            rows.append(
                {
                    "timestamp": bar.timestamp,
                    "open": values[0],
                    "high": values[1],
                    "low": values[2],
                    "close": values[3],
                    "volume": max(0, int(bar.volume)),
                }
            )
        except (TypeError, ValueError, OverflowError):
            continue
    return (
        pd.DataFrame(rows, columns=columns)
        .sort_values("timestamp")
        .drop_duplicates("timestamp")
        .reset_index(drop=True)
    )


def _nan_series(df: pd.DataFrame) -> pd.Series:
    return pd.Series(np.nan, index=df.index, dtype="float64")


def _set_if_ready(
    df: pd.DataFrame, n: int, minimum: int, name: str, values: pd.Series
) -> None:
    df[name] = values if n >= minimum else _nan_series(df)


def _volume_profile(window: pd.DataFrame, bins: int = 24) -> tuple[float, float, float]:
    """Return POC, value-area-high and value-area-low for one rolling window."""
    low = float(window["low"].min())
    high = float(window["high"].max())
    if not np.isfinite(low) or not np.isfinite(high):
        return (np.nan, np.nan, np.nan)
    if high <= low:
        price = float(window["close"].iloc[-1])
        return (price, price, price)

    typical = ((window["high"] + window["low"] + window["close"]) / 3.0).to_numpy(
        dtype=float
    )
    volume = window["volume"].to_numpy(dtype=float)
    edges = np.linspace(low, high, bins + 1)
    bucket = np.clip(np.digitize(typical, edges) - 1, 0, bins - 1)
    profile = np.bincount(bucket, weights=volume, minlength=bins)
    total = float(profile.sum())
    if total <= 0:
        return (np.nan, np.nan, np.nan)

    poc_idx = int(np.argmax(profile))
    included = {poc_idx}
    accumulated = float(profile[poc_idx])
    target = total * 0.70

    while accumulated < target and len(included) < bins:
        candidates = []
        left = min(included) - 1
        right = max(included) + 1
        if left >= 0:
            candidates.append(left)
        if right < bins:
            candidates.append(right)
        if not candidates:
            break
        selected = max(candidates, key=lambda idx: profile[idx])
        included.add(selected)
        accumulated += float(profile[selected])

    centers = (edges[:-1] + edges[1:]) / 2.0
    return (
        float(centers[poc_idx]),
        float(edges[max(included) + 1]),
        float(edges[min(included)]),
    )


def add_volume_profile(df: pd.DataFrame, window: int = 100) -> pd.DataFrame:
    """Add rolling volume-profile POC/value-area features."""
    if df.empty:
        return df

    pocs: list[float] = []
    vahs: list[float] = []
    vals: list[float] = []
    positions: list[float] = []

    for end in range(len(df)):
        start = max(0, end - window + 1)
        current = df.iloc[start : end + 1]
        if len(current) < window:
            pocs.append(np.nan)
            vahs.append(np.nan)
            vals.append(np.nan)
            positions.append(np.nan)
            continue
        poc, vah, val = _volume_profile(current)
        close = float(df["close"].iloc[end])
        width = vah - val
        position = (close - val) / width if np.isfinite(width) and width > 0 else np.nan
        pocs.append(poc)
        vahs.append(vah)
        vals.append(val)
        positions.append(position)

    df["VP_POC"] = pocs
    df["VP_VAH"] = vahs
    df["VP_VAL"] = vals
    df["VP_POSITION"] = positions
    return df


def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate all Phase 5 technical and statistical features safely."""
    if df.empty:
        return df

    n = len(df)
    close = df["close"]
    high = df["high"]
    low = df["low"]
    volume = df["volume"]

    for window, prefix in ((20, "SMA20"), (50, "SMA50"), (200, "SMA200")):
        _set_if_ready(
            df,
            n,
            window,
            prefix,
            SMAIndicator(close=close, window=window).sma_indicator(),
        )
    for window, prefix in ((9, "EMA9"), (20, "EMA20"), (50, "EMA50"), (200, "EMA200")):
        _set_if_ready(
            df,
            n,
            window,
            prefix,
            EMAIndicator(close=close, window=window).ema_indicator(),
        )

    if n >= 52:
        ichi = IchimokuIndicator(high=high, low=low, window1=9, window2=26, window3=52)
        df["ICHIMOKU_CONVERSION"] = ichi.ichimoku_conversion_line()
        df["ICHIMOKU_BASE"] = ichi.ichimoku_base_line()
        df["ICHIMOKU_SPAN_A"] = ichi.ichimoku_a()
        df["ICHIMOKU_SPAN_B"] = ichi.ichimoku_b()
    else:
        for name in (
            "ICHIMOKU_CONVERSION",
            "ICHIMOKU_BASE",
            "ICHIMOKU_SPAN_A",
            "ICHIMOKU_SPAN_B",
        ):
            df[name] = _nan_series(df)

    if n >= 14:
        df["RSI14"] = RSIIndicator(close=close, window=14).rsi()
        stochastic = StochasticOscillator(
            high=high, low=low, close=close, window=14, smooth_window=3
        )
        df["STOCH_K"] = stochastic.stoch()
        df["STOCH_D"] = stochastic.stoch_signal()
        df["WILLIAMS_R"] = WilliamsRIndicator(
            high=high, low=low, close=close, lbp=14
        ).williams_r()
        df["MFI14"] = MFIIndicator(
            high=high, low=low, close=close, volume=volume, window=14
        ).money_flow_index()
    else:
        for name in ("RSI14", "STOCH_K", "STOCH_D", "WILLIAMS_R", "MFI14"):
            df[name] = _nan_series(df)

    df["ROC"] = (
        ROCIndicator(close=close, window=12).roc() if n >= 13 else _nan_series(df)
    )
    df["CCI20"] = (
        CCIIndicator(high=high, low=low, close=close, window=20).cci()
        if n >= 20
        else _nan_series(df)
    )

    if n >= 35:
        macd = MACD(close=close, window_fast=12, window_slow=26, window_sign=9)
        df["MACD"] = macd.macd()
        df["MACD_SIGNAL"] = macd.macd_signal()
        df["MACD_HISTOGRAM"] = macd.macd_diff()
    else:
        for name in ("MACD", "MACD_SIGNAL", "MACD_HISTOGRAM"):
            df[name] = _nan_series(df)

    if n >= 14:
        atr = AverageTrueRange(high=high, low=low, close=close, window=14)
        df["ATR14"] = atr.average_true_range()
    else:
        df["ATR14"] = _nan_series(df)

    if n >= 20:
        bb = BollingerBands(close=close, window=20, window_dev=2)
        df["BB_MIDDLE"] = bb.bollinger_mavg()
        df["BB_UPPER"] = bb.bollinger_hband()
        df["BB_LOWER"] = bb.bollinger_lband()
        df["BB_WIDTH"] = bb.bollinger_wband()
        df["BB_PERCENT"] = bb.bollinger_pband()
        df["VOLUME_SMA20"] = volume.rolling(20).mean()
    else:
        for name in (
            "BB_MIDDLE",
            "BB_UPPER",
            "BB_LOWER",
            "BB_WIDTH",
            "BB_PERCENT",
            "VOLUME_SMA20",
        ):
            df[name] = _nan_series(df)

    if n >= 30:
        adx = ADXIndicator(high=high, low=low, close=close, window=14)
        df["ADX14"] = adx.adx()
        df["ADX_POSITIVE"] = adx.adx_pos()
        df["ADX_NEGATIVE"] = adx.adx_neg()
    else:
        for name in ("ADX14", "ADX_POSITIVE", "ADX_NEGATIVE"):
            df[name] = _nan_series(df)

    df["OBV"] = OnBalanceVolumeIndicator(close=close, volume=volume).on_balance_volume()

    typical_price = (high + low + close) / 3.0
    cumulative_volume = volume.cumsum()
    df["VWAP"] = (typical_price * volume).cumsum() / cumulative_volume.replace(
        0, np.nan
    )

    df["RETURN_1"] = close.pct_change()
    df["RETURN_5"] = close.pct_change(5) if n >= 6 else _nan_series(df)
    df["RETURN_20"] = close.pct_change(20) if n >= 21 else _nan_series(df)
    df["HIGH_LOW_RANGE"] = high - low
    df["HIGH_LOW_RANGE_PCT"] = ((high - low) / close.replace(0, np.nan)) * 100.0
    df["ATR_PERCENT"] = (df["ATR14"] / close.replace(0, np.nan)) * 100.0

    rolling_mean = close.rolling(20).mean()
    rolling_std = close.rolling(20).std(ddof=1)
    returns = close.pct_change()
    df["ROLLING_MEAN_20"] = rolling_mean
    df["ROLLING_STD_20"] = rolling_std
    df["ROLLING_VOLATILITY_20"] = returns.rolling(20).std(ddof=1) * np.sqrt(252)
    df["Z_SCORE_20"] = (close - rolling_mean) / rolling_std.replace(0, np.nan)

    # SuperTrend (ATR 10, mult 3.0) — staple trend-following overlay on Upstox/TradingView
    if n >= 15:
        st_atr = AverageTrueRange(high=high, low=low, close=close, window=10).average_true_range()
        hl2 = (high + low) / 2.0
        basic_upper = (hl2 + 3.0 * st_atr).to_numpy(dtype=float)
        basic_lower = (hl2 - 3.0 * st_atr).to_numpy(dtype=float)
        c_arr = close.to_numpy(dtype=float)
        final_upper = np.copy(basic_upper)
        final_lower = np.copy(basic_lower)
        st_vals = np.full(n, np.nan, dtype=float)
        st_dir = np.full(n, np.nan, dtype=float)
        first_valid = int(np.argmax(np.isfinite(basic_upper)))
        if first_valid < n and np.isfinite(basic_upper[first_valid]):
            st_dir[first_valid] = 1.0
            st_vals[first_valid] = final_lower[first_valid]
            for i in range(first_valid + 1, n):
                if not np.isfinite(basic_upper[i]) or not np.isfinite(basic_lower[i]):
                    continue
                if np.isfinite(final_upper[i - 1]):
                    final_upper[i] = (
                        basic_upper[i]
                        if (basic_upper[i] < final_upper[i - 1] or c_arr[i - 1] > final_upper[i - 1])
                        else final_upper[i - 1]
                    )
                if np.isfinite(final_lower[i - 1]):
                    final_lower[i] = (
                        basic_lower[i]
                        if (basic_lower[i] > final_lower[i - 1] or c_arr[i - 1] < final_lower[i - 1])
                        else final_lower[i - 1]
                    )
                prev_dir = st_dir[i - 1] if np.isfinite(st_dir[i - 1]) else 1.0
                if prev_dir == 1.0:
                    if c_arr[i] < final_lower[i]:
                        st_dir[i] = -1.0
                        st_vals[i] = final_upper[i]
                    else:
                        st_dir[i] = 1.0
                        st_vals[i] = final_lower[i]
                else:
                    if c_arr[i] > final_upper[i]:
                        st_dir[i] = 1.0
                        st_vals[i] = final_lower[i]
                    else:
                        st_dir[i] = -1.0
                        st_vals[i] = final_upper[i]
        df["SUPERTREND"] = st_vals
        df["SUPERTREND_DIR"] = st_dir
    else:
        df["SUPERTREND"] = _nan_series(df)
        df["SUPERTREND_DIR"] = _nan_series(df)

    # Donchian Channel (20) — classic Turtle breakout & support/resistance channel
    if n >= 20:
        dc_u = high.rolling(20).max()
        dc_l = low.rolling(20).min()
        df["DONCHIAN_UPPER"] = dc_u
        df["DONCHIAN_LOWER"] = dc_l
        df["DONCHIAN_MID"] = (dc_u + dc_l) / 2.0
    else:
        df["DONCHIAN_UPPER"] = _nan_series(df)
        df["DONCHIAN_LOWER"] = _nan_series(df)
        df["DONCHIAN_MID"] = _nan_series(df)

    # Keltner Channel (EMA20 ± 2.0 * ATR14) — paired with Bollinger Bands to detect TTM Volatility Squeeze
    if n >= 20 and "EMA20" in df and "ATR14" in df:
        df["KELTNER_UPPER"] = df["EMA20"] + 2.0 * df["ATR14"]
        df["KELTNER_LOWER"] = df["EMA20"] - 2.0 * df["ATR14"]
    else:
        df["KELTNER_UPPER"] = _nan_series(df)
        df["KELTNER_LOWER"] = _nan_series(df)

    add_volume_profile(df, window=100)
    return df

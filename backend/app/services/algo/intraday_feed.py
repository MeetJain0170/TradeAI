"""Zero-Key Multi-Timeframe Intraday & Daily OHLCV Ring-Buffer Feed."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

_YF_LOCK = threading.Lock()
_BAR_CACHE: dict[tuple[str, str], tuple[float, pd.DataFrame]] = {}

_DEFAULT_PERIOD_BY_INTERVAL: dict[str, str] = {
    "1m": "5d",
    "5m": "1mo",
    "15m": "60d",
    "1h": "3mo",
    "1d": "2y",
}

_TTL_BY_INTERVAL: dict[str, float] = {
    "1m": 25.0,
    "5m": 45.0,
    "15m": 90.0,
    "1h": 180.0,
    "1d": 600.0,
}


def fetch_bars_sync(
    symbol: str,
    interval: str = "1d",
    *,
    period: str | None = None,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Fetch real OHLCV bars via zero-key Yahoo feed with low-latency TTL cache."""
    sym = symbol.strip().upper()
    itv = interval if interval in _DEFAULT_PERIOD_BY_INTERVAL else "1d"
    key = (sym, itv)
    now = time.monotonic()
    ttl = _TTL_BY_INTERVAL[itv]

    if not force_refresh and key in _BAR_CACHE:
        ts, cached_df = _BAR_CACHE[key]
        if (now - ts) < ttl and not cached_df.empty:
            return cached_df

    per = period or _DEFAULT_PERIOD_BY_INTERVAL[itv]
    df = pd.DataFrame()
    try:
        with _YF_LOCK:
            df = yf.Ticker(sym).history(period=per, interval=itv, auto_adjust=True)
    except Exception:
        df = pd.DataFrame()

    if df is None or df.empty:
        # Return stale cache if available rather than crashing live loop
        if key in _BAR_CACHE:
            return _BAR_CACHE[key][1]
        return pd.DataFrame()

    clean = df[["Open", "High", "Low", "Close", "Volume"]].copy()
    clean = clean.rename(columns=str.lower).dropna(subset=["close"])
    # Ensure OHLC geometric consistency
    clean["high"] = np.maximum.reduce([clean["high"].to_numpy(), clean["open"].to_numpy(), clean["close"].to_numpy()])
    clean["low"] = np.minimum.reduce([clean["low"].to_numpy(), clean["open"].to_numpy(), clean["close"].to_numpy()])
    clean["volume"] = clean["volume"].fillna(0.0).clip(lower=0.0)
    clean = clean.sort_index()
    clean = clean[~clean.index.duplicated(keep="last")]

    _BAR_CACHE[key] = (now, clean)
    return clean


def fetch_bars_batch_sync(
    symbols: list[str],
    interval: str = "1d",
    *,
    force_refresh: bool = False,
) -> dict[str, pd.DataFrame]:
    """Fetch multiple tickers in parallel with shared TTL ring buffer."""
    uniq = list(dict.fromkeys(s.strip().upper() for s in symbols if s.strip()))
    if not uniq:
        return {}

    def _one(sym: str) -> tuple[str, pd.DataFrame]:
        return sym, fetch_bars_sync(sym, interval, force_refresh=force_refresh)

    out: dict[str, pd.DataFrame] = {}
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(uniq)))) as pool:
        for sym, df in pool.map(_one, uniq):
            if not df.empty:
                out[sym] = df
    return out


def compute_vwap_curve(slices: int) -> list[float]:
    """Return classic Kissell & Glantz (2003) U-shaped intraday volume weights summing to 1.0."""
    n = max(1, int(slices))
    if n == 1:
        return [1.0]
    raw: list[float] = []
    for i in range(n):
        u = (i / (n - 1)) * 2.0 - 1.0  # -1..+1
        # Higher liquidity near open & close, quieter midday
        w = 0.55 + 0.95 * (u * u)
        raw.append(w)
    total = sum(raw)
    weights = [round(w / total, 4) for w in raw]
    # Guarantee exact sum = 1.0
    weights[-1] = round(weights[-1] + (1.0 - sum(weights)), 4)
    return weights


def serialize_bars(df: pd.DataFrame, *, limit: int = 120) -> list[dict[str, Any]]:
    """Serialize tail bars cleanly for JSON API responses."""
    if df.empty:
        return []
    sub = df.tail(limit)
    out: list[dict[str, Any]] = []
    for idx, row in sub.iterrows():
        ts = idx.isoformat() if hasattr(idx, "isoformat") else str(idx)
        out.append(
            {
                "timestamp": ts,
                "open": round(float(row["open"]), 4),
                "high": round(float(row["high"]), 4),
                "low": round(float(row["low"]), 4),
                "close": round(float(row["close"]), 4),
                "volume": float(row["volume"]),
            }
        )
    return out

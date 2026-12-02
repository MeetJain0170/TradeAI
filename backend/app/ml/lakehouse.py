"""Local Parquet + DuckDB Market Data Lakehouse (Provider-Agnostic).

Eliminates fragile live Yahoo calls during ML training and cross-sectional
feature engineering by materializing multi-year daily OHLCV + benchmark data
into partitioned Parquet files queryable via DuckDB.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import duckdb
import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

DEFAULT_DATA_DIR = Path(
    os.environ.get(
        "TRADEAI_DATA_DIR",
        str(Path(__file__).resolve().parents[2] / "data"),
    )
)
LAKEHOUSE_DIR = DEFAULT_DATA_DIR / "lakehouse"
OHLCV_PARQUET = LAKEHOUSE_DIR / "ohlcv.parquet"
BENCHMARKS_PARQUET = LAKEHOUSE_DIR / "benchmarks.parquet"

BENCHMARK_TICKERS: dict[str, str] = {
    "IN": "^NSEI",
    "US": "^GSPC",
    "EU": "^STOXX50E",
    "JP": "^N225",
    "CA": "^GSPTSE",
    "UK": "^FTSE",
    "VIX_US": "^VIX",
    "VIX_IN": "^INDIAVIX",
}


class MarketDataSource(Protocol):
    """Provider-agnostic interface for historical OHLCV ingestion (Yahoo / Polygon / EODHD / Zerodha)."""

    def download_batch(self, symbols: list[str], period: str = "4y") -> pd.DataFrame: ...


class YahooBatchSource:
    """Default zero-cost historical OHLCV batch source using yfinance chunked downloads."""

    def __init__(self, chunk_size: int = 80) -> None:
        self.chunk_size = chunk_size

    def download_batch(self, symbols: list[str], period: str = "4y") -> pd.DataFrame:
        frames: list[pd.DataFrame] = []
        clean = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))
        for i in range(0, len(clean), self.chunk_size):
            chunk = clean[i : i + self.chunk_size]
            try:
                raw = yf.download(
                    tickers=" ".join(chunk),
                    period=period,
                    interval="1d",
                    group_by="ticker",
                    auto_adjust=True,
                    progress=False,
                    threads=True,
                )
            except Exception as exc:
                logger.warning("Lakehouse chunk %d download failed: %s", i, exc)
                continue

            if raw is None or raw.empty:
                continue

            is_multi = isinstance(raw.columns, pd.MultiIndex)
            for sym in chunk:
                try:
                    sub = raw[sym] if is_multi and sym in raw.columns.get_level_values(0) else (raw if not is_multi and len(chunk) == 1 else None)
                    if sub is None or sub.empty or "Close" not in sub:
                        continue
                    df = sub[["Open", "High", "Low", "Close", "Volume"]].copy()
                    df = df.dropna(subset=["Close"])
                    if len(df) < 80:
                        continue
                    df = df.reset_index()
                    date_col = df.columns[0]
                    df = df.rename(
                        columns={
                            date_col: "date",
                            "Open": "open",
                            "High": "high",
                            "Low": "low",
                            "Close": "close",
                            "Volume": "volume",
                        }
                    )
                    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
                    df["symbol"] = sym
                    df["market"] = (
                        "IN"
                        if sym.endswith((".NS", ".BO"))
                        else "EU"
                        if sym.endswith((".AS", ".DE", ".PA", ".MI", ".MC", ".SW"))
                        else "JP"
                        if sym.endswith((".T", ".JP"))
                        else "CA"
                        if sym.endswith((".TO", ".V"))
                        else "UK"
                        if sym.endswith((".L", ".LON"))
                        else "US"
                    )
                    df["volume"] = df["volume"].fillna(0.0).astype("float64")
                    for col in ("open", "high", "low", "close"):
                        df[col] = df[col].astype("float64")
                    frames.append(df[["date", "symbol", "market", "open", "high", "low", "close", "volume"]])
                except Exception:
                    continue
        if not frames:
            return pd.DataFrame(columns=["date", "symbol", "market", "open", "high", "low", "close", "volume"])
        combined = pd.concat(frames, ignore_index=True)
        combined = combined.drop_duplicates(subset=["symbol", "date"], keep="last")
        return combined.sort_values(["symbol", "date"]).reset_index(drop=True)


def get_training_universe(max_per_market: int = 200) -> tuple[list[str], dict[str, str]]:
    """Fetch liquid NIFTY 500 + S&P 500 constituents (with sectors) for lakehouse ingestion."""
    from app.services.intelligence.scanner import _load_universes_sync

    in_meta, us_meta = _load_universes_sync()
    in_syms = list(in_meta.keys())[:max_per_market]
    us_syms = list(us_meta.keys())[:max_per_market]
    # Always include our global benchmark validation tickers
    extra_global = ["ASML.AS", "SAP.DE", "7203.T", "SHOP.TO", "CELH", "DUOL", "KPRMILL.NS", "CAMS.NS", "SUPREMEIND.NS", "GRINDWELL.NS"]
    symbols = list(dict.fromkeys([*in_syms, *us_syms, *extra_global]))
    sectors = {s: m.get("sector", "Equities") for s, m in {**in_meta, **us_meta}.items()}
    return symbols, sectors


def ingest_lakehouse(
    *,
    max_per_market: int = 200,
    period: str = "4y",
    source: MarketDataSource | None = None,
) -> dict[str, object]:
    """Ingest multi-year OHLCV + regional benchmarks into Parquet Lakehouse."""
    t0 = time.perf_counter()
    LAKEHOUSE_DIR.mkdir(parents=True, exist_ok=True)
    src = source or YahooBatchSource()

    symbols, sectors = get_training_universe(max_per_market=max_per_market)
    ohlcv = src.download_batch(symbols, period=period)
    if ohlcv.empty:
        raise RuntimeError("Lakehouse ingestion produced zero OHLCV rows.")

    ohlcv["sector"] = ohlcv["symbol"].map(lambda s: sectors.get(s, "Equities"))
    ohlcv.to_parquet(OHLCV_PARQUET, index=False)

    # Ingest regional benchmarks + VIX
    bench_syms = list(BENCHMARK_TICKERS.values())
    bench_df = src.download_batch(bench_syms, period=period)
    rev_map = {v: k for k, v in BENCHMARK_TICKERS.items()}
    if not bench_df.empty:
        bench_df["bench_key"] = bench_df["symbol"].map(lambda s: rev_map.get(s, s))
        bench_df.to_parquet(BENCHMARKS_PARQUET, index=False)

    elapsed = round(time.perf_counter() - t0, 2)
    stats = {
        "status": "OK",
        "symbols_ingested": int(ohlcv["symbol"].nunique()),
        "rows_ingested": int(len(ohlcv)),
        "date_min": str(ohlcv["date"].min().date()),
        "date_max": str(ohlcv["date"].max().date()),
        "benchmarks_rows": int(len(bench_df)),
        "ohlcv_path": str(OHLCV_PARQUET),
        "elapsed_sec": elapsed,
        "ingested_at": datetime.now(UTC).isoformat(),
    }
    logger.info("Lakehouse ingestion complete: %s", stats)
    return stats


def query_lakehouse_ohlcv(min_date: str | None = None) -> pd.DataFrame:
    """Load historical OHLCV from Parquet using DuckDB."""
    if not OHLCV_PARQUET.exists():
        return pd.DataFrame()
    con = duckdb.connect(database=":memory:")
    try:
        where = f"WHERE date >= TIMESTAMP '{min_date}'" if min_date else ""
        df = con.execute(
            f"SELECT date, symbol, market, sector, open, high, low, close, volume "
            f"FROM read_parquet('{OHLCV_PARQUET.as_posix()}') {where} "
            f"ORDER BY symbol, date"
        ).df()
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        return df
    finally:
        con.close()


def query_lakehouse_benchmarks() -> pd.DataFrame:
    """Load benchmark index & VIX history from Parquet using DuckDB."""
    if not BENCHMARKS_PARQUET.exists():
        return pd.DataFrame()
    con = duckdb.connect(database=":memory:")
    try:
        df = con.execute(
            f"SELECT date, symbol, bench_key, close "
            f"FROM read_parquet('{BENCHMARKS_PARQUET.as_posix()}') "
            f"ORDER BY bench_key, date"
        ).df()
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        return df
    finally:
        con.close()


def lakehouse_summary() -> dict[str, object]:
    """Return lightweight DuckDB metadata about the local Parquet lakehouse."""
    if not OHLCV_PARQUET.exists():
        return {"available": False, "rows": 0, "symbols": 0}
    con = duckdb.connect(database=":memory:")
    try:
        row = con.execute(
            f"SELECT COUNT(*), COUNT(DISTINCT symbol), MIN(date), MAX(date) "
            f"FROM read_parquet('{OHLCV_PARQUET.as_posix()}')"
        ).fetchone()
        if not row:
            return {"available": False, "rows": 0, "symbols": 0}
        return {
            "available": True,
            "rows": int(row[0] or 0),
            "symbols": int(row[1] or 0),
            "date_min": str(row[2])[:10] if row[2] else None,
            "date_max": str(row[3])[:10] if row[3] else None,
            "size_mb": round(OHLCV_PARQUET.stat().st_size / (1024 * 1024), 2),
        }
    finally:
        con.close()

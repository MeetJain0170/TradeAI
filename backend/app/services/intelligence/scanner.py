"""Market Regime Detector & Daily Multi-Factor Opportunity Scanner (S&P 500 + NIFTY 500)."""

from __future__ import annotations

import asyncio
import csv
import io
import threading
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import numpy as np
import yfinance as yf

_YF_LOCK = threading.Lock()

# Fallback curated leaders if constituent CSVs are temporarily unreachable
_FALLBACK_IN = (
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
    "BHARTIARTL.NS", "SBIN.NS", "LT.NS", "ITC.NS", "BAJFINANCE.NS",
    "HINDUNILVR.NS", "AXISBANK.NS", "KOTAKBANK.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "WIPRO.NS", "HCLTECH.NS", "ASIANPAINT.NS", "ULTRACEMCO.NS",
)
_FALLBACK_US = (
    "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL",
    "META", "TSLA", "AMD", "AVGO", "NFLX",
    "JPM", "V", "MA", "LLY", "ORCL",
    "COST", "CRM", "PLTR", "UNH", "JNJ",
)

_NIFTY500_CSV_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
_SP500_CSV_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"

_UNIVERSE_TTL_SECONDS = 86_400.0
_CACHE_TTL_SECONDS = 900.0  # 15-minute cache for 1,000-stock market scans
_COMPARE_CACHE_TTL_SECONDS = 300.0  # 5-minute cache for side-by-side stock comparisons
_REGIME_CACHE: tuple[float, dict[str, Any]] | None = None
_SCAN_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_COMPARE_CACHE: dict[tuple[str, ...], tuple[float, dict[str, Any]]] = {}
_UNIVERSE_CACHE: tuple[float, dict[str, dict[str, str]], dict[str, dict[str, str]]] | None = None


def _load_universes_sync() -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    """Fetch live NIFTY 500 & S&P 500 constituent lists with sector metadata."""
    global _UNIVERSE_CACHE
    now = time.monotonic()
    if _UNIVERSE_CACHE is not None and (now - _UNIVERSE_CACHE[0]) < _UNIVERSE_TTL_SECONDS:
        return _UNIVERSE_CACHE[1], _UNIVERSE_CACHE[2]

    in_meta: dict[str, dict[str, str]] = {}
    us_meta: dict[str, dict[str, str]] = {}

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        r_in = httpx.get(_NIFTY500_CSV_URL, timeout=10.0, headers=headers, follow_redirects=True)
        if r_in.status_code == 200:
            for row in csv.DictReader(io.StringIO(r_in.text)):
                sym_raw = str(row.get("Symbol") or "").strip().upper()
                if not sym_raw or sym_raw.startswith("DUMMY"):
                    continue
                sym = f"{sym_raw}.NS"
                in_meta[sym] = {
                    "sector": str(row.get("Industry") or "Equities").strip(),
                    "name": str(row.get("Company Name") or sym_raw).strip(),
                }
    except Exception:
        pass

    try:
        r_us = httpx.get(_SP500_CSV_URL, timeout=10.0, headers=headers, follow_redirects=True)
        if r_us.status_code == 200:
            for row in csv.DictReader(io.StringIO(r_us.text)):
                sym_raw = str(row.get("Symbol") or "").strip().upper().replace(".", "-")
                if not sym_raw:
                    continue
                us_meta[sym_raw] = {
                    "sector": str(row.get("GICS Sector") or "Equities").strip(),
                    "name": str(row.get("Security") or sym_raw).strip(),
                }
    except Exception:
        pass

    if not in_meta:
        in_meta = {s: {"sector": "NIFTY Leader", "name": s} for s in _FALLBACK_IN}
    if not us_meta:
        us_meta = {s: {"sector": "S&P Leader", "name": s} for s in _FALLBACK_US}

    _UNIVERSE_CACHE = (now, in_meta, us_meta)
    return in_meta, us_meta


def _download_closes_and_vol(symbol: str, period: str = "1y") -> tuple[np.ndarray, np.ndarray]:
    hist = None
    for attempt in range(3):
        try:
            with _YF_LOCK:
                hist = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=True)
            break
        except Exception:
            if attempt < 2:
                time.sleep(0.25 * (attempt + 1))
            else:
                return np.array([], dtype=float), np.array([], dtype=float)
    if hist is None or hist.empty or "Close" not in hist:
        return np.array([], dtype=float), np.array([], dtype=float)
    closes = hist["Close"].dropna().to_numpy(dtype=float)
    vols = (
        hist["Volume"].fillna(0.0).to_numpy(dtype=float)
        if "Volume" in hist
        else np.zeros_like(closes)
    )
    return closes, vols


def _compute_rsi14(closes: np.ndarray) -> float:
    if len(closes) < 16:
        return 50.0
    diffs = np.diff(closes[-15:])
    gains = float(np.mean(np.maximum(diffs, 0.0)))
    losses = float(np.mean(np.maximum(-diffs, 0.0)))
    if losses <= 1e-9:
        return 100.0
    rs = gains / losses
    return round(100.0 - (100.0 / (1.0 + rs)), 2)


def _batch_download_closes_and_vol(
    symbols: list[str],
    period: str = "1y",
) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Download 1d OHLCV for multiple symbols in a single yf.download batch call."""
    unique = list(dict.fromkeys(s.strip() for s in symbols if s and s.strip()))
    out: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    if not unique:
        return out
    if len(unique) == 1:
        out[unique[0]] = _download_closes_and_vol(unique[0], period=period)
        return out

    try:
        with _YF_LOCK:
            data = yf.download(
                tickers=" ".join(unique),
                period=period,
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                progress=False,
                threads=True,
            )
    except Exception:
        data = None

    if data is not None and not data.empty:
        cols = data.columns
        is_multi = hasattr(cols, "nlevels") and cols.nlevels >= 2
        if is_multi:
            lvl0 = set(cols.get_level_values(0))
            for sym in unique:
                if sym in lvl0:
                    sub = data[sym]
                    if sub is not None and not sub.empty and "Close" in sub:
                        closes = sub["Close"].dropna().to_numpy(dtype=float)
                        if len(closes) > 0:
                            vols = (
                                sub["Volume"].reindex(sub["Close"].dropna().index).fillna(0.0).to_numpy(dtype=float)
                                if "Volume" in sub
                                else np.zeros_like(closes)
                            )
                            out[sym] = (closes, vols)

    # Fallback only for any symbol missing from the batch response
    for sym in unique:
        if sym not in out or len(out[sym][0]) == 0:
            out[sym] = _download_closes_and_vol(sym, period=period)
    return out


def _compute_regime_sync() -> dict[str, Any]:
    index_specs = [
        ("IN", "^NSEI", "NIFTY 50"),
        ("US", "^GSPC", "S&P 500"),
        ("EU", "^STOXX50E", "EURO STOXX 50"),
        ("JP", "^N225", "Nikkei 225"),
        ("CA", "^GSPTSE", "S&P/TSX"),
        ("UK", "^FTSE", "FTSE 100"),
    ]
    quote_specs = [
        ("us_vix", "^VIX"),
        ("india_vix", "^INDIAVIX"),
        ("us_10y", "^TNX"),
        ("USD/INR", "INR=X"),
        ("EUR/USD", "EURUSD=X"),
        ("USD/JPY", "JPY=X"),
        ("USD/CAD", "CAD=X"),
    ]

    all_tickers = [sym for _, sym, _ in index_specs] + [sym for _, sym in quote_specs]
    batch = _batch_download_closes_and_vol(all_tickers, period="1y")

    def _index_state(ticker: str, name: str, region: str) -> dict[str, Any]:
        closes, _ = batch.get(ticker, (np.array([], dtype=float), np.array([], dtype=float)))
        if len(closes) < 50:
            return {"symbol": ticker, "name": name, "region": region, "available": False}
        price = float(closes[-1])
        prev = float(closes[-2]) if len(closes) >= 2 else price
        sma50 = float(np.mean(closes[-50:]))
        sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else sma50
        ret_20 = (
            round(((price / float(closes[-21])) - 1.0) * 100.0, 2)
            if len(closes) >= 21 and float(closes[-21]) > 0
            else 0.0
        )
        ret_60 = (
            round(((price / float(closes[-60])) - 1.0) * 100.0, 2)
            if len(closes) >= 60 and float(closes[-60]) > 0
            else 0.0
        )
        return {
            "symbol": ticker,
            "name": name,
            "region": region,
            "available": True,
            "price": round(price, 2),
            "day_change_pct": round(((price - prev) / max(prev, 1e-9)) * 100.0, 2),
            "ret_20_pct": ret_20,
            "ret_60_pct": ret_60,
            "above_sma50": price >= sma50,
            "above_sma200": price >= sma200,
            "trend": "BULLISH" if price >= sma200 and price >= sma50 else "BEARISH" if price < sma200 else "MIXED",
        }

    regional_indices: dict[str, dict[str, Any]] = {
        reg: _index_state(sym, name, reg) for reg, sym, name in index_specs
    }
    quotes: dict[str, float | None] = {}
    for k, sym in quote_specs:
        c, _ = batch.get(sym, (np.array([], dtype=float), np.array([], dtype=float)))
        quotes[k] = round(float(c[-1]), 3) if len(c) else None

    nifty = regional_indices.get("IN", {"symbol": "^NSEI", "name": "NIFTY 50", "available": False})
    sp500 = regional_indices.get("US", {"symbol": "^GSPC", "name": "S&P 500", "available": False})
    us_vix = round(quotes["us_vix"], 2) if quotes.get("us_vix") is not None else None
    in_vix = round(quotes["india_vix"], 2) if quotes.get("india_vix") is not None else None
    us_10y = round(quotes["us_10y"], 2) if quotes.get("us_10y") is not None else None
    fx_rates = {
        k: round(v, 3)
        for k in ("USD/INR", "EUR/USD", "USD/JPY", "USD/CAD")
        if (v := quotes.get(k)) is not None
    }

    vix_ref = us_vix if us_vix is not None else (in_vix if in_vix is not None else 16.0)
    bull_indices = sum(1 for idx in (nifty, sp500) if idx.get("above_sma200"))

    if vix_ref >= 28 or bull_indices == 0:
        regime = "RISK_OFF"
        risk_mult = 0.5
        guidance = "Elevated volatility or broad downtrend - cut position sizes by 50% and prefer defensive setups."
    elif vix_ref >= 20 or bull_indices == 1:
        regime = "CAUTIOUS"
        risk_mult = 0.75
        guidance = "Mixed market breadth - focus strictly on Grade A relative-strength leaders."
    else:
        regime = "RISK_ON"
        risk_mult = 1.0
        guidance = "Constructive trend & calm volatility - full ATR-based position sizing permitted."

    return {
        "regime": regime,
        "risk_multiplier": risk_mult,
        "guidance": guidance,
        "us_vix": us_vix,
        "india_vix": in_vix,
        "us_10y_yield": us_10y,
        "fx_rates": fx_rates,
        "indices": [nifty, sp500],
        "regional_indices": regional_indices,
        "generated_at": datetime.now(UTC).isoformat(),
    }


def _currency_sym_for_scan(symbol: str) -> str:
    from app.services.decision.horizons import currency_symbol_for

    return currency_symbol_for(symbol)


def _score_arrays(
    symbol: str,
    closes: np.ndarray,
    vols: np.ndarray,
    bench_ret_60: float,
    meta: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    if len(closes) < 60:
        return None
    price = float(closes[-1])
    prev = float(closes[-2])
    day_chg_pct = ((price - prev) / max(prev, 1e-9)) * 100.0
    sma20 = float(np.mean(closes[-20:]))
    sma50 = float(np.mean(closes[-50:]))
    sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else sma50
    rsi = _compute_rsi14(closes)

    ret_20 = (price / float(closes[-21]) - 1.0) * 100.0
    ret_60 = (price / float(closes[-60]) - 1.0) * 100.0
    rel_strength = round(ret_60 - bench_ret_60, 2)

    avg_vol20 = float(np.mean(vols[-21:-1])) if len(vols) >= 21 else 0.0
    vol_ratio = round(float(vols[-1]) / max(avg_vol20, 1.0), 2) if avg_vol20 > 0 else 1.0

    atr_pct = float(np.mean(np.abs(np.diff(closes[-15:])))) / max(price, 1e-9)
    stop_loss = round(price * (1.0 - max(0.025, min(0.09, atr_pct * 2.0))), 2)
    target_1 = round(price * (1.0 + max(0.05, min(0.18, atr_pct * 3.8))), 2)
    rr = round((target_1 - price) / max(price - stop_loss, 1e-6), 2)

    score = 50
    reasons: list[str] = []
    if price > sma50:
        score += 14
        reasons.append("Above 50-DMA")
    else:
        score -= 15
    if price > sma200:
        score += 11
        reasons.append("Above 200-DMA")
    else:
        score -= 12
    if sma20 > sma50:
        score += 7
    else:
        score -= 4
    if rel_strength >= 8.0:
        score += 14
        reasons.append(f"Leader RS +{rel_strength:.1f}%")
    elif rel_strength >= 3.0:
        score += 10
        reasons.append(f"RS +{rel_strength:.1f}% vs Index")
    elif rel_strength <= -12.0:
        score -= 18
    elif rel_strength <= -5.0:
        score -= 11
    if 46 <= rsi <= 68:
        score += 7
        reasons.append(f"Healthy RSI ({rsi:.0f})")
    elif rsi > 76:
        score -= 10
    elif rsi < 32:
        reasons.append(f"Oversold RSI ({rsi:.0f})")
    if vol_ratio >= 1.3 and 0.0 < day_chg_pct <= 9.0:
        score += 5
        reasons.append(f"Volume {vol_ratio:.1f}x")

    # Anti-chase guard: penalize vertical 1-day spikes or stretched distance from 20-DMA
    dist_sma20_pct = ((price / max(sma20, 1e-9)) - 1.0) * 100.0
    extended_spike = day_chg_pct >= 10.0 or dist_sma20_pct >= 20.0
    if extended_spike:
        score -= 12
        reasons.append(f"Extended ({day_chg_pct:+.1f}% 1d)")

    structural_score = max(0, min(100, score))
    score = structural_score
    ml_alpha_score: float | None = None
    ml_win_prob_pct: float | None = None
    ml_model_version: str | None = None
    try:
        from app.ml.features import compute_live_feature_vector
        from app.ml.registry import get_quant_registry

        reg = get_quant_registry()
        if reg.is_ready():
            fvec = compute_live_feature_vector(
                closes,
                volumes=vols,
                bench_ret_60d=bench_ret_60 / 100.0,
            )
            if fvec is not None:
                alpha_pred = reg.predict_alpha_rank(fvec)
                meta_pred = reg.predict_meta_win_prob(fvec)
                if alpha_pred is not None:
                    ml_alpha_score = float(alpha_pred["alpha_score_0_100"])
                    ml_model_version = str(alpha_pred["model_version"])
                if meta_pred is not None:
                    ml_win_prob_pct = round(float(meta_pred["calibrated_win_prob"]) * 100.0, 1)
                if ml_alpha_score is not None and ml_win_prob_pct is not None:
                    # Evaluate P(Win) against true Triple-Barrier breakeven win rate = 1 / (1 + R:R)
                    # (e.g., at 2.0x R:R, breakeven is 33.3%, so 38% is positive EV, not negative).
                    breakeven_pct = 100.0 / (1.0 + max(rr, 1.0))
                    ev_edge_pct = ml_win_prob_pct - breakeven_pct
                    prob_score = max(0.0, min(100.0, 50.0 + ev_edge_pct * 2.5))
                    blended = 0.50 * structural_score + 0.35 * ml_alpha_score + 0.15 * prob_score
                    if ev_edge_pct < 0.0:
                        blended -= abs(ev_edge_pct) * 1.5
                    score = int(round(max(0.0, min(100.0, blended))))
                    reasons.insert(0, f"ML Rank {ml_alpha_score:.0f} · P(Win) {ml_win_prob_pct:.0f}%")
                elif ml_alpha_score is not None:
                    score = int(round(max(0.0, min(100.0, 0.55 * structural_score + 0.45 * ml_alpha_score))))
                    reasons.insert(0, f"ML Rank {ml_alpha_score:.0f}")
    except Exception:
        pass

    # Hard quality guardrails so Grade A+/A leaders genuinely align with Command Center:
    # A lagging stock (RS < -5%), broken trend, extended vertical spike, or negative-EV P(Win)
    # cannot top the Opportunities scanner as Grade A / A+.
    breakeven_pct = 100.0 / (1.0 + max(rr, 1.0))
    if rel_strength < -5.0 or price < sma50:
        score = min(score, 66)
    if extended_spike:
        score = min(score, 68)
    if ml_win_prob_pct is not None and ml_win_prob_pct < breakeven_pct:
        score = min(score, 64)
    if not (price > sma50 and price > sma200 and rel_strength >= 0.0 and rr >= 1.5):
        score = min(score, 79)

    if score >= 82:
        grade = "A+"
        action = "BUY"
    elif score >= 70:
        grade = "A"
        action = "BUY"
    elif score >= 55:
        grade = "B"
        action = "HOLD"
    elif score >= 40:
        grade = "C"
        action = "HOLD"
    else:
        grade = "AVOID"
        action = "SELL" if price < sma50 and rel_strength < -5 else "AVOID"

    is_in = symbol.endswith((".NS", ".BO"))
    return {
        "symbol": symbol,
        "name": (meta or {}).get("name") or symbol,
        "sector": (meta or {}).get("sector") or "Equities",
        "market": "IN" if is_in else "US",
        "currency": _currency_sym_for_scan(symbol),
        "price": round(price, 2),
        "day_change_pct": round(day_chg_pct, 2),
        "ret_20d_pct": round(ret_20, 2),
        "relative_strength_60d": rel_strength,
        "ml_alpha_score": ml_alpha_score,
        "ml_win_prob_pct": ml_win_prob_pct,
        "ml_model_version": ml_model_version,
        "rsi": rsi,
        "volume_ratio": vol_ratio,
        "conviction_score": score,
        "grade": grade,
        "action": action,
        "stop_loss": stop_loss,
        "target_1": target_1,
        "risk_reward": rr,
        "reasons": reasons[:3],
    }


def _batch_scan_sync(
    symbols: list[str],
    in_bench: float,
    us_bench: float,
    meta_map: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    """Fast chunked multi-ticker download via yf.download(threads=True)."""
    if not symbols:
        return []

    items: list[dict[str, Any]] = []
    chunk_size = 150
    for i in range(0, len(symbols), chunk_size):
        chunk = symbols[i : i + chunk_size]
        try:
            df = yf.download(
                tickers=chunk,
                period="1y",
                interval="1d",
                group_by="ticker",
                auto_adjust=True,
                threads=True,
                progress=False,
            )
        except Exception:
            continue
        if df is None or df.empty:
            continue

        single = len(chunk) == 1
        for sym in chunk:
            try:
                sub = df if single else df[sym]
                if sub is None or sub.empty or "Close" not in sub:
                    continue
                valid = sub["Close"].dropna()
                if len(valid) < 60:
                    continue
                closes = valid.to_numpy(dtype=float)
                vols = (
                    sub["Volume"].loc[valid.index].fillna(0.0).to_numpy(dtype=float)
                    if "Volume" in sub
                    else np.zeros_like(closes)
                )
                bench = in_bench if sym.endswith((".NS", ".BO")) else us_bench
                scored = _score_arrays(sym, closes, vols, bench, meta=meta_map.get(sym))
                if scored is not None:
                    items.append(scored)
            except Exception:
                continue
    return items


async def get_market_regime(*, force: bool = False) -> dict[str, Any]:
    global _REGIME_CACHE
    now = time.monotonic()
    if not force and _REGIME_CACHE is not None:
        return _REGIME_CACHE[1]
    data = await asyncio.to_thread(_compute_regime_sync)
    _REGIME_CACHE = (now, data)
    return data


async def scan_opportunities(market: str = "ALL", *, force: bool = False) -> dict[str, Any]:
    key = market.strip().upper()
    if key not in {"IN", "US", "ALL"}:
        key = "ALL"
    now = time.monotonic()
    cached = _SCAN_CACHE.get(key)
    if not force and cached is not None and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    def _bench_ret(ticker: str) -> float:
        c, _ = _download_closes_and_vol(ticker, "6mo")
        if len(c) < 60:
            return 0.0
        return float((c[-1] / c[-60] - 1.0) * 100.0)

    in_bench, us_bench = await asyncio.gather(
        asyncio.to_thread(_bench_ret, "^NSEI"),
        asyncio.to_thread(_bench_ret, "^GSPC"),
    )

    # Primary ultra-fast unbounded path: Bulk Screener API (~7,000+ NSE & US equities in ~2.5s) + Batch LightGBM ML
    items: list[dict[str, Any]] = []
    scan_source = "bulk_screener_ml"
    scan_elapsed_ms = 0.0
    try:
        from app.services.intelligence.bulk_screener import (
            scan_opportunities_via_screener,
        )

        items, scan_elapsed_ms = await scan_opportunities_via_screener(key, in_bench, us_bench)
    except Exception:
        items = []

    # Defensive offline fallback to chunked yfinance if screener API is unreachable
    if not items:
        scan_source = "yfinance_fallback"
        t_fb = time.perf_counter()
        in_meta, us_meta = await asyncio.to_thread(_load_universes_sync)
        meta_map = {**in_meta, **us_meta}
        symbols = (
            list(in_meta.keys())
            if key == "IN"
            else list(us_meta.keys())
            if key == "US"
            else [*in_meta.keys(), *us_meta.keys()]
        )
        items = await asyncio.to_thread(_batch_scan_sync, symbols, in_bench, us_bench, meta_map)
        items.sort(
            key=lambda x: (x["conviction_score"], x["relative_strength_60d"]),
            reverse=True,
        )
        scan_elapsed_ms = round((time.perf_counter() - t_fb) * 1000.0, 1)

    payload = {
        "market": key,
        "count": len(items),
        "scan_source": scan_source,
        "scan_elapsed_ms": scan_elapsed_ms,
        "opportunities": items,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    _SCAN_CACHE[key] = (now, payload)
    return payload


async def scan_custom_symbols(symbols: list[str]) -> dict[str, Any]:
    """Score an arbitrary list of user watchlist symbols."""
    clean = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))[:50]
    if not clean:
        return {"count": 0, "opportunities": [], "generated_at": datetime.now(UTC).isoformat()}

    in_meta, us_meta = await asyncio.to_thread(_load_universes_sync)
    meta_map = {**in_meta, **us_meta}

    def _bench_ret(ticker: str) -> float:
        c, _ = _download_closes_and_vol(ticker, "6mo")
        if len(c) < 60:
            return 0.0
        return float((c[-1] / c[-60] - 1.0) * 100.0)

    in_bench, us_bench = await asyncio.gather(
        asyncio.to_thread(_bench_ret, "^NSEI"),
        asyncio.to_thread(_bench_ret, "^GSPC"),
    )
    items = await asyncio.to_thread(_batch_scan_sync, clean, in_bench, us_bench, meta_map)
    items.sort(
        key=lambda x: (x["conviction_score"], x["relative_strength_60d"]),
        reverse=True,
    )
    return {
        "market": "WATCHLIST",
        "count": len(items),
        "opportunities": items,
        "generated_at": datetime.now(UTC).isoformat(),
    }


async def compare_symbols(symbols: list[str]) -> dict[str, Any]:
    """Compare 2-10 global equities side by side with Competitor Standing Agent verdicts."""
    from app.services.decision.horizons import currency_symbol_for
    from app.services.research.fundamentals import YahooFundamentalsProvider

    clean = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))[:10]
    if not clean:
        return {"items": [], "winners": {}, "competitor_standing": None, "generated_at": datetime.now(UTC).isoformat()}

    cache_key = tuple(clean)
    now = time.monotonic()
    cached = _COMPARE_CACHE.get(cache_key)
    if cached is not None and (now - cached[0]) < _COMPARE_CACHE_TTL_SECONDS:
        return cached[1]

    fund_provider = YahooFundamentalsProvider()

    # Fetch all OHLCV in ONE single batch call in parallel with cached fundamentals
    batch_task = asyncio.to_thread(_batch_download_closes_and_vol, clean, "1y")

    async def _safe_fund(sym: str) -> Any:
        try:
            return await asyncio.wait_for(fund_provider.get(sym), timeout=10.0)
        except Exception:
            return None

    batch_ohlcv, *fund_objs = await asyncio.gather(
        batch_task,
        *(_safe_fund(s) for s in clean),
    )

    def _build_one(sym: str, fund_obj: Any) -> dict[str, Any]:
        closes, vols = batch_ohlcv.get(sym, (np.array([], dtype=float), np.array([], dtype=float)))

        price = round(float(closes[-1]), 2) if len(closes) >= 1 else None
        prev = float(closes[-2]) if len(closes) >= 2 else (price or 0.0)
        day_chg = round(((price - prev) / max(prev, 1e-9)) * 100.0, 2) if price is not None and prev > 0 else None
        ret_20 = round(((price / float(closes[-21])) - 1.0) * 100.0, 2) if price is not None and len(closes) >= 21 else None
        ret_60 = round(((price / float(closes[-60])) - 1.0) * 100.0, 2) if price is not None and len(closes) >= 60 else None
        ret_1y = round(((price / float(closes[0])) - 1.0) * 100.0, 2) if price is not None and len(closes) >= 60 and float(closes[0]) > 0 else None
        rsi = _compute_rsi14(closes) if len(closes) >= 16 else None
        sma50 = float(np.mean(closes[-50:])) if len(closes) >= 50 else None
        sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else sma50
        above_50 = bool(price is not None and sma50 is not None and price >= sma50)
        above_200 = bool(price is not None and sma200 is not None and price >= sma200)
        trend = "BULLISH" if (above_50 and above_200) else "BEARISH" if (not above_50 and not above_200) else "MIXED"

        # Composite score (0-100) combining momentum, trend, growth, ROE, valuation, leverage
        comp_score = 50.0
        if above_50:
            comp_score += 8.0
        else:
            comp_score -= 6.0
        if above_200:
            comp_score += 10.0
        else:
            comp_score -= 8.0
        if ret_60 is not None:
            comp_score += max(-12.0, min(14.0, ret_60 * 0.45))
        if fund_obj:
            if fund_obj.revenue_growth is not None:
                comp_score += 10.0 if fund_obj.revenue_growth >= 0.12 else (5.0 if fund_obj.revenue_growth >= 0.04 else -8.0)
            if fund_obj.roe is not None:
                comp_score += 8.0 if fund_obj.roe >= 0.15 else (3.0 if fund_obj.roe >= 0.10 else -6.0)
            if fund_obj.pe is not None and fund_obj.pe > 0:
                comp_score += 6.0 if fund_obj.pe <= 25 else (-8.0 if fund_obj.pe >= 55 else 0.0)
            if fund_obj.debt_to_equity is not None and fund_obj.debt_to_equity > 1.5:
                comp_score -= 6.0
        comp_score = round(max(5.0, min(98.0, comp_score)), 1)
        grade = "A+" if comp_score >= 82 else "A" if comp_score >= 70 else "B" if comp_score >= 55 else "C"

        cur_sym = currency_symbol_for(sym, fund_obj.currency if fund_obj else None)
        summary = (fund_obj.business_summary or "")[:240] if fund_obj else ""
        if fund_obj and fund_obj.business_summary and len(fund_obj.business_summary) > 240:
            summary = summary.rsplit(" ", 1)[0].rstrip(",;:") + "..."

        return {
            "symbol": sym,
            "name": (fund_obj.company if fund_obj and fund_obj.company else sym),
            "currency": cur_sym,
            "sector": (fund_obj.sector if fund_obj else None) or "Equities",
            "industry": (fund_obj.industry if fund_obj else None) or "",
            "price": price,
            "day_change_pct": day_chg,
            "ret_20d_pct": ret_20,
            "ret_60d_pct": ret_60,
            "ret_1y_pct": ret_1y,
            "rsi14": rsi,
            "above_sma50": above_50,
            "above_sma200": above_200,
            "trend": trend,
            "market_cap": fund_obj.market_cap if fund_obj else None,
            "pe": round(fund_obj.pe, 2) if (fund_obj and fund_obj.pe is not None) else None,
            "pb": round(fund_obj.pb, 2) if (fund_obj and fund_obj.pb is not None) else None,
            "roe_pct": round(fund_obj.roe * 100.0, 2) if (fund_obj and fund_obj.roe is not None) else None,
            "roce_pct": round(fund_obj.roce * 100.0, 2) if (fund_obj and fund_obj.roce is not None) else None,
            "revenue_growth_pct": round(fund_obj.revenue_growth * 100.0, 2) if (fund_obj and fund_obj.revenue_growth is not None) else None,
            "operating_margin_pct": round(fund_obj.operating_margin * 100.0, 2) if (fund_obj and fund_obj.operating_margin is not None) else None,
            "debt_to_equity": round(fund_obj.debt_to_equity, 2) if (fund_obj and fund_obj.debt_to_equity is not None) else None,
            "free_cash_flow": fund_obj.free_cash_flow if fund_obj else None,
            "dividend_yield_pct": round(fund_obj.dividend_yield * 100.0, 2) if (fund_obj and fund_obj.dividend_yield is not None) else None,
            "composite_score": comp_score,
            "grade": grade,
            "overview": summary,
        }

    items = [_build_one(s, f_obj) for s, f_obj in zip(clean, fund_objs, strict=False)]

    def _best(field: str, *, lower_is_better: bool = False) -> str | None:
        valid = [it for it in items if isinstance(it.get(field), (int, float)) and (it[field] > 0 if lower_is_better else True)]
        if not valid:
            return None
        chosen = min(valid, key=lambda x: x[field]) if lower_is_better else max(valid, key=lambda x: x[field])
        return str(chosen["symbol"])

    winners = {
        "overall": _best("composite_score"),
        "momentum": _best("ret_60d_pct"),
        "growth": _best("revenue_growth_pct"),
        "profitability": _best("roe_pct"),
        "value": _best("pe", lower_is_better=True),
    }
    # Competitor Standing Agent summary for 2-10 stocks
    ranked = sorted(items, key=lambda x: float(x.get("composite_score") or 0.0), reverse=True)
    competitor_standing: dict[str, Any] | None = None
    if len(ranked) >= 2:
        top = ranked[0]
        runner = ranked[1]
        gap = round(float(top["composite_score"]) - float(runner["composite_score"]), 1)
        near_tie = gap <= 4.0
        peer_notes: list[dict[str, Any]] = []
        for idx, it in enumerate(ranked, start=1):
            strengths: list[str] = []
            weaknesses: list[str] = []
            if isinstance(it.get("ret_60d_pct"), (int, float)):
                if it["ret_60d_pct"] >= 5:
                    strengths.append(f"+{it['ret_60d_pct']:.1f}% 60D trend")
                elif it["ret_60d_pct"] <= -3:
                    weaknesses.append(f"{it['ret_60d_pct']:.1f}% 60D pullback")
            if isinstance(it.get("roe_pct"), (int, float)):
                if it["roe_pct"] >= 15:
                    strengths.append(f"{it['roe_pct']:.1f}% ROE")
                elif it["roe_pct"] < 8:
                    weaknesses.append(f"low {it['roe_pct']:.1f}% ROE")
            if isinstance(it.get("revenue_growth_pct"), (int, float)):
                if it["revenue_growth_pct"] >= 12:
                    strengths.append(f"+{it['revenue_growth_pct']:.1f}% sales growth")
                elif it["revenue_growth_pct"] < 3:
                    weaknesses.append(f"slow {it['revenue_growth_pct']:.1f}% sales growth")
            if isinstance(it.get("pe"), (int, float)) and it["pe"] > 0:
                if it["pe"] <= 22:
                    strengths.append(f"reasonable {it['pe']:.1f}x P/E")
                elif it["pe"] >= 45:
                    weaknesses.append(f"rich {it['pe']:.1f}x P/E")
            peer_notes.append(
                {
                    "rank": idx,
                    "symbol": it["symbol"],
                    "name": it["name"],
                    "score": it["composite_score"],
                    "grade": it["grade"],
                    "gap_from_leader": round(float(top["composite_score"]) - float(it["composite_score"]), 1),
                    "strengths": strengths[:3],
                    "weaknesses": weaknesses[:2],
                }
            )
        competitor_standing = {
            "compared_count": len(ranked),
            "winner_symbol": top["symbol"],
            "runner_up_symbol": runner["symbol"],
            "score_gap": gap,
            "near_tie": near_tie,
            "verdict": (
                f"{top['symbol']} and {runner['symbol']} are nearly tied ({top['composite_score']} vs {runner['composite_score']}/100 across {len(ranked)} peers)."
                if near_tie
                else f"{top['symbol']} stands #1 out of {len(ranked)} competitors ({top['composite_score']}/100, Grade {top['grade']}), leading {runner['symbol']} by {gap} pts."
            ),
            "rankings": peer_notes,
        }

    payload = {
        "items": items,
        "winners": winners,
        "competitor_standing": competitor_standing,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    _COMPARE_CACHE[cache_key] = (time.monotonic(), payload)
    if len(_COMPARE_CACHE) > 128:
        oldest = min(_COMPARE_CACHE, key=lambda k: _COMPARE_CACHE[k][0])
        _COMPARE_CACHE.pop(oldest, None)
    return payload


async def check_watchlist_alerts(symbols: list[str]) -> dict[str, Any]:
    """Scan a user's watched symbols for actionable technical, volume, and earnings alerts."""
    from external.yahoo_finance.client import YahooFinanceClient

    from app.services.decision.horizons import currency_symbol_for

    clean = list(dict.fromkeys(s.strip().upper() for s in symbols if s and s.strip()))[:30]
    if not clean:
        return {"count": 0, "alerts": [], "generated_at": datetime.now(UTC).isoformat()}

    yf_client = YahooFinanceClient()

    from concurrent.futures import ThreadPoolExecutor

    def _run_all() -> list[dict[str, Any]]:
        batch_ohlcv = _batch_download_closes_and_vol(clean, period="1y")

        def _scan_one_batched(sym: str) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = []
            closes, vols = batch_ohlcv.get(sym, (np.array([], dtype=float), np.array([], dtype=float)))
            if len(closes) < 30:
                return out
            price = float(closes[-1])
            cur = currency_symbol_for(sym)
            rsi = _compute_rsi14(closes)
            sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else float(np.mean(closes[-50:]))
            high_52 = float(np.max(closes))
            avg_vol20 = float(np.mean(vols[-21:-1])) if len(vols) >= 21 else 0.0
            vol_ratio = float(vols[-1]) / max(avg_vol20, 1.0) if avg_vol20 > 0 else 1.0

            if rsi <= 32.0:
                out.append({
                    "symbol": sym,
                    "type": "RSI_OVERSOLD",
                    "severity": "MEDIUM",
                    "direction": "BULLISH",
                    "title": f"Oversold RSI ({rsi:.1f})",
                    "detail": f"{sym} ({cur}{price:,.2f}) reached oversold territory - watch for mean-reversion bounce.",
                })
            elif rsi >= 72.0:
                out.append({
                    "symbol": sym,
                    "type": "RSI_OVERBOUGHT",
                    "severity": "MEDIUM",
                    "direction": "CAUTION",
                    "title": f"Overbought RSI ({rsi:.1f})",
                    "detail": f"{sym} ({cur}{price:,.2f}) is stretched short term - consider trailing stops.",
                })

            if high_52 > 0 and price >= high_52 * 0.98 and vol_ratio >= 1.3:
                out.append({
                    "symbol": sym,
                    "type": "BREAKOUT_52W",
                    "severity": "HIGH",
                    "direction": "BULLISH",
                    "title": "Near 52-Week High Breakout",
                    "detail": f"{sym} trading within 2% of 52W high ({cur}{high_52:,.2f}) on {vol_ratio:.1f}x average volume.",
                })
            elif len(closes) >= 200 and price < sma200 and float(closes[-2]) >= sma200:
                out.append({
                    "symbol": sym,
                    "type": "BELOW_200DMA",
                    "severity": "HIGH",
                    "direction": "BEARISH",
                    "title": "Crossed Below 200-DMA",
                    "detail": f"{sym} ({cur}{price:,.2f}) just closed below its 200-DMA ({cur}{sma200:,.2f}) - structural breakdown.",
                })
            elif vol_ratio >= 2.2:
                out.append({
                    "symbol": sym,
                    "type": "VOLUME_SPIKE",
                    "severity": "MEDIUM",
                    "direction": "INFO",
                    "title": f"Unusual Volume ({vol_ratio:.1f}x)",
                    "detail": f"{sym} traded {vol_ratio:.1f}x its 20-day average volume - institutional activity detected.",
                })

            try:
                cal = yf_client.fetch_calendar(sym)
                if isinstance(cal, dict):
                    ed = cal.get("Earnings Date")
                    ed_val = ed[0] if isinstance(ed, (list, tuple)) and ed else ed
                    if ed_val is not None:
                        ed_date = ed_val.date() if hasattr(ed_val, "date") else datetime.fromisoformat(str(ed_val)[:10]).date()
                        days = (ed_date - datetime.now(UTC).date()).days
                        if 0 <= days <= 10:
                            out.append({
                                "symbol": sym,
                                "type": "UPCOMING_EARNINGS",
                                "severity": "HIGH",
                                "direction": "CAUTION",
                                "title": f"Earnings in {days}d ({ed_date.isoformat()})",
                                "detail": f"{sym} reports earnings in {days} day(s) - expect heightened gap volatility.",
                            })
            except Exception:
                pass
            return out

        results: list[dict[str, Any]] = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            for batch in pool.map(_scan_one_batched, clean):
                results.extend(batch)
        sev_rank = {"HIGH": 0, "MEDIUM": 1, "INFO": 2}
        results.sort(key=lambda a: (sev_rank.get(a["severity"], 3), a["symbol"]))
        return results

    alerts = await asyncio.to_thread(_run_all)
    return {
        "count": len(alerts),
        "alerts": alerts,
        "generated_at": datetime.now(UTC).isoformat(),
    }

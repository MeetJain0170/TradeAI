"""Market Regime Detector & Daily Multi-Factor Opportunity Scanner (Stage 1)."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

import numpy as np
import yfinance as yf

IN_UNIVERSE = (
    "RELIANCE.NS",
    "TCS.NS",
    "HDFCBANK.NS",
    "INFY.NS",
    "ICICIBANK.NS",
    "SBIN.NS",
    "BHARTIARTL.NS",
    "LT.NS",
    "ITC.NS",
    "BAJFINANCE.NS",
    "AXISBANK.NS",
    "KOTAKBANK.NS",
    "HINDUNILVR.NS",
    "MARUTI.NS",
    "SUNPHARMA.NS",
    "TITAN.NS",
    "WIPRO.NS",
    "ADANIENT.NS",
)

US_UNIVERSE = (
    "NVDA",
    "AAPL",
    "MSFT",
    "AMZN",
    "GOOGL",
    "META",
    "TSLA",
    "AMD",
    "AVGO",
    "NFLX",
    "JPM",
    "V",
    "MA",
    "LLY",
    "ORCL",
    "COST",
    "CRM",
    "PLTR",
)

_CACHE_TTL_SECONDS = 300.0
_REGIME_CACHE: tuple[float, dict[str, Any]] | None = None
_SCAN_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _download_closes_and_vol(symbol: str, period: str = "1y") -> tuple[np.ndarray, np.ndarray]:
    hist = yf.Ticker(symbol).history(period=period, interval="1d", auto_adjust=True)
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


def _compute_regime_sync() -> dict[str, Any]:
    def _index_state(ticker: str, name: str) -> dict[str, Any]:
        closes, _ = _download_closes_and_vol(ticker, "1y")
        if len(closes) < 50:
            return {"symbol": ticker, "name": name, "available": False}
        price = float(closes[-1])
        prev = float(closes[-2]) if len(closes) >= 2 else price
        sma50 = float(np.mean(closes[-50:]))
        sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else sma50
        return {
            "symbol": ticker,
            "name": name,
            "available": True,
            "price": round(price, 2),
            "day_change_pct": round(((price - prev) / max(prev, 1e-9)) * 100.0, 2),
            "above_sma50": price >= sma50,
            "above_sma200": price >= sma200,
            "trend": "BULLISH" if price >= sma200 and price >= sma50 else "BEARISH" if price < sma200 else "MIXED",
        }

    nifty = _index_state("^NSEI", "NIFTY 50")
    sp500 = _index_state("^GSPC", "S&P 500")
    vix_us_c, _ = _download_closes_and_vol("^VIX", "1mo")
    vix_in_c, _ = _download_closes_and_vol("^INDIAVIX", "1mo")
    us_vix = round(float(vix_us_c[-1]), 2) if len(vix_us_c) else None
    in_vix = round(float(vix_in_c[-1]), 2) if len(vix_in_c) else None

    vix_ref = us_vix if us_vix is not None else (in_vix if in_vix is not None else 16.0)
    bull_indices = sum(1 for idx in (nifty, sp500) if idx.get("above_sma200"))

    if vix_ref >= 28 or bull_indices == 0:
        regime = "RISK_OFF"
        risk_mult = 0.5
        guidance = "Elevated volatility or broad downtrend — cut position sizes by 50% and prefer defensive setups."
    elif vix_ref >= 20 or bull_indices == 1:
        regime = "CAUTIOUS"
        risk_mult = 0.75
        guidance = "Mixed market breadth — focus strictly on Grade A relative-strength leaders."
    else:
        regime = "RISK_ON"
        risk_mult = 1.0
        guidance = "Constructive trend & calm volatility — full ATR-based position sizing permitted."

    return {
        "regime": regime,
        "risk_multiplier": risk_mult,
        "guidance": guidance,
        "us_vix": us_vix,
        "india_vix": in_vix,
        "indices": [nifty, sp500],
        "generated_at": datetime.now(UTC).isoformat(),
    }


def _score_symbol_sync(
    symbol: str, bench_ret_60: float
) -> dict[str, Any] | None:
    closes, vols = _download_closes_and_vol(symbol, "1y")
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

    # ATR proxy for R:R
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
        score -= 14
    if price > sma200:
        score += 10
        reasons.append("Above 200-DMA")
    else:
        score -= 10
    if sma20 > sma50:
        score += 8
    if rel_strength > 3.0:
        score += 12
        reasons.append(f"RS +{rel_strength:.1f}% vs Index")
    elif rel_strength < -5.0:
        score -= 10
    if 48 <= rsi <= 68:
        score += 8
        reasons.append(f"Healthy RSI ({rsi:.0f})")
    elif rsi > 76:
        score -= 8
    elif rsi < 32:
        reasons.append(f"Oversold RSI ({rsi:.0f})")
    if vol_ratio >= 1.3 and day_chg_pct > 0:
        score += 6
        reasons.append(f"Volume {vol_ratio:.1f}x")

    score = max(0, min(100, score))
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
        "market": "IN" if is_in else "US",
        "currency": "₹" if is_in else "$",
        "price": round(price, 2),
        "day_change_pct": round(day_chg_pct, 2),
        "ret_20d_pct": round(ret_20, 2),
        "relative_strength_60d": rel_strength,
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


async def get_market_regime() -> dict[str, Any]:
    global _REGIME_CACHE
    now = time.monotonic()
    if _REGIME_CACHE is not None and (now - _REGIME_CACHE[0]) < _CACHE_TTL_SECONDS:
        return _REGIME_CACHE[1]
    data = await asyncio.to_thread(_compute_regime_sync)
    _REGIME_CACHE = (now, data)
    return data


async def scan_opportunities(market: str = "ALL") -> dict[str, Any]:
    key = market.strip().upper()
    if key not in {"IN", "US", "ALL"}:
        key = "ALL"
    now = time.monotonic()
    cached = _SCAN_CACHE.get(key)
    if cached is not None and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    symbols = (
        list(IN_UNIVERSE)
        if key == "IN"
        else list(US_UNIVERSE)
        if key == "US"
        else [*IN_UNIVERSE[:12], *US_UNIVERSE[:12]]
    )

    def _bench_ret(ticker: str) -> float:
        c, _ = _download_closes_and_vol(ticker, "6mo")
        if len(c) < 60:
            return 0.0
        return float((c[-1] / c[-60] - 1.0) * 100.0)

    in_bench, us_bench = await asyncio.gather(
        asyncio.to_thread(_bench_ret, "^NSEI"),
        asyncio.to_thread(_bench_ret, "^GSPC"),
    )

    sem = asyncio.Semaphore(6)

    async def _run_one(sym: str) -> dict[str, Any] | None:
        async with sem:
            bench = in_bench if sym.endswith((".NS", ".BO")) else us_bench
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(_score_symbol_sync, sym, bench),
                    timeout=8.0,
                )
            except Exception:
                return None

    rows = await asyncio.gather(*(_run_one(s) for s in symbols))
    valid = [r for r in rows if r is not None]
    valid.sort(key=lambda x: (-int(x["conviction_score"]), -float(x["relative_strength_60d"])))

    result = {
        "market": key,
        "count": len(valid),
        "opportunities": valid,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    _SCAN_CACHE[key] = (now, result)
    return result

"""Self-Tuning Institutional Quant Execution & Parameter Engine.

Grounded in:
- Almgren & Chriss (2001, Journal of Risk): Optimal Execution & Market Impact Slicing
- Marcos Lopez de Prado (AFML) & Ernest Chan: Hurst Exponent & Volatility-Targeted Sizing
- Kelly (1956) / Edward Thorp (2006): Fractional Quarter-Kelly Position Sizing
- Robert Carver (Systematic Trading): Volatility-Adjusted Forecast & Stop Scaling

Automatically selects optimal execution policy (VWAP / TWAP / SMART_LIMIT / INSTANT),
slice count, VWAP lookback window, ATR stop multiplier, take-profit R:R, and Kelly
position size from live microstructure + optional natural-language prompt overrides.
"""

from __future__ import annotations

import math
import re
from typing import Any


def _compute_hurst(closes: list[float]) -> float:
    """Fast Variance-Ratio / R-S style Hurst exponent proxy on log returns (0..1)."""
    n = len(closes)
    if n < 40:
        return 0.50
    log_rets = [
        math.log(closes[i] / closes[i - 1])
        for i in range(1, n)
        if closes[i] > 0 and closes[i - 1] > 0
    ]
    if len(log_rets) < 35:
        return 0.50

    lags = (2, 5, 10, 20)
    log_lags: list[float] = []
    log_stds: list[float] = []
    for lag in lags:
        if len(log_rets) <= lag * 2:
            continue
        agg = [
            sum(log_rets[i : i + lag])
            for i in range(0, len(log_rets) - lag + 1, lag)
        ]
        if len(agg) < 3:
            continue
        mean_a = sum(agg) / len(agg)
        var_a = sum((x - mean_a) ** 2 for x in agg) / max(len(agg) - 1, 1)
        if var_a > 1e-14:
            log_lags.append(math.log(lag))
            log_stds.append(0.5 * math.log(var_a))

    if len(log_lags) < 2:
        return 0.50
    mx = sum(log_lags) / len(log_lags)
    my = sum(log_stds) / len(log_stds)
    num = sum((x - mx) * (y - my) for x, y in zip(log_lags, log_stds, strict=False))
    den = sum((x - mx) ** 2 for x in log_lags)
    h = num / den if den > 1e-12 else 0.50
    return round(max(0.15, min(0.85, h)), 3)


def select_optimal_quant_parameters(
    *,
    closes: list[float],
    volumes: list[float] | None = None,
    markov_consensus: str = "SIDEWAYS_OR_TRANSITION",
    carver_forecast: float = 0.0,
    user_prompt: str | None = None,
) -> dict[str, Any]:
    """Autonomously select optimal VWAP/TWAP, slices, stops, R:R, and Kelly sizing."""
    n = len(closes)
    price = float(closes[-1]) if n > 0 else 100.0
    rets = [
        (closes[i] - closes[i - 1]) / max(closes[i - 1], 1e-9)
        for i in range(max(1, n - 30), n)
    ]
    daily_vol = (
        math.sqrt(sum(r * r for r in rets) / max(len(rets), 1))
        if rets
        else 0.015
    )
    ann_vol_pct = round(daily_vol * math.sqrt(252.0) * 100.0, 1)

    hurst = _compute_hurst(closes)
    hurst_regime = (
        "PERSISTENT_TREND" if hurst >= 0.56
        else "MEAN_REVERTING" if hurst <= 0.44
        else "RANDOM_WALK"
    )

    # Average Daily Dollar/INR Turnover (ADV) for Almgren-Chriss impact sizing
    adv_notional = 0.0
    if volumes and len(volumes) >= 20:
        adv_vol = sum(float(v) for v in volumes[-20:]) / 20.0
        adv_notional = adv_vol * price

    # 1. Autonomous Almgren-Chriss Execution Algo & Slice Count
    if ann_vol_pct >= 35.0 or (0 < adv_notional < 50_000_000):
        algo = "VWAP"
        slices = 8
        exec_reason = "Elevated volatility / tighter liquidity -> 8-slice VWAP minimizes Almgren-Chriss market impact."
    elif ann_vol_pct >= 22.0:
        algo = "VWAP"
        slices = 5
        exec_reason = "Moderate volatility -> 5-slice U-curve VWAP tracks institutional open/close liquidity."
    elif hurst >= 0.58 and abs(carver_forecast) >= 8.0:
        algo = "TWAP"
        slices = 4
        exec_reason = "Strong persistent trend (Hurst >= 0.58) -> 4-slice TWAP captures momentum without chasing."
    else:
        algo = "SMART_LIMIT"
        slices = 3
        exec_reason = "Calm volatility & deep liquidity -> 3-slice Smart Limit captures bid-ask spread."

    # 2. Autonomous VWAP Lookback Window & ATR Stop / Target R:R
    if hurst_regime == "PERSISTENT_TREND":
        vwap_window = 50
        stop_atr_mult = 2.4
        target_rr = 3.5
    elif hurst_regime == "MEAN_REVERTING":
        vwap_window = 10
        stop_atr_mult = 1.6
        target_rr = 2.0
    else:
        vwap_window = 20
        stop_atr_mult = 2.0
        target_rr = 2.6

    # 3. Quarter-Kelly Volatility-Targeted Position Size (% of equity, capped 1%..12%)
    edge_strength = min(1.0, abs(carver_forecast) / 20.0)
    vol_scalar = 15.0 / max(ann_vol_pct, 10.0)
    kelly_size_pct = round(max(1.5, min(12.0, (2.5 + 7.5 * edge_strength) * vol_scalar)), 1)
    if "BEAR" in markov_consensus.upper():
        kelly_size_pct = round(min(kelly_size_pct, 3.0), 1)

    # 4. Natural-Language Prompt Overrides (user can always steer or override)
    prompt_overrides: list[str] = []
    if user_prompt and user_prompt.strip():
        low = user_prompt.lower()
        if "twap" in low:
            algo = "TWAP"
            prompt_overrides.append("algo=TWAP")
        elif "vwap" in low:
            algo = "VWAP"
            prompt_overrides.append("algo=VWAP")
        elif "smart limit" in low or "passive" in low:
            algo = "SMART_LIMIT"
            prompt_overrides.append("algo=SMART_LIMIT")
        elif "instant" in low or "market order" in low:
            algo = "INSTANT"
            slices = 1
            prompt_overrides.append("algo=INSTANT")

        m_slices = re.search(r"(\d{1,2})\s*[- ]?slice", low)
        if m_slices:
            slices = max(1, min(20, int(m_slices.group(1))))
            prompt_overrides.append(f"slices={slices}")

        if "aggressive" in low:
            kelly_size_pct = round(min(15.0, kelly_size_pct * 1.25), 1)
            target_rr = round(target_rr + 0.5, 1)
            prompt_overrides.append("profile=aggressive")
        elif "conservative" in low or "safe" in low:
            kelly_size_pct = round(max(1.0, kelly_size_pct * 0.65), 1)
            stop_atr_mult = round(max(1.3, stop_atr_mult - 0.3), 1)
            prompt_overrides.append("profile=conservative")

    return {
        "hurst_exponent": hurst,
        "hurst_regime": hurst_regime,
        "annualized_vol_pct": ann_vol_pct,
        "execution_algo": algo,
        "slices": slices,
        "vwap_window_days": vwap_window,
        "stop_atr_multiplier": stop_atr_mult,
        "target_rr_ratio": target_rr,
        "kelly_position_size_pct": kelly_size_pct,
        "prompt_overrides_applied": prompt_overrides,
        "overrideable": True,
        "rationale": exec_reason,
    }

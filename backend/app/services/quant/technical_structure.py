"""Institutional 6-Pillar Orthogonal Technical Analysis Engine.

Grounded in peer-reviewed empirical finance and institutional trading frameworks:
- Pillar 1 (22%): Naked Price Action & Market Structure (Dow, Grimes, Wyckoff CLV)
- Pillar 2 (22%): Multi-Timeframe Weekly Stage Analysis (Weinstein 30W SMA, Shannon MTF)
- Pillar 3 (20%): Volume Conviction & Institutional Footprint (Wyckoff, Bulkowski, Anchored VWAP)
- Pillar 4 (14%): Regime-Aware Momentum & Efficiency (Constance Brown RSI Shift, George-Hwang 52W High, Kaufman ER)
- Pillar 5 (12%): Volatility Contraction & Risk Geometry (Minervini VCP, Exact Invalidation, Zone R:R)
- Pillar 6 (10%): Liquidity & Derivatives Microstructure (Amihud ILLIQ, NSE F&O OI/PCR)
"""

from __future__ import annotations

from typing import Any

import numpy as np


def _safe_float(val: Any, default: float | None = None) -> float | None:
    if isinstance(val, (int, float)) and np.isfinite(val):
        return float(val)
    return default


def _compute_atr14(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray) -> float:
    n = len(closes)
    if n < 2:
        return max(float(highs[-1] - lows[-1]) if n == 1 else 0.0, 1e-6)
    prev_c = closes[:-1]
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(np.abs(highs[1:] - prev_c), np.abs(lows[1:] - prev_c)),
    )
    window = tr[-14:] if len(tr) >= 14 else tr
    return max(float(np.mean(window)), 1e-6)


def _compute_rsi14(closes: np.ndarray) -> float:
    if len(closes) < 15:
        return 50.0
    diffs = np.diff(closes[-30:])
    gains = np.maximum(diffs, 0.0)
    losses = np.maximum(-diffs, 0.0)
    avg_g = float(np.mean(gains[-14:]))
    avg_l = float(np.mean(losses[-14:]))
    if avg_l <= 1e-12:
        return 100.0 if avg_g > 0 else 50.0
    rs = avg_g / avg_l
    return 100.0 - (100.0 / (1.0 + rs))


def _find_swing_pivots(
    highs: np.ndarray, lows: np.ndarray, left: int = 3, right: int = 3
) -> tuple[list[tuple[int, float]], list[tuple[int, float]]]:
    """Causal swing highs and swing lows (confirmed after `right` bars)."""
    n = len(highs)
    swing_highs: list[tuple[int, float]] = []
    swing_lows: list[tuple[int, float]] = []
    if n < left + right + 1:
        return swing_highs, swing_lows
    for i in range(left, n - right):
        h_win = highs[i - left : i + right + 1]
        l_win = lows[i - left : i + right + 1]
        if highs[i] >= float(np.max(h_win)):
            swing_highs.append((i, float(highs[i])))
        if lows[i] <= float(np.min(l_win)):
            swing_lows.append((i, float(lows[i])))
    return swing_highs, swing_lows


def _cluster_zones(
    levels: list[float], atr: float, current_price: float, side: str
) -> list[dict[str, Any]]:
    """Cluster swing pivots into Supply/Demand Zones within +-0.5 ATR."""
    if not levels:
        return []
    tol = max(0.5 * atr, current_price * 0.004)
    sorted_lvls = sorted(levels)
    clusters: list[list[float]] = []
    for lv in sorted_lvls:
        if not clusters or abs(lv - float(np.mean(clusters[-1]))) > tol:
            clusters.append([lv])
        else:
            clusters[-1].append(lv)

    zones: list[dict[str, Any]] = []
    for cl in clusters:
        mid = float(np.mean(cl))
        lo = float(min(cl)) - 0.15 * atr
        hi = float(max(cl)) + 0.15 * atr
        if side == "support" and mid <= current_price * 1.005:
            dist_pct = ((current_price - mid) / max(current_price, 1e-6)) * 100.0
            zones.append(
                {
                    "low": round(max(0.0, lo), 2),
                    "high": round(hi, 2),
                    "mid": round(mid, 2),
                    "touches": len(cl),
                    "distance_pct": round(dist_pct, 2),
                }
            )
        elif side == "resistance" and mid >= current_price * 0.995:
            dist_pct = ((mid - current_price) / max(current_price, 1e-6)) * 100.0
            zones.append(
                {
                    "low": round(max(0.0, lo), 2),
                    "high": round(hi, 2),
                    "mid": round(mid, 2),
                    "touches": len(cl),
                    "distance_pct": round(dist_pct, 2),
                }
            )

    if side == "support":
        zones.sort(key=lambda z: z["mid"], reverse=True)
    else:
        zones.sort(key=lambda z: z["mid"])
    return zones[:3]


def analyze_technical_structure(
    *,
    price: float,
    highs: list[float],
    lows: list[float],
    closes: list[float],
    volumes: list[float],
    indicators: dict[str, Any] | None = None,
    derivatives: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the full 6-pillar institutional technical analysis in <10ms."""
    ind = indicators or {}
    deriv = derivatives or {}

    c = np.asarray(closes, dtype=float)
    h = np.asarray(highs, dtype=float) if len(highs) == len(closes) else c.copy()
    lo_arr = np.asarray(lows, dtype=float) if len(lows) == len(closes) else c.copy()
    v = (
        np.asarray(volumes, dtype=float)
        if len(volumes) == len(closes)
        else np.ones_like(c)
    )
    n = len(c)
    p = float(price)

    atr14 = _safe_float(ind.get("atr_14") or ind.get("ATR14")) or _compute_atr14(h, lo_arr, c)
    atr14 = max(atr14, p * 0.002, 1e-6)

    signals: list[str] = []
    risks: list[str] = []

    # =========================================================================
    # PILLAR 1 (22%): Naked Price Action & Market Structure (Dow, Grimes, CLV)
    # =========================================================================
    sh, sl = _find_swing_pivots(h[-120:], lo_arr[-120:], left=3, right=3)
    structure_label = "RANGE_CONSOLIDATION"
    p1_score = 0.0

    if len(sh) >= 2 and len(sl) >= 2:
        hh = sh[-1][1] > sh[-2][1] * 1.002
        hl = sl[-1][1] > sl[-2][1] * 1.002
        lh = sh[-1][1] < sh[-2][1] * 0.998
        ll = sl[-1][1] < sl[-2][1] * 0.998
        if hh and hl:
            structure_label = "UPTREND_HH_HL"
            p1_score += 0.65
            signals.append("Market Structure: Higher Highs & Higher Lows (Dow Uptrend)")
        elif lh and ll:
            structure_label = "DOWNTREND_LH_LL"
            p1_score -= 0.65
            risks.append("Market Structure: Lower Highs & Lower Lows (Dow Downtrend)")
        elif p > sh[-1][1]:
            structure_label = "BOS_BULLISH"
            p1_score += 0.75
            signals.append(f"Bullish Break of Structure above {sh[-1][1]:,.2f}")
        elif p < sl[-1][1]:
            structure_label = "BOS_BEARISH"
            p1_score -= 0.75
            risks.append(f"Bearish Break of Structure below {sl[-1][1]:,.2f}")
    elif n >= 20:
        if p > float(np.mean(c[-20:])) * 1.01:
            structure_label = "UPTREND_HH_HL"
            p1_score += 0.35
        elif p < float(np.mean(c[-20:])) * 0.99:
            structure_label = "DOWNTREND_LH_LL"
            p1_score -= 0.35

    support_zones = _cluster_zones([x[1] for x in sl], atr14, p, "support")
    resistance_zones = _cluster_zones([x[1] for x in sh], atr14, p, "resistance")
    if not support_zones and n >= 10:
        sup_min = float(np.min(lo_arr[-20:]))
        support_zones = [
            {
                "low": round(max(0.0, sup_min - 0.15 * atr14), 2),
                "high": round(sup_min + 0.15 * atr14, 2),
                "mid": round(sup_min, 2),
                "touches": 1,
                "distance_pct": round(((p - sup_min) / max(p, 1e-6)) * 100.0, 2),
            }
        ]
    if not resistance_zones and n >= 10:
        res_max = float(np.max(h[-20:]))
        resistance_zones = [
            {
                "low": round(max(0.0, res_max - 0.15 * atr14), 2),
                "high": round(res_max + 0.15 * atr14, 2),
                "mid": round(res_max, 2),
                "touches": 1,
                "distance_pct": round(((res_max - p) / max(p, 1e-6)) * 100.0, 2),
            }
        ]

    # Candlestick Battle Psychology: 3-bar Close Location Value (CLV)
    k = min(3, n)
    bar_ranges = np.maximum(h[-k:] - lo_arr[-k:], 1e-6)
    clv_3d = float(np.mean(((c[-k:] - lo_arr[-k:]) - (h[-k:] - c[-k:])) / bar_ranges))
    if clv_3d >= 0.45:
        p1_score += 0.25
        signals.append(f"Strong buyer close control (3D CLV {clv_3d:+.2f})")
    elif clv_3d <= -0.45:
        p1_score -= 0.25
        risks.append(f"Sellers dominating closes (3D CLV {clv_3d:+.2f})")

    p1_score = float(np.clip(p1_score, -1.0, 1.0))

    # =========================================================================
    # PILLAR 2 (22%): Multi-Timeframe Weekly Weinstein Stage (30W SMA) + Shannon MTF
    # =========================================================================
    # Resample daily closes to weekly (5-bar blocks) with zero extra API calls
    w_blocks = n // 5
    weinstein_stage = "STAGE_1_BASE"
    mtf_alignment = "NEUTRAL"
    p2_score = 0.0
    sma30w: float | None = None

    if w_blocks >= 12:
        w_closes = np.array([c[i * 5 + 4] for i in range(w_blocks)], dtype=float)
        if n % 5 != 0:
            w_closes = np.append(w_closes, c[-1])
        win_w = min(30, len(w_closes))
        sma30w = float(np.mean(w_closes[-win_w:]))
        prev_win = w_closes[max(0, len(w_closes) - win_w - 4) : max(1, len(w_closes) - 4)]
        sma30w_prev = float(np.mean(prev_win)) if len(prev_win) > 0 else sma30w
        slope_pct = ((sma30w - sma30w_prev) / max(sma30w_prev, 1e-6)) * 100.0

        if p > sma30w and slope_pct > 0.4:
            weinstein_stage = "STAGE_2_MARKUP"
            p2_score = 0.85
            signals.append(f"Weekly Weinstein Stage 2 Markup (above rising {win_w}W SMA {sma30w:,.2f})")
        elif p < sma30w and slope_pct < -0.4:
            weinstein_stage = "STAGE_4_MARKDOWN"
            p2_score = -0.85
            risks.append(f"Weekly Weinstein Stage 4 Markdown (below falling {win_w}W SMA {sma30w:,.2f})")
        elif p >= sma30w:
            weinstein_stage = "STAGE_3_DISTRIBUTION" if slope_pct <= 0.1 else "STAGE_1_BASE"
            p2_score = 0.15 if weinstein_stage == "STAGE_1_BASE" else -0.15
        else:
            weinstein_stage = "STAGE_1_BASE"
            p2_score = -0.10
    else:
        # Fallback to Daily 50/200 alignment if history < 60 bars
        ma50 = _safe_float(ind.get("sma_50") or ind.get("SMA50"))
        if ma50 is not None:
            weinstein_stage = "STAGE_2_MARKUP" if p > ma50 else "STAGE_4_MARKDOWN"
            p2_score = 0.50 if p > ma50 else -0.50

    # Brian Shannon MTF Alignment Gate
    daily_bull = structure_label in ("UPTREND_HH_HL", "BOS_BULLISH")
    daily_bear = structure_label in ("DOWNTREND_LH_LL", "BOS_BEARISH")
    mtf_conflict_cap = False
    if weinstein_stage == "STAGE_2_MARKUP" and daily_bull:
        mtf_alignment = "ALIGNED_BULL"
        p2_score = min(1.0, p2_score + 0.15)
    elif weinstein_stage == "STAGE_2_MARKUP" and not daily_bull:
        mtf_alignment = "PULLBACK_IN_UPTREND"
        signals.append("MTF Alignment: Weekly Stage 2 uptrend with daily pullback setup")
    elif weinstein_stage == "STAGE_4_MARKDOWN" and daily_bull:
        mtf_alignment = "COUNTER_TREND_TRAP"
        mtf_conflict_cap = True
        risks.append("MTF Conflict: Daily bounce fighting Weekly Stage 4 downtrend")
    elif weinstein_stage == "STAGE_4_MARKDOWN" and daily_bear:
        mtf_alignment = "ALIGNED_BEAR"
        p2_score = max(-1.0, p2_score - 0.15)

    p2_score = float(np.clip(p2_score, -1.0, 1.0))

    # =========================================================================
    # PILLAR 3 (20%): Volume Conviction, Wyckoff Effort/Result & Anchored VWAP
    # =========================================================================
    p3_score = 0.0
    vol_valid = bool(np.sum(v[-20:]) > 0) if n >= 5 else False
    rvol = 1.0
    obv_trend = "NEUTRAL"
    avwap_52w_high: float | None = None
    avwap_52w_low: float | None = None

    if vol_valid and n >= 20:
        avg_v20 = max(float(np.mean(v[-20:])), 1e-6)
        rvol = float(v[-1] / avg_v20)
        rvol_5d = float(np.mean(v[-5:]) / avg_v20)

        # Up-volume vs Down-volume balance over last 10 sessions
        c_diff10 = np.diff(c[-11:])
        v10 = v[-10:]
        up_vol = float(np.sum(v10[c_diff10 >= 0]))
        dn_vol = float(np.sum(v10[c_diff10 < 0]))
        vol_ratio = up_vol / max(dn_vol, 1.0)
        if vol_ratio >= 1.35:
            p3_score += 0.35
            signals.append(f"Accumulation volume edge ({vol_ratio:.2f}x up/down volume)")
        elif vol_ratio <= 0.72:
            p3_score -= 0.35
            risks.append(f"Distribution volume pressure ({vol_ratio:.2f}x up/down volume)")

        # Bulkowski Low-Volume Breakout Trap check
        if structure_label == "BOS_BULLISH" and rvol < 1.2 and rvol_5d < 1.15:
            p3_score -= 0.30
            risks.append(f"Low-volume breakout trap risk (RVOL {rvol:.2f}x < 1.2x)")
        elif structure_label == "BOS_BULLISH" and rvol >= 1.3:
            p3_score += 0.30
            signals.append(f"Breakout confirmed by institutional volume (RVOL {rvol:.2f}x)")

        # OBV trend
        obv_steps = np.sign(np.diff(c[-30:])) * v[-29:] if n >= 30 else np.sign(np.diff(c)) * v[1:]
        obv_series = np.cumsum(obv_steps)
        if len(obv_series) >= 10:
            if obv_series[-1] > float(np.mean(obv_series[-10:])) * 1.02:
                obv_trend = "RISING"
                p3_score += 0.15
            elif obv_series[-1] < float(np.mean(obv_series[-10:])) * 0.98:
                obv_trend = "FALLING"
                p3_score -= 0.15

        # Brian Shannon Anchored VWAPs (from 52W High and 52W Low)
        lookback = min(252, n)
        h_win = h[-lookback:]
        l_win = lo_arr[-lookback:]
        c_win = c[-lookback:]
        v_win = v[-lookback:]
        tp = (h_win + l_win + c_win) / 3.0

        idx_hi = int(np.argmax(h_win))
        idx_lo = int(np.argmin(l_win))
        if np.sum(v_win[idx_hi:]) > 0:
            avwap_52w_high = float(np.sum(tp[idx_hi:] * v_win[idx_hi:]) / np.sum(v_win[idx_hi:]))
        if np.sum(v_win[idx_lo:]) > 0:
            avwap_52w_low = float(np.sum(tp[idx_lo:] * v_win[idx_lo:]) / np.sum(v_win[idx_lo:]))

        if avwap_52w_low is not None:
            if p >= avwap_52w_low:
                p3_score += 0.25
                signals.append(f"Above Anchored VWAP from 52W low ({avwap_52w_low:,.2f})")
            else:
                p3_score -= 0.25
        if avwap_52w_high is not None:
            if p >= avwap_52w_high:
                p3_score += 0.20
                signals.append(f"Reclaimed Anchored VWAP from 52W high ({avwap_52w_high:,.2f})")
            elif p < avwap_52w_high * 0.97:
                p3_score -= 0.15

    p3_score = float(np.clip(p3_score, -1.0, 1.0))

    # =========================================================================
    # PILLAR 4 (14%): Regime-Aware Momentum (Constance Brown RSI, 52W High, KER)
    # =========================================================================
    rsi = _safe_float(ind.get("rsi_14") or ind.get("RSI14")) or _compute_rsi14(c)
    p4_score = 0.0
    rsi_regime_note = "Neutral momentum"

    # Constance Brown RSI Range Shift
    if weinstein_stage == "STAGE_2_MARKUP" or structure_label in ("UPTREND_HH_HL", "BOS_BULLISH"):
        if 40.0 <= rsi <= 52.0:
            p4_score += 0.45
            rsi_regime_note = f"Bull-regime RSI support zone ({rsi:.1f} in 40-52)"
            signals.append(rsi_regime_note)
        elif 52.0 < rsi <= 82.0:
            p4_score += 0.35
            rsi_regime_note = f"Healthy bull-regime RSI momentum ({rsi:.1f})"
        elif rsi > 82.0:
            p4_score -= 0.10
            rsi_regime_note = f"Extended RSI ({rsi:.1f} > 82) - short-term chase risk"
            risks.append(rsi_regime_note)
        else:
            p4_score -= 0.20
            rsi_regime_note = f"RSI broke below bull support floor ({rsi:.1f} < 40)"
    elif weinstein_stage == "STAGE_4_MARKDOWN" or structure_label in ("DOWNTREND_LH_LL", "BOS_BEARISH"):
        if 50.0 <= rsi <= 62.0:
            p4_score -= 0.45
            rsi_regime_note = f"Bear-regime RSI resistance ceiling ({rsi:.1f} in 50-62)"
            risks.append(rsi_regime_note)
        elif rsi < 30.0:
            p4_score += 0.10
            rsi_regime_note = f"Deeply oversold in downtrend ({rsi:.1f})"
        else:
            p4_score -= 0.25
            rsi_regime_note = f"Bear-regime RSI ({rsi:.1f})"
    else:
        if rsi <= 32.0:
            p4_score += 0.30
            rsi_regime_note = f"Range oversold RSI ({rsi:.1f})"
        elif rsi >= 68.0:
            p4_score -= 0.30
            rsi_regime_note = f"Range overbought RSI ({rsi:.1f})"

    # George & Hwang (2004) 52-Week High Proximity
    hi_52w = float(np.max(h[-min(252, n) :])) if n > 0 else p
    pct_from_52w_high = ((p - hi_52w) / max(hi_52w, 1e-6)) * 100.0
    if pct_from_52w_high >= -12.0:
        p4_score += 0.35
        signals.append(f"Near 52W High anchor ({pct_from_52w_high:+.1f}% from peak)")
    elif pct_from_52w_high <= -35.0:
        p4_score -= 0.30
        risks.append(f"Heavy overhead supply ({pct_from_52w_high:.1f}% below 52W high)")

    # Perry Kaufman Efficiency Ratio (20-day)
    ker = 0.35
    if n >= 21:
        net_move = abs(c[-1] - c[-21])
        sum_moves = float(np.sum(np.abs(np.diff(c[-21:]))))
        ker = float(net_move / max(sum_moves, 1e-6))
    if ker < 0.20:
        p4_score *= 0.70
        risks.append(f"Choppy price action (Kaufman Efficiency Ratio {ker:.2f} < 0.20)")

    p4_score = float(np.clip(p4_score, -1.0, 1.0))

    # =========================================================================
    # PILLAR 5 (12%): Minervini VCP Coil & Exact Structural Risk Geometry
    # =========================================================================
    p5_score = 0.0
    vcp_coil = False
    if n >= 50:
        atr10 = _compute_atr14(h[-11:], lo_arr[-11:], c[-11:])
        atr50 = _compute_atr14(h[-51:], lo_arr[-51:], c[-51:])
        rng10 = float(np.max(h[-10:]) - np.min(lo_arr[-10:])) / max(p, 1e-6)
        rng30 = float(np.max(h[-30:-10]) - np.min(lo_arr[-30:-10])) / max(p, 1e-6)
        vol_dry = (float(np.mean(v[-5:])) / max(float(np.mean(v[-20:])), 1e-6)) < 0.90 if vol_valid else True
        if atr10 < atr50 * 0.82 and rng10 < rng30 * 0.78 and vol_dry:
            vcp_coil = True
            p5_score += 0.55 if weinstein_stage != "STAGE_4_MARKDOWN" else 0.10
            signals.append("Minervini VCP Coil: Tightening volatility + drying volume before move")

    # Exact Structural Invalidation Price & Zone-to-Zone R:R
    nearest_sup = support_zones[0]["low"] if support_zones else p - 1.8 * atr14
    nearest_res = resistance_zones[0]["mid"] if resistance_zones else p + 2.5 * atr14
    invalidation_price = round(max(0.01, nearest_sup - 0.5 * atr14), 2)
    stop_dist = max(p - invalidation_price, 0.5 * atr14)
    stop_dist_atr = round(stop_dist / atr14, 2)
    upside_to_res = max(nearest_res - p, 0.0)
    zone_rr = round(upside_to_res / max(stop_dist, 1e-6), 2)

    if zone_rr >= 2.0:
        p5_score += 0.35
    elif zone_rr < 1.15 and upside_to_res > 0:
        p5_score -= 0.25
        risks.append(f"Tight overhead resistance (Zone R:R {zone_rr:.2f}x < 1.2x)")

    p5_score = float(np.clip(p5_score, -1.0, 1.0))

    # =========================================================================
    # PILLAR 6 (10%): Liquidity (Amihud ILLIQ) & Derivatives Microstructure
    # =========================================================================
    p6_score = 0.0
    amihud_illiq_flag = False
    if vol_valid and n >= 20:
        rets20 = np.abs(np.diff(c[-21:]) / np.maximum(c[-21:-1], 1e-6))
        dollar_vol20 = np.maximum(c[-20:] * v[-20:], 1.0)
        # Amihud ILLIQ scaled per 1M currency turnover
        illiq = float(np.mean(rets20 / (dollar_vol20 / 1e6)))
        if illiq > 0.25:
            amihud_illiq_flag = True
            p6_score -= 0.35
            risks.append("Thin liquidity (elevated Amihud price-impact risk)")

    if deriv.get("status") == "AVAILABLE" and deriv.get("bias"):
        bias = str(deriv["bias"]).upper()
        signals.append(f"Derivatives bias: {bias}")
        if "BULL" in bias:
            p6_score += 0.65
        elif "BEAR" in bias:
            p6_score -= 0.65
    elif isinstance(deriv.get("pcr"), (int, float)):
        pcr_val = float(deriv["pcr"])
        signals.append(f"Options PCR: {pcr_val:.2f}")
        if pcr_val < 0.65:
            p6_score += 0.40
        elif pcr_val > 1.35:
            p6_score -= 0.40

    p6_score = float(np.clip(p6_score, -1.0, 1.0))

    # =========================================================================
    # ORTHOGONAL COMPOSITE + MTF CONFLICT GATE
    # =========================================================================
    weights = {
        "market_structure": 0.22,
        "mtf_stage": 0.22,
        "volume_avwap": 0.20,
        "regime_momentum": 0.14,
        "vcp_risk_geometry": 0.12,
        "liquidity_derivatives": 0.10,
    }
    composite = (
        weights["market_structure"] * p1_score
        + weights["mtf_stage"] * p2_score
        + weights["volume_avwap"] * p3_score
        + weights["regime_momentum"] * p4_score
        + weights["vcp_risk_geometry"] * p5_score
        + weights["liquidity_derivatives"] * p6_score
    )

    # MTF Conflict Gate: never emit strong BULLISH when Weekly is Stage 4 Markdown
    if mtf_conflict_cap and composite > 0.12:
        composite = 0.12

    composite = round(float(np.clip(composite, -1.0, 1.0)), 4)

    return {
        "composite_score": composite,
        "pillar_scores": {
            "market_structure": round(p1_score, 3),
            "mtf_stage": round(p2_score, 3),
            "volume_avwap": round(p3_score, 3),
            "regime_momentum": round(p4_score, 3),
            "vcp_risk_geometry": round(p5_score, 3),
            "liquidity_derivatives": round(p6_score, 3),
        },
        "market_structure": structure_label,
        "weinstein_stage": weinstein_stage,
        "mtf_alignment": mtf_alignment,
        "sma_30w": round(sma30w, 2) if sma30w is not None else None,
        "support_zones": support_zones,
        "resistance_zones": resistance_zones,
        "clv_3d": round(clv_3d, 3),
        "rvol": round(rvol, 2),
        "obv_trend": obv_trend,
        "anchored_vwap_52w_high": round(avwap_52w_high, 2) if avwap_52w_high is not None else None,
        "anchored_vwap_52w_low": round(avwap_52w_low, 2) if avwap_52w_low is not None else None,
        "rsi": round(rsi, 2),
        "rsi_regime_interpretation": rsi_regime_note,
        "pct_from_52w_high": round(pct_from_52w_high, 2),
        "kaufman_er": round(ker, 3),
        "vcp_coil": vcp_coil,
        "atr14": round(atr14, 2),
        "invalidation_price": invalidation_price,
        "stop_distance_atr": stop_dist_atr,
        "zone_rr_ratio": zone_rr,
        "amihud_illiq_flag": amihud_illiq_flag,
        "signals": signals[:10],
        "risks": risks[:5],
    }

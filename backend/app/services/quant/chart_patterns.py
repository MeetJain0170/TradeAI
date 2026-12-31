"""Institutional Quantitative Chartist Engine (Classical Geometry + Candlesticks + Traps).

Grounded in:
- Lo, Mamaysky & Wang (2000, Journal of Finance): Nadaraya-Watson Gaussian Kernel Extrema
- Savin, Weller & Zvingelis (2007): Algorithmic Head & Shoulders + Neckline Confirmation
- Leigh, Purvis & Ragusa (2002): Quantitative Bull Flag Template Matching
- Caginalp & Laurent (1998) & Marshall, Young & Rose (2006): Context-Gated Candlesticks
- Thomas Bulkowski (Encyclopedia of Chart Patterns): Empirical Failure Rates, Throwbacks & Measured Moves
- William O'Neil (Cup & Handle), Nicolas Darvas (Darvas Box), John Bollinger (Squeeze / W-Bottoms)
- Peter Brandt & Al Brooks (Failed Breakouts, Bear/Bull Traps, Breakaway Gaps)
"""

from __future__ import annotations

from typing import Any

import numpy as np


# Empirical Bulkowski base failure rates (approximate % failing to reach +5% after breakout)
BULKOWSKI_FAILURE_RATES: dict[str, int] = {
    "Head & Shoulders Top": 7,
    "Inverse Head & Shoulders": 5,
    "Double Bottom (W)": 11,
    "Double Top (M)": 17,
    "Cup & Handle": 12,
    "Ascending Triangle": 13,
    "Descending Triangle": 16,
    "Symmetrical Triangle": 17,
    "Darvas Box / Rectangle": 10,
    "Bull Flag": 14,
    "Bear Flag": 15,
    "Bear Trap (Failed Breakdown)": 9,
    "Bull Trap (Failed Breakout)": 11,
}


def _kernel_smooth(series: np.ndarray, bandwidth: float = 2.2) -> np.ndarray:
    """Nadaraya-Watson Gaussian kernel regression smoother (Lo, Mamaysky & Wang 2000)."""
    n = len(series)
    if n < 5:
        return series.copy()
    idx = np.arange(n, dtype=float)
    diff = idx[:, None] - idx[None, :]
    w = np.exp(-0.5 * (diff / max(bandwidth, 0.5)) ** 2)
    w /= np.sum(w, axis=1, keepdims=True)
    return w @ series


def _extract_kernel_extrema(smoothed: np.ndarray) -> list[tuple[int, float, str]]:
    """Return alternating local maxima ('H') and minima ('L') from smoothed series."""
    n = len(smoothed)
    if n < 5:
        return []
    raw: list[tuple[int, float, str]] = []
    for i in range(1, n - 1):
        if smoothed[i] > smoothed[i - 1] and smoothed[i] >= smoothed[i + 1]:
            raw.append((i, float(smoothed[i]), "H"))
        elif smoothed[i] < smoothed[i - 1] and smoothed[i] <= smoothed[i + 1]:
            raw.append((i, float(smoothed[i]), "L"))

    # Enforce strict alternation (keep higher H or lower L when consecutive same-type)
    clean: list[tuple[int, float, str]] = []
    for pt in raw:
        if not clean:
            clean.append(pt)
        elif clean[-1][2] == pt[2]:
            if (pt[2] == "H" and pt[1] > clean[-1][1]) or (pt[2] == "L" and pt[1] < clean[-1][1]):
                clean[-1] = pt
        else:
            clean.append(pt)
    return clean


def _compute_atr14(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray) -> float:
    if len(closes) < 2:
        return max(float(highs[-1] - lows[-1]) if len(closes) == 1 else 1e-6, 1e-6)
    tr = np.maximum(
        highs[1:] - lows[1:],
        np.maximum(np.abs(highs[1:] - closes[:-1]), np.abs(lows[1:] - closes[:-1])),
    )
    return max(float(np.mean(tr[-14:])), 1e-6)


def _pattern_record(
    *,
    name: str,
    bias: str,
    status: str,
    trigger_price: float,
    measured_move_target: float,
    invalidation_price: float,
    volume_confirmed: bool,
    playbook_tag: str,
) -> dict[str, Any]:
    return {
        "name": name,
        "bias": bias,
        "status": status,
        "trigger_price": round(float(trigger_price), 2),
        "measured_move_target": round(float(measured_move_target), 2),
        "invalidation_price": round(float(invalidation_price), 2),
        "volume_confirmed": bool(volume_confirmed),
        "bulkowski_failure_rate_pct": BULKOWSKI_FAILURE_RATES.get(name, 18),
        "playbook_tag": playbook_tag,
    }


def analyze_chart_patterns(
    *,
    price: float,
    bars: list[dict[str, Any]],
    indicators: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run full institutional chart pattern, context-gated candlestick, squeeze & trap analysis."""
    ind = indicators or {}
    p = float(price)

    if len(bars) < 5:
        return {
            "score": 0.0,
            "detected_patterns": [],
            "macro_patterns": [],
            "candlestick_patterns": [],
            "playbook_tags": [],
            "signals": [],
            "risks": [],
            "selected_indicators": [],
            "squeeze_active": False,
            "primary_pattern": None,
        }

    opens = np.array([float(b.get("open", b["close"])) for b in bars], dtype=float)
    highs = np.array([float(b.get("high", b["close"])) for b in bars], dtype=float)
    lows = np.array([float(b.get("low", b["close"])) for b in bars], dtype=float)
    closes = np.array([float(b["close"]) for b in bars], dtype=float)
    volumes = np.array([float(b.get("volume", 0.0) or 0.0) for b in bars], dtype=float)
    n = len(closes)

    atr14 = _compute_atr14(highs, lows, closes)
    vol_valid = bool(np.sum(volumes[-20:]) > 0) if n >= 20 else False
    avg_vol20 = max(float(np.mean(volumes[-20:])), 1e-6) if vol_valid else 1.0
    rvol = float(volumes[-1] / avg_vol20) if vol_valid else 1.0
    vol_confirmed = (not vol_valid) or (rvol >= 1.25)

    macro_patterns: list[dict[str, Any]] = []
    candlestick_patterns: list[str] = []
    playbook_tags: list[str] = []
    signals: list[str] = []
    risks: list[str] = []
    selected_indicators: list[str] = []

    # =========================================================================
    # 1. LO-MAMAYSKY-WANG KERNEL REGRESSION EXTREMA (last 120 bars)
    # =========================================================================
    win_c = closes[-120:]
    win_h = highs[-120:]
    win_l = lows[-120:]
    smoothed = _kernel_smooth(win_c, bandwidth=2.2)
    extrema = _extract_kernel_extrema(smoothed)

    # 1A. Head & Shoulders Top / Inverse Head & Shoulders (5-point extrema)
    if len(extrema) >= 5:
        e1, e2, e3, e4, e5 = extrema[-5:]
        # Classic H&S Top: H - L - H - L - H
        if e1[2] == "H" and e2[2] == "L" and e3[2] == "H" and e4[2] == "L" and e5[2] == "H":
            ls, head, rs = e1[1], e3[1], e5[1]
            nl = (e2[1] + e4[1]) / 2.0
            shoulder_sym = abs(ls - rs) / max(head, 1e-6) <= 0.05
            if head > ls * 1.025 and head > rs * 1.025 and shoulder_sym and head > nl * 1.03:
                height = head - nl
                status = "CONFIRMED_BREAKOUT" if p < nl else "FORMING"
                macro_patterns.append(
                    _pattern_record(
                        name="Head & Shoulders Top",
                        bias="BEARISH",
                        status=status,
                        trigger_price=nl,
                        measured_move_target=max(0.01, nl - height),
                        invalidation_price=rs + 0.5 * atr14,
                        volume_confirmed=vol_confirmed,
                        playbook_tag="head_and_shoulders",
                    )
                )
        # Inverse H&S: L - H - L - H - L
        elif e1[2] == "L" and e2[2] == "H" and e3[2] == "L" and e4[2] == "H" and e5[2] == "L":
            ls, head, rs = e1[1], e3[1], e5[1]
            nl = (e2[1] + e4[1]) / 2.0
            shoulder_sym = abs(ls - rs) / max(nl, 1e-6) <= 0.05
            if head < ls * 0.975 and head < rs * 0.975 and shoulder_sym and nl > head * 1.03:
                height = nl - head
                status = "CONFIRMED_BREAKOUT" if p > nl else "FORMING"
                macro_patterns.append(
                    _pattern_record(
                        name="Inverse Head & Shoulders",
                        bias="BULLISH",
                        status=status,
                        trigger_price=nl,
                        measured_move_target=nl + height,
                        invalidation_price=max(0.01, rs - 0.5 * atr14),
                        volume_confirmed=vol_confirmed,
                        playbook_tag="inverse_head_and_shoulders",
                    )
                )

    # 1B. Double Bottom (W) & Double Top (M) (3-point extrema)
    if len(extrema) >= 3:
        a, b, d = extrema[-3:]
        # Double Bottom: L - H - L
        if a[2] == "L" and b[2] == "H" and d[2] == "L" and (d[0] - a[0]) >= 8:
            trough_diff = abs(a[1] - d[1]) / max(a[1], 1e-6)
            depth = (b[1] - min(a[1], d[1])) / max(b[1], 1e-6)
            if trough_diff <= 0.035 and depth >= 0.04:
                nl = b[1]
                height = nl - min(a[1], d[1])
                status = (
                    "CONFIRMED_BREAKOUT"
                    if p > nl
                    else "THROWBACK_RETEST"
                    if abs(p - nl) / max(nl, 1e-6) <= 0.012
                    else "FORMING"
                )
                macro_patterns.append(
                    _pattern_record(
                        name="Double Bottom (W)",
                        bias="BULLISH",
                        status=status,
                        trigger_price=nl,
                        measured_move_target=nl + height,
                        invalidation_price=max(0.01, min(a[1], d[1]) - 0.5 * atr14),
                        volume_confirmed=vol_confirmed,
                        playbook_tag="double_bottom",
                    )
                )
        # Double Top: H - L - H
        elif a[2] == "H" and b[2] == "L" and d[2] == "H" and (d[0] - a[0]) >= 8:
            peak_diff = abs(a[1] - d[1]) / max(a[1], 1e-6)
            depth = (max(a[1], d[1]) - b[1]) / max(max(a[1], d[1]), 1e-6)
            if peak_diff <= 0.035 and depth >= 0.04:
                nl = b[1]
                height = max(a[1], d[1]) - nl
                status = "CONFIRMED_BREAKOUT" if p < nl else "FORMING"
                macro_patterns.append(
                    _pattern_record(
                        name="Double Top (M)",
                        bias="BEARISH",
                        status=status,
                        trigger_price=nl,
                        measured_move_target=max(0.01, nl - height),
                        invalidation_price=max(a[1], d[1]) + 0.5 * atr14,
                        volume_confirmed=vol_confirmed,
                        playbook_tag="double_top",
                    )
                )

    # 1C. Bull Flag & Bear Flag (Leigh, Purvis & Ragusa 2002)
    if n >= 22:
        pole_ret = (closes[-9] - closes[-19]) / max(closes[-19], 1e-6)
        flag_hi = float(np.max(highs[-9:]))
        flag_lo = float(np.min(lows[-9:]))
        flag_rng = (flag_hi - flag_lo) / max(closes[-9], 1e-6)
        vol_contract = (
            (float(np.mean(volumes[-8:])) < float(np.mean(volumes[-19:-9])) * 0.92)
            if vol_valid
            else True
        )
        if pole_ret >= 0.08 and flag_rng <= 0.075 and closes[-1] >= closes[-9] * 0.94 and vol_contract:
            pole_h = closes[-9] - closes[-19]
            status = "CONFIRMED_BREAKOUT" if p >= flag_hi * 0.995 else "FORMING"
            macro_patterns.append(
                _pattern_record(
                    name="Bull Flag",
                    bias="BULLISH",
                    status=status,
                    trigger_price=flag_hi,
                    measured_move_target=flag_hi + pole_h,
                    invalidation_price=max(0.01, flag_lo - 0.4 * atr14),
                    volume_confirmed=vol_confirmed,
                    playbook_tag="bull_flag",
                )
            )
        elif pole_ret <= -0.08 and flag_rng <= 0.075 and closes[-1] <= closes[-9] * 1.06 and vol_contract:
            pole_h = closes[-19] - closes[-9]
            status = "CONFIRMED_BREAKOUT" if p <= flag_lo * 1.005 else "FORMING"
            macro_patterns.append(
                _pattern_record(
                    name="Bear Flag",
                    bias="BEARISH",
                    status=status,
                    trigger_price=flag_lo,
                    measured_move_target=max(0.01, flag_lo - pole_h),
                    invalidation_price=flag_hi + 0.4 * atr14,
                    volume_confirmed=vol_confirmed,
                    playbook_tag="bear_flag",
                )
            )

    # 1D. Darvas Box / Horizontal Rectangle (20-35 bars)
    if n >= 25:
        box_h = float(np.max(highs[-25:-1]))
        box_l = float(np.min(lows[-25:-1]))
        box_pct = (box_h - box_l) / max(box_l, 1e-6)
        if 0.025 <= box_pct <= 0.11:
            if p > box_h:
                macro_patterns.append(
                    _pattern_record(
                        name="Darvas Box / Rectangle",
                        bias="BULLISH",
                        status="CONFIRMED_BREAKOUT",
                        trigger_price=box_h,
                        measured_move_target=box_h + (box_h - box_l),
                        invalidation_price=max(0.01, box_l),
                        volume_confirmed=vol_confirmed,
                        playbook_tag="darvas_box",
                    )
                )
            elif p < box_l:
                macro_patterns.append(
                    _pattern_record(
                        name="Darvas Box / Rectangle",
                        bias="BEARISH",
                        status="CONFIRMED_BREAKOUT",
                        trigger_price=box_l,
                        measured_move_target=max(0.01, box_l - (box_h - box_l)),
                        invalidation_price=box_h,
                        volume_confirmed=vol_confirmed,
                        playbook_tag="darvas_box",
                    )
                )

    # 1E. William O'Neil Cup & Handle (60-120 bars)
    if n >= 65:
        cup_w = closes[-65:-10]
        left_rim = float(np.max(cup_w[:15]))
        cup_bot = float(np.min(cup_w[12:-10]))
        right_rim = float(np.max(cup_w[-12:]))
        cup_depth = (left_rim - cup_bot) / max(left_rim, 1e-6)
        rim_sym = abs(left_rim - right_rim) / max(left_rim, 1e-6) <= 0.05
        handle_lo = float(np.min(lows[-10:]))
        handle_hi = float(np.max(highs[-10:]))
        handle_depth = (right_rim - handle_lo) / max(right_rim, 1e-6)
        if 0.12 <= cup_depth <= 0.38 and rim_sym and 0.01 <= handle_depth <= 0.12:
            status = "CONFIRMED_BREAKOUT" if p > handle_hi * 0.995 else "FORMING"
            macro_patterns.append(
                _pattern_record(
                    name="Cup & Handle",
                    bias="BULLISH",
                    status=status,
                    trigger_price=handle_hi,
                    measured_move_target=handle_hi + (left_rim - cup_bot),
                    invalidation_price=max(0.01, handle_lo - 0.5 * atr14),
                    volume_confirmed=vol_confirmed,
                    playbook_tag="cup_and_handle",
                )
            )

    # =========================================================================
    # 2. PETER BRANDT / WYCKOFF FAILED BREAKOUTS (BEAR TRAP & BULL TRAP)
    # =========================================================================
    if n >= 24:
        prior_sup = float(np.min(lows[-24:-3]))
        prior_res = float(np.max(highs[-24:-3]))
        recent_broke_below = bool(np.min(lows[-3:]) < prior_sup * 0.995)
        recent_broke_above = bool(np.max(highs[-3:]) > prior_res * 1.005)
        if recent_broke_below and p > prior_sup * 1.002:
            macro_patterns.append(
                _pattern_record(
                    name="Bear Trap (Failed Breakdown)",
                    bias="BULLISH",
                    status="CONFIRMED_BREAKOUT",
                    trigger_price=prior_sup,
                    measured_move_target=prior_res,
                    invalidation_price=max(0.01, float(np.min(lows[-3:])) - 0.3 * atr14),
                    volume_confirmed=vol_confirmed,
                    playbook_tag="bear_trap",
                )
            )
        elif recent_broke_above and p < prior_res * 0.998:
            macro_patterns.append(
                _pattern_record(
                    name="Bull Trap (Failed Breakout)",
                    bias="BEARISH",
                    status="CONFIRMED_BREAKOUT",
                    trigger_price=prior_res,
                    measured_move_target=prior_sup,
                    invalidation_price=float(np.max(highs[-3:])) + 0.3 * atr14,
                    volume_confirmed=vol_confirmed,
                    playbook_tag="bull_trap",
                )
            )

    # =========================================================================
    # 3. CONTEXT-GATED CANDLESTICK ENGINE (Caginalp-Laurent / Nison)
    #    Strict rule: reversal candles ONLY score when preceded by a real move!
    # =========================================================================
    candle_score = 0.0
    prior_5d_ret = (closes[-2] - closes[-7]) / max(closes[-7], 1e-6) if n >= 7 else 0.0
    in_pullback_context = prior_5d_ret <= -0.015
    in_rally_context = prior_5d_ret >= 0.015

    co, ch, cl, cc = opens[-1], highs[-1], lows[-1], closes[-1]
    po, ph, pl, pc = opens[-2], highs[-2], lows[-2], closes[-2]
    body = abs(cc - co)
    rng = max(1e-9, ch - cl)
    upper_wick = ch - max(co, cc)
    lower_wick = min(co, cc) - cl

    if lower_wick >= body * 2.0 and upper_wick <= body * 0.6 and body > 0:
        if in_pullback_context:
            candlestick_patterns.append("Hammer at Pullback Support")
            playbook_tags.append("hammer")
            candle_score += 0.25 if vol_confirmed else 0.14
        else:
            candlestick_patterns.append("Hammer (Mid-Range - Low Edge)")
    elif upper_wick >= body * 2.0 and lower_wick <= body * 0.6 and body > 0:
        if in_rally_context:
            candlestick_patterns.append("Shooting Star at Resistance")
            playbook_tags.append("shooting_star")
            candle_score -= 0.25 if vol_confirmed else 0.14
        else:
            candlestick_patterns.append("Shooting Star (Mid-Range - Low Edge)")

    if cc > co and pc < po and cc >= po and co <= pc:
        if in_pullback_context:
            candlestick_patterns.append("Bullish Engulfing Reversal")
            playbook_tags.append("bullish_engulfing")
            candle_score += 0.30 if vol_confirmed else 0.16
    elif cc < co and pc > po and cc <= po and co >= pc:
        if in_rally_context:
            candlestick_patterns.append("Bearish Engulfing Reversal")
            playbook_tags.append("bearish_engulfing")
            candle_score -= 0.30 if vol_confirmed else 0.16

    if ch <= ph and cl >= pl:
        candlestick_patterns.append("Inside Bar Coil (ii)")
        playbook_tags.append("inside_bar")

    # =========================================================================
    # 4. BOLLINGER-KELTNER SQUEEZE & BREAKAWAY GAPS
    # =========================================================================
    squeeze_active = False
    bb_u, bb_l = ind.get("BB_UPPER"), ind.get("BB_LOWER")
    kc_u, kc_l = ind.get("KELTNER_UPPER"), ind.get("KELTNER_LOWER")
    if all(isinstance(x, (int, float)) for x in (bb_u, bb_l, kc_u, kc_l)):
        if float(bb_u) <= float(kc_u) and float(bb_l) >= float(kc_l):
            squeeze_active = True
            selected_indicators.extend(["bb", "keltner"])
            playbook_tags.append("bollinger_squeeze")
            signals.append("Bollinger-Keltner Volatility Squeeze active (energy coiling)")

    # Breakaway Gap (> 1.5 ATR opening gap on strong volume)
    gap_atr = (co - pc) / atr14
    if abs(gap_atr) >= 1.5 and vol_confirmed:
        if gap_atr > 0:
            signals.append(f"Bullish Breakaway Gap (+{gap_atr:.1f} ATR on {rvol:.1f}x vol)")
            candle_score += 0.20
        else:
            risks.append(f"Bearish Breakaway Gap ({gap_atr:.1f} ATR on {rvol:.1f}x vol)")
            candle_score -= 0.20

    # =========================================================================
    # 5. BULKOWSKI STATISTICAL SCORER
    # =========================================================================
    macro_score = 0.0
    for mp in macro_patterns:
        playbook_tags.append(mp["playbook_tag"])
        sign = 1.0 if mp["bias"] == "BULLISH" else -1.0
        base_w = 0.45 if mp["status"] == "CONFIRMED_BREAKOUT" else 0.22
        if mp["status"] == "CONFIRMED_BREAKOUT" and not mp["volume_confirmed"]:
            base_w *= 0.55
            risks.append(
                f"{mp['name']} breakout lacks volume confirmation (Bulkowski failure risk ~{mp['bulkowski_failure_rate_pct']}%)"
            )
        else:
            signals.append(
                f"{mp['name']} ({mp['status'].replace('_', ' ')}) -> Target {mp['measured_move_target']:,.2f} (fail rate ~{mp['bulkowski_failure_rate_pct']}%)"
            )
        macro_score += sign * base_w

    total_score = float(np.clip(macro_score + candle_score, -1.0, 1.0))
    primary = macro_patterns[0] if macro_patterns else None

    all_pattern_names = [
        f"{mp['name']} ({mp['status'].replace('_', ' ')})" for mp in macro_patterns
    ] + candlestick_patterns

    if macro_patterns:
        selected_indicators.extend(["bb", "donchian"])
    selected_indicators = list(dict.fromkeys(selected_indicators))[:6]

    return {
        "score": round(total_score, 4),
        "detected_patterns": all_pattern_names[:8],
        "macro_patterns": macro_patterns[:5],
        "candlestick_patterns": candlestick_patterns[:5],
        "playbook_tags": list(dict.fromkeys(playbook_tags))[:8],
        "signals": signals[:8],
        "risks": risks[:4],
        "selected_indicators": selected_indicators,
        "squeeze_active": squeeze_active,
        "primary_pattern": primary,
    }

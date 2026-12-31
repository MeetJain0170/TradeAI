"""Institutional Cross-Sectional Percentile Ranker for Global Opportunities Scanner.

Grounded in:
- Mark Minervini (Trade Like a Stock Market Wizard): Stage-2 Trend Template Gate
- Asness, Frazzini & Pedersen (2019, QMJ): Quality x Momentum Intersection
- George & Hwang (2004, Journal of Finance): 52-Week High Proximity Anchor
- Institutional Liquidity Gate (MDVT >= 2 Cr INR / $5M USD) + Anti-Chase Guardrail
"""

from __future__ import annotations

import math
from typing import Any


def _sf(val: Any) -> float | None:
    if isinstance(val, (int, float)) and math.isfinite(val):
        return float(val)
    return None


def _percentile_ranks(values: list[float | None], default_rank: float = 50.0) -> list[float]:
    """Compute cross-sectional percentile ranks (0..100) in O(N log N) pure Python."""
    valid = [(i, v) for i, v in enumerate(values) if v is not None]
    out = [default_rank] * len(values)
    m = len(valid)
    if m == 0:
        return out
    if m == 1:
        out[valid[0][0]] = 50.0
        return out
    valid.sort(key=lambda pair: pair[1])
    denom = float(m - 1)
    for pos, (orig_idx, _) in enumerate(valid):
        out[orig_idx] = (pos / denom) * 100.0
    return out


def apply_institutional_cross_sectional_ranking(
    items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Re-score and rank scanner opportunities using institutional cross-sectional percentiles."""
    n = len(items)
    if n == 0:
        return items

    mom_raw: list[float | None] = []
    qual_raw: list[float | None] = []
    trend_scores: list[float] = []
    hygiene_scores: list[float] = []
    passes_mdvt: list[bool] = []
    passes_stage2: list[bool] = []

    for it in items:
        sym = str(it.get("symbol") or "").upper()
        is_in = sym.endswith((".NS", ".BO")) or str(it.get("market") or "").upper() == "IN"
        close = _sf(it.get("price") or it.get("close")) or 0.0
        avg_vol = (
            _sf(it.get("avg_volume_30d"))
            or _sf(it.get("avg_vol_30"))
            or _sf(it.get("average_volume_30d_calc"))
            or _sf(it.get("volume"))
            or 0.0
        )
        mcap = _sf(it.get("market_cap")) or 0.0
        mdvt = close * avg_vol
        # Institutional liquidity floor: >= 2 Cr INR (20M) for NSE, >= $5M for US
        # Fallback to market_cap floor if volume field is missing/zero
        if avg_vol > 0:
            mdvt_ok = mdvt >= (20_000_000.0 if is_in else 5_000_000.0)
        elif mcap > 0:
            mdvt_ok = mcap >= (10_000_000_000.0 if is_in else 1_000_000_000.0)
        else:
            mdvt_ok = False
        passes_mdvt.append(mdvt_ok)

        p3m = _sf(it.get("perf_3m") or it.get("return_60d_pct"))
        p6m = _sf(it.get("perf_6m") or it.get("return_120d_pct"))
        hi52 = _sf(it.get("high_52w") or it.get("price_52_week_high"))
        prox_52w = (close / hi52) * 100.0 if (hi52 and hi52 > 0 and close > 0) else None

        if p3m is not None or p6m is not None or prox_52w is not None:
            m_val = (
                0.35 * (p3m if p3m is not None else 0.0)
                + 0.35 * (p6m if p6m is not None else 0.0)
                + 0.30 * ((prox_52w - 75.0) if prox_52w is not None else 0.0)
            )
            mom_raw.append(m_val)
        else:
            mom_raw.append(None)

        # Quality (Asness QMJ): ROE + Valuation sanity
        roe = _sf(it.get("roe") or it.get("return_on_equity"))
        pe = _sf(it.get("pe") or it.get("price_earnings_ttm"))
        if roe is not None or pe is not None:
            roe_pct = roe * 100.0 if (roe is not None and abs(roe) <= 1.5) else (roe or 10.0)
            pe_adj = 0.0
            if pe is not None:
                if 6.0 <= pe <= 32.0:
                    pe_adj = 8.0
                elif pe > 75.0 or pe <= 0:
                    pe_adj = -12.0
            qual_raw.append(roe_pct + pe_adj)
        else:
            qual_raw.append(None)

        # Minervini Stage-2 Trend Stack
        sma20 = _sf(it.get("sma20"))
        sma50 = _sf(it.get("sma50"))
        sma200 = _sf(it.get("sma200"))
        adx = _sf(it.get("adx")) or 20.0
        above_200 = (sma200 is None) or (close > sma200)
        stage2 = (
            above_200
            and (sma50 is None or close > sma50)
            and (sma50 is None or sma200 is None or sma50 >= sma200 * 0.98)
        )
        passes_stage2.append(stage2)

        t_sc = 50.0
        if sma20 is not None and close > sma20:
            t_sc += 12.0
        if sma50 is not None and close > sma50:
            t_sc += 14.0
        if sma200 is not None and close > sma200:
            t_sc += 14.0
        elif sma200 is not None:
            t_sc -= 25.0
        if adx >= 22.0:
            t_sc += 10.0
        trend_scores.append(max(0.0, min(100.0, t_sc)))

        # Entry Hygiene & Anti-Chase Guardrail
        rsi = _sf(it.get("rsi")) or 55.0
        chg1d = _sf(it.get("change_pct") or it.get("day_change_pct")) or 0.0
        h_sc = 75.0
        if rsi > 78.0:
            h_sc -= 35.0
        elif 48.0 <= rsi <= 68.0:
            h_sc += 15.0
        if chg1d > 10.0:
            h_sc -= 35.0  # anti-chase on vertical 1-day blow-off
        elif chg1d < -7.0:
            h_sc -= 20.0
        hygiene_scores.append(max(0.0, min(100.0, h_sc)))

    r_mom = _percentile_ranks(mom_raw, 50.0)
    r_qual = _percentile_ranks(qual_raw, 50.0)

    for idx, it in enumerate(items):
        comp = (
            0.40 * r_mom[idx]
            + 0.30 * r_qual[idx]
            + 0.20 * trend_scores[idx]
            + 0.10 * hygiene_scores[idx]
        )

        # Hard Grade A+ / A Gate: must pass MDVT liquidity & Stage-2 trend
        if not passes_mdvt[idx] or not passes_stage2[idx]:
            comp = min(comp, 68.0)

        final_score = int(round(max(1.0, min(99.0, comp))))
        if final_score >= 86:
            grade, action = "A+", "BUY"
        elif final_score >= 74:
            grade, action = "A", "BUY"
        elif final_score >= 58:
            grade, action = "B", "HOLD"
        elif final_score >= 42:
            grade, action = "C", "HOLD"
        else:
            grade, action = "D", "AVOID"
        it["conviction_score"] = final_score
        it["score"] = final_score
        it["grade"] = grade
        it["action"] = action
        it["institutional_liquidity_ok"] = passes_mdvt[idx]
        it["minervini_stage2_ok"] = passes_stage2[idx]
        it["rank_breakdown"] = {
            "momentum_pct": round(r_mom[idx], 1),
            "quality_pct": round(r_qual[idx], 1),
            "trend_score": round(trend_scores[idx], 1),
            "hygiene_score": round(hygiene_scores[idx], 1),
        }

    items.sort(key=lambda x: (x.get("conviction_score", 0), x.get("rank_breakdown", {}).get("momentum_pct", 0)), reverse=True)
    return items

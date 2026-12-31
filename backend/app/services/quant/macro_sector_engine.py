"""Institutional Macro, Intermarket & Sector Rotation Engine.

Grounded in:
- Ray Dalio (Bridgewater All-Weather): 4-Quadrant Growth x Inflation Matrix
- John J. Murphy (Intermarket Analysis): US 10Y Yield, VIX, USD/INR & Benchmark Nexus
- Sam Stovall (Sector Investing): Business-Cycle Sector Rotation Fit Matrix
- Moskowitz & Grinblatt (1999, Journal of Finance): Industry Momentum
- Julius de Kempenaer: Relative Rotation Graphs (RRG: RS-Ratio & RS-Momentum)
"""

from __future__ import annotations

import math
from typing import Any

# Sam Stovall Business-Cycle Sector Fit Matrix
# Maps Dalio Quadrant -> (tailwind_keywords, headwind_keywords)
_STOVALL_SECTOR_FIT: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "GOLDILOCKS": (
        ("tech", "software", "financial", "bank", "consumer cyclical", "auto", "discretionary", "industrial", "capital"),
        ("utilities",),
    ),
    "REFLATION": (
        ("energy", "oil", "metal", "basic material", "mining", "industrial", "financial", "bank", "commodit"),
        ("utilities", "real estate", "consumer defensive"),
    ),
    "STAGFLATION": (
        ("energy", "oil", "healthcare", "pharma", "consumer defensive", "fmcg", "staples", "utilities", "gold"),
        ("consumer cyclical", "auto", "real estate", "tech", "software", "discretionary"),
    ),
    "RISK_OFF_DEFLATION": (
        ("healthcare", "pharma", "consumer defensive", "fmcg", "staples", "utilities"),
        ("consumer cyclical", "auto", "metal", "mining", "real estate", "energy", "industrial"),
    ),
}


def _sf(val: Any) -> float | None:
    if isinstance(val, (int, float)) and math.isfinite(val):
        return float(val)
    return None


def _clip(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(v)))


def classify_dalio_quadrant(
    *,
    regime_label: str,
    home_trend: str,
    vix: float | None,
    us_10y: float | None,
) -> tuple[str, str]:
    """Classify live macro into Ray Dalio's 4 Quadrants."""
    reg = (regime_label or "CAUTIOUS").upper()
    trend = (home_trend or "MIXED").upper()
    high_vix = vix is not None and vix >= 21.0
    high_yield = us_10y is not None and us_10y >= 4.45

    if reg == "RISK_OFF" or high_vix or trend == "BEARISH":
        if high_yield:
            return (
                "STAGFLATION",
                "Weak equity breadth paired with elevated yields/inflation pressure favors defensives & energy.",
            )
        return (
            "RISK_OFF_DEFLATION",
            "Elevated volatility and risk aversion favor defensive cash-flow sectors over high-beta cyclicals.",
        )

    if high_yield:
        return (
            "REFLATION",
            "Resilient growth with elevated rates favors cyclicals, financials, industrials, and commodities.",
        )

    return (
        "GOLDILOCKS",
        "Constructive benchmark trend with contained volatility favors growth, technology, and financials.",
    )


def compute_rrg_coordinates(
    *,
    closes: list[float],
    bench_ret_20: float | None,
    bench_ret_60: float | None,
) -> dict[str, Any]:
    """Compute Julius de Kempenaer RRG RS-Ratio & RS-Momentum (centered at 100)."""
    if len(closes) < 60 or closes[-60] <= 0 or closes[-20] <= 0:
        return {
            "rrg_quadrant": "UNKNOWN",
            "rs_ratio": 100.0,
            "rs_momentum": 100.0,
            "stock_ret_20_pct": None,
            "stock_ret_60_pct": None,
            "rel_strength_60_pct": None,
        }

    s_ret_60 = ((float(closes[-1]) / float(closes[-60])) - 1.0) * 100.0
    s_ret_20 = ((float(closes[-1]) / float(closes[-20])) - 1.0) * 100.0
    b60 = bench_ret_60 if bench_ret_60 is not None else 0.0
    b20 = bench_ret_20 if bench_ret_20 is not None else (b60 / 3.0)

    alpha_60 = s_ret_60 - b60
    alpha_20 = s_ret_20 - b20
    # RS-Ratio reflects medium-term trend of relative strength; RS-Momentum reflects short-term acceleration
    rs_ratio = round(100.0 + max(-15.0, min(15.0, alpha_60 * 0.45)), 2)
    rs_momentum = round(100.0 + max(-15.0, min(15.0, (alpha_20 - alpha_60 / 3.0) * 0.65)), 2)

    if rs_ratio >= 100.0 and rs_momentum >= 100.0:
        quad = "LEADING"
    elif rs_ratio >= 100.0 and rs_momentum < 100.0:
        quad = "WEAKENING"
    elif rs_ratio < 100.0 and rs_momentum >= 100.0:
        quad = "IMPROVING"
    else:
        quad = "LAGGING"

    return {
        "rrg_quadrant": quad,
        "rs_ratio": rs_ratio,
        "rs_momentum": rs_momentum,
        "stock_ret_20_pct": round(s_ret_20, 2),
        "stock_ret_60_pct": round(s_ret_60, 2),
        "rel_strength_60_pct": round(alpha_60, 2),
    }


def analyze_macro_and_sector(
    *,
    region: str,
    sector: str,
    industry: str,
    macro_regime: dict[str, Any] | None,
    closes: list[float],
    alpha_vs_peers_20d_pct: float | None = None,
) -> dict[str, Any]:
    """Run full Dalio 4-Quadrant + Murphy Intermarket + Stovall Sector Fit + RRG analysis."""
    reg = macro_regime or {}
    regime_label = str(reg.get("regime") or "CAUTIOUS")
    us_vix = _sf(reg.get("us_vix"))
    in_vix = _sf(reg.get("india_vix"))
    us_10y = _sf(reg.get("us_10y_yield"))
    fx_rates = dict(reg.get("fx_rates") or {})
    vix_val = in_vix if region == "IN" and in_vix is not None else us_vix

    regional_indices = dict(reg.get("regional_indices") or {})
    home_idx = regional_indices.get(region)
    if not isinstance(home_idx, dict) or not home_idx.get("available"):
        home_idx = regional_indices.get("US") or next(
            (i for i in (reg.get("indices") or []) if isinstance(i, dict) and i.get("available")),
            None,
        )
    home_trend = str(home_idx.get("trend") or "MIXED") if isinstance(home_idx, dict) else "MIXED"
    bench_ret_60 = _sf(home_idx.get("ret_60_pct")) if isinstance(home_idx, dict) else None
    bench_ret_20 = _sf(home_idx.get("ret_20_pct")) if isinstance(home_idx, dict) else None

    # 1. Ray Dalio 4-Quadrant Classification
    quadrant, quad_desc = classify_dalio_quadrant(
        regime_label=regime_label,
        home_trend=home_trend,
        vix=vix_val,
        us_10y=us_10y,
    )

    # 2. Sam Stovall Sector-Cycle Fit
    sec_text = f"{sector} {industry}".lower()
    tw_keys, hw_keys = _STOVALL_SECTOR_FIT[quadrant]
    if any(k in sec_text for k in tw_keys):
        sector_fit = "TAILWIND"
        sector_fit_score = 0.28
    elif any(k in sec_text for k in hw_keys):
        sector_fit = "HEADWIND"
        sector_fit_score = -0.28
    else:
        sector_fit = "NEUTRAL"
        sector_fit_score = 0.0

    # 3. Julius de Kempenaer RRG Coordinates
    rrg = compute_rrg_coordinates(
        closes=closes,
        bench_ret_20=bench_ret_20,
        bench_ret_60=bench_ret_60,
    )
    rrg_scores = {
        "LEADING": 0.35,
        "IMPROVING": 0.18,
        "WEAKENING": 0.05 if (rrg["rel_strength_60_pct"] or 0.0) >= 15.0 else -0.10,
        "LAGGING": -0.35,
        "UNKNOWN": 0.0,
    }
    rrg_score = rrg_scores[rrg["rrg_quadrant"]]

    # 4. John Murphy Intermarket & Benchmark Trend Score
    score = sector_fit_score + rrg_score
    signals: list[str] = [
        f"Dalio Macro Quadrant: {quadrant.replace('_', ' ').title()}",
        f"Stovall Sector Fit ({sector}): {sector_fit}",
    ]
    if rrg["rrg_quadrant"] != "UNKNOWN":
        signals.append(
            f"RRG Quadrant: {rrg['rrg_quadrant']} (RS-Ratio {rrg['rs_ratio']:.1f} · RS-Mom {rrg['rs_momentum']:.1f})"
        )
    risks: list[str] = []

    if home_trend == "BULLISH":
        score += 0.22
    elif home_trend == "BEARISH":
        score -= 0.22

    if us_10y is not None and us_10y >= 4.55:
        if any(k in sec_text for k in ("tech", "software", "real estate", "utilities")):
            score -= 0.12
            risks.append(f"High US 10Y yield ({us_10y:.2f}%) pressures {sector} valuation multiples")

    if vix_val is not None and vix_val >= 22.0:
        score -= 0.12
        risks.append(f"Elevated market fear (VIX {vix_val:.1f}) - tighten position sizing")

    usdinr = _sf(fx_rates.get("USD/INR"))
    if region == "IN" and usdinr is not None and usdinr >= 83.5:
        if any(k in sec_text for k in ("tech", "software", "health", "pharma")):
            score += 0.10
            signals.append(f"FX Tailwind: Weak INR ({usdinr:.2f}) boosts {sector} export margins")
        elif any(k in sec_text for k in ("aviation", "paint", "oil", "refining")):
            score -= 0.08
            risks.append(f"FX Headwind: Weak INR ({usdinr:.2f}) raises imported input costs")

    if alpha_vs_peers_20d_pct is not None:
        if alpha_vs_peers_20d_pct >= 3.0:
            score += 0.14
            signals.append(f"Outperforming sector peers by {alpha_vs_peers_20d_pct:+.1f}% (20d)")
        elif alpha_vs_peers_20d_pct <= -3.0:
            score -= 0.14
            risks.append(f"Lagging sector peers by {alpha_vs_peers_20d_pct:+.1f}% (20d)")

    composite = round(_clip(score), 4)

    return {
        "composite_score": composite,
        "dalio_quadrant": quadrant,
        "dalio_description": quad_desc,
        "sector_cycle_fit": sector_fit,
        "rrg_quadrant": rrg["rrg_quadrant"],
        "rs_ratio": rrg["rs_ratio"],
        "rs_momentum": rrg["rs_momentum"],
        "stock_ret_60_pct": rrg["stock_ret_60_pct"],
        "rel_strength_60_pct": rrg["rel_strength_60_pct"],
        "home_benchmark_trend": home_trend,
        "signals": signals[:7],
        "risks": risks[:4],
    }

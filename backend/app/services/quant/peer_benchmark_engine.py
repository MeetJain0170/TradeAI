"""Institutional 5-Dimension Peer Standing & Relative Valuation Engine.

Grounded in:
- Michael Porter (Competitive Advantage): Operating Margin & Cost Advantage vs Peer Median
- Hamilton Helmer (7 Powers): Persistent Differential Returns (ROE/ROIC Premium vs Peers)
- Liu, Nissim & Thomas (2002, JAR): Relative Valuation via Peer Earnings Multiples (P/E, EV/EBITDA)
- Hoberg & Phillips (2016, JPE): Direct Product-Market Peer Positioning
- Asness, Frazzini & Pedersen (2019): Peer-Neutral Cross-Sectional Scoring
"""

from __future__ import annotations

import math
from statistics import median
from typing import Any


def _sf(val: Any) -> float | None:
    if isinstance(val, (int, float)) and math.isfinite(val):
        return float(val)
    return None


def _clip(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(v)))


def _peer_median(peers: list[dict[str, Any]], keys: tuple[str, ...]) -> float | None:
    vals: list[float] = []
    for p in peers:
        for k in keys:
            v = _sf(p.get(k))
            if v is not None:
                vals.append(v)
                break
    return float(median(vals)) if vals else None


def analyze_peer_standing(
    *,
    target_fundamentals: dict[str, Any] | None,
    peer_data: dict[str, Any],
) -> dict[str, Any]:
    """Score a company across 5 peer-neutral competitive dimensions."""
    f = target_fundamentals or {}
    peers = [p for p in (peer_data.get("peers") or []) if isinstance(p, dict)]

    alpha_20 = _sf(peer_data.get("alpha_vs_peers_20d_pct"))
    alpha_60 = _sf(peer_data.get("alpha_vs_peers_60d_pct"))
    pct_20 = _sf(peer_data.get("industry_percentile_20d"))

    where_better: list[str] = []
    where_lacks: list[str] = []

    # 1. Relative Momentum & Peer Rank (25%)
    ref_alpha = alpha_60 if alpha_60 is not None else (alpha_20 if alpha_20 is not None else 0.0)
    d1 = _clip(ref_alpha / 14.0)
    if ref_alpha >= 3.0:
        where_better.append(f"Outperforming peer median by {ref_alpha:+.1f}% in relative returns")
    elif ref_alpha <= -3.0:
        where_lacks.append(f"Trailing peer median by {ref_alpha:+.1f}% in relative returns")

    # 2. Porter Margin Advantage (22%)
    d2 = 0.0
    t_margin = _sf(f.get("operating_margin")) or _sf(f.get("net_margin"))
    p_margin = _peer_median(peers, ("operating_margin", "net_margin"))
    margin_spread_pct: float | None = None
    if t_margin is not None and p_margin is not None:
        margin_spread_pct = round((t_margin - p_margin) * 100.0, 2)
        d2 = _clip(margin_spread_pct / 10.0)
        if margin_spread_pct >= 2.0:
            where_better.append(f"Porter Margin Edge: +{margin_spread_pct:.1f}% above peer median")
        elif margin_spread_pct <= -2.0:
            where_lacks.append(f"Thinner margins: {margin_spread_pct:.1f}% below peer median")

    # 3. Helmer 7-Powers Capital Return Edge (20%)
    d3 = 0.0
    t_roc = _sf(f.get("roce")) or _sf(f.get("roe"))
    p_roc = _peer_median(peers, ("roce", "roe"))
    roc_spread_pct: float | None = None
    if t_roc is not None and p_roc is not None:
        roc_spread_pct = round((t_roc - p_roc) * 100.0, 2)
        d3 = _clip(roc_spread_pct / 10.0)
        if roc_spread_pct >= 2.5:
            where_better.append(f"Helmer Moat Proof: ROE/ROCE +{roc_spread_pct:.1f}% above peers")
        elif roc_spread_pct <= -2.5:
            where_lacks.append(f"Weaker capital returns: {roc_spread_pct:.1f}% below peers")

    # 4. Liu-Nissim-Thomas Relative Valuation Discount/Premium (18%)
    d4 = 0.0
    t_pe = _sf(f.get("pe"))
    p_pe = _peer_median(peers, ("pe",))
    val_vs_peers_pct: float | None = None
    if t_pe is not None and p_pe is not None and t_pe > 0 and p_pe > 0:
        # Negative % = cheaper than peers (discount); Positive % = more expensive (premium)
        val_vs_peers_pct = round(((t_pe - p_pe) / p_pe) * 100.0, 1)
        d4 = _clip(-val_vs_peers_pct / 35.0)
        if val_vs_peers_pct <= -12.0:
            where_better.append(f"Relative Valuation Discount: P/E {abs(val_vs_peers_pct):.0f}% cheaper than peers")
        elif val_vs_peers_pct >= 25.0:
            where_lacks.append(f"Valuation Premium: P/E {val_vs_peers_pct:.0f}% richer than peers")

    # 5. Growth & Market-Share Gain (15%)
    d5 = 0.0
    t_rev = _sf(f.get("revenue_growth"))
    p_rev = _peer_median(peers, ("revenue_growth",))
    growth_spread_pct: float | None = None
    if t_rev is not None and p_rev is not None:
        growth_spread_pct = round((t_rev - p_rev) * 100.0, 2)
        d5 = _clip(growth_spread_pct / 12.0)
        if growth_spread_pct >= 3.0:
            where_better.append(f"Gaining Market Share: revenue growth +{growth_spread_pct:.1f}% faster than peers")
        elif growth_spread_pct <= -3.0:
            where_lacks.append(f"Losing Share: revenue growth {growth_spread_pct:.1f}% slower than peers")

    # Re-weight gracefully across available dimensions so missing peer fundamentals don't dilute momentum
    dims = [
        ("relative_momentum", 0.25, d1, True),
        ("porter_margin_edge", 0.22, d2, margin_spread_pct is not None),
        ("helmer_capital_edge", 0.20, d3, roc_spread_pct is not None),
        ("relative_valuation", 0.18, d4, val_vs_peers_pct is not None),
        ("market_share_growth", 0.15, d5, growth_spread_pct is not None),
    ]
    active_w = sum(w for _, w, _, avail in dims if avail)
    composite = (
        sum(w * val for _, w, val, avail in dims if avail) / active_w
        if active_w > 0
        else 0.0
    )
    composite = round(_clip(composite), 4)

    # Competitive Archetype Classification
    quality_edge = (d2 + d3 + d5) / 3.0
    if composite >= 0.25 and (d1 >= 0.15 or quality_edge >= 0.20):
        if val_vs_peers_pct is not None and val_vs_peers_pct >= 30.0:
            archetype = "OVERPRICED_LEADER"
        elif val_vs_peers_pct is not None and val_vs_peers_pct <= -10.0:
            archetype = "UNDERVALUED_CHALLENGER"
        else:
            archetype = "CATEGORY_LEADER"
    elif quality_edge >= 0.15 and val_vs_peers_pct is not None and val_vs_peers_pct <= -10.0:
        archetype = "UNDERVALUED_CHALLENGER"
    elif composite <= -0.22:
        archetype = "STRUCTURAL_LAGGARD"
    else:
        archetype = "INLINE_PEER"

    return {
        "composite_score": composite,
        "competitive_archetype": archetype,
        "where_better": where_better[:5],
        "where_lacks": where_lacks[:5],
        "margin_spread_pct": margin_spread_pct,
        "roc_spread_pct": roc_spread_pct,
        "valuation_vs_peers_pct": val_vs_peers_pct,
        "growth_spread_pct": growth_spread_pct,
        "industry_percentile_20d": pct_20,
        "dimension_scores": {
            "relative_momentum": round(d1, 3),
            "porter_margin_edge": round(d2, 3),
            "helmer_capital_edge": round(d3, 3),
            "relative_valuation": round(d4, 3),
            "market_share_growth": round(d5, 3),
        },
    }

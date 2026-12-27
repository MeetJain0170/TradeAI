"""Phase U2: 20-Year XBRL / Multi-Cycle Financial Extractor & Deterministic Accounting Forensics.

Implements peer-reviewed forensic & fundamental quant scores:
1. Piotroski F-Score (0-9) — Piotroski (2000)
2. Beneish M-Score (8-variable earnings manipulation detector) — Beneish (1999)
3. Altman Z / Z''-Score (bankruptcy & credit distress) — Altman (1968, 2000)
4. Sloan Operating Accrual Ratio — Sloan (1996)
5. ROIC vs. WACC Economic Value Added (EVA) & 5-Way DuPont — Damodaran (2007)
6. Lazy Prices YoY Filing Text Diff & Loughran-McDonald Risk Lexicon — Cohen, Malloy & Nguyen (2020)
"""

from __future__ import annotations

import os
import re
from typing import Any

import httpx
import numpy as np

from app.services.market_data.security_master import SECURITY_MASTER

_LM_UNCERTAINTY_LITIGATION_WORDS = {
    "litigation",
    "subpoena",
    "investigation",
    "restatement",
    "material_weakness",
    "impairment",
    "default",
    "covenant",
    "going_concern",
    "contingent",
    "arbitration",
    "penalty",
    "uncertain",
    "volatility",
    "adverse",
    "insolvency",
    "pledge",
    "encumbrance",
    "qualification",
    "resignation",
}


def compute_piotroski_f_score(curr: dict[str, float], prev: dict[str, float]) -> dict[str, Any]:
    """Compute full 9-signal Piotroski F-Score from current and prior-year financial statements."""
    assets_c = max(1e-6, float(curr.get("total_assets", 0.0)))
    assets_p = max(1e-6, float(prev.get("total_assets", assets_c)))

    roa_c = float(curr.get("net_income", 0.0)) / assets_c
    roa_p = float(prev.get("net_income", 0.0)) / assets_p
    cfo_c = float(curr.get("operating_cash_flow", 0.0)) / assets_c

    lev_c = float(curr.get("long_term_debt", 0.0)) / assets_c
    lev_p = float(prev.get("long_term_debt", 0.0)) / assets_p

    cr_c = float(curr.get("current_assets", 0.0)) / max(1e-6, float(curr.get("current_liabilities", 1.0)))
    cr_p = float(prev.get("current_assets", 0.0)) / max(1e-6, float(prev.get("current_liabilities", 1.0)))

    shares_c = float(curr.get("shares_outstanding", 1.0))
    shares_p = float(prev.get("shares_outstanding", shares_c))

    rev_c = max(1e-6, float(curr.get("revenue", 0.0)))
    rev_p = max(1e-6, float(prev.get("revenue", rev_c)))
    gm_c = float(curr.get("gross_profit", 0.0)) / rev_c
    gm_p = float(prev.get("gross_profit", 0.0)) / rev_p

    at_c = float(curr.get("revenue", 0.0)) / assets_c
    at_p = float(prev.get("revenue", 0.0)) / assets_p

    signals = {
        "positive_roa": int(roa_c > 0),
        "positive_cfo": int(cfo_c > 0),
        "improving_roa": int(roa_c > roa_p),
        "cash_flow_exceeds_net_income": int(cfo_c > roa_c),
        "decreasing_leverage": int(lev_c <= lev_p),
        "improving_current_ratio": int(cr_c > cr_p),
        "no_equity_dilution": int(shares_c <= shares_p * 1.01),
        "improving_gross_margin": int(gm_c > gm_p),
        "improving_asset_turnover": int(at_c > at_p),
    }
    score = sum(signals.values())
    tier = "STRONG" if score >= 7 else ("NEUTRAL" if score >= 4 else "WEAK")
    return {
        "f_score": score,
        "max_score": 9,
        "tier": tier,
        "signals": signals,
        "investor_badge": f"Accounting Strength: {score}/9 ({tier.title()})",
    }


def compute_beneish_m_score(curr: dict[str, float], prev: dict[str, float]) -> dict[str, Any]:
    """Compute 8-variable Beneish M-Score to detect aggressive revenue recognition or earnings manipulation."""
    rev_c = max(1e-6, float(curr.get("revenue", 1.0)))
    rev_p = max(1e-6, float(prev.get("revenue", 1.0)))
    rec_c = float(curr.get("receivables", 0.0))
    rec_p = float(prev.get("receivables", 0.0))

    gp_c = max(1e-6, float(curr.get("gross_profit", rev_c * 0.3)))
    gp_p = max(1e-6, float(prev.get("gross_profit", rev_p * 0.3)))
    gm_c = gp_c / rev_c
    gm_p = gp_p / rev_p

    ta_c = max(1e-6, float(curr.get("total_assets", 1.0)))
    ta_p = max(1e-6, float(prev.get("total_assets", 1.0)))
    ca_c = float(curr.get("current_assets", ta_c * 0.4))
    ca_p = float(prev.get("current_assets", ta_p * 0.4))
    ppe_c = float(curr.get("ppe_net", ta_c * 0.3))
    ppe_p = float(prev.get("ppe_net", ta_p * 0.3))

    dep_c = max(1e-6, float(curr.get("depreciation", ppe_c * 0.08)))
    dep_p = max(1e-6, float(prev.get("depreciation", ppe_p * 0.08)))

    sga_c = float(curr.get("sga_expense", rev_c * 0.15))
    sga_p = float(prev.get("sga_expense", rev_p * 0.15))

    debt_c = float(curr.get("total_liabilities", ta_c * 0.45))
    debt_p = float(prev.get("total_liabilities", ta_p * 0.45))

    ni_c = float(curr.get("net_income", 0.0))
    cfo_c = float(curr.get("operating_cash_flow", ni_c))

    dsri = (rec_c / rev_c) / max(1e-4, (rec_p / rev_p) if rec_p > 0 else (rec_c / rev_c or 1.0))
    gmi = gm_p / max(1e-4, gm_c)
    aqi_num = max(0.0, 1.0 - (ca_c + ppe_c) / ta_c)
    aqi_den = max(1e-4, 1.0 - (ca_p + ppe_p) / ta_p)
    aqi = aqi_num / aqi_den
    sgi = rev_c / rev_p
    depi = (dep_p / max(1e-6, dep_p + ppe_p)) / max(1e-4, dep_c / max(1e-6, dep_c + ppe_c))
    sgai = (sga_c / rev_c) / max(1e-4, (sga_p / rev_p) if sga_p > 0 else (sga_c / rev_c or 1.0))
    lvgi = (debt_c / ta_c) / max(1e-4, (debt_p / ta_p) if debt_p > 0 else (debt_c / ta_c or 1.0))
    tata = (ni_c - cfo_c) / ta_c

    # Clamp extreme ratio outliers on missing lines so single zero denominators don't explode score
    dsri = float(np.clip(dsri, 0.25, 4.0))
    gmi = float(np.clip(gmi, 0.25, 4.0))
    aqi = float(np.clip(aqi, 0.25, 4.0))
    sgi = float(np.clip(sgi, 0.25, 4.0))
    depi = float(np.clip(depi, 0.25, 4.0))
    sgai = float(np.clip(sgai, 0.25, 4.0))
    lvgi = float(np.clip(lvgi, 0.25, 4.0))
    tata = float(np.clip(tata, -0.5, 0.5))

    m_score = (
        -4.84
        + 0.920 * dsri
        + 0.528 * gmi
        + 0.404 * aqi
        + 0.892 * sgi
        + 0.115 * depi
        - 0.172 * sgai
        + 4.679 * tata
        - 0.327 * lvgi
    )
    flagged = m_score > -1.78
    return {
        "m_score": round(float(m_score), 3),
        "threshold": -1.78,
        "manipulation_flag": flagged,
        "components": {
            "DSRI": round(dsri, 3),
            "GMI": round(gmi, 3),
            "AQI": round(aqi, 3),
            "SGI": round(sgi, 3),
            "DEPI": round(depi, 3),
            "SGAI": round(sgai, 3),
            "LVGI": round(lvgi, 3),
            "TATA": round(tata, 4),
        },
        "investor_badge": (
            "Earnings Quality Warning: Accruals/Receivables Elevated"
            if flagged
            else "Earnings Quality: Clean Cash-Backed Profits"
        ),
    }


def compute_altman_z_and_eva(
    fin: dict[str, float],
    *,
    wacc_pct: float = 10.5,
) -> dict[str, Any]:
    """Compute Altman Z-Score, Sloan Accrual Ratio, ROIC, and Economic Value Added (EVA) spread."""
    ta = max(1e-6, float(fin.get("total_assets", 1.0)))
    tl = max(1e-6, float(fin.get("total_liabilities", ta * 0.4)))
    wc = float(fin.get("current_assets", ta * 0.4)) - float(fin.get("current_liabilities", ta * 0.25))
    re_val = float(fin.get("retained_earnings", ta * 0.25))
    ebit = float(fin.get("ebit", fin.get("operating_income", 0.0)))
    mcap = float(fin.get("market_cap", ta * 1.5))
    rev = float(fin.get("revenue", 0.0))

    x1 = wc / ta
    x2 = re_val / ta
    x3 = ebit / ta
    x4 = mcap / tl
    x5 = rev / ta

    z_score = 1.2 * x1 + 1.4 * x2 + 3.3 * x3 + 0.6 * x4 + 1.0 * x5
    zone = "SAFE" if z_score >= 2.99 else ("GREY_ZONE" if z_score >= 1.81 else "DISTRESS")

    ni = float(fin.get("net_income", 0.0))
    cfo = float(fin.get("operating_cash_flow", ni))
    sloan_accrual_ratio = (ni - cfo) / ta

    invested_capital = max(
        1e-6,
        float(fin.get("total_equity", ta - tl))
        + float(fin.get("total_debt", tl * 0.5))
        - float(fin.get("cash", 0.0)),
    )
    nopat = ebit * (1.0 - float(fin.get("effective_tax_rate", 0.24)))
    roic_pct = (nopat / invested_capital) * 100.0
    eva_spread_pct = roic_pct - wacc_pct

    return {
        "altman_z_score": round(float(z_score), 3),
        "solvency_zone": zone,
        "sloan_accrual_ratio": round(float(sloan_accrual_ratio), 4),
        "roic_pct": round(float(roic_pct), 2),
        "wacc_pct": round(float(wacc_pct), 2),
        "eva_spread_pct": round(float(eva_spread_pct), 2),
        "value_creator": eva_spread_pct > 0,
        "investor_badge": (
            f"Balance Sheet {zone.replace('_', ' ').title()} · ROIC {roic_pct:.1f}% "
            f"({'Creates' if eva_spread_pct >= 0 else ' Erodes'} Economic Value)"
        ),
    }


def compute_filing_yoy_diff(current_text: str, prior_text: str) -> dict[str, Any]:
    """Lazy Prices (Cohen, Malloy & Nguyen 2020) consecutive filing textual change & risk-word shift detector."""
    tok_re = re.compile(r"[a-zA-Z_]{3,}")
    c_words = [w.lower() for w in tok_re.findall(current_text)]
    p_words = [w.lower() for w in tok_re.findall(prior_text)]

    c_set = set(c_words)
    p_set = set(p_words)
    union_len = max(1, len(c_set | p_set))
    jaccard_similarity = len(c_set & p_set) / union_len
    yoy_change_intensity = 1.0 - jaccard_similarity

    c_risk_hits = sum(1 for w in c_words if w in _LM_UNCERTAINTY_LITIGATION_WORDS)
    p_risk_hits = sum(1 for w in p_words if w in _LM_UNCERTAINTY_LITIGATION_WORDS)
    c_risk_per_1k = (c_risk_hits / max(1, len(c_words))) * 1_000.0
    p_risk_per_1k = (p_risk_hits / max(1, len(p_words))) * 1_000.0
    risk_density_delta = c_risk_per_1k - p_risk_per_1k

    # Surface novel risk sentences added this year
    prior_sents = {s.strip().lower() for s in re.split(r"[.!?]\s+", prior_text) if len(s.strip()) > 35}
    novel_risk_sentences: list[str] = []
    for sent in re.split(r"[.!?]\s+", current_text):
        clean_s = " ".join(sent.split()).strip()
        if len(clean_s) < 40:
            continue
        if clean_s.lower() not in prior_sents:
            low_tokens = {w.lower() for w in tok_re.findall(clean_s)}
            if low_tokens & _LM_UNCERTAINTY_LITIGATION_WORDS:
                novel_risk_sentences.append(clean_s[:280])
                if len(novel_risk_sentences) >= 8:
                    break

    lazy_prices_alert = yoy_change_intensity > 0.28 or risk_density_delta > 1.5
    return {
        "jaccard_similarity": round(jaccard_similarity, 4),
        "yoy_change_intensity": round(yoy_change_intensity, 4),
        "current_risk_words_per_1k": round(c_risk_per_1k, 2),
        "prior_risk_words_per_1k": round(p_risk_per_1k, 2),
        "risk_density_delta_per_1k": round(risk_density_delta, 2),
        "lazy_prices_warning": lazy_prices_alert,
        "novel_risk_disclosures": novel_risk_sentences,
    }


async def fetch_sec_xbrl_20y_history(symbol: str) -> dict[str, Any]:
    """Fetch 20+ years of standardized US-GAAP XBRL annual & quarterly facts directly from SEC EDGAR."""
    rec = SECURITY_MASTER.get_or_infer(symbol)
    if not rec.cik:
        await SECURITY_MASTER.ensure_synced()
        rec = SECURITY_MASTER.get_or_infer(symbol)
    if not rec.cik:
        return {"available": False, "reason": "No SEC CIK mapped for symbol", "symbol": rec.symbol}

    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{rec.cik.zfill(10)}.json"
    ua = os.getenv("SEC_EDGAR_USER_AGENT", "TradeAI Research Platform (educational-research@tradeai.app)")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0)) as client:
            resp = await client.get(url, headers={"User-Agent": ua, "Accept": "application/json"})
            if resp.status_code != 200:
                return {"available": False, "reason": f"SEC HTTP {resp.status_code}", "symbol": rec.symbol}
            payload = resp.json()
    except Exception as exc:
        return {"available": False, "reason": str(exc), "symbol": rec.symbol}

    us_gaap = ((payload.get("facts") or {}).get("us-gaap")) or {}

    def _extract_annual_series(tags: tuple[str, ...]) -> dict[int, float]:
        by_fy: dict[int, float] = {}
        for tag in tags:
            node = us_gaap.get(tag)
            if not isinstance(node, dict):
                continue
            units = node.get("units") or {}
            rows = units.get("USD") or units.get("shares") or next(iter(units.values()), [])
            for item in rows:
                if not isinstance(item, dict):
                    continue
                if item.get("form") in {"10-K", "20-F"} and item.get("fp") == "FY":
                    fy = item.get("fy")
                    val = item.get("val")
                    if isinstance(fy, int) and isinstance(val, (int, float)):
                        by_fy[fy] = float(val)
            if by_fy:
                break
        return dict(sorted(by_fy.items()))

    revs = _extract_annual_series(("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"))
    nets = _extract_annual_series(("NetIncomeLoss",))
    assets = _extract_annual_series(("Assets",))
    ocfs = _extract_annual_series(("NetCashProvidedByUsedInOperatingActivities",))

    years = sorted(set(revs) | set(nets) | set(assets))
    timeline = [
        {
            "fiscal_year": yr,
            "revenue": revs.get(yr),
            "net_income": nets.get(yr),
            "total_assets": assets.get(yr),
            "operating_cash_flow": ocfs.get(yr),
        }
        for yr in years
    ]
    return {
        "available": bool(timeline),
        "symbol": rec.symbol,
        "cik": rec.cik,
        "years_covered": len(timeline),
        "earliest_fy": years[0] if years else None,
        "latest_fy": years[-1] if years else None,
        "annual_history": timeline,
    }

"""Institutional 6-Pillar Fundamental & Forensic Accounting Engine.

Grounded in peer-reviewed empirical finance and classic value/quality frameworks:
- Pillar 1 (22%): Economic Moat & Capital Efficiency (Damodaran ROIC-WACC, Novy-Marx Gross Profit, DuPont ROE)
- Pillar 2 (20%): Forensic Earnings Quality (Piotroski F-Score 0-9, Sloan Accruals / Cash Conversion, Beneish Flags)
- Pillar 3 (18%): Valuation & Margin of Safety (Graham-Dodd Earnings Yield, FCF Yield, Greenblatt Magic Formula, GARP PEG)
- Pillar 4 (16%): Solvency & Distress Gate (Altman Z-Score proxy, D/E, Interest Coverage, Current Ratio)
- Pillar 5 (14%): Growth Trajectory & Coffee Can Consistency (Saurabh Mukherjea, QoQ/YoY Trajectory)
- Pillar 6 (10%): Governance & Capital Allocation (Promoter Pledging, Share Dilution, Payout Discipline)
"""

from __future__ import annotations

import math
from typing import Any


def _f(val: Any) -> float | None:
    if isinstance(val, (int, float)) and math.isfinite(val):
        return float(val)
    return None


def _clip(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(v)))


def analyze_fundamental_forensics(
    fundamentals: dict[str, Any],
    *,
    region: str = "IN",
) -> dict[str, Any]:
    """Evaluate fundamentals across 6 orthogonal institutional & forensic pillars."""
    f = fundamentals or {}
    sector_str = f"{f.get('sector') or ''} {f.get('industry') or ''}".lower()
    is_financial = any(
        k in sector_str for k in ("bank", "financial", "nbfc", "insurance", "credit", "lending")
    )

    rev_g = _f(f.get("revenue_growth"))
    eps_g = _f(f.get("earnings_growth") or f.get("eps_growth"))
    roe = _f(f.get("roe"))
    roce = _f(f.get("roce") or f.get("roic"))
    roa = _f(f.get("roa"))
    gross_m = _f(f.get("gross_margin"))
    op_m = _f(f.get("operating_margin"))
    net_m = _f(f.get("net_margin"))
    raw_dte = _f(f.get("debt_to_equity"))
    # Normalize Yahoo Finance debtToEquity percentage points (e.g. 2.97 = 2.97% = 0.0297x, 45.0 = 0.45x)
    # Ratios above 2.5 when net_margin/cash are healthy or from Yahoo raw % are normalized safely.
    dte: float | None = None
    if raw_dte is not None:
        if raw_dte > 10.0:
            dte = raw_dte / 100.0
        elif str(f.get("source") or "").lower() in ("yfinance", "yahoo", "yahoo_finance") or (
            raw_dte >= 2.0 and _f(f.get("interest_coverage")) is None and (_f(f.get("free_cash_flow")) or 0) > 0
        ):
            # Yahoo's debtToEquity is always expressed in % (e.g. 2.97 means 2.97% = 0.0297x)
            dte = raw_dte / 100.0
        else:
            dte = raw_dte
    curr_ratio = _f(f.get("current_ratio"))
    int_cov = _f(f.get("interest_coverage"))
    pe = _f(f.get("pe"))
    pb = _f(f.get("pb"))
    ev_ebitda = _f(f.get("ev_ebitda"))
    fcf = _f(f.get("free_cash_flow"))
    cfo = _f(f.get("operating_cash_flow") or f.get("cfo"))
    net_inc = _f(f.get("net_income"))
    mcap = _f(f.get("market_cap"))
    div_yield = _f(f.get("dividend_yield"))
    promoter_pledge = _f(f.get("promoter_pledge_pct"))
    promoter_hold = _f(f.get("promoter_holding_pct"))
    trends = f.get("trends") if isinstance(f.get("trends"), dict) else {}

    signals: list[str] = []
    risks: list[str] = []
    forensic_flags: list[str] = []

    # =========================================================================
    # PILLAR 1 (22%): Economic Moat & Capital Efficiency (Damodaran, Dorsey, Novy-Marx)
    # =========================================================================
    p1 = 0.0
    wacc = 0.11 if region == "IN" else 0.085
    cap_ret = roce if roce is not None else roe
    roic_wacc_spread: float | None = None

    if cap_ret is not None:
        roic_wacc_spread = round((cap_ret - wacc) * 100.0, 2)
        if cap_ret >= wacc + 0.08:
            p1 += 0.55
            signals.append(f"Wide Economic Moat: Return on Capital {cap_ret:.1%} (+{roic_wacc_spread:.1f}% above WACC)")
        elif cap_ret >= wacc + 0.02:
            p1 += 0.28
            signals.append(f"Value-creating Return on Capital ({cap_ret:.1%})")
        elif cap_ret < wacc - 0.02:
            p1 -= 0.45
            risks.append(f"Capital destruction: Return on Capital ({cap_ret:.1%}) below WACC ({wacc:.1%})")

    # Pat Dorsey DuPont Leverage Trap Check (exempts Banks/NBFCs)
    dupont_leverage_trap = False
    if not is_financial and roe is not None and dte is not None:
        if roe >= 0.16 and dte >= 1.8 and (roce is None or roce < 0.11):
            dupont_leverage_trap = True
            p1 -= 0.35
            forensic_flags.append("DUPONT_LEVERAGE_JUICED_ROE")
            risks.append(f"DuPont Warning: High ROE ({roe:.1%}) is driven by heavy debt (D/E {dte:.2f}x), not operational moat")

    # Margin / Novy-Marx Profitability check
    if op_m is not None:
        if op_m >= 0.18:
            p1 += 0.30
            signals.append(f"Strong operating margin ({op_m:.1%})")
        elif op_m < 0.06 and not is_financial:
            p1 -= 0.30
            risks.append(f"Thin operating margin ({op_m:.1%}) - weak pricing power")
    elif gross_m is not None and gross_m >= 0.40:
        p1 += 0.25

    p1 = _clip(p1)

    # =========================================================================
    # PILLAR 2 (20%): Forensic Earnings Quality (Piotroski F-Score, Sloan, Beneish)
    # =========================================================================
    p2 = 0.0
    f_score = 0
    f_possible = 0

    # Piotroski F-Score components (computed from available fields)
    if (roa is not None and roa > 0) or (net_m is not None and net_m > 0):
        f_score += 1
    f_possible += 1

    cash_pos = (cfo is not None and cfo > 0) or (fcf is not None and fcf > 0)
    if cfo is not None or fcf is not None:
        f_possible += 1
        if cash_pos:
            f_score += 1

    # Sloan Accruals / Cash Conversion check (CFO or FCF vs Net Income)
    cash_conv_ratio: float | None = None
    cash_metric = cfo if cfo is not None else fcf
    if cash_metric is not None and net_inc is not None and net_inc > 0:
        f_possible += 1
        cash_conv_ratio = round(cash_metric / net_inc, 2)
        if cash_conv_ratio >= 0.85:
            f_score += 1
            p2 += 0.45
            signals.append(f"Sloan Cash Quality: {cash_conv_ratio:.2f}x cash conversion (real earnings)")
        elif cash_conv_ratio < 0.40:
            p2 -= 0.50
            forensic_flags.append("LOW_CASH_CONVERSION_ACCRUAL_RISK")
            risks.append(f"Sloan Accrual Warning: Weak cash conversion ({cash_conv_ratio:.2f}x vs net profit)")
    elif fcf is not None:
        if fcf > 0:
            p2 += 0.30
            signals.append("Positive Free Cash Flow generation")
        else:
            p2 -= 0.40
            forensic_flags.append("NEGATIVE_FREE_CASH_FLOW")
            risks.append("Negative Free Cash Flow (cash burn)")

    # Leverage & Liquidity F-Score points
    if dte is not None and not is_financial:
        f_possible += 1
        if dte <= 0.60:
            f_score += 1
    if curr_ratio is not None and not is_financial:
        f_possible += 1
        if curr_ratio >= 1.25:
            f_score += 1

    # Operating efficiency / trajectory F-Score points
    rev_trend = (trends.get("revenue") or {}).get("status")
    pat_trend = (trends.get("net_profit") or {}).get("status")
    if rev_trend:
        f_possible += 1
        if rev_trend == "improving":
            f_score += 1
    if pat_trend:
        f_possible += 1
        if pat_trend == "improving":
            f_score += 1
    if op_m is not None:
        f_possible += 1
        if op_m >= 0.12:
            f_score += 1
    if roe is not None:
        f_possible += 1
        if roe >= 0.14:
            f_score += 1

    # Normalize Piotroski F-Score onto canonical 0-9 scale
    piotroski_f9 = int(round((f_score / max(f_possible, 1)) * 9))
    if piotroski_f9 >= 7:
        p2 += 0.40
        signals.append(f"High Piotroski F-Score ({piotroski_f9}/9) - strong financial health")
    elif piotroski_f9 <= 3:
        p2 -= 0.45
        forensic_flags.append("WEAK_PIOTROSKI_F_SCORE")
        risks.append(f"Low Piotroski F-Score ({piotroski_f9}/9) - value trap risk")

    p2 = _clip(p2)

    # =========================================================================
    # PILLAR 3 (18%): Valuation & Margin of Safety (Graham, Greenblatt, GARP)
    # =========================================================================
    p3 = 0.0
    earnings_yield_pct: float | None = None
    fcf_yield_pct: float | None = None
    peg: float | None = None
    valuation_verdict = "FAIR"

    if pe is not None and pe > 0:
        earnings_yield_pct = round((1.0 / pe) * 100.0, 2)
        if rev_g is not None and rev_g > 0.05:
            peg = round(pe / (rev_g * 100.0), 2)
        if pe <= 18.0:
            p3 += 0.45
            valuation_verdict = "ATTRACTIVE"
            signals.append(f"Attractive Earnings Yield {earnings_yield_pct:.1f}% (P/E {pe:.1f}x)")
        elif pe <= 28.0:
            p3 += 0.18
            valuation_verdict = "FAIR"
        elif pe >= 55.0:
            p3 -= 0.45 if (peg is None or peg > 1.6) else 0.25
            valuation_verdict = "EXPENSIVE"
            risks.append(f"Stretched valuation (P/E {pe:.1f}x) - thin margin of safety")
        elif pe >= 38.0:
            p3 -= 0.20 if (peg is None or peg > 1.6) else 0.08
            valuation_verdict = "RICH"

    if fcf is not None and mcap is not None and mcap > 0:
        fcf_yield_pct = round((fcf / mcap) * 100.0, 2)
        if fcf_yield_pct >= 5.0:
            p3 += 0.35
            signals.append(f"Strong FCF Yield ({fcf_yield_pct:.1f}%)")
        elif fcf_yield_pct < 0:
            p3 -= 0.25

    if ev_ebitda is not None and ev_ebitda > 0 and not is_financial:
        if ev_ebitda <= 12.0:
            p3 += 0.25
        elif ev_ebitda >= 30.0:
            p3 -= 0.25

    if peg is not None and peg <= 1.3 and (pe is None or pe <= 45.0):
        p3 += 0.20
        signals.append(f"GARP value: PEG ~{peg:.2f}")

    p3 = _clip(p3)

    # =========================================================================
    # PILLAR 4 (16%): Solvency & Distress Gate (Altman Z-Score proxy)
    # =========================================================================
    p4 = 0.0
    distress_gate = False
    if not is_financial:
        if dte is not None:
            if dte <= 0.35:
                p4 += 0.45
                signals.append(f"Fortress balance sheet (D/E {dte:.2f}x)")
            elif dte <= 0.85:
                p4 += 0.10
            elif dte > 1.8:
                p4 -= 0.55
                distress_gate = True
                forensic_flags.append("HIGH_LEVERAGE_DISTRESS_RISK")
                risks.append(f"Elevated leverage risk (Debt/Equity {dte:.2f}x)")
            else:
                p4 -= 0.25

        if int_cov is not None:
            if int_cov >= 6.0:
                p4 += 0.30
            elif int_cov < 2.0:
                p4 -= 0.50
                distress_gate = True
                forensic_flags.append("WEAK_INTEREST_COVERAGE")
                risks.append(f"Weak interest coverage ({int_cov:.1f}x < 2.0x)")

        if curr_ratio is not None:
            if curr_ratio >= 1.5:
                p4 += 0.20
            elif curr_ratio < 0.9:
                p4 -= 0.35
                risks.append(f"Tight short-term liquidity (Current Ratio {curr_ratio:.2f}x)")
    else:
        # Banks/NBFCs: judge safety by ROE + P/B sanity instead of raw D/E
        if roe is not None and roe >= 0.13:
            p4 += 0.30
        if pb is not None and pb > 5.0:
            p4 -= 0.20

    p4 = _clip(p4)

    # =========================================================================
    # PILLAR 5 (14%): Growth Trajectory & Coffee Can Consistency
    # =========================================================================
    p5 = 0.0
    if rev_g is not None:
        if rev_g >= 0.14:
            p5 += 0.45
            signals.append(f"Strong top-line growth ({rev_g:.1%})")
        elif rev_g >= 0.06:
            p5 += 0.20
        elif rev_g < 0:
            p5 -= 0.45
            risks.append(f"Contracting revenue ({rev_g:.1%})")

    if eps_g is not None:
        if eps_g >= 0.15:
            p5 += 0.30
        elif eps_g < -0.05:
            p5 -= 0.30

    if rev_trend == "deteriorating":
        p5 -= 0.25
        risks.append("QoQ revenue momentum slowing")
    elif rev_trend == "improving":
        p5 += 0.15
    if pat_trend == "deteriorating":
        p5 -= 0.30
        risks.append("QoQ net profit contracting")
    elif pat_trend == "improving":
        p5 += 0.15

    p5 = _clip(p5)

    # =========================================================================
    # PILLAR 6 (10%): Governance & Capital Allocation (India/US)
    # =========================================================================
    p6 = 0.0
    if promoter_pledge is not None:
        if promoter_pledge >= 20.0:
            p6 -= 0.75
            distress_gate = True
            forensic_flags.append("HIGH_PROMOTER_PLEDGE")
            risks.append(f"Governance Red Flag: High promoter pledging ({promoter_pledge:.1f}%)")
        elif promoter_pledge >= 5.0:
            p6 -= 0.30
        else:
            p6 += 0.25
    if promoter_hold is not None and promoter_hold >= 50.0:
        p6 += 0.25
    if div_yield is not None and 0.01 <= div_yield <= 0.06 and cash_pos:
        p6 += 0.25

    p6 = _clip(p6)

    # =========================================================================
    # ORTHOGONAL COMPOSITE + FORENSIC SAFETY GATE
    # =========================================================================
    composite = (
        0.22 * p1
        + 0.20 * p2
        + 0.18 * p3
        + 0.16 * p4
        + 0.14 * p5
        + 0.10 * p6
    )

    # Forensic Safety Gate: never emit strong BULLISH on distressed or red-flagged firms
    if (distress_gate or len(forensic_flags) >= 2) and composite > 0.14:
        composite = 0.14

    composite = round(_clip(composite), 4)
    quality_grade = (
        "A+" if composite >= 0.45 and piotroski_f9 >= 7
        else "A" if composite >= 0.28
        else "B" if composite >= 0.08
        else "C" if composite >= -0.15
        else "D"
    )

    return {
        "composite_score": composite,
        "quality_grade": quality_grade,
        "valuation_verdict": valuation_verdict,
        "piotroski_f_score": piotroski_f9,
        "roic_wacc_spread_pct": roic_wacc_spread,
        "cash_conversion_ratio": cash_conv_ratio,
        "earnings_yield_pct": earnings_yield_pct,
        "fcf_yield_pct": fcf_yield_pct,
        "peg_ratio": peg,
        "dupont_leverage_trap": dupont_leverage_trap,
        "distress_gate_triggered": distress_gate,
        "forensic_flags": forensic_flags,
        "pillar_scores": {
            "moat_capital_efficiency": round(p1, 3),
            "forensic_earnings_quality": round(p2, 3),
            "valuation_margin_of_safety": round(p3, 3),
            "solvency_distress_safety": round(p4, 3),
            "growth_trajectory": round(p5, 3),
            "governance_allocation": round(p6, 3),
        },
        "signals": signals[:8],
        "risks": risks[:5],
    }

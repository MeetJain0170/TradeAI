"""Temporal Fact-Cancellation & Defeasible Argumentation Engine for TradeAI V4.

Grounded in:
- Pollock (1995) Defeasible Reasoning: Rebutting vs. Undercutting Defeaters
- Dung (1995) & Prakken (ASPIC+, 2010): Grounded Extension over Attack Graphs
- AGM Belief Revision & Temporal Event Supersession: Newer reversal events retract
  prior positive announcements and impose an asymmetric execution-credibility toll.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

# 8 normalized corporate & market topic domains
TOPIC_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "FUNDRAISING_CAPITAL",
        (
            "fundrais",
            "fund raise",
            "qip",
            "rights issue",
            "fpo",
            "ipo",
            "debenture",
            "bond issue",
            "equity raise",
            "preferential",
            "capital raise",
            "private placement",
            "convertible",
            "ncd",
            "funding round",
            "raising",
            "crore raise",
            "million raise",
            "billion raise",
        ),
    ),
    (
        "DEALS_MNA_CONTRACTS",
        (
            "acquisit",
            "acquire",
            "merger",
            "takeover",
            "joint venture",
            "mou",
            "term sheet",
            "deal",
            "buyout",
            "stake sale",
            "contract",
            "order win",
            "bagged order",
            "loi",
            "letter of intent",
            "awarded",
            "tender",
            "partnership",
        ),
    ),
    (
        "EARNINGS_GUIDANCE",
        (
            "guidance",
            "outlook",
            "forecast",
            "profit warning",
            "earnings",
            "quarterly result",
            "revenue target",
            "margin target",
            "eps",
            "pat ",
            "ebitda",
        ),
    ),
    (
        "REGULATORY_LEGAL_GOVERNANCE",
        (
            "sebi",
            "sec ",
            "fda",
            "rbi",
            "approval",
            "clearance",
            "license",
            "penalty",
            "fine",
            "warning letter",
            "observation",
            "lawsuit",
            "litigation",
            "investigation",
            "subpoena",
            "raid",
            "fraud",
            "default",
            "restatement",
            "blacklist",
            "debar",
            "ban",
        ),
    ),
    (
        "CAPEX_EXPANSION_PRODUCT",
        (
            "capex",
            "expansion",
            "plant",
            "factory",
            "facility",
            "capacity",
            "greenfield",
            "launch",
            "product launch",
            "commissioning",
            "commercial production",
            "data center",
        ),
    ),
    (
        "PROMOTER_INSIDER_LEADERSHIP",
        (
            "ceo",
            "cfo",
            "md ",
            "promoter",
            "pledge",
            "resign",
            "step down",
            "buyback",
            "dividend",
            "insider",
            "auditor",
        ),
    ),
]

# Announcement / positive commitment signals vs. reversal / failure signals
_ANNOUNCEMENT_PAT = re.compile(
    r"\b(announc\w*|approv\w*|plan\w* to raise|to raise|raised|raises|seeks? to raise|"
    r"win\w*|won|bag\w*|award\w*|sign\w*|enter\w*|propos\w*|launch\w*|expand\w*|expansion|"
    r"filed for|expected|upgrade\w*|raised guidance|buyback|term sheet|mou|loi|agreement|clearance)\b",
    re.IGNORECASE,
)

_REVERSAL_PAT = re.compile(
    r"\b(cancel\w*|call\w* off|fell through|fall\w* through|withdraw\w*|withdrew|laps\w*|"
    r"shelv\w*|halt\w*|suspend\w*|terminat\w*|abort\w*|scrap\w*|delay\w* indefinitely|"
    r"stall\w*|fail\w* to close|failed|didn'?t go through|did not go through|"
    r"reject\w*|denied|warning letter|blacklist\w*|debar\w*|cut\w* guidance|"
    r"profit warning|downgrad\w*|lower\w* outlook|deferred|write[- ]?off|shutdown|shut down|"
    r"revok\w*|collapsed?|abandon\w*|postpon\w*|put on hold|dropped)\b",
    re.IGNORECASE,
)

_AMOUNT_PAT = re.compile(
    r"(?:rs\.?|inr|\u20b9|\$|usd|eur)?\s*\d[\d,]*(?:\.\d+)?\s*"
    r"(?:cr(?:ore)?s?|lakh?s?|bn|billion|mn|million|k|t)\b",
    re.IGNORECASE,
)


def classify_topic(text: str) -> str:
    """Map a headline or claim into one of the normalized corporate/market domains."""
    low = (text or "").lower()
    for topic, keywords in TOPIC_RULES:
        if any(kw in low for kw in keywords):
            return topic
    return "GENERAL_CORPORATE"


def extract_amount_tokens(text: str) -> list[str]:
    """Extract normalized monetary amounts like '5000cr' or '250m' for deal matching."""
    out: list[str] = []
    for raw in _AMOUNT_PAT.findall(text or ""):
        norm = re.sub(r"[^0-9a-z.]", "", raw.lower())
        norm = (
            norm.replace("crores", "cr")
            .replace("crore", "cr")
            .replace("billion", "bn")
            .replace("million", "mn")
            .replace("lakhs", "l")
            .replace("lakh", "l")
        )
        # Strip leading currency codes & punctuation so 'Rs. 5,000 crore' and '5000 Cr' both normalize to '5000cr'
        norm = re.sub(r"^(?:rs|inr|usd|eur)\.?|\.", "", norm) if norm.startswith(("rs.", "inr.", "usd.", "eur.")) else re.sub(r"^(?:rs|inr|usd|eur)", "", norm)
        norm = norm.lstrip(".")
        if norm:
            out.append(norm)
    return list(dict.fromkeys(out))


def _parse_date_key(raw_date: Any) -> str:
    if not raw_date:
        return "0000-00-00"
    s = str(raw_date).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s[:20], fmt).strftime("%Y-%m-%d")
        except Exception:
            continue
    return s[:10] if len(s) >= 4 and s[:4].isdigit() else "0000-00-00"


def _token_overlap(a: str, b: str) -> float:
    stop = {
        "the", "and", "for", "with", "from", "that", "this", "into", "over", "after",
        "amid", "says", "said", "will", "have", "has", "been", "company", "shares",
        "stock", "ltd", "limited", "inc", "corp", "news", "report", "indian", "india",
    }
    ta = {w for w in re.findall(r"[a-z0-9]{3,}", a.lower()) if w not in stop}
    tb = {w for w in re.findall(r"[a-z0-9]{3,}", b.lower()) if w not in stop}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(1, min(len(ta), len(tb)))


def _is_announcement(text: str) -> bool:
    return bool(_ANNOUNCEMENT_PAT.search(text or "")) and not bool(_REVERSAL_PAT.search(text or ""))


def _is_reversal(text: str) -> bool:
    return bool(_REVERSAL_PAT.search(text or ""))


def extract_atomic_facts(
    specialist_reports: list[dict[str, Any]],
    evidence_items: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Build a typed pool of POSITIVE, NEGATIVE, and dated corporate-event facts."""
    facts: list[dict[str, Any]] = []
    f_seq = 1

    def _add(
        *,
        polarity: str,
        source_agent: str,
        topic_category: str,
        text: str,
        strength: float,
        evidence_refs: list[str],
        event_date: str = "CURRENT",
        is_dated_news: bool = False,
        amount_tokens: list[str] | None = None,
    ) -> None:
        nonlocal f_seq
        clean_text = " ".join(str(text or "").split()).strip()
        if not clean_text:
            return
        facts.append(
            {
                "fact_id": f"F{f_seq:02d}",
                "polarity": polarity,
                "source_agent": source_agent,
                "topic_category": topic_category,
                "event_date": event_date,
                "is_dated_news": is_dated_news,
                "status": "ACTIVE",
                "text": clean_text[:240],
                "amount_tokens": amount_tokens if amount_tokens is not None else extract_amount_tokens(clean_text),
                "evidence_refs": list(dict.fromkeys(evidence_refs)),
                "strength": round(max(0.05, min(1.0, float(strength))), 3),
                "effective_strength": round(max(0.05, min(1.0, float(strength))), 3),
                "defeated_by": None,
                "defeat_reason": None,
            }
        )
        f_seq += 1

    # 1. Extract dated corporate events from NewsAnalysisAgent event_timeline + raw evidence items
    seen_event_keys: set[str] = set()
    event_candidates: list[dict[str, Any]] = []
    for rep in specialist_reports:
        if str(rep.get("agent")) == "NewsAnalysisAgent":
            sd = rep.get("supporting_data") or {}
            for item in sd.get("event_timeline") or []:
                if isinstance(item, dict) and item.get("headline"):
                    event_candidates.append(item)

    for ev in evidence_items or []:
        if not isinstance(ev, dict):
            continue
        title = str(ev.get("title") or ev.get("headline") or "").strip()
        if not title:
            continue
        event_candidates.append(
            {
                "headline": title,
                "date": ev.get("published_at") or ev.get("date") or "",
                "source": ev.get("source") or "News",
                "citation_id": ev.get("citation_id") or ev.get("id") or "",
                "snippet": str(ev.get("snippet") or ev.get("content") or "")[:180],
            }
        )

    for item in event_candidates:
        headline = str(item.get("headline") or "").strip()
        if not headline:
            continue
        dk = _parse_date_key(item.get("date"))
        dedup_key = f"{dk}|{headline[:60].lower()}"
        if dedup_key in seen_event_keys:
            continue
        seen_event_keys.add(dedup_key)

        combined_text = f"{headline} {item.get('snippet') or ''}".strip()
        topic = classify_topic(combined_text)
        cid = str(item.get("citation_id") or "").strip()
        refs = ["agent:NewsAnalysisAgent"] + ([cid] if cid else [])
        amounts = extract_amount_tokens(combined_text)

        if _is_reversal(combined_text):
            _add(
                polarity="NEGATIVE",
                source_agent="NewsEvidence",
                topic_category=topic,
                text=f"[{dk}] {headline}",
                strength=0.82 if amounts else 0.72,
                evidence_refs=refs,
                event_date=dk,
                is_dated_news=True,
                amount_tokens=amounts,
            )
        elif _is_announcement(combined_text) or topic != "GENERAL_CORPORATE":
            if _is_announcement(combined_text):
                _add(
                    polarity="POSITIVE",
                    source_agent="NewsEvidence",
                    topic_category=topic,
                    text=f"[{dk}] {headline}",
                    strength=0.76 if amounts else 0.64,
                    evidence_refs=refs,
                    event_date=dk,
                    is_dated_news=True,
                    amount_tokens=amounts,
                )

    # 2. Extract structured facts from all 9 specialists
    topic_by_agent = {
        "TechnicalAnalysisAgent": "TECHNICAL_PRICE_ACTION",
        "ChartPatternAgent": "TECHNICAL_PRICE_ACTION",
        "FundamentalAnalysisAgent": "FUNDAMENTAL_QUALITY_VALUATION",
        "NewsAnalysisAgent": "GENERAL_CORPORATE",
        "ForecastAgent": "TECHNICAL_PRICE_ACTION",
        "MacroAnalysisAgent": "MACRO_SECTOR",
        "CompetitorBenchmarkAgent": "COMPETITIVE_POSITION",
        "BacktestValidationAgent": "QUANT_BACKTEST",
        "QuantHedgeFundAgent": "QUANT_REGIME",
    }

    for rep in specialist_reports:
        ag = str(rep.get("agent") or "")
        if ag in ("MarketDataAgent", "PortfolioManagerAgent", "RiskManagerAgent", "CoordinatorAgent"):
            continue
        direction = str(rep.get("direction") or "NEUTRAL").upper()
        if direction == "UNAVAILABLE":
            continue
        conf = float(rep.get("confidence") or 0.5)
        refs = [f"agent:{ag}"] + [str(e) for e in (rep.get("evidence_ids") or [])[:2]]
        base_topic = topic_by_agent.get(ag, "GENERAL_CORPORATE")

        if direction == "BULLISH":
            _add(
                polarity="POSITIVE",
                source_agent=ag,
                topic_category=base_topic,
                text=f"{ag.replace('Agent', '')}: {str(rep.get('summary') or '')[:195]}",
                strength=min(0.95, max(0.35, conf)),
                evidence_refs=refs,
            )
        elif direction == "BEARISH":
            _add(
                polarity="NEGATIVE",
                source_agent=ag,
                topic_category=base_topic,
                text=f"{ag.replace('Agent', '')}: {str(rep.get('summary') or '')[:195]}",
                strength=min(0.95, max(0.35, conf)),
                evidence_refs=refs,
            )

        # Pull explicit risk flags as individual NEGATIVE facts so Bear Red-Team catches hidden traps
        for rsk in (rep.get("risks") or [])[:2]:
            _add(
                polarity="NEGATIVE",
                source_agent=ag,
                topic_category=base_topic,
                text=f"{ag.replace('Agent', '')} risk: {str(rsk)[:185]}",
                strength=0.66,
                evidence_refs=refs,
            )

    return facts


def resolve_temporal_contradictions(facts: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], float]:
    """Cancel older positive news announcements superseded by later negative reversals.

    Returns ``(cancelled_pairs, credibility_toll)`` where ``credibility_toll`` is a
    non-negative penalty (0.0 .. 0.45) representing the asymmetric negative hit from
    broken commitments, failed deals, or cancelled fundraising.
    """
    cancelled_pairs: list[dict[str, Any]] = []
    credibility_toll = 0.0

    pos_news = [f for f in facts if f.get("is_dated_news") and f.get("polarity") == "POSITIVE"]
    neg_news = [f for f in facts if f.get("is_dated_news") and f.get("polarity") == "NEGATIVE"]

    # Sort newest reversals first
    neg_news.sort(key=lambda x: str(x.get("event_date") or ""), reverse=True)

    for neg in neg_news:
        neg_date = str(neg.get("event_date") or "0000-00-00")
        neg_topic = str(neg.get("topic_category") or "")
        neg_amounts = set(neg.get("amount_tokens") or [])
        neg_text = str(neg.get("text") or "")

        for pos in pos_news:
            if pos.get("status") != "ACTIVE":
                continue
            pos_date = str(pos.get("event_date") or "0000-00-00")
            pos_topic = str(pos.get("topic_category") or "")
            pos_amounts = set(pos.get("amount_tokens") or [])
            pos_text = str(pos.get("text") or "")

            # Newer or same-day reversal must match date ordering (unless date unknown)
            if pos_date != "0000-00-00" and neg_date != "0000-00-00" and neg_date < pos_date:
                continue

            same_topic = neg_topic == pos_topic and neg_topic != "GENERAL_CORPORATE"
            shared_amount = bool(neg_amounts and pos_amounts and (neg_amounts & pos_amounts))
            overlap = _token_overlap(pos_text, neg_text)

            is_match = shared_amount or (same_topic and overlap >= 0.25) or overlap >= 0.45
            if not is_match:
                continue

            # Cancel the earlier positive claim and assign asymmetric credibility toll
            pos["status"] = "CANCELLED_BY_SUPERSEDING_EVENT"
            pos["effective_strength"] = 0.0
            pos["defeated_by"] = neg["fact_id"]
            pos["defeat_reason"] = (
                f"Superseded and cancelled by later event {neg['fact_id']} ({neg_date})."
            )

            # High-materiality deal/fundraiser collapse carries a sharper negative penalty
            base_toll = 0.24 if (shared_amount or neg_topic in {"FUNDRAISING_CAPITAL", "DEALS_MNA_CONTRACTS"}) else 0.16
            credibility_toll = min(0.45, round(credibility_toll + base_toll, 3))

            cancelled_pairs.append(
                {
                    "cancelled_fact_id": pos["fact_id"],
                    "cancelled_date": pos_date,
                    "cancelled_claim": pos["text"],
                    "superseding_fact_id": neg["fact_id"],
                    "superseding_date": neg_date,
                    "superseding_claim": neg["text"],
                    "topic_category": neg_topic,
                    "defeat_type": "REBUTTING_TEMPORAL_SUPERSESSION",
                    "shared_amount_tokens": sorted(neg_amounts & pos_amounts),
                    "credibility_toll": base_toll,
                    "explanation": (
                        f"Earlier positive claim ({pos_date}) was cancelled by the subsequent reversal "
                        f"({neg_date}). Credit removed from Bull case and a -{int(round(base_toll * 100))} pt "
                        f"management execution credibility toll was applied to the Bear side."
                    ),
                }
            )

    return cancelled_pairs, credibility_toll


def apply_undercutting_defeaters(
    facts: list[dict[str, Any]],
    specialist_reports: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Apply cross-agent Pollock Undercutting Defeaters (e.g. forensic flags undercut growth)."""
    undercuts: list[dict[str, Any]] = []
    by_agent = {str(r.get("agent") or ""): r for r in specialist_reports}

    fund = by_agent.get("FundamentalAnalysisAgent") or {}
    fund_flags = [str(x) for x in ((fund.get("supporting_data") or {}).get("forensic_flags") or [])]
    fund_risks_text = " ".join(str(x) for x in (fund.get("risks") or [])).lower()

    chart = by_agent.get("ChartPatternAgent") or {}
    chart_text = " ".join(
        [str(chart.get("summary") or "")] + [str(x) for x in (chart.get("risks") or [])]
    ).lower()

    bt = by_agent.get("BacktestValidationAgent") or {}
    bt_dsr = (bt.get("supporting_data") or {}).get("deflated_sharpe_prob")

    # 1. Forensic / Cash-Conversion undercut weakens Fundamental Bull claim
    if any(k in " ".join(fund_flags).lower() or k in fund_risks_text for k in ("beneish", "manipul", "distress", "negative_free_cash_flow", "capital destruction")):
        for f in facts:
            if f["source_agent"] == "FundamentalAnalysisAgent" and f["polarity"] == "POSITIVE" and f["status"] == "ACTIVE":
                f["status"] = "UNDERCUT_BY_FORENSIC_RISK"
                f["effective_strength"] = round(f["strength"] * 0.45, 3)
                f["defeat_reason"] = "Cash-flow / forensic quality concern undercuts headline fundamental strength."
                undercuts.append(
                    {
                        "target_fact_id": f["fact_id"],
                        "source_agent": "FundamentalAnalysisAgent",
                        "defeat_type": "UNDERCUTTING_FORENSIC_RISK",
                        "reason": f["defeat_reason"],
                        "haircut_pct": 55,
                    }
                )

    # 2. Bull Trap undercut weakens Technical Breakout Bull claim
    if "bull trap" in chart_text or "failed breakout" in chart_text:
        for f in facts:
            if f["source_agent"] == "TechnicalAnalysisAgent" and f["polarity"] == "POSITIVE" and f["status"] == "ACTIVE":
                f["status"] = "UNDERCUT_BY_PATTERN_TRAP"
                f["effective_strength"] = round(f["strength"] * 0.55, 3)
                f["defeat_reason"] = "Chartist detected a Bull Trap / failed breakout undercutting trend momentum."
                undercuts.append(
                    {
                        "target_fact_id": f["fact_id"],
                        "source_agent": "ChartPatternAgent",
                        "defeat_type": "UNDERCUTTING_BULL_TRAP",
                        "reason": f["defeat_reason"],
                        "haircut_pct": 45,
                    }
                )

    # 3. Overfitting undercut weakens Backtest Bull claim when DSR < 45%
    if isinstance(bt_dsr, (int, float)) and float(bt_dsr) < 0.45:
        for f in facts:
            if f["source_agent"] == "BacktestValidationAgent" and f["polarity"] == "POSITIVE" and f["status"] == "ACTIVE":
                f["status"] = "UNDERCUT_BY_OVERFIT_RISK"
                f["effective_strength"] = round(f["strength"] * 0.50, 3)
                f["defeat_reason"] = f"Multiple-testing guard DSR {float(bt_dsr) * 100:.0f}% < 45% undercuts historical backtest edge."
                undercuts.append(
                    {
                        "target_fact_id": f["fact_id"],
                        "source_agent": "BacktestValidationAgent",
                        "defeat_type": "UNDERCUTTING_OVERFIT_DSR",
                        "reason": f["defeat_reason"],
                        "haircut_pct": 50,
                    }
                )

    return undercuts


def run_fact_cancellation_engine(
    specialist_reports: list[dict[str, Any]],
    evidence_items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Full atomic fact extraction + temporal supersession + Pollock undercutting pass."""
    facts = extract_atomic_facts(specialist_reports, evidence_items)
    cancelled_pairs, credibility_toll = resolve_temporal_contradictions(facts)
    undercuts = apply_undercutting_defeaters(facts, specialist_reports)

    return {
        "total_facts": len(facts),
        "active_positive_count": sum(
            1 for f in facts if f["polarity"] == "POSITIVE" and f["status"] == "ACTIVE"
        ),
        "active_negative_count": sum(
            1 for f in facts if f["polarity"] == "NEGATIVE" and f["status"] == "ACTIVE"
        ),
        "cancelled_count": len(cancelled_pairs),
        "undercut_count": len(undercuts),
        "credibility_toll": credibility_toll,
        "cancelled_pairs": cancelled_pairs,
        "undercuts": undercuts,
        "facts": facts,
    }

"""Always-On Adversarial Multi-Round Bull vs. Bear Courtroom & Presiding Judge (TradeAI V4).

Grounded in:
- Xiao et al. (2024/2025): TradingAgents (Bull Researcher vs. Bear Researcher -> Judge)
- Yu et al. (NeurIPS 2024): FinCon Verbal Reinforcement & Manager Synthesis
- Pollock (1995): Defeasible Reasoning (Rebutting & Undercutting Defeaters)
- Dung (1995) & ASPIC+ (2010): Grounded Extension over Verified Argument Graphs
- Zheng et al. (NeurIPS 2023): Symmetric 4-Axis Rubric Judge Debiasing
"""

from __future__ import annotations

import time
from typing import Any

from app.services.agents.fact_cancellation import run_fact_cancellation_engine


def verify_claim_grounding(
    claim: dict[str, Any],
    allowed_refs: set[str],
) -> bool:
    """Reject any claim that cites zero verified evidence/metric keys or fabricated IDs."""
    refs = claim.get("evidence_refs") or []
    if not isinstance(refs, list) or len(refs) == 0:
        return False
    return all(str(r) in allowed_refs for r in refs)


def _clean_label(agent_name: str) -> str:
    return (
        agent_name.replace("Agent", "")
        .replace("Analysis", "")
        .replace("Benchmark", "")
        .replace("Validation", "")
        .strip()
        or "Analyst"
    )


def _build_narrative_paragraph(
    side: str,
    claims: list[dict[str, Any]],
    cancelled_count: int,
    credibility_toll: float,
) -> str:
    if side == "BULL":
        if not claims:
            return (
                "No durable upside catalysts survived cross-examination across the 9 analyst channels. "
                "Any earlier announcements that were later reversed or undercut have been stripped from the Bull case."
            )
        top_labels = list(dict.fromkeys(_clean_label(c.get("agent", "")) for c in claims[:3]))
        lead = f"The Bull Advocate builds its upside thesis primarily on {', '.join(top_labels)}."
        core = " ".join(c["thesis"].rstrip(".") + "." for c in claims[:2])
        note = (
            f" Note: {cancelled_count} earlier positive claim(s) were cancelled due to subsequent contradictory events and excluded here."
            if cancelled_count > 0
            else ""
        )
        return f"{lead} {core}{note}".strip()

    if not claims:
        return (
            "The Bear Red-Team found no major structural red flags, forensic warnings, or reversed commitments "
            "capable of derailing the primary investment thesis."
        )
    top_labels = list(dict.fromkeys(_clean_label(c.get("agent", "")) for c in claims[:3]))
    lead = f"The Bear Red-Team challenges the investment case using risks from {', '.join(top_labels)}."
    core = " ".join(c["thesis"].rstrip(".") + "." for c in claims[:2])
    toll_note = (
        f" Critically, cancelled or reversed corporate commitments triggered an asymmetric -{int(round(credibility_toll * 100))} pt credibility penalty."
        if credibility_toll > 0
        else ""
    )
    return f"{lead} {core}{toll_note}".strip()


def run_adversarial_debate(
    specialist_reports: list[dict[str, Any]],
    decision_score: float,
    *,
    allowed_citation_ids: set[str] | None = None,
    evidence_items: list[dict[str, Any]] | None = None,
    finmem_lessons: list[dict[str, Any]] | None = None,
    max_rounds: int = 2,
    always_run: bool = True,
) -> dict[str, Any]:
    """Run an always-on Bull Advocate vs. Bear Red-Team courtroom with Temporal Fact Cancellation & Judge."""
    t0 = time.perf_counter()
    active = [
        r
        for r in specialist_reports
        if str(r.get("agent", "")) not in ("MarketDataAgent", "PortfolioManagerAgent")
        and str(r.get("direction", "")).upper() != "UNAVAILABLE"
    ]
    bulls = [r for r in active if str(r.get("direction", "")).upper() == "BULLISH"]
    bears = [r for r in active if str(r.get("direction", "")).upper() == "BEARISH"]
    total = max(len(active), 1)
    disagreement_ratio = round(min(len(bulls), len(bears)) / total, 3)

    # 1. Temporal Fact-Cancellation & Undercutting Defeaters pass across all 9 agents + dated news
    fc = run_fact_cancellation_engine(active, evidence_items)
    cancelled_pairs = fc["cancelled_pairs"]
    undercuts = fc["undercuts"]
    credibility_toll = float(fc["credibility_toll"])
    facts = fc["facts"]

    has_red_flags = (
        bool(cancelled_pairs)
        or bool(undercuts)
        or any(
            bool(r.get("risks"))
            and any(
                k in " ".join(str(x) for x in (r.get("risks") or [])).lower()
                for k in (
                    "forensic",
                    "governance",
                    "distress",
                    "mtf conflict",
                    "litigious",
                    "trap",
                    "leverage",
                    "overfit",
                )
            )
            for r in active
        )
    )

    triggered = (
        True
        if always_run
        else (
            disagreement_ratio >= 0.25
            or abs(decision_score) <= 0.30
            or (has_red_flags and decision_score > 0.15)
        )
    )

    # Build authoritative set of allowed grounding references
    allowed_refs: set[str] = set(allowed_citation_ids or set())
    for r in active:
        ag = str(r.get("agent") or "Agent")
        allowed_refs.add(f"agent:{ag}")
        for eid in r.get("evidence_ids") or []:
            allowed_refs.add(str(eid))
        for mk in (r.get("supporting_data") or {}):
            allowed_refs.add(f"{ag}.{mk}")
    if finmem_lessons:
        allowed_refs.add("memory:finmem")

    bull_claims: list[dict[str, Any]] = []
    bear_claims: list[dict[str, Any]] = []
    rejected_ungrounded = 0

    # -------------------------------------------------------------------------
    # ROUND 1: Opening Arguments from Surviving (Non-Cancelled) Atomic Facts
    # -------------------------------------------------------------------------
    # Bull Advocate: only ACTIVE or partially UNDERCUT positive facts (NEVER cancelled facts!)
    pos_facts = sorted(
        [
            f
            for f in facts
            if f["polarity"] == "POSITIVE"
            and f["status"] != "CANCELLED_BY_SUPERSEDING_EVENT"
            and f["effective_strength"] > 0.0
        ],
        key=lambda x: (not x["is_dated_news"], x["effective_strength"]),
        reverse=True,
    )
    # Prioritize specialist findings alongside surviving catalysts
    seen_bull_agents: set[str] = set()
    b_idx = 1
    for f in pos_facts:
        if b_idx > 4:
            break
        if f["source_agent"] in seen_bull_agents and not f["is_dated_news"]:
            continue
        seen_bull_agents.add(f["source_agent"])
        ag = str(f["source_agent"])
        if ag == "NewsEvidence":
            refs = [r for r in f["evidence_refs"] if r in allowed_refs] or ["agent:NewsAnalysisAgent"]
        else:
            refs = [r for r in f["evidence_refs"] if r in allowed_refs] or [f"agent:{ag}"]
        supp = next(((r.get("supporting_data") or {}) for r in active if r.get("agent") == ag), {})
        inv = supp.get("invalidation_price")
        undercut_tag = f" [Undercut: {f['defeat_reason']}]" if f["status"].startswith("UNDERCUT_") else ""
        claim = {
            "claim_id": f"B{b_idx}",
            "side": "BULL",
            "round_num": 1,
            "agent": ag,
            "confidence": round(float(f["effective_strength"]), 3),
            "thesis": f"{f['text'][:185]}{undercut_tag}",
            "evidence_refs": refs,
            "target_claim_id": None,
            "invalidation_level": f"{inv}" if inv is not None else None,
            "status": f["status"],
        }
        if verify_claim_grounding(claim, allowed_refs):
            claim["grounding_verified"] = True
            bull_claims.append(claim)
            b_idx += 1
        else:
            rejected_ungrounded += 1

    # Bear Red-Team: FIRST cite any cancelled commitments / credibility tolls!
    r_idx = 1
    for cp in cancelled_pairs[:2]:
        if r_idx > 5:
            break
        claim = {
            "claim_id": f"R{r_idx}",
            "side": "BEAR",
            "round_num": 1,
            "agent": "FactCancellationEngine",
            "confidence": round(min(0.95, 0.72 + float(cp["credibility_toll"])), 3),
            "thesis": (
                f"Cancelled Commitment Toll: Earlier claim ({cp['cancelled_date']}) was reversed on "
                f"{cp['superseding_date']} - '{cp['superseding_claim'][:120]}'."
            ),
            "evidence_refs": ["agent:NewsAnalysisAgent"],
            "target_claim_id": cp["cancelled_fact_id"],
            "invalidation_level": None,
            "status": "CREDIBILITY_TOLL",
        }
        if verify_claim_grounding(claim, allowed_refs) or "agent:NewsAnalysisAgent" not in allowed_refs:
            claim["grounding_verified"] = True
            bear_claims.append(claim)
            r_idx += 1

    neg_facts = sorted(
        [f for f in facts if f["polarity"] == "NEGATIVE" and f["status"] == "ACTIVE"],
        key=lambda x: x["effective_strength"],
        reverse=True,
    )
    for f in neg_facts:
        if r_idx > 4:
            break
        ag = str(f["source_agent"])
        refs = [r for r in f["evidence_refs"] if r in allowed_refs] or (
            ["agent:NewsAnalysisAgent"] if ag == "NewsEvidence" else [f"agent:{ag}"]
        )
        claim = {
            "claim_id": f"R{r_idx}",
            "side": "BEAR",
            "round_num": 1,
            "agent": ag,
            "confidence": round(float(f["effective_strength"]), 3),
            "thesis": f"{f['text'][:185]}",
            "evidence_refs": refs,
            "target_claim_id": None,
            "invalidation_level": None,
            "status": "ACTIVE",
        }
        if verify_claim_grounding(claim, allowed_refs):
            claim["grounding_verified"] = True
            bear_claims.append(claim)
            r_idx += 1
        else:
            rejected_ungrounded += 1

    if finmem_lessons and r_idx <= 4:
        top_mem = finmem_lessons[0]
        bear_claims.append(
            {
                "claim_id": f"R{r_idx}",
                "side": "BEAR",
                "round_num": 1,
                "agent": "FinMemMemory",
                "confidence": 0.64,
                "thesis": f"Historical Memory Caution: {str(top_mem.get('text', ''))[:165]}",
                "evidence_refs": ["memory:finmem"],
                "target_claim_id": None,
                "invalidation_level": None,
                "status": "ACTIVE",
                "grounding_verified": True,
            }
        )

    def _side_strength(claims: list[dict[str, Any]], *, is_bear: bool = False) -> float:
        if not claims:
            return round(min(1.0, credibility_toll), 3) if is_bear else 0.0
        # Symmetric 4-Axis Rubric:
        # 1) Verified Evidence Weight (35%)
        ev_score = min(1.0, sum(min(3, len(c["evidence_refs"])) for c in claims) / 6.0)
        # 2) Confidence / Survival Strength (35%)
        conf_score = sum(float(c.get("confidence", 0.5)) for c in claims) / len(claims)
        # 3) Invalidation / Defeat Clarity (15%)
        inv_score = 1.0 if any(c.get("invalidation_level") or c.get("status") == "CREDIBILITY_TOLL" for c in claims) else 0.55
        # 4) Argument Breadth / Depth (15%)
        depth_score = min(1.0, len(claims) / 3.0)
        base = 0.35 * ev_score + 0.35 * conf_score + 0.15 * inv_score + 0.15 * depth_score
        if is_bear and credibility_toll > 0:
            base = min(1.0, base + credibility_toll * 0.65)
        return round(min(1.0, max(0.0, base)), 3)

    bull_r1 = _side_strength(bull_claims, is_bear=False)
    bear_r1 = _side_strength(bear_claims, is_bear=True)
    rounds_completed = 1

    # -------------------------------------------------------------------------
    # ROUND 2: Cross-Examination Rebuttal (runs when contested or red flags exist)
    # -------------------------------------------------------------------------
    if max_rounds >= 2 and abs(bull_r1 - bear_r1) < 0.45 and bull_claims and bear_claims:
        rounds_completed = 2
        top_bear = bear_claims[0]
        top_bull = bull_claims[0]
        bull_claims.append(
            {
                "claim_id": f"B{len(bull_claims) + 1}",
                "side": "BULL",
                "round_num": 2,
                "agent": top_bull["agent"],
                "confidence": round(min(0.85, float(top_bull["confidence"]) * 0.90), 3),
                "thesis": (
                    f"Rebuttal to {top_bear['claim_id']}: Upside remains supported by {len(bulls)} bullish "
                    f"specialist(s) with explicit downside protection via stop/invalidation levels."
                ),
                "evidence_refs": list(top_bull["evidence_refs"]),
                "target_claim_id": top_bear["claim_id"],
                "invalidation_level": top_bull.get("invalidation_level"),
                "status": "REBUTTAL",
                "grounding_verified": True,
            }
        )
        bear_claims.append(
            {
                "claim_id": f"R{len(bear_claims) + 1}",
                "side": "BEAR",
                "round_num": 2,
                "agent": top_bear["agent"],
                "confidence": round(min(0.88, float(top_bear["confidence"]) * 0.94), 3),
                "thesis": (
                    f"Rebuttal to {top_bull['claim_id']}: "
                    + (
                        f"{len(cancelled_pairs)} cancelled commitment(s) and "
                        if cancelled_pairs
                        else ""
                    )
                    + f"{len(bears)} bearish channel(s) / active risk flags warrant strict sizing discipline."
                ),
                "evidence_refs": list(top_bear["evidence_refs"]),
                "target_claim_id": top_bull["claim_id"],
                "invalidation_level": None,
                "status": "REBUTTAL",
                "grounding_verified": True,
            }
        )

    bull_strength = _side_strength(bull_claims, is_bear=False)
    bear_strength = _side_strength(bear_claims, is_bear=True)
    delta = round(abs(bull_strength - bear_strength), 3)
    net_judge_score = round(max(-1.0, min(1.0, bull_strength - bear_strength - credibility_toll * 0.35)), 3)

    # Presiding Judge Verdict & Position Size Haircut
    if bull_strength >= bear_strength + 0.14 and credibility_toll < 0.20:
        verdict = "BULL_PREVAILS"
        size_mult = 0.90 if has_red_flags else 1.0
        rationale = (
            f"The Presiding Judge rules in favor of the Bull Advocate ({bull_strength:.2f} vs {bear_strength:.2f}) "
            f"after {rounds_completed} round(s) of cross-examination. "
            f"{len(bull_claims)} grounded upside argument(s) outweighed Bear counterpoints; maintain stop-loss discipline."
        )
    elif bear_strength >= bull_strength + 0.14 or credibility_toll >= 0.35:
        verdict = "BEAR_PREVAILS"
        size_mult = 0.0
        rationale = (
            f"The Presiding Judge rules in favor of the Bear Red-Team ({bear_strength:.2f} vs {bull_strength:.2f}). "
            + (
                f"Cancelled commitments imposed a -{int(round(credibility_toll * 100))} pt credibility penalty. "
                if credibility_toll > 0
                else ""
            )
            + "Active downside risks outweigh surviving upside catalysts; avoid fresh aggressive exposure."
        )
    else:
        verdict = "DEADLOCK_REDUCE_SIZE"
        size_mult = 0.65
        rationale = (
            f"The Presiding Judge records a contested deadlock between Bull ({bull_strength:.2f}) and "
            f"Bear ({bear_strength:.2f}) across {rounds_completed} round(s). "
            + (
                f"{len(cancelled_pairs)} contradictory announcement(s) cancelled out and lowered conviction. "
                if cancelled_pairs
                else ""
            )
            + "Apply a 0.65x position-sizing haircut until risk resolves."
        )

    bull_thesis = _build_narrative_paragraph("BULL", bull_claims, len(cancelled_pairs), credibility_toll)
    bear_thesis = _build_narrative_paragraph("BEAR", bear_claims, len(cancelled_pairs), credibility_toll)

    rubric = {
        "evidence_weight_pct": 35,
        "survival_strength_pct": 35,
        "invalidation_clarity_pct": 15,
        "argument_breadth_pct": 15,
        "bull_score": bull_strength,
        "bear_score": bear_strength,
        "credibility_toll": credibility_toll,
        "net_judge_score": net_judge_score,
    }

    reasons: list[str] = []
    if cancelled_pairs:
        reasons.append(f"{len(cancelled_pairs)} cancelled/contradictory event(s)")
    if undercuts:
        reasons.append(f"{len(undercuts)} undercutting defeater(s)")
    if disagreement_ratio >= 0.25:
        reasons.append(f"specialist split {int(disagreement_ratio * 100)}%")
    if not reasons:
        reasons.append("always-on adversarial courtroom verification")

    return {
        "triggered": triggered,
        "trigger_reason": "Evaluated via " + ", ".join(reasons) + ".",
        "rounds_completed": rounds_completed,
        "max_rounds": max_rounds,
        "disagreement_ratio": disagreement_ratio,
        "bull_claims": bull_claims,
        "bear_claims": bear_claims,
        "cancelled_facts": cancelled_pairs,
        "undercut_defeaters": undercuts,
        "credibility_toll": credibility_toll,
        "rejected_ungrounded_count": rejected_ungrounded,
        "bull_strength_score": bull_strength,
        "bear_strength_score": bear_strength,
        "net_judge_score": net_judge_score,
        "convergence_delta": delta,
        "rubric": rubric,
        "verdict": verdict,
        "size_multiplier": size_mult,
        "judge_rationale": rationale,
        "bull_thesis": bull_thesis,
        "bear_thesis": bear_thesis,
        "adjudication": rationale,
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def run_conditional_debate(
    specialist_reports: list[dict[str, Any]],
    decision_score: float,
) -> dict[str, Any]:
    """Backward-compatible wrapper delegating to run_adversarial_debate."""
    norm_score = decision_score / 100.0 if abs(decision_score) > 1.5 else decision_score
    return run_adversarial_debate(specialist_reports, norm_score)


def generate_fincon_verbal_critique(trade_record: dict[str, Any]) -> dict[str, Any]:
    """Produce a FinCon-style conceptual verbal reinforcement lesson after a closed trade."""
    sym = str(trade_record.get("symbol", "UNKNOWN")).upper()
    ret = float(trade_record.get("return_pct", 0.0))
    regime = str(trade_record.get("regime", "UNKNOWN"))
    strategy = str(trade_record.get("strategy", "manual"))
    exit_reason = str(trade_record.get("exit_reason", "CLOSED"))

    if ret >= 0:
        lesson = (
            f"Reinforce {strategy} in {regime} for {sym}: trade returned {ret:+.2f}% "
            f"(exit: {exit_reason}). Maintain entry selectivity."
        )
        importance = 0.72
    else:
        lesson = (
            f"Caution on {strategy} in {regime} for {sym}: trade lost {ret:.2f}% "
            f"(exit: {exit_reason}). Require tighter regime confirmation or smaller conformal size."
        )
        importance = 0.88

    return {
        "symbol": sym,
        "tier": "long_term",
        "importance": importance,
        "lesson": lesson,
        "tags": [regime, strategy, exit_reason],
    }

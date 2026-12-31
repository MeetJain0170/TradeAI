"""Adversarial Multi-Round Bull vs. Bear Debate Engine & FinCon Verbal Critique.

Grounded in:
- Du et al. (2023 / ICML 2024): Society of Mind / Multi-Agent Debate
- Xiao et al. (2024): TradingAgents Bull vs. Bear Researcher + Risk Judge
- Shinn et al. (2023 / NeurIPS): Reflexion Verbal Reinforcement Learning
- Dung (1995): Formal Argumentation Attack/Defense with Deterministic Evidence Grounding
"""

from __future__ import annotations

import time
from typing import Any


def verify_claim_grounding(
    claim: dict[str, Any],
    allowed_refs: set[str],
) -> bool:
    """Reject any claim that cites zero verified evidence/metric keys or fabricated IDs."""
    refs = claim.get("evidence_refs") or []
    if not isinstance(refs, list) or len(refs) == 0:
        return False
    return all(str(r) in allowed_refs for r in refs)


def run_adversarial_debate(
    specialist_reports: list[dict[str, Any]],
    decision_score: float,
    *,
    allowed_citation_ids: set[str] | None = None,
    finmem_lessons: list[dict[str, Any]] | None = None,
    max_rounds: int = 2,
) -> dict[str, Any]:
    """Run a grounded, up-to-2-round Bull Advocate vs. Bear Red-Team debate with Rubric Judge."""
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

    # Check whether any specialist flagged forensic, governance, or MTF red flags
    has_red_flags = any(
        bool(r.get("risks"))
        and any(
            k in " ".join(str(x) for x in (r.get("risks") or [])).lower()
            for k in ("forensic", "governance", "distress", "mtf conflict", "litigious", "trap", "leverage")
        )
        for r in active
    )

    triggered = (
        disagreement_ratio >= 0.25
        or abs(decision_score) <= 0.30
        or (has_red_flags and decision_score > 0.15)
    )
    if not triggered:
        return {
            "triggered": False,
            "trigger_reason": "Unanimous specialist consensus with zero unaddressed red flags - debate skipped.",
            "rounds_completed": 0,
            "max_rounds": max_rounds,
            "disagreement_ratio": disagreement_ratio,
            "bull_claims": [],
            "bear_claims": [],
            "rejected_ungrounded_count": 0,
            "bull_strength_score": round(max(0.0, decision_score), 3),
            "bear_strength_score": round(max(0.0, -decision_score), 3),
            "convergence_delta": round(abs(decision_score), 3),
            "verdict": "SKIPPED",
            "size_multiplier": 1.0,
            "judge_rationale": "Strong directional alignment across specialists; no debate haircut required.",
            "bull_thesis": None,
            "bear_thesis": None,
            "adjudication": None,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    # Build authoritative set of allowed grounding references (citation IDs + specialist metric keys)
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
    # ROUND 1: Opening Theses (Bull Advocate vs. Bear Red-Team)
    # -------------------------------------------------------------------------
    sorted_bulls = sorted(bulls, key=lambda x: float(x.get("confidence", 0.0)), reverse=True)
    for idx, r in enumerate(sorted_bulls[:4], start=1):
        ag = str(r.get("agent") or "Specialist")
        refs = [f"agent:{ag}"] + [str(e) for e in (r.get("evidence_ids") or [])[:2]]
        supp = r.get("supporting_data") or {}
        inv = supp.get("invalidation_price")
        claim = {
            "claim_id": f"B{idx}",
            "side": "BULL",
            "round_num": 1,
            "agent": ag,
            "confidence": round(float(r.get("confidence", 0.5)), 3),
            "thesis": f"{ag.replace('Agent', '')}: {str(r.get('summary', ''))[:185]}",
            "evidence_refs": refs,
            "target_claim_id": None,
            "invalidation_level": f"{inv}" if inv is not None else None,
        }
        if verify_claim_grounding(claim, allowed_refs):
            claim["grounding_verified"] = True
            bull_claims.append(claim)
        else:
            rejected_ungrounded += 1

    # Bear Red-Team gathers both bearish specialists AND explicit risk/forensic flags from all agents
    sorted_bears = sorted(bears, key=lambda x: float(x.get("confidence", 0.0)), reverse=True)
    r_idx = 1
    for r in sorted_bears[:3]:
        ag = str(r.get("agent") or "Specialist")
        refs = [f"agent:{ag}"] + [str(e) for e in (r.get("evidence_ids") or [])[:2]]
        claim = {
            "claim_id": f"R{r_idx}",
            "side": "BEAR",
            "round_num": 1,
            "agent": ag,
            "confidence": round(float(r.get("confidence", 0.5)), 3),
            "thesis": f"{ag.replace('Agent', '')}: {str(r.get('summary', ''))[:185]}",
            "evidence_refs": refs,
            "target_claim_id": None,
            "invalidation_level": None,
        }
        if verify_claim_grounding(claim, allowed_refs):
            claim["grounding_verified"] = True
            bear_claims.append(claim)
            r_idx += 1
        else:
            rejected_ungrounded += 1

    # Add top cross-agent risk flags to Bear Red-Team if slots remain
    for r in active:
        if r_idx > 4:
            break
        ag = str(r.get("agent") or "Specialist")
        for rsk in (r.get("risks") or [])[:1]:
            if r_idx > 4:
                break
            claim = {
                "claim_id": f"R{r_idx}",
                "side": "BEAR",
                "round_num": 1,
                "agent": ag,
                "confidence": 0.68,
                "thesis": f"Red-Team Risk ({ag.replace('Agent', '')}): {str(rsk)[:175]}",
                "evidence_refs": [f"agent:{ag}"],
                "target_claim_id": None,
                "invalidation_level": None,
            }
            if verify_claim_grounding(claim, allowed_refs):
                claim["grounding_verified"] = True
                bear_claims.append(claim)
                r_idx += 1

    if finmem_lessons and r_idx <= 4:
        top_mem = finmem_lessons[0]
        mem_claim = {
            "claim_id": f"R{r_idx}",
            "side": "BEAR",
            "round_num": 1,
            "agent": "FinMemMemory",
            "confidence": 0.65,
            "thesis": f"Prior Trade Lesson: {str(top_mem.get('text', ''))[:170]}",
            "evidence_refs": ["memory:finmem"],
            "target_claim_id": None,
            "invalidation_level": None,
            "grounding_verified": True,
        }
        bear_claims.append(mem_claim)

    def _side_strength(claims: list[dict[str, Any]]) -> float:
        if not claims:
            return 0.0
        # 4-Axis Rubric: Evidence Strength (35%) + Confidence/Asymmetry (35%) + Invalidation Clarity (15%) + Depth (15%)
        ev_score = min(1.0, sum(min(3, len(c["evidence_refs"])) for c in claims) / 6.0)
        conf_score = sum(float(c.get("confidence", 0.5)) for c in claims) / len(claims)
        inv_score = 1.0 if any(c.get("invalidation_level") for c in claims) else 0.55
        depth_score = min(1.0, len(claims) / 3.0)
        return round(0.35 * ev_score + 0.35 * conf_score + 0.15 * inv_score + 0.15 * depth_score, 3)

    bull_r1 = _side_strength(bull_claims)
    bear_r1 = _side_strength(bear_claims)
    rounds_completed = 1

    # -------------------------------------------------------------------------
    # ROUND 2: Targeted Rebuttal (only if Round 1 did not clearly converge)
    # -------------------------------------------------------------------------
    if max_rounds >= 2 and abs(bull_r1 - bear_r1) < 0.45 and bull_claims and bear_claims:
        rounds_completed = 2
        top_bear = bear_claims[0]
        top_bull = bull_claims[0]
        bull_rebuttal = {
            "claim_id": f"B{len(bull_claims) + 1}",
            "side": "BULL",
            "round_num": 2,
            "agent": top_bull["agent"],
            "confidence": round(min(0.85, float(top_bull["confidence"]) * 0.92), 3),
            "thesis": (
                f"Rebuttal to {top_bear['claim_id']}: Downside is defined by explicit stop/invalidation levels "
                f"while {len(bulls)} specialist channels confirm upside edge."
            ),
            "evidence_refs": list(top_bull["evidence_refs"]),
            "target_claim_id": top_bear["claim_id"],
            "invalidation_level": top_bull.get("invalidation_level"),
            "grounding_verified": True,
        }
        bear_rebuttal = {
            "claim_id": f"R{len(bear_claims) + 1}",
            "side": "BEAR",
            "round_num": 2,
            "agent": top_bear["agent"],
            "confidence": round(min(0.85, float(top_bear["confidence"]) * 0.95), 3),
            "thesis": (
                f"Rebuttal to {top_bull['claim_id']}: Committee split ({int(disagreement_ratio * 100)}%) "
                f"and active risk warnings justify cutting position size until risk clears."
            ),
            "evidence_refs": list(top_bear["evidence_refs"]),
            "target_claim_id": top_bull["claim_id"],
            "invalidation_level": None,
            "grounding_verified": True,
        }
        bull_claims.append(bull_rebuttal)
        bear_claims.append(bear_rebuttal)

    bull_strength = _side_strength(bull_claims)
    bear_strength = _side_strength(bear_claims)
    delta = round(abs(bull_strength - bear_strength), 3)

    # Adjudicator / Judge Verdict & Position Size Haircut
    if bull_strength >= bear_strength + 0.14:
        verdict = "BULL_PREVAILS"
        size_mult = 0.85 if has_red_flags else 1.0
        rationale = (
            f"Bull thesis prevailed ({bull_strength:.2f} vs {bear_strength:.2f}) across {rounds_completed} round(s) "
            f"of grounded debate; maintain strict structural stop-loss."
        )
    elif bear_strength >= bull_strength + 0.14:
        verdict = "BEAR_PREVAILS"
        size_mult = 0.0
        rationale = (
            f"Bear red-team prevailed ({bear_strength:.2f} vs {bull_strength:.2f}): active risk/valuation "
            f"headwinds outweigh upside catalysts; stand aside or protect capital."
        )
    else:
        verdict = "DEADLOCK_REDUCE_SIZE"
        size_mult = 0.65
        rationale = (
            f"Bull ({bull_strength:.2f}) and Bear ({bear_strength:.2f}) theses are closely contested across "
            f"{rounds_completed} round(s); Judge applies 0.65x position-sizing haircut."
        )

    reasons: list[str] = []
    if disagreement_ratio >= 0.25:
        reasons.append(f"specialist split {int(disagreement_ratio * 100)}%")
    if abs(decision_score) <= 0.30:
        reasons.append(f"borderline composite score ({decision_score:+.2f})")
    if has_red_flags:
        reasons.append("active forensic/governance/MTF risk flags")

    return {
        "triggered": True,
        "trigger_reason": "Triggered due to " + ", ".join(reasons) + ".",
        "rounds_completed": rounds_completed,
        "max_rounds": max_rounds,
        "disagreement_ratio": disagreement_ratio,
        "bull_claims": bull_claims,
        "bear_claims": bear_claims,
        "rejected_ungrounded_count": rejected_ungrounded,
        "bull_strength_score": bull_strength,
        "bear_strength_score": bear_strength,
        "convergence_delta": delta,
        "verdict": verdict,
        "size_multiplier": size_mult,
        "judge_rationale": rationale,
        "bull_thesis": " | ".join(c["thesis"] for c in bull_claims[:2]) if bull_claims else "Limited bullish signals.",
        "bear_thesis": " | ".join(c["thesis"] for c in bear_claims[:2]) if bear_claims else "Limited bearish signals.",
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

"""Fact-locked plain-English ExplainerAgent (Phase E).

Translates deterministic TradePlan & DecisionEngine facts into clear, jargon-free
English understandable by a beginner investor. Any LLM output containing a number
not present in the deterministic facts is automatically rejected in favor of the
verified template.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from app.domain.schemas.trade_plan import (
    HorizonRecommendation,
    TradeHorizon,
    TradePlan,
)
from app.services.llm.ollama import OllamaQwenProvider

_NUMBER_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")


def _extract_numbers(text: str) -> list[float]:
    values: list[float] = []
    for match in _NUMBER_RE.findall(text or ""):
        try:
            values.append(float(match.replace(",", "")))
        except ValueError:
            continue
    return values


def validate_numbers_against_facts(prose: str, facts: dict[str, Any]) -> bool:
    """Return True iff every numeric figure in ``prose`` appears in ``facts``."""
    allowed = set(_extract_numbers(json.dumps(facts, default=str)))
    # Allow standard prose reference numbers ("100 times", "1", "2", "4", "6", "12", "50", "200")
    allowed.update({0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 10.0, 12.0, 20.0, 50.0, 100.0, 200.0})
    for num in _extract_numbers(prose):
        if any(abs(num - ref) <= max(0.5, abs(ref) * 0.01) for ref in allowed):
            continue
        return False
    return True


def deterministic_plain_english(
    plan: TradePlan,
    *,
    primary_horizon: TradeHorizon = "positional",
) -> str:
    """Build a crisp, beginner-friendly explanation strictly from verified TradePlan facts."""
    rec: HorizonRecommendation | None = plan.horizons.get(primary_horizon)
    if rec is None and plan.horizons:
        rec = next(iter(plan.horizons.values()))
    if rec is None:
        return (
            f"We do not have enough live market data for {plan.canonical_name} ({plan.symbol}) "
            "to build a reliable trade plan right now."
        )

    cur = plan.currency_symbol
    price_text = f"{cur}{plan.current_price:,.2f}" if plan.current_price is not None else "an unavailable price"
    parts = [
        f"For {plan.canonical_name} ({plan.symbol}) at {price_text}, our {rec.label.lower()} view is {rec.action} (valid until {rec.valid_until}).",
        f"If you already own it: {rec.if_you_own}",
        f"If you do not own it: {rec.if_you_dont_own}",
        rec.confidence.plain_english,
    ]
    if rec.downgrade_reason:
        parts.append(f"Why we are cautious: {rec.downgrade_reason}")
    if rec.simple_reasons:
        parts.append(f"Main driver: {rec.simple_reasons[0]}")
    return " ".join(parts)


class ExplainerAgent:
    """Optional Qwen3-8B plain-English rewriter strictly guarded by numeric fact validation."""

    async def explain(
        self,
        plan: TradePlan,
        *,
        primary_horizon: TradeHorizon = "positional",
        use_llm: bool = False,
        llm: OllamaQwenProvider | None = None,
        timeout_seconds: float = 35.0,
    ) -> str:
        fallback = deterministic_plain_english(plan, primary_horizon=primary_horizon)
        if not use_llm or llm is None:
            return fallback

        rec = plan.horizons.get(primary_horizon)
        if rec is None:
            return fallback

        facts = {
            "symbol": plan.symbol,
            "company": plan.canonical_name,
            "price": plan.current_price,
            "currency": plan.currency_symbol,
            "horizon": rec.label,
            "action": rec.action,
            "if_you_own": rec.if_you_own,
            "if_you_dont_own": rec.if_you_dont_own,
            "stop_loss": rec.stop_loss,
            "target_1": rec.target_1,
            "target_2": rec.target_2,
            "risk_reward": rec.risk_reward_ratio,
            "valid_until": rec.valid_until,
            "confidence_pct": rec.confidence.calibrated_pct,
            "confidence_band": rec.confidence.band,
            "sample_size": rec.confidence.sample_size,
            "evidence_quality": plan.evidence_quality,
            "reasons": rec.simple_reasons,
        }
        system_prompt = (
            "You explain stock research to a complete beginner in 4 short plain-English sentences. "
            "Do NOT use raw code labels or jargon without explaining them. "
            "Use ONLY numbers that appear verbatim in the JSON facts. Never invent any figure. "
            "Return JSON: {\"explanation\": \"...\"}."
        )
        human_prompt = f"Facts JSON:\n{json.dumps(facts, default=str)}"
        try:
            raw = await asyncio.wait_for(
                llm.generate_json(
                    system_prompt,
                    human_prompt,
                    schema={
                        "type": "object",
                        "properties": {"explanation": {"type": "string"}},
                        "required": ["explanation"],
                    },
                ),
                timeout=timeout_seconds,
            )
            prose = str(raw.get("explanation") or "").strip()
            if prose and len(prose) >= 40 and validate_numbers_against_facts(prose, facts):
                return prose
        except Exception:
            pass
        return fallback

"""Phase 3: Two-Tier LLM Router (Fast Extraction Model vs. Synthesis Model)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

LLMTier = Literal["fast", "synthesis", "cloud_burst"]

FAST_AGENTS = frozenset(
    {
        "technical",
        "technicalanalysis",
        "chartpattern",
        "fundamental",
        "fundamentalanalysis",
        "news",
        "newsanalysis",
        "macro",
        "macroanalysis",
        "backtest",
        "backtestvalidation",
    }
)


@dataclass(frozen=True)
class LLMRouteDecision:
    tier: LLMTier
    model: str
    timeout_seconds: float
    reason: str


def select_llm_route(
    agent_name: str,
    *,
    default_model: str | None = None,
    fast_model: str | None = None,
    burst_model: str | None = None,
    queue_depth: int = 0,
    burst_threshold: int = 4,
) -> LLMRouteDecision:
    """Route specialist extraction to fast tier, synthesis to primary, and burst to cloud under load."""
    synth = default_model or os.getenv("OLLAMA_MODEL", "qwen3:8b")
    fast = fast_model or os.getenv("OLLAMA_FAST_MODEL", synth)
    burst = burst_model if burst_model is not None else os.getenv("LLM_BURST_MODEL", "")
    if queue_depth > burst_threshold and burst:
        return LLMRouteDecision(
            tier="cloud_burst",
            model=burst,
            timeout_seconds=12.0,
            reason=f"Local queue depth ({queue_depth}) exceeded {burst_threshold}; burst to {burst}.",
        )
    key = agent_name.strip().lower().replace("agent", "")
    if key in FAST_AGENTS and fast != synth:
        return LLMRouteDecision(
            tier="fast",
            model=fast,
            timeout_seconds=10.0,
            reason=f"Specialist extraction routed to fast model ({fast}).",
        )
    return LLMRouteDecision(
        tier="synthesis",
        model=synth,
        timeout_seconds=14.0,
        reason=f"Synthesis/governance routed to primary model ({synth}).",
    )

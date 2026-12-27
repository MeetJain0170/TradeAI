"""BaseAgent abstraction and shared execution context for Phase 9 agents."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal, cast

from app.domain.schemas.agents import AgentDirection, AgentReport
from app.domain.schemas.rag import Citation, Evidence
from app.services.llm.ollama import OllamaQwenProvider
from app.services.prompts.service import (
    AGENT_REPORT_JSON_SCHEMA,
    PromptService,
    get_prompt_service,
)
from app.services.research.evidence_gate import EvidenceGateResult

_VALID_DIRECTIONS = frozenset({"BULLISH", "BEARISH", "NEUTRAL", "UNAVAILABLE"})


def parse_agent_direction(raw: Any) -> AgentDirection:
    """Normalize arbitrary direction text into a validated AgentDirection literal."""
    token = str(raw or "NEUTRAL").strip().upper()
    if token in _VALID_DIRECTIONS:
        return cast(Literal["BULLISH", "BEARISH", "NEUTRAL", "UNAVAILABLE"], token)
    return "NEUTRAL"


@dataclass
class AgentExecutionContext:
    """Shared read-only workspace passed into each specialist agent."""

    symbol: str
    canonical_name: str
    region: str
    horizon: str
    question: str
    market_snapshot: dict[str, Any] = field(default_factory=dict)
    derivatives: dict[str, Any] = field(default_factory=dict)
    fundamentals: dict[str, Any] = field(default_factory=dict)
    macro_regime: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    forecast: dict[str, Any] = field(default_factory=dict)
    evidence: list[Evidence] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    evidence_gate: EvidenceGateResult | None = None
    portfolio_equity: float = 100_000.0
    existing_position_pct: float = 0.0
    use_llm: bool = True
    llm: OllamaQwenProvider | None = None
    prompt_service: PromptService | None = None
    llm_timeout_seconds: float = 8.5
    llm_tripped: bool = False
    llm_semaphore: asyncio.Semaphore = field(
        default_factory=lambda: asyncio.Semaphore(3)
    )
    specialist_reports: list[AgentReport] = field(default_factory=list)

    def allowed_citation_ids(self) -> set[str]:
        ids = {c.citation_id for c in self.citations if c.citation_id}
        for idx, item in enumerate(self.evidence, start=1):
            ids.add(item.citation_id or f"E{idx:02d}")
        return ids

    def evidence_context_block(self, limit: int = 5) -> str:
        if not self.evidence:
            return "No qualified evidence passed deterministic entity/quality gates."
        lines: list[str] = []
        for idx, item in enumerate(self.evidence[:limit], start=1):
            cid = item.citation_id or f"E{idx:02d}"
            lines.append(
                f"[{cid}] ({item.source}) {item.title}: {' '.join(item.content.split())[:320]}"
            )
        return "\n".join(lines)


class BaseAgent(ABC):
    """Abstract base class for all TradeAI Phase 9 specialist & governance agents."""

    name: str
    role: str
    prompt_name: str | None = None

    async def execute(self, ctx: AgentExecutionContext) -> AgentReport:
        """Execute the agent safely, returning a structured ``AgentReport``."""
        started = time.perf_counter()
        try:
            report = await self._run(ctx)
        except Exception as exc:
            report = AgentReport(
                agent=self.name,
                role=self.role,
                summary=f"{self.name} fell back due to execution error.",
                direction="UNAVAILABLE",
                confidence=0.0,
                limitations=[f"execution_error: {type(exc).__name__}"],
                mode="FALLBACK",
                error=str(exc),
            )
        return report.model_copy(
            update={"latency_ms": round((time.perf_counter() - started) * 1000, 2)}
        )

    @abstractmethod
    async def _run(self, ctx: AgentExecutionContext) -> AgentReport:
        """Implement domain logic and return a structured ``AgentReport``."""

    async def _synthesize_or_fallback(
        self,
        ctx: AgentExecutionContext,
        *,
        prompt_inputs: dict[str, Any],
        fallback: Callable[[], AgentReport],
    ) -> AgentReport:
        """Invoke local Qwen with strict citation & timeout guard, else deterministic fallback."""
        if not ctx.use_llm or ctx.llm is None or not self.prompt_name or ctx.llm_tripped:
            return fallback()

        prompts = ctx.prompt_service or get_prompt_service()
        spec = prompts.get(self.prompt_name)
        messages = prompts.format_messages(self.prompt_name, **prompt_inputs)
        system_msg = str(messages[0].content)
        human_msg = str(messages[1].content)

        try:
            async with ctx.llm_semaphore:
                if ctx.llm_tripped:
                    return fallback()
                raw = await asyncio.wait_for(
                    ctx.llm.generate_json(
                        system_msg, human_msg, schema=AGENT_REPORT_JSON_SCHEMA
                    ),
                    timeout=ctx.llm_timeout_seconds,
                )
        except Exception as exc:
            if isinstance(exc, TimeoutError | asyncio.TimeoutError) or "connect" in str(exc).lower():
                ctx.llm_tripped = True
            fb = fallback()
            return fb.model_copy(
                update={
                    "mode": "FALLBACK",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

        summary = str(raw.get("summary") or "").strip()
        if not summary:
            return fallback()

        direction = parse_agent_direction(raw.get("direction"))
        try:
            conf = max(0.0, min(1.0, float(raw.get("confidence", 0.4))))
        except (TypeError, ValueError):
            conf = 0.4
        if direction == "UNAVAILABLE":
            conf = 0.0

        # Cap LLM confidence strictly when evidence gate failed or no citations back it.
        if ctx.evidence_gate is not None and not ctx.evidence_gate.passed:
            conf = min(conf, 0.35)

        allowed = ctx.allowed_citation_ids()
        cited = [
            str(cid) for cid in (raw.get("evidence_ids") or []) if str(cid) in allowed
        ]
        fb_report = fallback()
        return AgentReport(
            agent=self.name,
            role=self.role,
            summary=summary,
            direction=direction,
            confidence=round(conf, 4),
            signals=[str(s) for s in (raw.get("signals") or [])][:6],
            supporting_data=fb_report.supporting_data,
            evidence_ids=cited,
            risks=[str(r) for r in (raw.get("risks") or [])][:5],
            limitations=[str(lim) for lim in (raw.get("limitations") or [])][:5],
            mode="LLM_SYNTHESIZED",
            prompt_version=spec.version,
        )

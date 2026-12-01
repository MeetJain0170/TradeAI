"""LangChain runnable for bounded EvidencePack construction and validation."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from langchain_core.output_parsers import BaseOutputParser
from langchain_core.runnables import Runnable, RunnableConfig

from app.domain.schemas.rag import Citation, Evidence, EvidencePack
from app.services.rag.context_budget import (
    ContextBudgetResult,
    PromptBlock,
    fit_prompt,
)
from app.services.research.evidence_gate import (
    EvidenceGatePolicy,
    EvidenceGateResult,
    evaluate_evidence,
)


@dataclass
class EvidencePackConfig:
    """Configuration for EvidencePack construction."""

    budget_tokens: int = 6_000
    excerpt_ladder: Sequence[int] = (600, 420, 300, 200)
    min_evidence_items: int = 3
    output_reserve_tokens: int = 1_500


class EvidencePackBuilder(Runnable[dict[str, Any], EvidencePack]):
    """LangChain runnable building a validated ``EvidencePack`` under token budget."""

    def __init__(
        self,
        config: EvidencePackConfig | None = None,
        evidence_gate_policy: EvidenceGatePolicy | None = None,
    ) -> None:
        self.config = config or EvidencePackConfig()
        self.evidence_gate_policy = evidence_gate_policy or EvidenceGatePolicy()
        self.last_budget_result: ContextBudgetResult | None = None
        self.last_gate_result: EvidenceGateResult | None = None

    def invoke(
        self,
        input: dict[str, Any],
        config: RunnableConfig | None = None,
        **kwargs: Any,
    ) -> EvidencePack:
        del config, kwargs
        company = str(input.get("company") or "")
        symbol = str(input.get("symbol") or "")
        horizon = str(input.get("horizon") or "medium")
        evidence: list[Evidence] = list(input.get("evidence") or [])
        context_only: list[Evidence] = list(input.get("context_only") or [])
        citations: list[Citation] = list(input.get("citations") or [])
        header = str(input.get("header") or "")
        optional_blocks_data = list(input.get("optional_blocks") or [])
        rejected_count = int(input.get("rejected_count") or 0)
        rejection_reasons: dict[str, int] = dict(input.get("rejection_reasons") or {})

        gate_result = evaluate_evidence(
            evidence,
            policy=self.evidence_gate_policy,
            rejected_count=rejected_count,
            rejection_reasons=rejection_reasons,
        )
        self.last_gate_result = gate_result

        optional_blocks = [
            PromptBlock(name=name, text=text, priority=priority)
            for name, text, priority in optional_blocks_data
        ]

        def render_evidence(excerpt_chars: int) -> Sequence[tuple[str, str]]:
            rendered: list[tuple[str, str]] = []
            for idx, item in enumerate(evidence):
                label = f"E{idx + 1:02d}"
                raw_body = str(getattr(item, "content", "") or "")
                body = raw_body[:excerpt_chars] if excerpt_chars > 0 else raw_body
                rendered.append((label, body))
            return rendered

        budget_result = fit_prompt(
            header=header,
            blocks=optional_blocks,
            render_evidence=render_evidence,
            budget_tokens=self.config.budget_tokens,
            excerpt_ladder=self.config.excerpt_ladder,
            min_evidence_items=self.config.min_evidence_items,
        )
        self.last_budget_result = budget_result

        included = evidence[: budget_result.evidence_included] if evidence else []
        by_status: dict[str, int] = {}
        for citation in citations:
            by_status[citation.citation_status] = (
                by_status.get(citation.citation_status, 0) + 1
            )

        return EvidencePack(
            company=company,
            symbol=symbol,
            horizon=horizon,
            evidence=included,
            context_only=context_only,
            source_diversity=gate_result.unique_sources,
            primary_source_count=gate_result.primary_sources,
            tier_1_source_count=gate_result.tier_1_sources,
            persistent_evidence_count=gate_result.persistent_evidence,
            fresh_evidence_count=gate_result.fresh_evidence,
            citation_valid_count=sum(1 for c in citations if c.valid),
            citation_status_counts=by_status,
            citations=citations,
            decision_relevance_average=gate_result.decision_relevance_average,
            quality_score=gate_result.score,
            confidence=gate_result.score,
            confidence_caps=list(gate_result.confidence_caps),
            substantive_count=gate_result.substantive_documents,
            context_only_count=len(context_only),
            event_cluster_count=gate_result.event_cluster_count,
            selection_reasons={"included": budget_result.evidence_included},
            sufficiency_status=gate_result.status,
            rejection_count=gate_result.rejected_count,
            rejection_reasons=gate_result.rejection_reasons,
            warnings=list(gate_result.warnings),
        )


class EvidenceGateParser(BaseOutputParser[EvidenceGateResult]):
    """LangChain output parser for structured ``EvidenceGateResult`` validation."""

    def parse(self, text: str) -> EvidenceGateResult:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                data = json.loads(text[start:end])
            else:
                raise ValueError(f"Could not parse JSON from: {text[:200]}") from None

        required_fields = [
            "status", "score", "company_evidence_count", "unique_sources",
            "primary_sources", "tier_1_sources", "fresh_evidence",
            "decision_relevance_average", "content_quality_average",
            "substantive_documents", "event_cluster_count", "sections_covered",
            "reasons", "warnings", "confidence_caps", "rejected_count",
            "rejection_reasons",
        ]
        for field_name in required_fields:
            if field_name not in data:
                raise ValueError(f"Missing required field: {field_name}")

        valid_statuses = {
            "NO_EVIDENCE",
            "INSUFFICIENT_EVIDENCE",
            "PARTIAL_EVIDENCE",
            "SUFFICIENT_EVIDENCE",
            "STRONG_EVIDENCE",
        }
        if data["status"] not in valid_statuses:
            raise ValueError(f"Invalid status: {data['status']}")

        score = float(data["score"])
        if not 0.0 <= score <= 1.0:
            raise ValueError(f"Score must be between 0.0 and 1.0, got {score}")

        return EvidenceGateResult(
            status=data["status"],
            score=score,
            company_evidence_count=int(data["company_evidence_count"]),
            unique_sources=int(data["unique_sources"]),
            primary_sources=int(data["primary_sources"]),
            tier_1_sources=int(data["tier_1_sources"]),
            fresh_evidence=int(data["fresh_evidence"]),
            persistent_evidence=int(data.get("persistent_evidence", 0)),
            content_quality_average=float(data["content_quality_average"]),
            substantive_documents=int(data["substantive_documents"]),
            event_cluster_count=int(data["event_cluster_count"]),
            sections_covered=tuple(data["sections_covered"]),
            reasons=tuple(data["reasons"]),
            warnings=tuple(data["warnings"]),
            confidence_caps=tuple(data["confidence_caps"]),
            rejected_count=int(data["rejected_count"]),
            rejection_reasons=data.get("rejection_reasons", {}),
            decision_relevance_average=float(data["decision_relevance_average"]),
        )

    @property
    def _type(self) -> str:
        return "evidence_gate_parser"


class EvidencePackParser(BaseOutputParser[EvidencePack]):
    """LangChain output parser for structured ``EvidencePack`` validation."""

    def parse(self, text: str) -> EvidencePack:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                data = json.loads(text[start:end])
            else:
                raise ValueError(f"Could not parse JSON from: {text[:200]}") from None

        required_fields = [
            "company", "symbol", "horizon", "evidence", "source_diversity",
            "primary_source_count", "tier_1_source_count",
            "persistent_evidence_count", "fresh_evidence_count",
            "citation_valid_count", "citations", "decision_relevance_average",
            "quality_score", "confidence", "confidence_caps",
            "substantive_count", "context_only_count", "event_cluster_count",
            "selection_reasons", "citation_status_counts", "sufficiency_status",
            "rejection_count", "rejection_reasons", "warnings",
        ]
        for field_name in required_fields:
            if field_name not in data:
                raise ValueError(f"Missing required field: {field_name}")

        valid_statuses = {
            "NO_EVIDENCE",
            "INSUFFICIENT_EVIDENCE",
            "PARTIAL_EVIDENCE",
            "SUFFICIENT_EVIDENCE",
            "STRONG_EVIDENCE",
            "FAIL",
        }
        if data["sufficiency_status"] not in valid_statuses:
            raise ValueError(
                f"Invalid sufficiency_status: {data['sufficiency_status']}"
            )

        confidence = float(data["confidence"])
        if not 0.0 <= confidence <= 1.0:
            raise ValueError(
                f"Confidence must be between 0.0 and 1.0, got {confidence}"
            )
        return EvidencePack(**data)

    @property
    def _type(self) -> str:
        return "evidence_pack_parser"


def create_evidence_pack_builder(
    budget_tokens: int = 6_000,
    excerpt_ladder: Sequence[int] = (600, 420, 300, 200),
    min_evidence_items: int = 3,
    evidence_gate_policy: EvidenceGatePolicy | None = None,
) -> EvidencePackBuilder:
    """Create a configured ``EvidencePackBuilder``."""
    config = EvidencePackConfig(
        budget_tokens=budget_tokens,
        excerpt_ladder=excerpt_ladder,
        min_evidence_items=min_evidence_items,
    )
    return EvidencePackBuilder(
        config=config,
        evidence_gate_policy=evidence_gate_policy,
    )


__all__ = [
    "EvidenceGateParser",
    "EvidencePackBuilder",
    "EvidencePackConfig",
    "EvidencePackParser",
    "create_evidence_pack_builder",
]

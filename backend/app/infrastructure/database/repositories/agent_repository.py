"""Repository for persisted Phase 9-11 multi-agent analysis runs."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.schemas.agents import MultiAgentAnalysisResponse
from app.infrastructure.database.models.agent_run import AgentRun
from app.infrastructure.database.repositories.base_repository import BaseRepository


class AgentRepository(BaseRepository[AgentRun]):
    """Persists and queries multi-agent analysis runs for audit and reflection."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, AgentRun)

    async def save_analysis(
        self,
        response: MultiAgentAnalysisResponse,
        *,
        user_id: uuid.UUID | None = None,
    ) -> AgentRun:
        record = AgentRun(
            run_id=response.run_id,
            user_id=user_id,
            symbol=response.symbol.strip().upper(),
            canonical_name=response.canonical_name,
            horizon=str(response.horizon),
            question=response.question,
            evidence_status=response.evidence_status,
            evidence_confidence=float(response.evidence_confidence),
            recommended_action=response.decision.action,
            risk_approved=bool(response.risk_validation.approved),
            decision_after_risk=response.risk_validation.decision_after_risk,
            decision_score=float(response.decision.score),
            decision_confidence=float(response.decision.confidence),
            risk_score=float(response.risk_validation.risk_score),
            recommended_position_pct=float(
                response.risk_validation.recommended_position_pct
            ),
            agent_reports=[r.model_dump(mode="json") for r in response.agent_reports],
            coordinator_report=response.coordinator_report.model_dump(mode="json"),
            advisory_risk_report=response.advisory_risk_report.model_dump(mode="json"),
            decision_payload=response.decision.model_dump(mode="json"),
            risk_payload=response.risk_validation.model_dump(mode="json"),
            citations=[c.model_dump(mode="json") for c in response.citations],
            timings_ms=dict(response.timings_ms),
            prompt_versions=dict(response.prompt_versions),
        )
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_by_symbol(
        self,
        symbol: str,
        *,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        clean = symbol.strip().upper()
        stmt = (
            select(AgentRun)
            .where(func.upper(AgentRun.symbol) == clean)
            .order_by(AgentRun.created_at.desc())
            .limit(max(1, min(limit, 50)))
        )
        stmt = self._apply_soft_delete_filter(stmt)
        rows = list((await self.session.execute(stmt)).scalars().all())
        return [
            {
                "run_id": row.run_id,
                "symbol": row.symbol,
                "canonical_name": row.canonical_name,
                "horizon": row.horizon,
                "question": row.question,
                "evidence_status": row.evidence_status,
                "evidence_confidence": row.evidence_confidence,
                "recommended_action": row.recommended_action,
                "risk_approved": row.risk_approved,
                "decision_after_risk": row.decision_after_risk,
                "decision_score": row.decision_score,
                "decision_confidence": row.decision_confidence,
                "risk_score": row.risk_score,
                "recommended_position_pct": row.recommended_position_pct,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]

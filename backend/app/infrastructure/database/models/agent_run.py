"""Multi-agent orchestration audit run ORM model."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Boolean, Float, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.models.base_model import BaseModel


class AgentRun(BaseModel):
    """Persisted audit trail for a Phase 9-11 Multi-Agent analysis run."""

    __tablename__ = "agent_runs"

    run_id: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
        index=True,
    )
    symbol: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    canonical_name: Mapped[str] = mapped_column(String(300), nullable=False)
    horizon: Mapped[str] = mapped_column(String(32), nullable=False)
    question: Mapped[str] = mapped_column(String(2000), nullable=False)
    evidence_status: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recommended_action: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    decision_after_risk: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    decision_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    decision_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    recommended_position_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    agent_reports: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    coordinator_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    advisory_risk_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    decision_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    risk_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    citations: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    timings_ms: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    prompt_versions: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

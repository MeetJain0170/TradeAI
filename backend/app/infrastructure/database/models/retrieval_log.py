"""RetrievalLog ORM model for auditing Phase 8 RAG queries and evidence gates."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.models.base_model import BaseModel


class RetrievalLog(BaseModel):
    """Audit log capturing RAG retrieval inputs, evidence counts, gate, and latency."""

    __tablename__ = "retrieval_logs"

    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    query: Mapped[str] = mapped_column(String(2_000), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    resolved_company: Mapped[str | None] = mapped_column(String(300), nullable=True)
    collection: Mapped[str] = mapped_column(String(128), nullable=False)
    retrieval_status: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    evidence_gate_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    candidate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejection_reasons: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    stages: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    embedding_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reranker_model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(200), nullable=True)

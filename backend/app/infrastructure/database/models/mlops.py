"""PostgreSQL ORM models for TradeAI MLOps Ground-Truth Ledger & Drift Monitoring."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.models.base_model import BaseModel


class MLPredictionLedger(BaseModel):
    """Immutable prediction-vs-outcome ledger for live ground-truth grading & Champion/Challenger eval."""

    __tablename__ = "ml_prediction_ledger"

    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    horizon: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    challenger_version: Mapped[str | None] = mapped_column(String(64), nullable=True)

    predicted_action: Mapped[str] = mapped_column(String(16), nullable=False)
    predicted_win_prob: Mapped[float | None] = mapped_column(Float, nullable=True)
    challenger_win_prob: Mapped[float | None] = mapped_column(Float, nullable=True)
    alpha_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    entry_price: Mapped[float] = mapped_column(Float, nullable=False)
    stop_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_1: Mapped[float | None] = mapped_column(Float, nullable=True)
    horizon_days: Mapped[int] = mapped_column(Integer, nullable=False, default=20)

    feature_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    # Realized ground-truth outcome populated by automated grader
    actual_outcome: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING", index=True
    )
    realized_return_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MLDriftSnapshot(BaseModel):
    """Periodic feature-drift (PSI) & rolling calibration telemetry snapshot."""

    __tablename__ = "ml_drift_snapshots"

    model_version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_psi: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    mean_psi: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="HEALTHY")
    live_brier_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    live_hit_rate_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    feature_psi_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

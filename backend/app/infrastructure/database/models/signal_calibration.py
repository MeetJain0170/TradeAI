"""PostgreSQL ORM model storing walk-forward signal calibration buckets."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.models.base_model import BaseModel


class SignalCalibration(BaseModel):
    """Persisted walk-forward hit-rate calibration statistics per symbol/horizon/bucket."""

    __tablename__ = "signal_calibration"

    symbol: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    horizon: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    score_bucket: Mapped[str] = mapped_column(String(32), nullable=False)
    hit_rate_pct: Mapped[float] = mapped_column(Float, nullable=False)
    sample_size: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_return_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    max_drawdown_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    scope: Mapped[str] = mapped_column(String(64), nullable=False, default="symbol_walk_forward")
    as_of_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

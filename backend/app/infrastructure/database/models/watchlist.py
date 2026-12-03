"""Persistent user watchlist groups stored in PostgreSQL."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.models.base_model import BaseModel


class UserWatchlist(BaseModel):
    """Stores a user's named watchlists and active selection."""

    __tablename__ = "user_watchlists"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    active_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        default="main",
    )

    groups: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
    )

"""add_signal_calibration

Revision ID: f6a1d4e3c2b1
Revises: e5f9c3d2b1a0
Create Date: 2026-12-01 05:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a1d4e3c2b1"
down_revision: str | Sequence[str] | None = "e5f9c3d2b1a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create signal_calibration table for walk-forward confidence calibration."""
    op.create_table(
        "signal_calibration",
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("horizon", sa.String(length=32), nullable=False),
        sa.Column("score_bucket", sa.String(length=32), nullable=False),
        sa.Column("hit_rate_pct", sa.Float(), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=False),
        sa.Column("avg_return_pct", sa.Float(), nullable=False),
        sa.Column("max_drawdown_pct", sa.Float(), nullable=False),
        sa.Column("scope", sa.String(length=64), nullable=False),
        sa.Column("as_of_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_signal_calibration")),
    )
    op.create_index(op.f("ix_signal_calibration_symbol"), "signal_calibration", ["symbol"], unique=False)
    op.create_index(op.f("ix_signal_calibration_horizon"), "signal_calibration", ["horizon"], unique=False)
    op.create_index(op.f("ix_signal_calibration_deleted_at"), "signal_calibration", ["deleted_at"], unique=False)


def downgrade() -> None:
    """Drop signal_calibration table."""
    op.drop_index(op.f("ix_signal_calibration_deleted_at"), table_name="signal_calibration")
    op.drop_index(op.f("ix_signal_calibration_horizon"), table_name="signal_calibration")
    op.drop_index(op.f("ix_signal_calibration_symbol"), table_name="signal_calibration")
    op.drop_table("signal_calibration")

"""add_mlops_ledger_and_drift

Revision ID: b8c3d5e6f7a8
Revises: a7b2c5d4e3f2
Create Date: 2026-12-02 12:55:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b8c3d5e6f7a8"
down_revision: str | Sequence[str] | None = "a7b2c5d4e3f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ml_prediction_ledger",
        sa.Column("symbol", sa.String(length=32), nullable=False),
        sa.Column("horizon", sa.String(length=24), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("challenger_version", sa.String(length=64), nullable=True),
        sa.Column("predicted_action", sa.String(length=16), nullable=False),
        sa.Column("predicted_win_prob", sa.Float(), nullable=True),
        sa.Column("challenger_win_prob", sa.Float(), nullable=True),
        sa.Column("alpha_score", sa.Float(), nullable=True),
        sa.Column("entry_price", sa.Float(), nullable=False),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("target_1", sa.Float(), nullable=True),
        sa.Column("horizon_days", sa.Integer(), nullable=False),
        sa.Column("feature_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("actual_outcome", sa.String(length=24), nullable=False),
        sa.Column("realized_return_pct", sa.Float(), nullable=True),
        sa.Column("graded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ml_prediction_ledger_symbol", "ml_prediction_ledger", ["symbol"])
    op.create_index("ix_ml_prediction_ledger_model_version", "ml_prediction_ledger", ["model_version"])
    op.create_index("ix_ml_prediction_ledger_actual_outcome", "ml_prediction_ledger", ["actual_outcome"])
    op.create_index("ix_ml_prediction_ledger_deleted_at", "ml_prediction_ledger", ["deleted_at"])

    op.create_table(
        "ml_drift_snapshots",
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=False),
        sa.Column("max_psi", sa.Float(), nullable=False),
        sa.Column("mean_psi", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("live_brier_score", sa.Float(), nullable=True),
        sa.Column("live_hit_rate_pct", sa.Float(), nullable=True),
        sa.Column("feature_psi_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ml_drift_snapshots_model_version", "ml_drift_snapshots", ["model_version"])
    op.create_index("ix_ml_drift_snapshots_deleted_at", "ml_drift_snapshots", ["deleted_at"])


def downgrade() -> None:
    op.drop_table("ml_drift_snapshots")
    op.drop_table("ml_prediction_ledger")

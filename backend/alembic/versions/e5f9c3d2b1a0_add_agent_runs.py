"""add_agent_runs

Revision ID: e5f9c3d2b1a0
Revises: d4e8b2c1a9f0
Create Date: 2026-12-01 03:32:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e5f9c3d2b1a0"
down_revision: str | Sequence[str] | None = "d4e8b2c1a9f0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create agent_runs table for Phase 9-11 multi-agent audit logs."""
    op.create_table(
        "agent_runs",
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("canonical_name", sa.String(length=300), nullable=False),
        sa.Column("horizon", sa.String(length=32), nullable=False),
        sa.Column("question", sa.String(length=2000), nullable=False),
        sa.Column("evidence_status", sa.String(length=64), nullable=False),
        sa.Column("evidence_confidence", sa.Float(), nullable=False),
        sa.Column("recommended_action", sa.String(length=32), nullable=False),
        sa.Column("risk_approved", sa.Boolean(), nullable=False),
        sa.Column("decision_after_risk", sa.String(length=32), nullable=False),
        sa.Column("decision_score", sa.Float(), nullable=False),
        sa.Column("decision_confidence", sa.Float(), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=False),
        sa.Column("recommended_position_pct", sa.Float(), nullable=False),
        sa.Column("agent_reports", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("coordinator_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("advisory_risk_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("decision_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("risk_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("citations", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("timings_ms", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("prompt_versions", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent_runs")),
    )
    op.create_index(op.f("ix_agent_runs_run_id"), "agent_runs", ["run_id"], unique=True)
    op.create_index(op.f("ix_agent_runs_user_id"), "agent_runs", ["user_id"], unique=False)
    op.create_index(op.f("ix_agent_runs_symbol"), "agent_runs", ["symbol"], unique=False)
    op.create_index(
        op.f("ix_agent_runs_decision_after_risk"),
        "agent_runs",
        ["decision_after_risk"],
        unique=False,
    )
    op.create_index(op.f("ix_agent_runs_deleted_at"), "agent_runs", ["deleted_at"], unique=False)


def downgrade() -> None:
    """Drop agent_runs table."""
    op.drop_index(op.f("ix_agent_runs_deleted_at"), table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_decision_after_risk"), table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_symbol"), table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_user_id"), table_name="agent_runs")
    op.drop_index(op.f("ix_agent_runs_run_id"), table_name="agent_runs")
    op.drop_table("agent_runs")

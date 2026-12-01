"""add_paper_trading_and_hitl

Revision ID: a7b2c5d4e3f2
Revises: f6a1d4e3c2b1
Create Date: 2026-12-01 09:27:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7b2c5d4e3f2"
down_revision: str | Sequence[str] | None = "f6a1d4e3c2b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create persistent paper_accounts, paper_positions, paper_orders, trade_proposals."""
    op.create_table(
        "paper_accounts",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("starting_cash", sa.Float(), nullable=False),
        sa.Column("cash_balance", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_accounts")),
        sa.UniqueConstraint("user_id", name=op.f("uq_paper_accounts_user_id")),
    )
    op.create_index(op.f("ix_paper_accounts_user_id"), "paper_accounts", ["user_id"], unique=True)
    op.create_index(op.f("ix_paper_accounts_deleted_at"), "paper_accounts", ["deleted_at"], unique=False)

    op.create_table(
        "paper_positions",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("avg_entry_price", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("target_price", sa.Float(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_positions")),
    )
    op.create_index(op.f("ix_paper_positions_user_id"), "paper_positions", ["user_id"], unique=False)
    op.create_index(op.f("ix_paper_positions_symbol"), "paper_positions", ["symbol"], unique=False)
    op.create_index(op.f("ix_paper_positions_deleted_at"), "paper_positions", ["deleted_at"], unique=False)

    op.create_table(
        "paper_orders",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("proposal_id", sa.UUID(), nullable=True),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("filled_price", sa.Float(), nullable=False),
        sa.Column("total_value", sa.Float(), nullable=False),
        sa.Column("realized_pnl", sa.Float(), nullable=True),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("target_price", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_paper_orders")),
    )
    op.create_index(op.f("ix_paper_orders_user_id"), "paper_orders", ["user_id"], unique=False)
    op.create_index(op.f("ix_paper_orders_proposal_id"), "paper_orders", ["proposal_id"], unique=False)
    op.create_index(op.f("ix_paper_orders_symbol"), "paper_orders", ["symbol"], unique=False)
    op.create_index(op.f("ix_paper_orders_deleted_at"), "paper_orders", ["deleted_at"], unique=False)

    op.create_table(
        "trade_proposals",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("proposed_price", sa.Float(), nullable=False),
        sa.Column("proposed_qty", sa.Float(), nullable=False),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("target_price", sa.Float(), nullable=True),
        sa.Column("conviction_grade", sa.String(length=16), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("approved_price", sa.Float(), nullable=True),
        sa.Column("approved_qty", sa.Float(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trade_proposals")),
    )
    op.create_index(op.f("ix_trade_proposals_user_id"), "trade_proposals", ["user_id"], unique=False)
    op.create_index(op.f("ix_trade_proposals_symbol"), "trade_proposals", ["symbol"], unique=False)
    op.create_index(op.f("ix_trade_proposals_status"), "trade_proposals", ["status"], unique=False)
    op.create_index(op.f("ix_trade_proposals_deleted_at"), "trade_proposals", ["deleted_at"], unique=False)


def downgrade() -> None:
    """Drop paper trading and HITL proposal tables."""
    op.drop_table("trade_proposals")
    op.drop_table("paper_orders")
    op.drop_table("paper_positions")
    op.drop_table("paper_accounts")

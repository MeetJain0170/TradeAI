"""add_rag_documents_and_retrieval_logs

Revision ID: d4e8b2c1a9f0
Revises: b3253645e930
Create Date: 2026-11-30 18:35:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "d4e8b2c1a9f0"
down_revision: str | Sequence[str] | None = "b3253645e930"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create documents and retrieval_logs tables."""
    op.create_table(
        "documents",
        sa.Column("document_id", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("source", sa.String(length=200), nullable=False),
        sa.Column("canonical_source", sa.String(length=200), nullable=True),
        sa.Column("canonical_url", sa.String(length=1024), nullable=True),
        sa.Column("discovery_url", sa.String(length=1024), nullable=True),
        sa.Column("document_type", sa.String(length=64), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=True),
        sa.Column("canonical_company_id", sa.String(length=128), nullable=True),
        sa.Column("corpus_origin", sa.String(length=64), nullable=False),
        sa.Column("region", sa.String(length=16), nullable=True),
        sa.Column("content_hash", sa.String(length=128), nullable=True),
        sa.Column("chunk_count", sa.Integer(), nullable=False),
        sa.Column("collection", sa.String(length=128), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
    )
    op.create_index(op.f("ix_documents_deleted_at"), "documents", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_documents_document_id"), "documents", ["document_id"], unique=True)
    op.create_index(op.f("ix_documents_source"), "documents", ["source"], unique=False)
    op.create_index(op.f("ix_documents_document_type"), "documents", ["document_type"], unique=False)
    op.create_index(op.f("ix_documents_symbol"), "documents", ["symbol"], unique=False)
    op.create_index(
        op.f("ix_documents_canonical_company_id"),
        "documents",
        ["canonical_company_id"],
        unique=False,
    )
    op.create_index(op.f("ix_documents_corpus_origin"), "documents", ["corpus_origin"], unique=False)
    op.create_index(op.f("ix_documents_content_hash"), "documents", ["content_hash"], unique=False)

    op.create_table(
        "retrieval_logs",
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("query", sa.String(length=2000), nullable=False),
        sa.Column("symbol", sa.String(length=64), nullable=True),
        sa.Column("resolved_company", sa.String(length=300), nullable=True),
        sa.Column("collection", sa.String(length=128), nullable=False),
        sa.Column("retrieval_status", sa.String(length=64), nullable=False),
        sa.Column("evidence_gate_status", sa.String(length=64), nullable=True),
        sa.Column("candidate_count", sa.Integer(), nullable=False),
        sa.Column("accepted_count", sa.Integer(), nullable=False),
        sa.Column("rejected_count", sa.Integer(), nullable=False),
        sa.Column(
            "rejection_reasons", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column("stages", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("embedding_model", sa.String(length=200), nullable=True),
        sa.Column("reranker_model", sa.String(length=200), nullable=True),
        sa.Column("llm_model", sa.String(length=200), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_retrieval_logs_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_logs")),
    )
    op.create_index(op.f("ix_retrieval_logs_deleted_at"), "retrieval_logs", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_retrieval_logs_user_id"), "retrieval_logs", ["user_id"], unique=False)
    op.create_index(op.f("ix_retrieval_logs_symbol"), "retrieval_logs", ["symbol"], unique=False)
    op.create_index(
        op.f("ix_retrieval_logs_retrieval_status"),
        "retrieval_logs",
        ["retrieval_status"],
        unique=False,
    )


def downgrade() -> None:
    """Drop documents and retrieval_logs tables."""
    op.drop_index(op.f("ix_retrieval_logs_retrieval_status"), table_name="retrieval_logs")
    op.drop_index(op.f("ix_retrieval_logs_symbol"), table_name="retrieval_logs")
    op.drop_index(op.f("ix_retrieval_logs_user_id"), table_name="retrieval_logs")
    op.drop_index(op.f("ix_retrieval_logs_deleted_at"), table_name="retrieval_logs")
    op.drop_table("retrieval_logs")

    op.drop_index(op.f("ix_documents_content_hash"), table_name="documents")
    op.drop_index(op.f("ix_documents_corpus_origin"), table_name="documents")
    op.drop_index(op.f("ix_documents_canonical_company_id"), table_name="documents")
    op.drop_index(op.f("ix_documents_symbol"), table_name="documents")
    op.drop_index(op.f("ix_documents_document_type"), table_name="documents")
    op.drop_index(op.f("ix_documents_source"), table_name="documents")
    op.drop_index(op.f("ix_documents_document_id"), table_name="documents")
    op.drop_index(op.f("ix_documents_deleted_at"), table_name="documents")
    op.drop_table("documents")

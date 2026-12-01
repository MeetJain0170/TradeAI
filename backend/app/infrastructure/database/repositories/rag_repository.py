"""Repositories for RAG document metadata and retrieval audit logs."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.models.document import DocumentRecord
from app.infrastructure.database.models.retrieval_log import RetrievalLog
from app.infrastructure.database.repositories.base_repository import BaseRepository


class DocumentRepository(BaseRepository[DocumentRecord]):
    """Repository managing persisted RAG document metadata."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, DocumentRecord)

    async def get_by_document_id(self, document_id: str) -> DocumentRecord | None:
        stmt = select(DocumentRecord).where(DocumentRecord.document_id == document_id)
        stmt = self._apply_soft_delete_filter(stmt)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_metadata(self, payload: dict[str, Any]) -> DocumentRecord:
        existing = await self.get_by_document_id(str(payload["document_id"]))
        if existing is not None:
            for key, value in payload.items():
                if hasattr(existing, key):
                    setattr(existing, key, value)
            await self.session.flush()
            return existing
        record = DocumentRecord(**payload)
        self.session.add(record)
        await self.session.flush()
        return record

    async def list_documents(
        self,
        *,
        symbol: str | None = None,
        document_type: str | None = None,
        corpus_origin: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[DocumentRecord], int]:
        base = select(DocumentRecord)
        base = self._apply_soft_delete_filter(base)
        if symbol:
            base = base.where(
                func.upper(DocumentRecord.symbol) == symbol.strip().upper()
            )
        if document_type:
            base = base.where(
                func.upper(DocumentRecord.document_type) == document_type.strip().upper()
            )
        if corpus_origin:
            base = base.where(DocumentRecord.corpus_origin == corpus_origin.strip())

        count_stmt = select(func.count()).select_from(base.subquery())
        total = int((await self.session.execute(count_stmt)).scalar() or 0)
        rows_stmt = (
            base.order_by(DocumentRecord.created_at.desc())
            .offset(max(0, offset))
            .limit(max(1, min(limit, 200)))
        )
        rows = list((await self.session.execute(rows_stmt)).scalars().all())
        return rows, total


class RetrievalLogRepository(BaseRepository[RetrievalLog]):
    """Repository managing RAG retrieval audit logs."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, RetrievalLog)

    async def log_retrieval(self, payload: dict[str, Any]) -> RetrievalLog:
        record = RetrievalLog(**payload)
        self.session.add(record)
        await self.session.flush()
        return record

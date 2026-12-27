"""Domain Books & PDF/Markdown Manual Loader for Qdrant RAG.

Scans `backend/data/books/` for `.pdf`, `.md`, and `.txt` trading/investing books
(candlesticks, technical analysis, fundamental valuation) and chunks them into
Qdrant under non-ticker knowledge symbols without overwriting cached runtime collections.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

BOOKS_DIR = Path(
    os.environ.get(
        "TRADEAI_DATA_DIR",
        str(Path(__file__).resolve().parents[3] / "data"),
    )
) / "books"

_INDEXED_FILES: set[str] = set()


def _chunk_text(text: str, chunk_size: int = 900, overlap: int = 120) -> list[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        chunks.append(clean[start:end])
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _extract_book_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in {".md", ".txt"}:
        return path.read_text(encoding="utf-8", errors="ignore")
    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages[:120]]
        return "\n".join(pages)
    return ""


async def ensure_local_books_indexed(rag_service: Any) -> int:
    """Ingest any user-supplied `.pdf`/`.md`/`.txt` domain books in `backend/data/books/` into Qdrant once."""
    if not BOOKS_DIR.exists():
        return 0
    files = sorted(
        p for p in BOOKS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in {".pdf", ".md", ".txt"} and p.name != "README.md"
    )
    if not files:
        return 0

    from app.domain.schemas.rag import (
        CorpusOrigin,
        DocumentType,
        RAGDocument,
        RAGIngestRequest,
    )

    ingested = 0
    for book_path in files:
        sig = f"{book_path.name}:{book_path.stat().st_mtime}"
        if sig in _INDEXED_FILES:
            continue
        try:
            text = _extract_book_text(book_path)
            chunks = _chunk_text(text)[:60]
            for idx, chunk in enumerate(chunks):
                cid = hashlib.sha1(f"{book_path.name}:{idx}".encode()).hexdigest()[:16]
                await rag_service.ingest(
                    RAGIngestRequest(
                        document=RAGDocument(
                            id=f"book_{cid}",
                            title=f"{book_path.stem} (Ch. Chunk {idx + 1})",
                            content=chunk,
                            source=f"Domain Book: {book_path.stem}",
                            source_url=f"book://{book_path.name}#chunk={idx + 1}",
                            symbol="TA_PLAYBOOK",
                            company="Financial & Technical Domain Literature",
                            document_type=DocumentType.KNOWLEDGE,
                            corpus_origin=CorpusOrigin.PERSISTENT,
                            metadata={"book_file": book_path.name, "chunk": idx + 1, "playbook": True},
                        )
                    )
                )
                ingested += 1
            _INDEXED_FILES.add(sig)
        except Exception:
            continue
    return ingested

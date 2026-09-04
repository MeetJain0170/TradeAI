"""Unit tests for Phase 6 RAG primitives."""

from __future__ import annotations

from app.domain.schemas.rag import RAGDocument
from app.services.rag.chunking import chunk_document, content_hash, document_id_for


def make_document(content: str = "one two three four five six") -> RAGDocument:
    return RAGDocument(
        title="Test document",
        source="test",
        symbol="RELIANCE.NS",
        content=content,
    )


def test_content_hash_is_deterministic_and_whitespace_insensitive() -> None:
    assert content_hash("one   two") == content_hash("one two")
    assert content_hash("one two") != content_hash("one three")


def test_document_id_is_deterministic() -> None:
    document = make_document()
    assert document_id_for(document) == document_id_for(document)


def test_chunking_preserves_relationship_and_metadata() -> None:
    document = make_document("one two three four five six seven")
    chunks = chunk_document(document, chunk_size=3, chunk_overlap=1)

    assert len(chunks) == 3
    assert all(chunk.document_id == document_id_for(document) for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == [0, 1, 2]
    assert chunks[0].metadata["symbol"] == "RELIANCE.NS"
    assert chunks[0].metadata["document_type"] == "OTHER"


def test_short_document_remains_single_chunk() -> None:
    chunks = chunk_document(make_document("one two"), chunk_size=100, chunk_overlap=10)
    assert len(chunks) == 1
    assert chunks[0].content == "one two"

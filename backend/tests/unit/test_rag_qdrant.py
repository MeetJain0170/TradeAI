"""Tests for Qdrant REST request construction."""

from __future__ import annotations

import httpx
import pytest
from app.services.rag.vector_store.qdrant import QdrantVectorStore


@pytest.mark.asyncio
async def test_qdrant_search_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    store = QdrantVectorStore("http://qdrant:6333", "tradeai_knowledge", 5)
    captured: dict[str, object] = {}

    class FakeClient:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> FakeClient:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, **kwargs: object) -> httpx.Response:
            captured["url"] = url
            captured["json"] = kwargs["json"]
            return httpx.Response(
                200, json={"result": [{"id": "1", "score": 0.9, "payload": {}}]}
            )

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    result = await store.search(
        [0.1, 0.2],
        limit=20,
        score_threshold=0.2,
        query_filter={"must": [{"key": "symbol", "match": {"value": "RELIANCE.NS"}}]},
    )

    assert result[0]["id"] == "1"
    payload = captured["json"]
    assert isinstance(payload, dict)
    assert payload["limit"] == 20
    assert payload["score_threshold"] == 0.2
    assert payload["filter"]["must"][0]["key"] == "symbol"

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
                200,
                json={"result": {"points": [{"id": "1", "score": 0.9, "payload": {}}]}},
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


@pytest.mark.asyncio
async def test_qdrant_search_supports_legacy_response_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = QdrantVectorStore("http://qdrant:6333", "tradeai_knowledge", 5)

    class FakeClient:
        async def post(self, url: str, **kwargs: object) -> httpx.Response:
            return httpx.Response(
                200, json={"result": [{"id": "1", "score": 0.9, "payload": {}}]}
            )

    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: FakeClient())
    result = await store.search([0.1, 0.2], limit=2)
    assert result[0]["id"] == "1"


@pytest.mark.asyncio
async def test_qdrant_search_raises_with_http_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = QdrantVectorStore("http://qdrant:6333", "tradeai_knowledge", 5)

    class FakeClient:
        async def post(self, url: str, **kwargs: object) -> httpx.Response:
            return httpx.Response(500, text="vector dimension mismatch")

    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: FakeClient())
    with pytest.raises(Exception, match="HTTP 500"):
        await store.search([0.1, 0.2], limit=2)


@pytest.mark.asyncio
async def test_qdrant_search_falls_back_only_for_missing_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = QdrantVectorStore("http://qdrant:6333", "tradeai_knowledge", 5)
    calls: list[str] = []

    class FakeClient:
        async def post(self, url: str, **kwargs: object) -> httpx.Response:
            calls.append(url)
            if url.endswith("/points/query"):
                return httpx.Response(404, text="not found")
            return httpx.Response(
                200, json={"result": [{"id": "legacy", "score": 0.8, "payload": {}}]}
            )

    monkeypatch.setattr(httpx, "AsyncClient", lambda *args, **kwargs: FakeClient())
    result = await store.search([0.1, 0.2], limit=2)
    assert result[0]["id"] == "legacy"
    assert calls[-1].endswith("/points/search")


@pytest.mark.asyncio
async def test_qdrant_validate_detects_dimension_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = QdrantVectorStore("http://qdrant:6333", "tradeai_knowledge", 5)

    class FakeClient:
        async def get(self, url: str, **kwargs: object) -> httpx.Response:
            if url.endswith("/collections"):
                return httpx.Response(200, json={"result": {}})
            return httpx.Response(
                200,
                json={
                    "result": {
                        "config": {
                            "params": {
                                "vectors": {
                                    "size": 768,
                                    "distance": "Cosine",
                                }
                            }
                        },
                        "payload_schema": {},
                    }
                },
            )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda *args, **kwargs: FakeClient(),
    )
    result = await store.validate(1024)
    assert result["status"] == "DIMENSION_MISMATCH"
    assert result["actual_dimension"] == 768

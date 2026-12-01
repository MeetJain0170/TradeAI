"""Unit tests for n8n automation authentication and workflow definitions."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from app.api.dependencies import get_db
from app.main import app
from config.settings import get_settings
from pydantic import SecretStr


@pytest.mark.asyncio
async def test_automation_key_authentication_and_rejection(monkeypatch) -> None:
    class FakeSession:
        async def execute(self, *args, **kwargs):
            return SimpleNamespace(
                scalars=lambda: SimpleNamespace(all=lambda: []),
                scalar_one=lambda: 0,
                scalar=lambda: 0,
            )

        def add(self, obj):
            del obj

        async def flush(self):
            return None

    settings = get_settings()
    monkeypatch.setattr(
        settings,
        "AUTOMATION_API_KEY",
        SecretStr("tradeai-super-secret-n8n-key-32chars"),
    )
    app.dependency_overrides[get_db] = lambda: FakeSession()

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            missing = await client.get("/api/v1/rag/documents")
            assert missing.status_code == 401

            wrong = await client.get(
                "/api/v1/rag/documents",
                headers={"X-Automation-Key": "wrong-key"},
            )
            assert wrong.status_code == 401

            valid = await client.get(
                "/api/v1/rag/documents",
                headers={"X-Automation-Key": "tradeai-super-secret-n8n-key-32chars"},
            )
            assert valid.status_code == 200
            assert valid.json()["data"]["documents"] == []
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_automation_key_rejects_when_unconfigured(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "AUTOMATION_API_KEY", None)
    app.dependency_overrides[get_db] = lambda: SimpleNamespace(
        execute=AsyncMock(), add=lambda _o: None, flush=AsyncMock()
    )
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            resp = await client.get(
                "/api/v1/rag/documents",
                headers={"X-Automation-Key": "tradeai-super-secret-n8n-key-32chars"},
            )
            assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()


def test_n8n_workflow_templates_are_valid_json() -> None:
    root = Path(__file__).resolve().parents[3] / "automation" / "n8n" / "workflows"
    ingest = json.loads(
        (root / "01_financial_news_rag_ingestion.json").read_text(encoding="utf-8")
    )
    health = json.loads(
        (root / "02_corpus_health_guard.json").read_text(encoding="utf-8")
    )
    assert len(ingest["nodes"]) >= 4
    assert any("rag/ingest/batch" in json.dumps(n) for n in ingest["nodes"])
    assert len(health["nodes"]) >= 3
    assert any("rag/status" in json.dumps(n) for n in health["nodes"])

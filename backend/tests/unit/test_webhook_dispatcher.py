"""Unit tests for HMAC-signed n8n WebhookDispatcher."""

from __future__ import annotations

import json

import httpx
import pytest
from app.services.notifications.webhook_dispatcher import (
    WebhookDispatcher,
    sign_webhook_payload,
)


@pytest.mark.asyncio
async def test_webhook_dispatcher_signs_and_posts(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _FakeResponse:
        status_code = 200

    class _FakeClient:
        def __init__(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            del args, kwargs

        async def __aenter__(self):  # type: ignore[no-untyped-def]
            return self

        async def __aexit__(self, *args):  # type: ignore[no-untyped-def]
            del args

        async def post(self, url: str, content: bytes, headers: dict[str, str]):  # type: ignore[no-untyped-def]
            captured["url"] = url
            captured["content"] = content
            captured["headers"] = headers
            return _FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)
    dispatcher = WebhookDispatcher(
        webhook_url="http://n8n:5678/webhook/tradeai-events",
        webhook_secret="super-secret-signing-key",
    )
    ok = await dispatcher.emit("risk.vetoed", {"symbol": "RTNPOWER.NS"})
    assert ok is True
    assert captured["url"] == "http://n8n:5678/webhook/tradeai-events"
    headers = captured["headers"]
    assert isinstance(headers, dict)
    body = captured["content"]
    assert isinstance(body, bytes)
    assert headers["X-TradeAI-Event"] == "risk.vetoed"
    assert headers["X-TradeAI-Signature"] == sign_webhook_payload(
        body, "super-secret-signing-key"
    )
    parsed = json.loads(body.decode("utf-8"))
    assert parsed["payload"]["symbol"] == "RTNPOWER.NS"


@pytest.mark.asyncio
async def test_webhook_dispatcher_degrades_gracefully_without_url_or_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    no_url = WebhookDispatcher(webhook_url="")
    assert await no_url.emit("agents.decision", {}) is False

    class _FailingClient:
        def __init__(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            del args, kwargs

        async def __aenter__(self):  # type: ignore[no-untyped-def]
            return self

        async def __aexit__(self, *args):  # type: ignore[no-untyped-def]
            del args

        async def post(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "AsyncClient", _FailingClient)
    down = WebhookDispatcher(webhook_url="http://n8n:5678/webhook/tradeai-events")
    assert await down.emit("agents.decision", {"symbol": "NVDA"}) is False

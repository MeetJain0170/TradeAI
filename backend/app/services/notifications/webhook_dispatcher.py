"""Signed outbound webhook dispatcher for TradeAI -> n8n event notifications."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from config.settings import get_settings

logger = logging.getLogger(__name__)


def sign_webhook_payload(body: bytes, secret: str) -> str:
    """Return an HMAC-SHA256 signature header value (`sha256=<hex>`)."""
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class WebhookDispatcher:
    """Best-effort non-blocking HMAC-signed JSON webhook emitter for n8n."""

    def __init__(
        self,
        *,
        webhook_url: str | None = None,
        webhook_secret: str | None = None,
        timeout_seconds: float = 4.0,
    ) -> None:
        settings = get_settings()
        self.webhook_url = (
            webhook_url if webhook_url is not None else settings.N8N_WEBHOOK_URL
        )
        if webhook_secret is not None:
            self.webhook_secret: str | None = webhook_secret
        elif settings.N8N_WEBHOOK_SECRET is not None:
            self.webhook_secret = settings.N8N_WEBHOOK_SECRET.get_secret_value()
        else:
            self.webhook_secret = None
        self.timeout_seconds = timeout_seconds

    async def emit(self, event_type: str, payload: dict[str, Any]) -> bool:
        """Emit an event envelope to n8n; fails closed/quietly on offline errors."""
        if not self.webhook_url:
            return False

        envelope = {
            "event": event_type,
            "timestamp": datetime.now(UTC).isoformat(),
            "payload": payload,
        }
        body = json.dumps(envelope, default=str, separators=(",", ":")).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "X-TradeAI-Event": event_type,
        }
        if self.webhook_secret:
            headers["X-TradeAI-Signature"] = sign_webhook_payload(
                body, self.webhook_secret
            )

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(
                    self.webhook_url,
                    content=body,
                    headers=headers,
                )
            if resp.status_code >= 400:
                logger.warning(
                    "Webhook event=%s returned HTTP %s",
                    event_type,
                    resp.status_code,
                )
                return False
            return True
        except Exception as exc:
            logger.warning("Webhook event=%s failed: %s", event_type, exc)
            return False

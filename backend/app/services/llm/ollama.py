"""Local Ollama provider for evidence-grounded TradeAI synthesis."""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.exceptions import InfrastructureError


class OllamaQwenProvider:
    """HTTP adapter for a locally hosted Qwen model in Ollama."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float,
        temperature: float,
        context_length: int,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.context_length = context_length

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{self.base_url}/api/tags")
            if not response.is_success:
                return False
            return any(
                item.get("name") == self.model
                for item in response.json().get("models", [])
            )
        except (httpx.HTTPError, ValueError):
            return False

    @staticmethod
    def _parse_json(raw: str) -> dict[str, Any]:
        text = raw.strip()
        if not text:
            raise ValueError("Ollama returned empty content")
        # Structured output should already be JSON. This fallback handles harmless
        # markdown fences from older/local model templates without accepting prose.
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("Ollama returned non-object JSON")
        return parsed

    async def generate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Generate validated JSON while explicitly disabling Qwen thinking output."""
        payload: dict[str, Any] = {
            "model": self.model,
            "system": system,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "format": schema or "json",
            "keep_alive": "5m",
            "options": {
                "temperature": self.temperature,
                "num_ctx": self.context_length,
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/api/generate", json=payload
                )
                response.raise_for_status()
                body = response.json()
            raw = str(body.get("response") or "")
            return self._parse_json(raw)
        except (httpx.HTTPError, ValueError, json.JSONDecodeError) as exc:
            raise InfrastructureError(
                "Qwen3-8B generation failed or returned invalid JSON."
            ) from exc

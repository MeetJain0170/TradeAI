"""Cloud LLM failover router (Groq -> OpenRouter -> Google Gemini -> optional Ollama).

Drop-in replacement for ``OllamaQwenProvider`` in cloud production where no local
GPU is attached. All cloud backends speak the OpenAI Chat Completions schema over
``httpx.AsyncClient`` so zero extra heavy SDKs are required.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from time import perf_counter
from typing import Any

import httpx

from app.core.exceptions import InfrastructureError
from app.infrastructure.logging.logger import get_logger

logger = get_logger(__name__)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


@dataclass(frozen=True)
class CloudProviderTarget:
    name: str
    base_url: str
    api_key: str
    model: str
    extra_headers: dict[str, str] | None = None


class CloudFailoverLLMProvider:
    """Async JSON-generating LLM provider with automatic multi-provider failover."""

    def __init__(
        self,
        targets: list[CloudProviderTarget],
        *,
        timeout: float = 45.0,
        temperature: float = 0.15,
        output_reserve_tokens: int = 1_536,
        prompt_budget_tokens: int = 4_000,
        ollama_fallback: Any | None = None,
    ) -> None:
        self.targets = targets
        self.timeout = timeout
        self.temperature = temperature
        self.output_reserve_tokens = output_reserve_tokens
        self.prompt_budget_tokens = prompt_budget_tokens
        self.ollama_fallback = ollama_fallback
        self.model = targets[0].model if targets else "cloud-unconfigured"
        self.effective_context_length = 32_768
        self.last_stats: dict[str, Any] = {}

    @property
    def context_budget_contract(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "provider_chain": [f"{t.name}:{t.model}" for t in self.targets],
            "num_ctx": self.effective_context_length,
            "prompt_budget_tokens": self.prompt_budget_tokens,
            "output_reserve_tokens": self.output_reserve_tokens,
        }

    async def health(self) -> bool:
        if self.targets:
            return True
        if self.ollama_fallback is not None:
            return bool(await self.ollama_fallback.health())
        return False

    async def warm(self) -> bool:
        return await self.health()

    @staticmethod
    def _parse_json(raw: str) -> dict[str, Any]:
        text = _THINK_RE.sub("", raw or "").strip()
        if not text:
            raise ValueError("Cloud LLM returned empty content")
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        # Extract outermost JSON object if provider wrapped prose around it
        if not text.startswith("{"):
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end > start:
                text = text[start : end + 1]
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("Cloud LLM returned non-object JSON")
        return parsed

    async def _call_target(
        self,
        target: CloudProviderTarget,
        system: str,
        prompt: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        headers: dict[str, str] = {
            "Authorization": f"Bearer {target.api_key}",
            "Content-Type": "application/json",
        }
        if target.extra_headers:
            headers.update(target.extra_headers)

        body: dict[str, Any] = {
            "model": target.model,
            "temperature": self.temperature,
            "max_tokens": self.output_reserve_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        url = f"{target.base_url.rstrip('/')}/chat/completions"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, headers=headers, json=body)
            # Some OpenRouter free models reject response_format; retry once without it
            if resp.status_code == 400 and "response_format" in resp.text.lower():
                body.pop("response_format", None)
                resp = await client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()

        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"{target.name} returned empty choices")
        content = choices[0].get("message", {}).get("content", "")
        parsed = self._parse_json(str(content))
        usage = data.get("usage") or {}
        return parsed, usage

    async def generate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        del schema
        started = perf_counter()
        errors: list[str] = []

        for target in self.targets:
            try:
                parsed, usage = await self._call_target(target, system, prompt)
                self.last_stats = {
                    "provider": target.name,
                    "model": target.model,
                    "latency_ms": round((perf_counter() - started) * 1000, 2),
                    "input_tokens": usage.get("prompt_tokens"),
                    "output_tokens": usage.get("completion_tokens"),
                    "total_tokens": usage.get("total_tokens"),
                    "failover_errors": errors,
                }
                return parsed
            except Exception as exc:
                msg = f"{target.name}({target.model}): {type(exc).__name__}: {exc}"
                errors.append(msg)
                logger.warning("Cloud LLM target failed, trying next failover", extra={"error": msg})
                continue

        if self.ollama_fallback is not None:
            try:
                parsed = await self.ollama_fallback.generate_json(system, prompt)
                self.last_stats = {
                    **getattr(self.ollama_fallback, "last_stats", {}),
                    "provider": "ollama_fallback",
                    "failover_errors": errors,
                }
                return parsed
            except Exception as exc:
                errors.append(f"ollama_fallback: {type(exc).__name__}: {exc}")

        self.last_stats = {
            "provider": "none",
            "latency_ms": round((perf_counter() - started) * 1000, 2),
            "error": " | ".join(errors) or "No cloud LLM targets configured.",
        }
        raise InfrastructureError(
            f"All cloud LLM providers failed ({len(errors)} attempted)."
        )

    async def agenerate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return await self.generate_json(system, prompt, schema)

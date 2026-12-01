"""Local Ollama provider backed by LangChain ChatOllama."""

from __future__ import annotations

import json
from time import perf_counter
from typing import Any

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from app.core.exceptions import InfrastructureError


class OllamaQwenProvider:
    """LangChain-backed adapter for a locally hosted Qwen model in Ollama.

    The context window is sized once, at construction, from the Phase 6 prompt
    budget plus the response reserve. Because the application enforces the
    prompt budget before calling, the model server never has to truncate input
    (and ``num_ctx`` never changes between requests, so Ollama never reloads
    the model to resize its KV cache).
    """

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: float,
        temperature: float,
        context_length: int,
        prompt_budget_tokens: int | None = None,
        output_reserve_tokens: int = 1_500,
        max_num_ctx: int = 6_144,
        system_reserve_tokens: int = 1_000,
        *,
        chat_model: ChatOllama | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.context_length = context_length
        self.prompt_budget_tokens = prompt_budget_tokens
        self.output_reserve_tokens = output_reserve_tokens
        self.max_num_ctx = max_num_ctx
        self.system_reserve_tokens = system_reserve_tokens
        required = (
            (
                prompt_budget_tokens
                + output_reserve_tokens
                + system_reserve_tokens
            )
            if prompt_budget_tokens
            else context_length
        )
        self.effective_context_length = min(
            max_num_ctx, max(context_length, required)
        )
        # Populated after every generation for diagnostics.
        self.last_stats: dict[str, Any] = {}
        self._chat_model = chat_model
        self._fallback_chat_model: ChatOllama | None = None

    def get_chat_model(self, *, base_url: str | None = None) -> ChatOllama:
        """Return a reusable LangChain ``ChatOllama`` client."""
        target_url = (base_url or self.base_url).rstrip("/")
        if target_url == self.base_url and self._chat_model is not None:
            return self._chat_model
        if target_url != self.base_url and self._fallback_chat_model is not None:
            return self._fallback_chat_model

        client = ChatOllama(
            base_url=target_url,
            model=self.model,
            temperature=self.temperature,
            num_ctx=self.effective_context_length,
            num_predict=self.output_reserve_tokens,
            reasoning=False,
            keep_alive="30m",
            sync_client_kwargs={"timeout": self.timeout},
            async_client_kwargs={"timeout": self.timeout},
        )
        if target_url == self.base_url:
            self._chat_model = client
        else:
            self._fallback_chat_model = client
        return client

    @property
    def context_budget_contract(self) -> dict[str, Any]:
        """Static contract data for diagnostics."""

        return {
            "model": self.model,
            "num_ctx": self.effective_context_length,
            "prompt_budget_tokens": self.prompt_budget_tokens,
            "output_reserve_tokens": self.output_reserve_tokens,
            "system_reserve_tokens": self.system_reserve_tokens,
            "max_num_ctx": self.max_num_ctx,
        }

    def _candidate_urls(self) -> list[str]:
        urls = [self.base_url]
        if "ollama" in self.base_url:
            fallback = self.base_url.replace("ollama", "localhost")
            if fallback not in urls:
                urls.append(fallback)
        return urls

    async def health(self) -> bool:
        for base_url in self._candidate_urls():
            try:
                async with httpx.AsyncClient(timeout=5) as client:
                    response = await client.get(f"{base_url}/api/tags")
                if not response.is_success:
                    continue
                if any(
                    item.get("name") == self.model
                    for item in response.json().get("models", [])
                ):
                    return True
            except (httpx.HTTPError, ValueError):
                continue
        return False

    async def warm(self) -> bool:
        """Warm the local Ollama model so first research request avoids cold load."""
        if not await self.health():
            return False
        try:
            await self.generate_json(
                "Return JSON only.",
                'Return {"status": "ready"}.',
            )
            return True
        except InfrastructureError:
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
        """Generate validated JSON via LangChain ChatOllama with thinking disabled."""
        prompt_tokens_estimate = max(
            1,
            (len(system) + len(prompt) + 3) // 4,
        )
        started = perf_counter()
        self.last_stats = {
            "model": self.model,
            "prompt_tokens_estimate": prompt_tokens_estimate,
            "num_ctx": self.effective_context_length,
            "output_reserve_tokens": self.output_reserve_tokens,
            "prompt_truncated": False,
            "within_ctx": (
                prompt_tokens_estimate + self.output_reserve_tokens
                <= self.effective_context_length
            ),
        }
        messages = [
            SystemMessage(content=system),
            HumanMessage(content=prompt),
        ]
        last_exc: Exception | None = None
        for base_url in self._candidate_urls():
            try:
                chat = self.get_chat_model(base_url=base_url)
                ai_message = await chat.ainvoke(
                    messages,
                    format=schema or "json",
                )
                raw = ai_message.content
                if isinstance(raw, list):
                    raw_text = "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in raw
                    )
                else:
                    raw_text = str(raw or "")
                parsed = self._parse_json(raw_text)
                usage = getattr(ai_message, "usage_metadata", None) or {}
                self.last_stats.update(
                    {
                        "latency_ms": round((perf_counter() - started) * 1000, 2),
                        "input_tokens": usage.get("input_tokens"),
                        "output_tokens": usage.get("output_tokens"),
                        "total_tokens": usage.get("total_tokens"),
                        "base_url": base_url,
                    }
                )
                return parsed
            except (httpx.HTTPError, ValueError, json.JSONDecodeError, OSError) as exc:
                last_exc = exc
                continue
            except Exception as exc:
                # Preserve unexpected non-network errors only after retrying fallback URL
                # when Ollama host resolution fails in local vs Docker setups.
                last_exc = exc
                continue

        self.last_stats["latency_ms"] = round((perf_counter() - started) * 1000, 2)
        self.last_stats["error"] = (
            f"{type(last_exc).__name__}: {last_exc}" if last_exc else "unknown"
        )
        raise InfrastructureError(
            "Qwen3-8B generation failed or returned invalid JSON."
        ) from last_exc

    async def agenerate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Async alias matching LangChain wrapper callers."""
        return await self.generate_json(system, prompt, schema)

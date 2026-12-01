"""LangChain wrapper for local Ollama Qwen3-8B model integration.

This module bridges LangChain's ``LLM`` / ``ChatOllama`` abstractions with
TradeAI's injected ``OllamaQwenProvider`` so there is only one model
configuration, one context-window contract, and one client lifecycle per process.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.llms import LLM
from langchain_core.messages import HumanMessage
from pydantic import ConfigDict, PrivateAttr

from app.services.llm.ollama import OllamaQwenProvider


class OllamaQwen3_8B(LLM):
    """LangChain LLM adapter delegating to :class:`OllamaQwenProvider`."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    base_url: str = "http://localhost:11434"
    model: str = "qwen3:8b"
    temperature: float = 0.1
    timeout: float = 180.0
    context_length: int = 8_500
    prompt_budget_tokens: int | None = 6_000
    output_reserve_tokens: int = 1_500
    max_num_ctx: int = 16_384

    _provider: OllamaQwenProvider | None = PrivateAttr(default=None)

    def __init__(
        self,
        provider: OllamaQwenProvider | None = None,
        **data: Any,
    ) -> None:
        if provider is not None:
            data.setdefault("base_url", provider.base_url)
            data.setdefault("model", provider.model)
            data.setdefault("temperature", provider.temperature)
            data.setdefault("timeout", provider.timeout)
            data.setdefault("context_length", provider.effective_context_length)
            data.setdefault("prompt_budget_tokens", provider.prompt_budget_tokens)
            data.setdefault("output_reserve_tokens", provider.output_reserve_tokens)
            data.setdefault("max_num_ctx", provider.max_num_ctx)
        super().__init__(**data)
        self._provider = provider

    @property
    def provider(self) -> OllamaQwenProvider:
        if self._provider is None:
            self._provider = OllamaQwenProvider(
                base_url=self.base_url,
                model=self.model,
                timeout=self.timeout,
                temperature=self.temperature,
                context_length=self.context_length,
                prompt_budget_tokens=self.prompt_budget_tokens,
                output_reserve_tokens=self.output_reserve_tokens,
                max_num_ctx=self.max_num_ctx,
            )
        return self._provider

    @property
    def effective_context_length(self) -> int:
        return self.provider.effective_context_length

    @property
    def last_stats(self) -> dict[str, Any]:
        return self.provider.last_stats

    @property
    def _llm_type(self) -> str:
        return "ollama-qwen3-8b"

    def _call(
        self,
        prompt: str,
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> str:
        chat = self.provider.get_chat_model()
        result = chat.invoke([HumanMessage(content=prompt)], stop=stop, **kwargs)
        content = result.content
        if isinstance(content, list):
            return "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        return str(content or "")

    async def _acall(
        self,
        prompt: str,
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> str:
        chat = self.provider.get_chat_model()
        result = await chat.ainvoke([HumanMessage(content=prompt)], stop=stop, **kwargs)
        content = result.content
        if isinstance(content, list):
            return "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content
            )
        return str(content or "")

    async def agenerate_json(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Async generate validated JSON using the shared Ollama provider."""
        # Keep runtime temperature/timeout aligned if updated on the wrapper.
        self.provider.temperature = self.temperature
        self.provider.timeout = self.timeout
        return await self.provider.generate_json(system, prompt, schema)

    def generate_json_sync(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return asyncio.run(self.agenerate_json(system, prompt, schema))

    @staticmethod
    def _parse_json(raw: str) -> dict[str, Any]:
        return OllamaQwenProvider._parse_json(raw)

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "base_url": self.base_url,
            "temperature": self.temperature,
            "context_length": self.effective_context_length,
        }


def create_ollama_qwen3_8b(
    provider: OllamaQwenProvider | None = None,
    *,
    use_settings: bool = False,
) -> OllamaQwen3_8B:
    """Create a configured ``OllamaQwen3_8B`` wrapping ``provider`` when supplied."""
    if provider is not None:
        return OllamaQwen3_8B(provider=provider)
    if not use_settings:
        return OllamaQwen3_8B()
    from config.settings import get_settings

    settings = get_settings()
    settings_provider = OllamaQwenProvider(
        base_url=settings.OLLAMA_BASE_URL,
        model=settings.OLLAMA_MODEL,
        timeout=settings.OLLAMA_TIMEOUT_SECONDS,
        temperature=settings.OLLAMA_TEMPERATURE,
        context_length=settings.OLLAMA_CONTEXT_LENGTH,
        prompt_budget_tokens=settings.RAG_LLM_CONTEXT_BUDGET_TOKENS,
        output_reserve_tokens=settings.RAG_LLM_OUTPUT_RESERVE_TOKENS,
        max_num_ctx=settings.RAG_LLM_MAX_NUM_CTX,
    )
    return OllamaQwen3_8B(provider=settings_provider)


__all__ = ["OllamaQwen3_8B", "create_ollama_qwen3_8b", "json"]

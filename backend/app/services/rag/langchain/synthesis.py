"""LangChain synthesis chain for TradeAI research.

Uses the injected Ollama/ChatOllama provider so timeout, effective context
length (``num_ctx``), JSON schema enforcement, and ``last_stats`` telemetry stay
under one shared configuration.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any

from langchain_core.output_parsers import BaseOutputParser
from langchain_core.runnables import Runnable, RunnableConfig
from pydantic import ValidationError

from app.services.llm.ollama import OllamaQwenProvider
from app.services.rag.langchain.ollama_wrapper import (
    OllamaQwen3_8B,
    create_ollama_qwen3_8b,
)
from app.services.rag.langchain.prompt_templates import (
    SYNTHESIS_JSON_SCHEMA,
    SynthesisOutput,
    get_chat_prompt_template,
    get_prompt_spec,
)

logger = logging.getLogger(__name__)


class SynthesisOutputParser(BaseOutputParser[SynthesisOutput]):
    """LangChain output parser for structured synthesis output validation."""

    def parse(self, text: str) -> SynthesisOutput:
        """Parse LLM output into SynthesisOutput."""
        try:
            cleaned = text.strip()
            if cleaned.startswith("```"):
                lines = cleaned.splitlines()
                if lines and lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].strip() == "```":
                    lines = lines[:-1]
                cleaned = "\n".join(lines).strip()

            data = json.loads(cleaned)
            return SynthesisOutput(**data)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Failed to parse JSON: {exc}") from exc
        except ValidationError as exc:
            raise ValueError(f"Validation failed: {exc}") from exc

    @property
    def _type(self) -> str:
        return "synthesis_output_parser"


@dataclass
class SynthesisConfig:
    """Configuration for the synthesis chain."""

    max_retries: int = 3
    retry_delay_seconds: float = 1.0
    retry_backoff: float = 2.0
    timeout_seconds: float = 180.0
    temperature: float = 0.1
    schema: dict[str, Any] | None = None


@dataclass
class SynthesisResult:
    """Result of synthesis with diagnostics."""

    output: SynthesisOutput
    raw_response: str
    prompt_tokens_estimate: int
    latency_ms: float
    retries: int
    success: bool
    prompt_version: str = "2.0.0"
    error: str | None = None


class TradeAISynthesisChain(Runnable[dict[str, Any], SynthesisOutput]):
    """LangChain runnable for TradeAI research synthesis."""

    def __init__(
        self,
        llm: OllamaQwenProvider | OllamaQwen3_8B | None = None,
        config: SynthesisConfig | None = None,
        prompt_template: Any = None,
        output_parser: SynthesisOutputParser | None = None,
    ) -> None:
        self._llm_instance = llm
        self._prompt_template = prompt_template
        self.output_parser = output_parser or SynthesisOutputParser()
        self.prompt_version = get_prompt_spec("evidence_synthesis").version

        if config is not None:
            self.config = config
        else:
            timeout = float(getattr(llm, "timeout", 180.0) or 180.0)
            temperature = float(getattr(llm, "temperature", 0.1) or 0.1)
            self.config = SynthesisConfig(
                timeout_seconds=timeout,
                temperature=temperature,
                schema=SYNTHESIS_JSON_SCHEMA,
            )
        self.last_result: SynthesisResult | None = None

    @property
    def llm(self) -> OllamaQwenProvider | OllamaQwen3_8B:
        if self._llm_instance is None:
            self._llm_instance = create_ollama_qwen3_8b()
        return self._llm_instance

    @property
    def prompt_template(self) -> Any:
        if self._prompt_template is None:
            self._prompt_template = get_chat_prompt_template()
        return self._prompt_template

    def _prepare_prompt_input(
        self,
        input_data: dict[str, Any],
    ) -> dict[str, str]:
        return {
            "symbol": str(input_data.get("symbol", "")),
            "company": str(input_data.get("company", "")),
            "horizon": str(input_data.get("horizon", "medium")),
            "as_of": str(input_data.get("as_of", "")),
            "question": str(input_data.get("question", "")),
            "market_snapshot": str(input_data.get("market_snapshot", "")),
            "technicals": str(input_data.get("technicals", "")),
            "fundamentals": str(input_data.get("fundamentals", "")),
            "deterministic_signal": str(input_data.get("deterministic_signal", "")),
            "forecast": str(input_data.get("forecast", "")),
            "news_sentiment": str(input_data.get("news_sentiment", "")),
            "events": str(input_data.get("events", "")),
            "derivatives": str(input_data.get("derivatives", "")),
            "headlines": str(input_data.get("headlines", "")),
            "evidence": str(input_data.get("evidence", "")),
        }

    async def _invoke_with_retry(
        self,
        prompt_input: dict[str, str],
        config: RunnableConfig | None = None,
    ) -> SynthesisResult:
        return await self._invoke_with_retry_internal(
            system_msg="",
            user_msg="",
            prompt_input=prompt_input,
            use_preformatted=False,
            config=config,
        )

    async def _invoke_with_preformatted_prompt(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
        config: RunnableConfig | None = None,
    ) -> SynthesisResult:
        return await self._invoke_with_retry_internal(
            system_msg=system_prompt,
            user_msg=user_prompt,
            prompt_input={},
            use_preformatted=True,
            schema=schema,
            config=config,
        )

    async def _invoke_llm_json(
        self,
        system_msg: str,
        user_msg: str,
        schema: dict[str, Any] | None,
    ) -> dict[str, Any]:
        llm = self.llm
        if hasattr(llm, "agenerate_json"):
            return await llm.agenerate_json(system_msg, user_msg, schema)
        if hasattr(llm, "generate_json"):
            return await llm.generate_json(system_msg, user_msg, schema)
        raise TypeError("Injected LLM does not expose generate_json/agenerate_json")

    async def _invoke_with_retry_internal(
        self,
        system_msg: str,
        user_msg: str,
        prompt_input: dict[str, str],
        use_preformatted: bool,
        schema: dict[str, Any] | None = None,
        config: RunnableConfig | None = None,
    ) -> SynthesisResult:
        del config
        last_error: str | None = None
        retry_delay = self.config.retry_delay_seconds
        active_schema = schema if schema is not None else self.config.schema

        for attempt in range(self.config.max_retries):
            start_time = time.perf_counter()
            try:
                if not use_preformatted:
                    messages = self.prompt_template.format_messages(**prompt_input)
                    system_msg = ""
                    user_msg = ""
                    for msg in messages:
                        if msg.type == "system":
                            system_msg = str(msg.content)
                        elif msg.type == "human":
                            user_msg = str(msg.content)

                response = await asyncio.wait_for(
                    self._invoke_llm_json(system_msg, user_msg, active_schema),
                    timeout=self.config.timeout_seconds,
                )

                raw_response = json.dumps(response)
                parsed = self.output_parser.parse(raw_response)
                latency_ms = (time.perf_counter() - start_time) * 1000
                prompt_tokens_estimate = max(
                    1, (len(system_msg) + len(user_msg) + 3) // 4
                )

                result = SynthesisResult(
                    output=parsed,
                    raw_response=raw_response,
                    prompt_tokens_estimate=prompt_tokens_estimate,
                    latency_ms=latency_ms,
                    retries=attempt,
                    success=True,
                    prompt_version=self.prompt_version,
                )
                self.last_result = result
                return result

            except TimeoutError:
                last_error = f"Timeout after {self.config.timeout_seconds}s"
                logger.warning("Synthesis attempt %s timed out", attempt + 1)
            except Exception as exc:
                last_error = str(exc)
                logger.warning("Synthesis attempt %s failed: %s", attempt + 1, exc)

            if attempt < self.config.max_retries - 1:
                await asyncio.sleep(retry_delay)
                retry_delay *= self.config.retry_backoff

        failure = SynthesisResult(
            output=SynthesisOutput(
                summary="Synthesis failed after retries",
                overall_assessment="Unable to generate assessment",
            ),
            raw_response="",
            prompt_tokens_estimate=0,
            latency_ms=0.0,
            retries=self.config.max_retries,
            success=False,
            prompt_version=self.prompt_version,
            error=last_error,
        )
        self.last_result = failure
        return failure

    def invoke(
        self,
        input: dict[str, Any],
        config: RunnableConfig | None = None,
        **kwargs: Any,
    ) -> SynthesisOutput:
        del kwargs
        prompt_input = self._prepare_prompt_input(input)
        result = asyncio.run(self._invoke_with_retry(prompt_input, config))
        if not result.success:
            raise RuntimeError(f"Synthesis failed: {result.error}")
        return result.output

    async def ainvoke(
        self,
        input: dict[str, Any],
        config: RunnableConfig | None = None,
        **kwargs: Any,
    ) -> SynthesisOutput:
        del kwargs
        prompt_input = self._prepare_prompt_input(input)
        result = await self._invoke_with_retry(prompt_input, config)
        if not result.success:
            raise RuntimeError(f"Synthesis failed: {result.error}")
        return result.output

    async def ainvoke_with_prompt(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: dict[str, Any] | None = None,
        config: RunnableConfig | None = None,
    ) -> SynthesisOutput:
        """Async invoke with pre-formatted prompt preserving token budgeting."""
        result = await self._invoke_with_preformatted_prompt(
            system_prompt,
            user_prompt,
            schema=schema,
            config=config,
        )
        if not result.success:
            raise RuntimeError(f"Synthesis failed: {result.error}")
        return result.output


def create_synthesis_chain(
    llm: OllamaQwenProvider | OllamaQwen3_8B | None = None,
    max_retries: int = 3,
    retry_delay_seconds: float = 1.0,
    retry_backoff: float = 2.0,
    timeout_seconds: float | None = None,
    temperature: float | None = None,
    schema: dict[str, Any] | None = None,
) -> TradeAISynthesisChain:
    """Create a configured ``TradeAISynthesisChain`` bound to ``llm``."""
    resolved_timeout = (
        float(timeout_seconds)
        if timeout_seconds is not None
        else float(getattr(llm, "timeout", 180.0) or 180.0)
    )
    resolved_temp = (
        float(temperature)
        if temperature is not None
        else float(getattr(llm, "temperature", 0.1) or 0.1)
    )
    config = SynthesisConfig(
        max_retries=max_retries,
        retry_delay_seconds=retry_delay_seconds,
        retry_backoff=retry_backoff,
        timeout_seconds=resolved_timeout,
        temperature=resolved_temp,
        schema=schema if schema is not None else SYNTHESIS_JSON_SCHEMA,
    )
    return TradeAISynthesisChain(llm=llm, config=config)


__all__ = [
    "SynthesisConfig",
    "SynthesisOutputParser",
    "SynthesisResult",
    "TradeAISynthesisChain",
    "create_synthesis_chain",
]

"""Phase 6 contract tests: LLM context budget and bounded reranking."""

from __future__ import annotations

from app.services.llm.ollama import OllamaQwenProvider
from app.services.rag.context_budget import (
    PromptBlock,
    estimate_tokens,
    fit_prompt,
)
from app.services.rag.reranking.bge import bounded_rerank_text


def test_estimate_tokens_is_conservative_and_monotonic() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 401) >= 101
    assert estimate_tokens("a" * 800) > estimate_tokens("a" * 400)


def test_fit_prompt_keeps_everything_when_within_budget() -> None:
    result = fit_prompt(
        header="HEADER",
        blocks=[
            PromptBlock("first", "A" * 200, 10),
            PromptBlock("second", "B" * 200, 20),
        ],
        render_evidence=lambda size: [("E01", "x" * 50)],
        budget_tokens=10_000,
    )
    assert result.within_budget
    assert result.tokens_estimate <= result.budget_tokens
    assert result.evidence_included == 1
    assert result.excerpt_chars_used == 600
    assert result.dropped_blocks == []
    assert "E01" in result.prompt


def test_fit_prompt_drops_lowest_priority_block_first() -> None:
    result = fit_prompt(
        header="HEADER",
        blocks=[
            PromptBlock("important", "K" * 80, 10),
            PromptBlock("disposable", "D" * 8_000, 20),
        ],
        render_evidence=lambda size: [("E01", "short")],
        budget_tokens=200,
    )
    assert result.within_budget
    assert result.dropped_blocks == ["disposable"]
    assert "important" in result.prompt or "K" * 80 in result.prompt
    assert "D" * 8_000 not in result.prompt


def test_fit_prompt_shrinks_evidence_excerpts_before_dropping_items() -> None:
    result = fit_prompt(
        header="HEADER",
        blocks=[],
        render_evidence=lambda size: [
            (f"E{index:02d}", "Z" * min(size, 4_000)) for index in range(3)
        ],
        budget_tokens=400,
        excerpt_ladder=(600, 420, 300, 200),
    )
    assert result.within_budget
    assert result.tokens_estimate <= 400
    assert result.evidence_included >= 1
    assert result.excerpt_chars_used < 600
    assert not result.hard_sliced


def test_fit_prompt_hard_slices_as_a_final_guarantee() -> None:
    # A renderer that ignores the requested excerpt size forces the manager
    # into its hard-slice stage; the prompt must still fit the budget.
    result = fit_prompt(
        header="HEADER",
        blocks=[],
        render_evidence=lambda size: [
            (f"E{index:02d}", "Z" * 4_000) for index in range(10)
        ],
        budget_tokens=300,
        excerpt_ladder=(600, 420, 300, 200),
        min_evidence_items=3,
    )
    assert result.within_budget
    assert result.tokens_estimate <= 300
    assert result.hard_sliced
    assert result.evidence_included >= 3


def test_bounded_rerank_text_normalizes_and_caps() -> None:
    raw = "  Title\n\n" + "word " * 2_000
    bounded = bounded_rerank_text(raw, 1_200)
    assert len(bounded) == 1_200
    assert "\n" not in bounded
    assert "  " not in bounded
    short = bounded_rerank_text("already short", 1_200)
    assert short == "already short"


def test_ollama_context_window_covers_budget_plus_reserve() -> None:
    provider = OllamaQwenProvider(
        "http://localhost:11434",
        "qwen3:8b",
        60.0,
        0.1,
        context_length=4_096,
        prompt_budget_tokens=6_000,
        output_reserve_tokens=1_500,
        max_num_ctx=16_384,
    )
    # budget + output reserve + system reserve = 6000 + 1500 + 1000.
    assert provider.effective_context_length == 8_500
    contract = provider.context_budget_contract
    assert contract["prompt_budget_tokens"] == 6_000
    assert contract["num_ctx"] == 8_500


def test_ollama_context_window_respects_configured_ceiling() -> None:
    provider = OllamaQwenProvider(
        "http://localhost:11434",
        "qwen3:8b",
        60.0,
        0.1,
        context_length=8_192,
        prompt_budget_tokens=6_000,
        output_reserve_tokens=1_500,
        max_num_ctx=16_384,
    )
    # The requested 8192 window is below the 8500-token requirement, so the
    # provider widens it — the server must never run out of context.
    assert provider.effective_context_length == 8_500

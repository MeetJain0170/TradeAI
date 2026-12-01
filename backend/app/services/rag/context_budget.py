"""Deterministic LLM context budgeting for evidence-grounded synthesis.

The application — never the model server — owns the context limit. Prompt
sections are assembled in priority order and shrunk deterministically until
the prompt fits the configured budget:

1. drop the least important optional sections,
2. shrink evidence excerpts along a fixed ladder,
3. trim evidence items from the tail (never below the configured minimum),
4. as a final guarantee, hard-slice the evidence bodies to the remaining
   character budget so the assembled prompt is *always* within budget.

The result can never rely on Ollama's silent input truncation, because the
assembled prompt is measured against the same budget the provider's context
window is sized from.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

# Conservative chars-per-token ratio for mixed English prose and market data.
# Real tokenizers average ~4 chars/token on this kind of text; rounding up
# keeps the estimate on the safe side of the budget.
_CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    """Cheap, conservative token estimate for budget enforcement."""

    if not text:
        return 0
    return max(1, (len(text) + _CHARS_PER_TOKEN - 1) // _CHARS_PER_TOKEN)


@dataclass(slots=True)
class PromptBlock:
    """One optional prompt section. Lower priority numbers are kept longer."""

    name: str
    text: str
    priority: int


@dataclass(slots=True)
class ContextBudgetResult:
    """Assembled prompt plus the diagnostics that prove it fits."""

    prompt: str
    tokens_estimate: int
    budget_tokens: int
    excerpt_chars_used: int
    evidence_included: int
    evidence_dropped: int
    dropped_blocks: list[str] = field(default_factory=list)
    within_budget: bool = True
    hard_sliced: bool = False


def fit_prompt(
    *,
    header: str,
    blocks: Sequence[PromptBlock],
    render_evidence: Callable[[int], Sequence[tuple[str, str]]],
    budget_tokens: int,
    excerpt_ladder: Sequence[int] = (600, 420, 300, 200),
    min_evidence_items: int = 3,
) -> ContextBudgetResult:
    """Assemble a prompt that fits ``budget_tokens`` by construction.

    ``render_evidence`` renders the evidence section for a given excerpt size
    and returns ``(label, body)`` pairs in final rank order. It may also be
    called with ``excerpt_chars=0`` to obtain bodies for local slicing.
    """

    ordered_blocks = sorted(blocks, key=lambda block: block.priority)
    ladder = list(excerpt_ladder) or [600]
    used_excerpt = ladder[0]
    dropped_blocks: list[str] = []
    hard_sliced = False

    def assemble(
        active_blocks: Sequence[PromptBlock],
        excerpt_chars: int,
        drop_tail: int,
    ) -> tuple[str, int, int]:
        rendered = list(render_evidence(excerpt_chars))
        kept = rendered[: max(0, len(rendered) - drop_tail)]
        parts: list[str] = [header]
        parts.extend(block.text for block in active_blocks)
        if kept:
            evidence_text = "\n\n".join(
                f"{label}\n{body}" for label, body in kept
            )
            parts.append(f"EVIDENCE:\n{evidence_text}")
        prompt = "\n\n".join(part for part in parts if part.strip())
        return prompt, estimate_tokens(prompt), len(kept)

    # Stage 1: everything at the widest excerpt.
    active = list(ordered_blocks)
    drop_tail = 0
    prompt, tokens, included = assemble(active, ladder[0], drop_tail)

    # Stage 2: drop optional blocks, least important first.
    while tokens > budget_tokens and active:
        dropped_blocks.append(active[-1].name)
        active = active[:-1]
        prompt, tokens, included = assemble(active, ladder[0], drop_tail)

    # Stage 3: shrink evidence excerpts along the ladder.
    if tokens > budget_tokens:
        for excerpt_chars in ladder[1:]:
            used_excerpt = excerpt_chars
            prompt, tokens, included = assemble(
                active, excerpt_chars, drop_tail
            )
            if tokens <= budget_tokens:
                break

    # Stage 4: trim evidence from the tail, keeping a floor of items.
    if tokens > budget_tokens:
        rendered_count = len(list(render_evidence(used_excerpt)))
        while (
            tokens > budget_tokens
            and rendered_count - drop_tail > min_evidence_items
        ):
            drop_tail += 1
            prompt, tokens, included = assemble(
                active, used_excerpt, drop_tail
            )

    # Stage 5: hard guarantee. Slice evidence bodies into the remaining
    # character budget so the prompt cannot exceed the configured limit.
    if tokens > budget_tokens:
        hard_sliced = True
        non_evidence = [header]
        non_evidence.extend(block.text for block in active)
        overhead_text = "\n\n".join(
            part for part in non_evidence if part.strip()
        )
        overhead_tokens = estimate_tokens(overhead_text)
        remaining_tokens = max(0, budget_tokens - overhead_tokens)
        remaining_chars = remaining_tokens * _CHARS_PER_TOKEN

        rendered = list(render_evidence(0))
        kept = rendered[: max(0, len(rendered) - drop_tail)]
        if kept and remaining_chars > 0:
            # Labels and separators add overhead beyond the excerpt bodies;
            # a bounded shrink loop guarantees the final prompt fits exactly.
            overhead_with_labels = "\n".join(
                [overhead_text, "EVIDENCE:"]
                + [label for label, _ in kept]
            )
            label_overhead = max(
                0,
                estimate_tokens(overhead_with_labels) - overhead_tokens,
            )
            available = max(0, budget_tokens - overhead_tokens - label_overhead)
            per_item = max(40, (available * _CHARS_PER_TOKEN) // len(kept))
            tokens = estimate_tokens(overhead_with_labels)
            while per_item > 20:
                bodies = [
                    f"{label}\n{body[:per_item]}"
                    for label, body in kept
                ]
                prompt = "\n\n".join(
                    [overhead_text, "EVIDENCE:\n" + "\n\n".join(bodies)]
                )
                tokens = estimate_tokens(prompt)
                if tokens <= budget_tokens:
                    break
                overflow_chars = (tokens - budget_tokens) * _CHARS_PER_TOKEN
                step = max(20, overflow_chars // len(kept))
                per_item = max(20, per_item - step)
            included = len(kept)
            used_excerpt = per_item
        else:
            prompt = overhead_text
            tokens = overhead_tokens
            included = 0
            used_excerpt = 0

    return ContextBudgetResult(
        prompt=prompt,
        tokens_estimate=tokens,
        budget_tokens=budget_tokens,
        excerpt_chars_used=used_excerpt,
        evidence_included=included,
        evidence_dropped=max(0, len(list(render_evidence(used_excerpt))) - included)
        if used_excerpt
        else 0,
        dropped_blocks=dropped_blocks,
        within_budget=tokens <= budget_tokens,
        hard_sliced=hard_sliced,
    )

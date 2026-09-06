# TradeAI Research V2

Research V2 deepens financial analysis and reduces avoidable RAG work while
keeping deterministic signal/confidence authoritative.

## Pipeline

```text
Market + Fundamentals + News + Events
              │
              ├── deterministic technical/fundamental/event scoring
              │
Fresh News ── bulk RAG ingestion ──> BGE-M3 ──> Qdrant
                                              │
Research families ── batched query embeddings ─┐
                                                ├─> candidate pruning
                                                └─> BGE reranking
                                                      │
                                                   evidence
                                                      │
                         deterministic signal <────────┘
                                  │
                         Qwen3 narrative synthesis
```

## V2 improvements

- Sector-aware fundamentals, including banking/NBFC metrics when exposed by
  the provider.
- Period-aware statement extraction and deterministic trend observations.
- Fundamental completeness and evidence-aware confidence.
- Batched fresh-news ingestion.
- Batched RAG query embeddings.
- Bounded reranker candidate funnel.
- Qdrant HTTP connection reuse within a research request.
- Canonical source/event diversity preservation.
- Deterministic news theme/materiality summary.
- Upcoming/recent/historical/unresolved event separation.
- Deterministic contradiction detection.
- Per-stage research timing in the API response.
- Backward-compatible research response fields.

## Latency philosophy

The system must not claim a speed improvement merely by reducing evidence.
Benchmark retrieval quality and latency together. Reranking remains enabled;
optimization comes from batching, pruning and avoiding repeated work.

## Run

```bash
uv sync
uv run pytest
uv run ruff check app config tests
uv run ruff format --check app config tests
uv run mypy
```

Research timing is returned under `research_timing` and includes the measured
end-to-end total plus major stages.

## Fundamental data policy

Unavailable financial metrics remain `null`. Banking metrics are not inferred
from industrial-company ratios. The local LLM can explain structured facts but
cannot change the deterministic signal or confidence.

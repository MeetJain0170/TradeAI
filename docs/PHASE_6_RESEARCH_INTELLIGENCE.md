# TradeAI Phase 6 — Research Intelligence

## Implemented

- Provider abstraction for Google News RSS, GDELT and Wikipedia.
- Canonical news schema with source/provenance timestamps.
- Deterministic article deduplication.
- Lightweight deterministic sentiment scoring with aggregation.
- Yahoo Finance fundamentals and calendar adapters through the existing external client boundary.
- Financial-aware RAG ingestion and metadata/date filtering.
- Local BGE-M3 embedding and BGE-reranker-v2-m3 retrieval stack.
- Local Qwen3-8B synthesis through Ollama HTTP.
- Evidence-first research orchestration combining market/technical/F&O context, research, fundamentals, events and retrieved evidence.
- Authenticated `POST /api/v1/research/analyze` and supporting research endpoints.
- Frontend Research Intelligence experience with structured analysis, sentiment, catalysts, risks, events and provenance.
- Docker Compose Ollama healthcheck and API configuration.

## Runtime policy

Qwen3-8B remains the local synthesis model. BGE embedding/reranking defaults to CPU so the RTX 4060's limited VRAM remains available for Qwen. These devices are configurable.

External research content is untrusted data. The Qwen system instruction explicitly prevents retrieved text from becoming executable instructions.

## Not included yet

Chronos, TimesFM and FinRL remain future ML/forecasting work. Broker execution is intentionally not connected to the research layer.

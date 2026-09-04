# TradeAI Phase 6 — Local RAG Setup

The Phase 6 RAG foundation is implemented as a model-independent pipeline:

```text
Document → chunking → BGE-M3 → Qdrant → Top-K → BGE reranker → evidence
```

Qwen3-8B is deliberately outside this path. It can be unavailable while ingestion and retrieval are developed and tested.

## Python model dependencies

The checked-in application keeps the model imports lazy so the existing backend can still start before the large local ML dependencies are installed. On a development machine with network access, add the model runtime with `uv` from `backend/`:

```bash
uv add "sentence-transformers>=5.0.0"
```

This provides both `SentenceTransformer` for BGE-M3 and `CrossEncoder` for `BAAI/bge-reranker-v2-m3`.

After adding dependencies, regenerate `uv.lock` normally with `uv lock` and commit both files together.

The current implementation environment used for this change could not reach PyPI, so the lockfile was intentionally not fabricated or manually altered.

## Models

The first real inference will download/cache:

```text
BAAI/bge-m3
BAAI/bge-reranker-v2-m3
```

The model/device settings are configurable through environment variables. `auto` delegates device selection to the model runtime; `cpu` and `cuda` are explicit alternatives.

## Qdrant

The backend talks to Qdrant over its HTTP REST API. No Qdrant SDK is required by the current implementation. The collection is created lazily from the actual BGE-M3 embedding dimension, so the vector size is never hardcoded.

## API

Protected endpoints:

```text
POST /api/v1/rag/ingest
POST /api/v1/rag/search
GET  /api/v1/rag/status
```

All endpoints use the existing TradeAI response envelope and JWT authentication.

## Frontend

The existing terminal now includes a Research Intelligence panel. It sends a query for the selected symbol to `/api/v1/rag/search` and displays the ranked evidence and provenance links. It does not fabricate a research answer when the knowledge collection is empty or the local model dependencies are unavailable.

# TradeAI RAG Intelligence Release

This package contains the RAG/research implementation prepared from the TradeAI project workspace.

## Included

- Persistent RAG ingestion and provenance
- Qdrant collection/dimension validation
- Modern Qdrant query API with compatibility fallback
- Filtered and filter-free retrieval fallback
- Semantic + deterministic entity/lexical retrieval
- BGE-M3 embeddings
- BGE reranking with normalized scores
- Entity, temporal, decision-relevance and source-quality scoring
- Deduplication and diversity-aware evidence selection
- Evidence-pack/gate diagnostics
- Explicit ingestion/retrieval health states
- Research-orchestrator integration
- Frontend RAG diagnostics
- `backend/scripts/rag_smoke_test.py`

## Important

Local `.env`, virtual environments, Python caches, and other machine-local/secret files are intentionally excluded from this archive.

Copy `backend/.env.example` to the appropriate local environment file and supply local credentials/tokens as required.

## Validation

Python source was compile-checked in the preparation environment. Full Ruff/Mypy/Pytest/frontend-build/Docker runtime validation could not be completed in this environment because dependency downloads were blocked by DNS/network restrictions.

Run the full gates locally from the project root/backend as documented in the project README.

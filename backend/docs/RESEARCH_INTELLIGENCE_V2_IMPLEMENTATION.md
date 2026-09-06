# Research Intelligence V2 Implementation Report

## Implemented

- Deterministic multi-component signal engine.
- Time-horizon-aware technical/fundamental/news/RAG/event weights.
- Deterministic confidence with conflict/data-availability caps.
- Price-location-aware technical trend logic.
- Technical score using moving averages, MACD, RSI, ROC, ADX, Bollinger and volume confirmation where available.
- Fundamental score using growth, margins, profitability, ROE/ROCE, leverage, valuation and cash flow.
- Finance-aware local news sentiment and event classification.
- Source-aware Google News discovery for Indian and major global markets.
- Central source registry with tier/quality and region awareness.
- Hybrid-style RAG ranking using semantic score, reranker score, lexical overlap, source quality, recency, specificity and corroboration.
- Diversity-aware RAG result selection.
- News near-duplicate/event clustering and corroboration metadata.
- Claim-to-evidence mapping for LLM-generated material claims.
- Lightweight post-generation contradiction guard.
- Expanded research response with signal components and confidence breakdown.
- Added research horizon and news-limit request controls.
- Added unit tests for signal aggregation and source registry.
- Added documentation.

## Important behavior

Qwen3-8B no longer controls final signal or confidence. It synthesizes narrative only.

For an Indian stock, the discovery layer now gives higher priority to Indian primary/regulatory sources and Indian financial media, while keeping Reuters/Bloomberg/Yahoo Finance as global corroboration.

The system does not treat more websites as automatically better; it prioritizes source authority, relevance, diversity, recency and corroboration.

## Validation

`python -m compileall -q app tests` completed successfully.

The full pytest suite could not be executed in this packaging environment because the runtime did not have the project's `bcrypt` dependency installed. No test failure was attributed to the changes; test collection stopped at the missing environment dependency.

## Security

Secrets from the supplied archive's `.env`, `.env.local`, `.env.docker`, and `.env.docker.example` files are not included in the output archive where possible. Use your existing local environment files or examples when running the project.

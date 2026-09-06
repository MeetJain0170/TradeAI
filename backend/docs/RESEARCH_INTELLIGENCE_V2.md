# TradeAI Research Intelligence V2

## What changed

This backend now treats financial research as an evidence-grounded signal pipeline rather than an LLM-generated opinion.

### Signal authority

- Technical analysis, fundamentals, news, RAG and events are scored independently.
- Final signal and confidence are deterministic.
- Qwen3-8B synthesizes narrative only.
- Structured technical/fundamental values cannot be overwritten by the LLM.
- Confidence is reduced when data is missing or signals conflict.
- Research horizon (`short`, `medium`, `long`) changes deterministic component weights.

### Technical signal

The technical engine now materially contributes to the final signal using:

- price vs SMA20/SMA50/SMA200
- moving-average structure
- MACD and histogram
- RSI
- ROC
- ADX directional confirmation
- Bollinger position
- volume confirmation when available

Missing indicators reduce confidence rather than being fabricated.

### Financial fundamentals

The fundamental score considers available:

- revenue growth
- EBITDA margin
- profitability
- ROE / ROCE
- leverage
- valuation
- free cash flow

Profitability alone is not considered sufficient evidence of a strong fundamental setup.

### Country-aware news discovery

A source registry now ranks sources by:

- authority
- country/region relevance
- primary vs secondary status
- financial-media quality

For Indian equities, targeted Google News RSS discovery prioritizes Indian financial publications such as Moneycontrol, Economic Times, Business Standard, Mint and Financial Express, while retaining Reuters, Bloomberg and Yahoo Finance for international corroboration.

The architecture is extensible to US/UK/Japan and other markets.

### Financial news intelligence

News processing now adds:

- finance-aware sentiment terms and phrases
- event classification
- materiality
- sentiment confidence
- company relevance metadata

The current implementation is dependency-light and local. It is intentionally structured so a local FinBERT-class model can be added later without changing the API contract.

### Deduplication

News is deduplicated using:

- normalized title/content
- URL identity
- near-duplicate similarity
- event clusters

A single event reported by several publishers is represented as one event with corroborating-source metadata.

### RAG retrieval

RAG now:

1. over-retrieves candidates
2. reranks with BGE-reranker-v2-m3
3. applies source-quality and recency scoring
4. considers lexical overlap
5. enforces source diversity
6. avoids repeated event clusters
7. preserves primary-source priority

The existing BGE-M3 + Qdrant architecture remains intact.

### Grounding

Qwen receives explicit authoritative data and evidence boundaries.

Generated claims are accepted only when their evidence IDs refer to retrieved evidence. A lightweight contradiction guard also blocks the class of narrative reversal previously seen with RTNPOWER.

### Evaluation

New unit tests cover:

- signal aggregation/confidence caps
- technical scoring
- source registry quality/tiering

The environment used for this archive did not contain all project runtime dependencies, so the full pytest suite could not be executed here. `compileall` completed successfully for the application and tests.

## Recommended next step

Run the backend with Docker Compose and benchmark:

- RTNPOWER
- AURIGROW
- RELIANCE.NS
- TCS.NS
- INFY.NS
- HDFCBANK.NS

Compare the new signal components, confidence breakdown, source mix, and evidence quality against the old frontend output.

The long-term target is a calibrated research engine with a labelled benchmark and measured Recall@K, MRR/NDCG, grounding rate, contradiction rate, sentiment accuracy and confidence calibration.

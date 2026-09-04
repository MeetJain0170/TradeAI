# TradeAI RAG — Current Limitations and Mitigations

TradeAI's Phase 6 RAG is an evidence-retrieval system, not a guarantee of factual truth. The design deliberately keeps deterministic market data and retrieved source evidence separate from Qwen synthesis.

## Current pipeline

```text
source documents
  -> normalization
  -> deterministic IDs / hashes
  -> chunking
  -> BGE-M3 embeddings
  -> Qdrant metadata-filtered retrieval
  -> BGE-reranker-v2-m3
  -> evidence set
  -> Qwen3-8B synthesis
```

## Known limitations

1. **News coverage is incomplete.** Google News RSS and GDELT provide discovery rather than a complete paid financial-news archive. Article bodies can be snippets or summaries.
2. **Source quality varies.** Retrieval scores measure semantic relevance, not source authority. Source reliability is therefore retained as metadata and should be expanded into a configurable ranking layer later.
3. **Freshness is metadata-aware but not a truth guarantee.** Published/retrieved timestamps are preserved; stale documents are not automatically deleted because historical context is valuable.
4. **Entity linking is heuristic.** Company/ticker aliases reduce exact-match failures, but ambiguous company names can still create false associations.
5. **Chunking is word-based.** It is deterministic and easy to test, but it is not semantic boundary-aware. A future version can add heading/paragraph-aware chunking and parent-child retrieval.
6. **Dense retrieval can miss lexical details.** Exact identifiers, numbers, section names, and unusual financial terms can be poorly represented by dense vectors. A future hybrid BM25 + dense retriever is recommended.
7. **Reranking is relevance-focused.** BGE reranking improves query-document relevance but does not independently verify financial correctness.
8. **Embeddings/reranker run on CPU by default.** This protects the RTX 4060's limited VRAM for Qwen3-8B, but increases first-query latency and model inference latency.
9. **Qwen is a synthesizer, not a data authority.** It can still produce an incorrect interpretation even when the evidence is correct. Responses therefore retain evidence and deterministic fields separately.
10. **No automatic investment execution exists in Phase 6.** Research output is decision support and must not be treated as a broker instruction.

## Practical mitigations already implemented

- deterministic document/chunk IDs
- idempotent Qdrant upserts
- source URL and timestamp provenance
- metadata filtering by symbol/source/type/date
- BGE reranking after top-K retrieval
- explicit untrusted-document prompt-injection instructions
- deterministic technical/fundamental/news/event fields are not allowed to be overwritten by Qwen
- Pydantic validation of the structured LLM output
- model caching and Docker-persistent Hugging Face cache
- Qdrant payload indexes for common filters
- one-shot Docker services for database migrations and RAG-model preloading

## Recommended Phase 7+ RAG improvements

- hybrid sparse + dense retrieval
- parent-child document retrieval
- semantic paragraph/section chunking
- source authority scoring
- temporal decay as a configurable ranking feature
- reranking evaluation dataset for Indian equities
- retrieval precision/recall and groundedness benchmarks
- claim-to-evidence attribution
- document-level versioning
- corporate filing ingestion
- exchange announcements
- sector/company knowledge graphs

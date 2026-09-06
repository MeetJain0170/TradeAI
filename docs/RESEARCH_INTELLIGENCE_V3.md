# TradeAI Research Intelligence V3

## Purpose

V3 makes the Phase 6 research pipeline evidence-first and deterministic at the
decision layer. Qwen3-8B is used only for narrative synthesis.

## Research flow

1. Fetch structured market, technical, fundamental, event and derivatives data concurrently.
2. Discover current news through source-aware providers.
3. Separate current news from company-profile context.
4. Deduplicate reports and cluster reports about the same underlying event.
5. Score financial sentiment with event-aware rules.
6. Ingest fresh evidence into Qdrant using deterministic document/chunk IDs.
7. Retrieve evidence across research dimensions.
8. Rerank retrieved passages with BGE-Reranker.
9. Combine semantic relevance with lexical relevance, source authority, primary-source status,
   freshness and corroboration.
10. Apply source and event-cluster diversity.
11. Compute deterministic technical, fundamental, news, RAG and event scores.
12. Aggregate a horizon-aware signal and evidence confidence.
13. Ask Qwen to synthesize narrative only from authoritative structured context and retrieved evidence.
14. Validate claims and discard unsupported claims/catalysts/risks.
15. Return the deterministic signal and confidence together with traceable evidence.

## Evidence ranking

Current research uses freshness decay so stale documents cannot dominate simply because
their embeddings are similar. Source quality and Tier-1 primary-source preference are
explicit ranking factors.

Tier 1 examples include exchange/regulator/rating-agency/company-filing sources.
Tier 2 includes major financial journalism. Tier 3 is primarily aggregators and
lower-authority research portals.

## Confidence semantics

`confidence` is evidence/assessment confidence, not the probability that a stock will
rise or fall and not model accuracy.

It incorporates component reliability, data completeness, evidence quality, freshness,
source diversity and agreement between components.

A high technical confidence means the technical dataset is sufficiently complete and
consistent for the technical assessment. It does not mean the price outcome is certain.

## Forward decision context

The API returns:

- `bullish_confirmation`
- `bearish_confirmation`
- `key_unknowns`

These are deterministic conditions that explain what could strengthen, weaken or
invalidate the current assessment.

## Failure isolation

Provider failures are isolated. A failed news source, reranker or LLM should not
turn the entire research request into a false market-data failure. Missing evidence
reduces confidence instead.

## Frontend contract

The ResearchPanel consumes the backend's current `ResearchAnalysis`, `RAGEvidence`,
`ResearchClaim` and `ResearchDecisionContext` structures. Evidence cards expose
source tier, primary-source status, freshness, corroboration and ranking scores.

## Known limitations

- Google News RSS/GDELT are discovery mechanisms, not primary filing databases.
- Primary-source quality is strongest when the corresponding source URL/domain is available.
- The local sentiment engine is deterministic and lightweight; a finance-specific
  classifier can be introduced later as a second-stage scorer.
- Historical documents remain in Qdrant, but current research strongly discounts stale evidence.

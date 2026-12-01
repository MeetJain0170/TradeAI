# TradeAI n8n Automation Workflows

Versioned n8n workflow templates integrating TradeAI's RAG, Research, and Multi-Agent APIs without bypassing deterministic EvidenceGate or RiskEngine checks.

## Authentication
Automation calls authenticate via the scoped `X-Automation-Key` header matching `AUTOMATION_API_KEY` in TradeAI backend settings (or via standard JWT bearer tokens).

## Workflows
1. `01_financial_news_rag_ingestion.json`: Scheduled RSS/news ingestion into `POST /api/v1/rag/ingest/batch` so Qdrant & PostgreSQL `documents` stay populated before user queries.
2. `02_corpus_health_guard.json`: Scheduled Qdrant & payload index check via `GET /api/v1/rag/status`.
3. `03_watchlist_morning_brief.json`: Weekday `08:00` scheduled multi-agent analysis batch (`POST /api/v1/agents/analyze`) across watchlist tickers.
4. `04_signal_and_risk_alerts.json`: Outbound HMAC-SHA256 (`X-TradeAI-Signature`) webhook receiver handling `agents.decision` and `risk.vetoed` events.
5. `05_reflection_postmortem.json`: Nightly `22:30` audit query against `GET /api/v1/agents/runs/{symbol}` to summarize RiskEngine veto & decision drift.

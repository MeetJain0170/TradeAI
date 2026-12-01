# TradeAI

AI-powered stock research and trade-decision platform combining **LangChain RAG**, **LangGraph Multi-Agent Orchestration**, **3-model time-series forecasting**, **deterministic risk & calibration gates**, **Ollama (`qwen3:8b`)**, and **n8n automation** — built for Indian (NSE/BSE) and US equities.

> **Disclaimer:** TradeAI is an educational research and analytics platform. It is not SEBI-registered investment advice and does not execute live broker orders.

---

## Architecture

```text
Next.js 15 Frontend (4-Tab Decision Workspace)  :3000
                     │
                     ▼
        FastAPI Backend (JWT + RBAC)            :8000
        ├── Market Data & Features (Yahoo Finance, Upstox, TA indicators, Derivatives)
        ├── 3-Model Forecast Ensemble (Damped ETS + Ridge Lag + Volatility Bootstrap)
        ├── Triple-Barrier Walk-Forward Calibration + Multi-Horizon Trade Plan
        ├── LangChain RAG Pipeline (Qdrant + BAAI/bge-m3 + bge-reranker-v2-m3)
        │     └── Live Sources: SEC EDGAR, NSE Filings, Yahoo News, Publisher RSS, GDELT
        ├── LangGraph Multi-Agent Engine (Ollama qwen3:8b)
        │     └── Specialists -> Coordinator -> Deterministic DecisionEngine -> RiskEngine
        └── PostgreSQL 16  |  Redis 7  |  Qdrant  |  Ollama  |  n8n (:5678)
```

---

## Key Capabilities

- **4-Tab Trade Decision UI**:
  1. **Trade Decision** — Multi-horizon (`Intraday`, `1–4 weeks`, `1–6 months`, `6–12+ months`) BUY/HOLD/SELL/AVOID plan with ATR-based entry zone, stop-loss, targets, R:R, and triple-barrier calibrated confidence.
  2. **AI Agents & Why** — Concise specialist agent votes (Technical, Fundamental, News & Filings, Forecast, Macro, Risk) reconciled by Coordinator, deterministic `DecisionEngine`, and non-overridable `RiskEngine`.
  3. **Evidence & News** — Entity-validated company news and Tier-1 primary filings (SEC EDGAR 10-K/10-Q/8-K, NSE corporate announcements) with clickable canonical URLs and catalysts/risks.
  4. **Price Chart** — Lazy-loaded interactive candlestick chart with technical overlays.
- **Evidence-First RAG**:
  - Hybrid dense+sparse retrieval in **Qdrant** (`BAAI/bge-m3` embeddings + `BAAI/bge-reranker-v2-m3` cross-encoder).
  - Strict entity disambiguation, content quality gating, and automatic Qdrant ingestion of newly verified articles.
- **3-Model Forecasting Ensemble**:
  - Runs 3 CPU-native models (`DampedETS`, `RidgeLag`, `VolatilityBootstrap`) out of the box with multi-model consensus (`Chronos-2` and `TimesFM-2.5` available as opt-in env plugins via `ENABLE_CHRONOS=true` / `ENABLE_TIMESFM=true`).
- **n8n Automation**:
  - 6 ready-to-import workflows under `automation/n8n/` for scheduled news ingestion, corpus health checks, morning watchlist briefs, risk alerts, post-mortem reflection, and primary filings refresh.

---

## Quickstart (Docker Compose)

```powershell
# 1. Configure environment
Copy-Item .env.docker .env

# 2. Start the full stack (API, Frontend, PostgreSQL, Redis, Qdrant, Ollama, n8n)
docker compose up --build -d

# 3. Apply database migrations
docker compose exec api uv run alembic upgrade head
```

### Service URLs

| Service | URL |
|---|---|
| Frontend UI | http://localhost:3000 |
| FastAPI Docs (Swagger) | http://localhost:8000/docs |
| n8n Automation | http://localhost:5678 |
| Qdrant Dashboard | http://localhost:6333/dashboard |
| Ollama API | http://localhost:11434 |

---

## Local Development (Without Docker)

### Backend (`Python 3.13` + `uv`)
```powershell
cd backend
uv sync --dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

### Frontend (`Node.js 24`)
```powershell
cd frontend
npm install
npm run dev
```

---

## Active API Endpoints

| Prefix | Purpose |
|---|---|
| `POST /api/v1/auth/*` | Registration, JWT login, refresh, profile |
| `GET /api/v1/market-data/*` | Quotes, OHLCV history, indices, options/futures |
| `GET /api/v1/features/*` | Technical indicators & feature schema |
| `GET /api/v1/derivatives/*` | PCR, Max Pain, OI support/resistance, derivatives bias |
| `POST /api/v1/rag/*` | Ingest documents, hybrid search, corpus health |
| `POST /api/v1/research/*` | Full RAG research, forecast, news refresh, multi-horizon `trade-plan` |
| `POST /api/v1/agents/*` | Sync & async (`jobs`) LangGraph multi-agent analysis, run history |

---

## n8n Workflows (`automation/n8n/`)

| Workflow | Purpose |
|---|---|
| `01_financial_news_rag_ingestion.json` | Scheduled news & filings ingestion into Qdrant |
| `02_corpus_health_guard.json` | Periodic Qdrant & pipeline health monitoring |
| `03_watchlist_morning_brief.json` | Daily pre-market multi-agent summary for watchlist |
| `04_signal_and_risk_alerts.json` | Threshold-based trade signal & risk-gate alerts |
| `05_reflection_postmortem.json` | Post-trade outcome reflection logging |
| `06_primary_filings_and_calibration.json` | Primary filings ingestion & walk-forward calibration refresh |

---

## Testing & Verification

```powershell
# Backend tests, lint, and typecheck
cd backend
uv run pytest
uv run ruff check app config tests
uv run mypy app config

# Frontend typecheck, lint, and production build
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

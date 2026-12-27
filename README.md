# TradeAI v4: Institutional-Grade AI Stock Research, Unbounded GraphRAG, Quantitative Finance & Paper Trading Platform

**TradeAI** is a full-stack, local-first global equity research, quantitative finance, and paper-trading operating system spanning **India (NSE/BSE)**, **United States (NYSE/NASDAQ)**, and **13+ Global Exchanges (LSE, XETRA, Euronext, SIX, TSE, HKEX, SGX, TSX, ASX, KRX)**.

Instead of relying on a single chatbot or hardcoded ticker lists, TradeAI v4 unifies:
- **Universal Global Security Master (`12,997+` live equities synced from official NSE + SEC EDGAR scrip masters + OpenFIGI V3 ISIN/CIK/FIGI bridge & multi-currency FX normalizer)**
- **Dual-Mode Investor / Developer UX** — a calm, zero-jargon **Investor Mode** alongside a full telemetry **Developer & Quant Lab Workstation** (OKLCH dark & light design system)
- **8-Agent FinMem + Debate Research Committee** streaming live via SSE on your local GPU (`Ollama` / `Qwen3` 2-tier router) with deterministic Decision & Risk safety gates
- **Unbounded Long-Document RAPTOR GraphRAG & 20-Year XBRL Forensics** (zero 40-page PDF truncation, `8,192`-token `BGE-Reranker-v2-M3`, bi-temporal supply-chain Knowledge Graph, `Piotroski F`, `Beneish M`, `Altman Z`, `ROIC-WACC EVA`, and `Lazy Prices` YoY filing diffs)
- **Institutional Quantitative Finance Engine** (`Barra` multi-factor decomposition, `WorldQuant Alpha101` + `Qlib Alpha158` + AST-regularized evolutionary `AlphaAgent`/`QuantaAlpha`, `Johansen`/`Kalman`/`Ornstein-Uhlenbeck` StatArb, `Black-Litterman` fusing AI committee views, `Marchenko-Pastur RMT` denoising, `NCO`/`HERC`/`CVaR`/`EVT` tail risk, `GJR-GARCH`/`HAR-RV` volatility, `Almgren-Chriss` Square-Root market impact, and `CPCV`/`PBO`/`Hansen SPA` validation)
- **Regime-Adaptive Multi-Currency Portfolio Backtester & HITL Paper OMS** with Conformal HRP, Triple-Barrier Meta-Labeling, Thematic Direct-Indexing Baskets, and Broker Staging (`Zerodha Kite` / `Upstox` / `Alpaca`)

> **Disclaimer:** TradeAI is built for education, quantitative research, and paper trading with virtual capital. It is not SEBI-registered or licensed financial advice and never executes autonomous real-money trades.

---

## System Architecture

```mermaid
flowchart TB
    classDef ui fill:#1f2937,stroke:#60a5fa,stroke-width:1.5px,color:#f3f4f6
    classDef api fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc
    classDef source fill:#18181b,stroke:#71717a,stroke-width:1.5px,color:#e4e4e7
    classDef ai fill:#1e1b4b,stroke:#a78bfa,stroke-width:1.5px,color:#f5f3ff
    classDef gate fill:#14532d,stroke:#4ade80,stroke-width:2px,color:#f0fdf4
    classDef db fill:#27272a,stroke:#a1a1aa,stroke-width:1.5px,color:#fafafa

    User["1. Dual-Mode Client & Automation\nNext.js 15 (:3000 Investor / Developer & Quant Lab) · n8n HITL (:5678)"]:::ui
    API["2. Hardened FastAPI Gateway (:8000)\nJWT + Timing-Safe Automation Key · Redis Sliding RateLimiter · SSRF Firewall"]:::api

    User --> API

    Market["3A. Universal Security Master & Data\nNSE + SEC EDGAR + OpenFIGI · Multi-Currency FX · NSE Depth"]:::source
    News["3B. Unbounded Filings, News & Forensics\nZero-Cap RAPTOR + PageIndex · 20Y XBRL (F/M/Z/EVA) · Live News SSE"]:::source
    Lake[("3C. Columnar Lakehouse & Vectors\nDuckDB Parquet · Qdrant int8 · Bi-Temporal Supply-Chain KG")]:::db

    API --> Market
    API --> News
    API --> Lake

    Quant["4A. Institutional Quant Engine (/api/v1/quant)\nBarra Factors · Alpha101/AlphaAgent · StatArb · Black-Litterman · RMT · Almgren-Chriss"]:::ai
    Agents["4B. 8-Agent FinMem & Debate Committee\n2-Tier LLM Router (Qwen3-4B/8B) · Bull/Bear Rebuttal · SSE Stream"]:::ai
    ML["4C. Regime Router, TSFM & Meta-Labeler\n5-State Regime · Chronos/TimesFM · Triple-Barrier LightGBM · Conformal HRP"]:::ai

    Market --> Quant
    News --> Agents
    Lake --> ML

    Gate["5. Deterministic Decision, Risk & Overfitting Firewall\nDecisionEngine · RiskEngine · CPCV / PBO / Hansen SPA · HITL Kill Switch"]:::gate

    Quant --> Gate
    Agents --> Gate
    ML --> Gate

    Store[("6. Persistent State & Telemetry\nPostgreSQL 16 (Paper OMS, Audit Trail, Ledger, Watchlists) · Redis 7 · MLflow / Grafana")]:::db
    Gate --> Store
```

---

## Core Capabilities (v4 Highlights)

### 1. Universal Global Security Master & Zero-Threshold Data Layer
- **Live Global Coverage (`12,997+` equities indexed on boot, extensible to `50,000+`):** Automatically hydrates official **NSE (`EQUITY_L.csv`, 2,663+ symbols with ISINs)** and **SEC EDGAR (`company_tickers_exchange.json`, 10,314+ symbols with CIKs)** alongside **OpenFIGI V3** on-demand `ISIN`/`CUSIP`/`Ticker` mapping across `IN`, `US`, `UK`, `EU`, `CH`, `JP`, `HK`, `SG`, `CA`, `AU`, and `KR`.
- **Multi-Currency FX Normalization & Statutory Cost Models:** Automatically applies market-accurate statutory round-trip costs (India `26 bps` STT/stamp/GST, UK `55 bps` SDRT, HK `28 bps`, US `9 bps`) and spot FX conversion (`INR`, `USD`, `EUR`, `GBP`, `JPY`, `HKD`, `SGD`, `CAD`, `AUD`).
- **Unbounded Streaming APIs:** Zero `12`-stock basket limit, zero `50`-quote batch cap (`POST /api/v1/market-data/quotes/stream` NDJSON), full cross-sectional sector peer percentiles (zero `limit=5` cap), and arbitrary backtest horizons (`1y` through `max` 30Y+ or custom `[start_date, end_date]`).

### 2. Unbounded Long-Document GraphRAG & 20-Year Accounting Forensics
- **Zero-Page-Cap Filing Ingestion (`RAPTOR + PageIndex`):** Ingests complete 150–600+ page SEC 10-Ks, NSE Ind-AS Annual Reports, and SEBI DRHPs with zero 40-page truncation, preserving financial tables, unit context (`₹ in Crores`, `$ in Millions`), and `#page=N` citation deep links.
- **Full `8,192`-Token Cross-Encoder Reranking & Submodular Retrieval:** Unlocks `BAAI/bge-reranker-v2-m3`'s native `8,192`-token context window and selects evidence via marginal information-gain stopping rather than rigid small integer caps.
- **Bi-Temporal Supply-Chain & Macro Knowledge Graph:** Stores `(Source, Relation, Target, disclosed_at)` edges (`SUPPLIES_TO`, `COMPETES_WITH`, `EXPOSED_TO_MACRO`) enforcing `disclosed_at <= as_of_date` to eliminate look-ahead bias, with 2-hop shock spillover propagation.
- **Deterministic 20-Year Accounting Forensics:** Computes **Piotroski F-Score (`0–9`)**, **Beneish M-Score** (8-variable earnings manipulation detector), **Altman Z-Score**, **Sloan Accruals**, **ROIC vs. WACC Economic Value Added (EVA)**, SEC EDGAR 20-year XBRL timelines, and **Lazy Prices** consecutive-filing risk-word redline diffs.

### 3. Institutional Quantitative Finance Engine (`/api/v1/quant/*`)
- **Barra Structural Multi-Factor Model & Rank-IC:** Decomposes total volatility into systematic factor variance (`MKT`, `MOM`, `BAB`, `QMJ`, `HML_REV`, `SMB`) vs. idiosyncratic stock-specific alpha, alongside Spearman Rank-IC decay curves and Grinold's Fundamental Law IR.
- **WorldQuant `Alpha101`, Qlib `Alpha158` & Evolutionary `AlphaAgent`:** Vectorized execution of 14+ closed-form alphas (`500 equities × 500 days = 250,000 bar-cells` in **`0.78s`**), a Turing-safe AST symbolic expression compiler (immune to `eval` injection), and *AlphaAgent / QuantaAlpha* evolutionary factor mining with AST originality & complexity regularization.
- **Statistical Arbitrage & Random Matrix Theory:** Pairwise **Engle-Granger ADF** + multivariate **Johansen VECM** cointegration, **Kalman Filter** dynamic hedge ratios ($\beta_t$), **Ornstein-Uhlenbeck** mean-reversion half-life ($\tau_{1/2}$) & cost-adjusted $z$-score signals, plus **Marchenko-Pastur RMT** eigenvalue clipping and Ledoit-Wolf shrinkage.
- **Black-Litterman Agent-Quant Fusion & Tail-Risk Allocation:** Mathematically combines equilibrium priors with TradeAI's Multi-Agent committee views $(P, Q, \Omega)$, compared side-by-side against **NCO**, **HERC**, **Rockafellar-Uryasev Convex Min-CVaR**, **EVT Generalized Pareto 99% Expected Shortfall**, and **Quarter-Kelly** sizing.
- **Volatility Econometrics, Market Impact & Overfitting Firewall:** Asymmetric **GJR-GARCH(1,1)** + **Corsi HAR-RV** + **Yang-Zhang OHLC** volatility forecasting, **Square-Root Market Impact Law** ($\Delta P/P \propto \sigma \sqrt{Q/V_{\text{ADV}}}$) + **Almgren-Chriss** multi-slice execution schedules, **CPCV**, **CSCV Probability of Backtest Overfitting (PBO)**, **White's Reality Check**, **Hansen's SPA**, and **1-Wasserstein** regime-drift detection.

### 4. Dual-Mode Workspace (Investor Simplicity vs. Developer / Quant Lab)
Switch instantaneously between **Investor Mode** and **Developer Mode** from the sidebar:
- **Investor Mode (Zero Jargon):**
  - *Opportunities* (Regime-aware global scanner + AI Alert Sentinel)
  - *Trade Plan* (Instant multi-horizon ladder, 7-channel plain-English pointers, 360° Accounting Health badges, progressive-disclosure drivers, Quick Paper Ticket)
  - *News & Filings* (Live one-by-one SSE news streaming + cited Filings Copilot)
  - *Compare Stocks* (Plain-English narrative winner/near-tie/runner-up comparator)
  - *Strategy Tester* (Auto-opens on the regime-optimal strategy + Plain-English Custom Idea Builder + Portfolio Simulator)
  - *Price Chart* (TradingView Lightweight Charts with 37+ indicators)
  - *Paper Portfolio* (Persistent PostgreSQL ledger, Portfolio X-Ray, Thematic Baskets, Kill Switch)
- **Developer & Quant Mode (Full Telemetry):** Adds **AI Agents** (Dify-style node execution inspector, latency waterfall, Bull/Bear debate banner), **Quant Lab** (5-tab institutional quantitative workstation + Master Regulatory/Factor Knowledge Base), and **Model Lab** (Champion/Challenger LightGBM, calibration curves, PSI drift, attribution ledger).

### 5. Strix Security Hardening
- **SSRF Outbound URL Firewall (`backend/app/security/ssrf.py`):** Blocks private RFC-1918 LANs, loopback, cloud metadata (`169.254.169.254`), and internal Docker service hostnames on outbound web/article scraping.
- **ML Registry Integrity & Path Containment (`backend/app/ml/registry.py`):** Regex-validated version IDs, strict `Path.resolve().relative_to()` containment, and optional SHA-256 verification before loading model bundles.
- **Per-Endpoint Sliding-Window Rate Limiting & Scoped Auth:** Redis-backed `RateLimiter` protecting compute-heavy `/quant/*` and search endpoints, timing-safe `hmac.compare_digest` for `X-Automation-Key`, and strict CORS + `SecurityHeadersMiddleware`.
- **Loopback Infrastructure & Hardened CSP:** All internal Docker databases/services (`postgres`, `redis`, `qdrant`, `ollama`, `n8n`, `mlflow`, `prometheus`, `grafana`) bind strictly to `127.0.0.1`; Next.js ships production CSP (no `'unsafe-eval'`), `object-src 'none'`, `frame-ancestors 'none'`, and HSTS.

---

## Verified Benchmarks & Test Coverage

| Verification Suite | Result | Highlight Metrics |
|---|---|---|
| **Backend Unit & Scale Suite (`pytest`)** | **`21 passed, 0 failed`** (`4.74s`) | Covers Phases 1–4, v3 Waves 1–4, Scaling Stages 1–2, and v4 Quant/GraphRAG/SSRF |
| **500 Equities × 500 Days (`250,000` cells)** | **`0.777s`** | Full vectorized WorldQuant `Alpha101` + Qlib `Alpha158` + 500×500 RMT denoising |
| **212-Case Historical Walk-Forward Eval** | **`212 passed, 0 failed`** | 5Y/10Y live portfolios (`+83.4%` India 10Y / `+196.8%` US 10Y, `0.93` Sharpe, `-16.2%` DD) |
| **Frontend Build (`tsc` + `next build --turbopack`)** | **`0` errors** | Lean **`29.6 kB`** `/` route (`151 kB` First Load JS) via `next/dynamic` code-splitting |

---

## Quickstart (Docker Compose)

### Prerequisites
- **Docker Desktop** (NVIDIA GPU recommended for local Ollama `qwen3:8b`)
- **Node.js 22/24+** (for the Next.js 15 frontend)
- **Python 3.13+ & `uv`** (optional, for running local tests/benchmarks outside Docker)

### 1. Start Backend & Core Services
```powershell
Copy-Item .env.docker .env
docker compose up -d --build
```

> **GPU & Startup Tuning:** `Dockerfile.api` launches `/app/.venv/bin/uvicorn` directly (zero startup package downloads), and `docker-compose.yml` configures Ollama Flash Attention (`OLLAMA_FLASH_ATTENTION=1`) + 8-bit KV cache (`q8_0`) so `qwen3:8b` runs cleanly on an 8 GB GPU.

### 2. Apply Database Migrations
```powershell
docker compose exec api /app/.venv/bin/alembic upgrade head
```

### 3. Run the Frontend
```powershell
cd frontend
npm install
npm run dev
```

### Optional: Start Observability Stack (MLflow + Prometheus + Grafana)
```powershell
docker compose --profile observability up -d
```

### Local Service URLs

| Service | URL | Binding |
|---|---|---|
| **TradeAI Web App** | http://localhost:3000 | Next.js 15 Investor & Developer/Quant UI |
| **FastAPI & Swagger Docs** | http://localhost:8000/docs | Core API + `/api/v1/quant` + SSE streams |
| **n8n Automation** | http://127.0.0.1:5678 | HITL approvals & nightly cache warmer |
| **Qdrant Dashboard** | http://127.0.0.1:6333/dashboard | `int8`-quantized hybrid vector store |
| **Ollama Local LLM** | http://127.0.0.1:11434 | Local GPU inference server |
| **MLflow / Grafana** *(observability profile)* | http://127.0.0.1:5000 / http://127.0.0.1:3001 | Experiments & Prometheus dashboards |

---

## Active API Endpoints (`/api/v1`)

| Prefix | Capabilities |
|---|---|
| `/api/v1/auth/*` | Registration, JWT access/refresh tokens, RBAC profile |
| `/api/v1/market-data/*` | Live quotes, NDJSON batch streaming (`/quotes/stream`), Universal Security Master search (Ticker/ISIN/CIK/OpenFIGI), history, options |
| `/api/v1/quant/*` | 360° Factor/Forensics/Vol/Execution tearsheet, `Alpha101`/`AlphaAgent` miner, Black-Litterman + RMT + NCO/HERC/CVaR/EVT optimizer, Johansen/Kalman/OU StatArb scanner, unbounded RAPTOR filing forensics, Master Knowledge Base |
| `/api/v1/agents/*` | 8-Agent FinMem + Bull/Bear debate jobs with real-time SSE streaming (`/jobs/{id}/stream`) & run history |
| `/api/v1/research/*` | Multi-horizon Trade Plans, instant quick-brief, one-by-one live news SSE (`/news-stream`), 20Y fundamentals, 4-model forecasts |
| `/api/v1/rag/*` | Unbounded filing ingestion, contextual chunking, `8,192`-ctx reranking, cited Stock Copilot |
| `/api/v1/backtesting/*` | 9-strategy simulator, 5-state Regime Router + Walk-Forward OOS, multi-currency Portfolio Simulator, Natural-Language Strategy DSL |
| `/api/v1/trading/*` | PostgreSQL Paper OMS, HITL bracket staging (`Kite`/`Upstox`/`Alpaca`), unbounded direct-indexing baskets, Portfolio X-Ray, Kill Switch, event-sourced audit trail |
| `/api/v1/intelligence/*` | Market regime mood, global opportunity scanner, full-cohort sector peers, narrative comparison, AI Alert Sentinel |
| `/api/v1/features/*` & `/derivatives/*` | 37+ chart indicators, PCR, IV regime, OI support/resistance |
| `/api/v1/mlops/*` | Lakehouse ingestion, Champion/Challenger LightGBM training & promotion, outcome ledger, PSI drift, agent attribution |

---

## Repository Structure

```text
TradeAI/
├── automation/n8n/workflows/        # HITL approvals, nightly cache warmer & scheduled research flows
├── backend/
│   ├── alembic/                     # PostgreSQL migrations
│   ├── app/
│   │   ├── api/v1/                  # 13 FastAPI v1 route modules (including /quant)
│   │   ├── domain/                  # SQLAlchemy models & Pydantic schemas
│   │   ├── infrastructure/          # Postgres, Redis DistributedJobStore & SlidingWindowRateLimiter
│   │   ├── ml/                      # DuckDB Lakehouse, LightGBM, path-safe Registry, drift, QLoRA
│   │   ├── security/                # JWT, RBAC, SSRF outbound URL firewall
│   │   └── services/
│   │       ├── agents/              # 8 specialists, FinMem, conditional Debate, 2-tier LLM Router
│   │       ├── backtesting/         # Regime router, Walk-Forward, Portfolio engine, Conformal HRP, DSL
│   │       ├── forecasting/         # ETS, Ridge, Vol, GBDT, Chronos/TimesFM ensemble
│   │       ├── intelligence/        # Global scanner, full-cohort sector peers, Compare, Alert Sentinel
│   │       ├── market_data/         # Universal Security Master (NSE/SEC/OpenFIGI), FX, NSE depth
│   │       ├── mlops/               # Prediction ledger & closed-loop trade attribution
│   │       ├── quant/               # Barra factors, Alpha101/AlphaAgent, StatArb, BL/RMT/EVT, Almgren-Chriss, CPCV/SPA
│   │       ├── rag/                 # Unbounded RAPTOR GraphRAG, Bi-Temporal KG, 8192-ctx BGE, int8 Qdrant
│   │       ├── research/            # 20Y XBRL forensics (F/M/Z/EVA/Lazy Prices), persistent corpus, news SSE
│   │       └── trading/             # Paper OMS, HITL broker adapters, baskets, market guards
│   └── tests/unit/                  # Full v1–v4 unit, security & 500x500 scale test suites
├── docker/                          # Production Dockerfile.api, Ollama GPU init, Prometheus/Grafana
└── frontend/
    ├── DESIGN.md                    # OKLCH dual-theme design system tokens & UX specification
    ├── app/                         # Next.js 15 App Router workspace + globals.css
    ├── components/                  # Investor & Developer tabs including lazy-loaded QuantLabTab
    └── lib/                         # Typed API client, SSE streams, uiMode, watchlists, tearsheet export
```

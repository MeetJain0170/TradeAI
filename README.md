<div align="center">

<img src="frontend/app/icon.svg" alt="TradeAI Logo" width="72" height="72" />

# TradeAI

**Autonomous AI Equity Research, Adversarial Bull vs. Bear Courtroom, Hedge Fund Quant & 24/7 Algorithmic Trading Platform**

*Built for India (NSE / BSE) and Global (NYSE / NASDAQ) equities.*

<p>
  <a href="#why-tradeai">Overview</a> &bull;
  <a href="#product-screenshots">Screenshots</a> &bull;
  <a href="#architecture">Architecture</a> &bull;
  <a href="#core-capabilities">Capabilities</a> &bull;
  <a href="#12-tab-dual-mode-workspace">Workspaces</a> &bull;
  <a href="#api-surface--repo-structure">API &amp; Repo</a> &bull;
  <a href="#quickstart">Quickstart</a> &bull;
  <a href="#cloud-production--cicd">Cloud Deploy</a> &bull;
  <a href="#testing--security">Testing &amp; Security</a>
</p>

<p>
  <img src="https://img.shields.io/badge/Frontend-Next.js%2015%20%2B%20TypeScript-182740?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%2B%20Python%203.13-0d7a55?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/AI%20%26%20RAG-LangGraph%20%2B%20Qdrant%20%2B%20BGE--M3-b5892e?style=flat-square" alt="AI & RAG" />
  <img src="https://img.shields.io/badge/Data-PostgreSQL%20%2B%20Redis%20%2B%20DuckDB-336791?style=flat-square&logo=postgresql&logoColor=white" alt="Data Stack" />
  <img src="https://img.shields.io/badge/Tests-72%20Suites%20%2B%201089%20Fuzz%20Assertions-16a34a?style=flat-square" alt="Tests" />
  <img src="https://img.shields.io/badge/Deploy-Docker%20%2B%20Vercel%20%2B%20GH%20Actions-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker & CI/CD" />
</p>

</div>

---

## Why TradeAI?

Retail trading apps hand you isolated charts and noisy alerts; institutional desks combine **fundamental forensics**, **adversarial debate**, **quantitative regime math**, **systematic backtesting**, and **risk-governed execution** in one closed-loop system. TradeAI unifies all five:

- **9 Parallel Specialists + Always-On Bull vs. Bear Courtroom:** Every analysis runs 9 specialized agents in parallel, executes a **Temporal Fact-Cancellation Engine** (cancelling earlier positive news superseded by later reversals and applying an asymmetric credibility toll), convenes an always-on **Bull Advocate vs. Bear Red-Team** with a **4-Axis Presiding Judge**, and monitors every agent with a **Meta-Evaluator Health Supervisor (`0-100`)**.
- **Unified 12-Pillar Conviction (`X/100`):** Combines the regime-weighted 9-agent committee (`55%`), Bull vs. Bear Judge (`25%`), Risk/Reward & Evidence Gate (`12%`), and Supervisor Health (`8%`) minus any cancelled-commitment credibility toll.
- **Institutional Quant, Not Vibes:** Strictly causal `3x3` Markov transition matrices, Forward-Only Gaussian HMM, Statistical Jump Models, 5-Pod Robert Carver strategy factory, 15 systematic backtest presets with **Deflated Sharpe Ratio (DSR)** overfitting guards, and a 52-feature Point-in-Time ML pipeline.
- **Risk-Governed 24/7 Algo Bots with Real DSAs (TradeAI V6):** Built with `REDUCE_ONLY` exit invariants (daily loss locks can never trap open positions), dynamic expected-utility hurdles, adaptive cooldowns, native `INR`/`USD` multi-currency ledgers, rejection ledgers, and pure-Python streaming data structures (`RingBuffer`, `WelfordOnlineStats`, `FenwickTree`, `UtilityMaxHeap`, `OrderBookIndex`, `RollingCorrelationGraph`).
- **Dual-Mode Workspace:** **Investor Mode** (9 calm, plain-English workspaces including Settings & replayable 5-step Newcomer Tutorial) and **Developer Mode** (adds AI Agents, Quant Lab, and Model Lab), styled in **Obsidian & Champagne Gold Dark** and **Royal Sovereign Light**.

> **Disclaimer:** TradeAI is an educational equity research, quantitative simulation, and paper-trading platform. It is not SEBI-registered investment advice.

---

## Product Screenshots

### AI Agents: Live Parallel DAG & 3-Column Bull vs. Bear Courtroom
Real-time per-node SSE flowchart (`PipelineFlowCanvas`) showing exact execution timing across all 9 parallel specialists, Fact Cancellation, Bull Advocate, Bear Red-Team, Presiding Judge, and Meta-Evaluator Supervisor.

![TradeAI AI Agents Live Pipeline DAG and Bull vs Bear Courtroom](docs/screenshots/ai-agents-courtroom.png)

### Trade Plan: 12-Pillar Conviction, Price Ladder & Analyst Consensus Grid
Unified `X/100` conviction score, actionable entry/stop/target price ladder, and a clickable 3x3 specialist consensus grid opening a plain-English multi-paragraph Research Drawer.

![TradeAI Trade Plan 12-Pillar Conviction](docs/screenshots/trade-plan.png)

![TradeAI 9-Channel AI, Backtest and Quant Consensus Grid](docs/screenshots/analyst-grid.png)

### Opportunities Scanner & 24/7 Algo Bots (Phase 0 Capital Protection)
Cross-sectional global screener alongside the multi-bot Algo Desk featuring `1m High-Fee Guard`, daily turnover caps, native `INR`/`USD` ledger reporting, Rejection Ledger pills, and Emergency Flatten controls.

![TradeAI Global Opportunities Scanner](docs/screenshots/opportunities.png)

![TradeAI 24/7 Algo Bots Desk](docs/screenshots/algo-bots.png)

### Quant Lab: Markov Matrix & 5-Pod Hedge Fund Factory
Developer Mode institutional quantitative analytics including transition matrix heatmaps, Forward-HMM, Statistical Jump Model, and 5-Pod Carver execution profiles.

![TradeAI Quant Lab Markov and 5-Pod Hedge Fund Lab](docs/screenshots/quant-lab.png)

---

## Architecture

### 1. Multi-Agent Research, Adversarial Courtroom & Real-Time SSE Pipeline

```mermaid
flowchart LR
    U["Select Stock<br/>(NSE / BSE / US)"] --> HUB["Stage 0: Data & Evidence Hub<br/>OHLCV · 34 Indicators · 20Y XBRL<br/>httpx + trafilatura News · Qdrant RAG"]

    HUB ==> S1["Stage 1: 9 Specialists (Parallel)<br/>Technicals · Chartist · Fundamentals<br/>10Y News · Forecast 4/4 · Macro/RRG<br/>Competitors · Backtest+DSR · Quant"]

    S1 ==> FC["Fact-Cancellation Engine<br/>Temporal Supersession<br/>Pollock Undercutting Defeaters"]
    FC ==> BULL["Bull Advocate"]
    FC ==> BEAR["Bear Red-Team"]
    BULL & BEAR ==> JUDGE["Presiding Judge<br/>4-Axis Rubric + Credibility Toll"]

    S1 & JUDGE ==> SUP["Meta-Evaluator Supervisor<br/>0-100 Health + Circuit Breakers"]
    JUDGE & SUP ==> DEC["Unified Decision & 12-Pillar X/100<br/>Deterministic Risk Engine & Trade Plan"]
```

### 2. TradeAI V6 Algo Execution & Capital Protection Architecture

```mermaid
flowchart LR
    IN["Prompt Compiler / Lego Blocks<br/>Opportunities -> Top N -> 9 Agents"] --> AST["Editable Strategy AST<br/>Universe · Rules · Stops · EMS"]
    AST --> SAFE["Phase 0 Safety Layer<br/>Dynamic Expected-Utility Hurdle<br/>Adaptive Cooldown · Daily Cap<br/>Idempotency Keys · Native FX"]
    SAFE --> DSA["Phase 1 DSA Core<br/>RingBuffer · Welford · Fenwick VWAP<br/>UtilityMaxHeap · OrderBookIndex<br/>RollingCorrelationGraph"]
    DSA --> FW["Independent Risk Firewall<br/>REDUCE_ONLY Exits ALWAYS Allowed<br/>Cross-Bot Netting · CUSUM Drift"]
    FW --> EMS["EMS Child Slicer<br/>VWAP · TWAP · Smart Limit · TCA"]
    EMS --> OUT["Paper Ledger / Rejection Ledger<br/>or HITL Broker Queue"]
```

### 3. Cloud Production, Observability & MLOps Stack

```mermaid
flowchart TB
    Browser["Browser (60-Day Sliding Silent JWT Refresh)"] -->|HTTPS| Vercel["Vercel Frontend (Next.js 15 Edge CDN)"]
    Vercel -->|HTTPS / SSE| Edge["Caddy Auto-HTTPS or Cloudflare Tunnel"]
    Edge --> API["FastAPI API (BGE-M3 · LightGBM · 14 Routers)"]
    API & Worker["24/7 Algo Worker Daemon"] --> Neon["Neon Postgres (Always-On)"]
    API & Worker --> Upstash["Upstash Redis (Locks · Cache · Heartbeat)"]
    API --> Qdrant["Qdrant Vector DB (<1ms Hybrid RAG)"]
    API --> LLM["LLM Router<br/>Groq -> OpenRouter -> Gemini (-> Local Ollama)"]
    API --> Alloy["Grafana Alloy -> Grafana Cloud"]
    Vercel & API --> Sentry["Sentry Error & Trace Tracking"]
```

---

## Core Capabilities

### 1. 9 Specialist Agents + Always-On Courtroom & Meta-Evaluator Supervisor
No single signal can hijack the verdict. The pipeline pairs 9 domain specialists with adversarial verification:

<details>
<summary><strong>Expand all 9 specialists + 3 courtroom/governance agents</strong></summary>

| Agent | Domain & Models | Role |
|---|---|---|
| **1. TechnicalAnalysisAgent** | 6-pillar structure, Stage 1-4, supply/demand zones, anchored VWAP, NSE Options PCR | Trend & momentum conviction |
| **2. ChartPatternAgent** | LMW kernel extrema, classical patterns, Bulkowski failure rates, Bull/Bear traps | Chart geometry & trap detection |
| **3. FundamentalAnalysisAgent** | Piotroski F-Score, Sloan cash conversion, ROIC-WACC, DuPont, normalized Yahoo/NSE D/E | Quality, valuation & forensics |
| **4. NewsAnalysisAgent** | 10-year qualitative NLP, SimHash reprint dedup, Entity Salience filter, Governance Gate, dated `event_timeline` | Strategic narrative & catalysts |
| **5. ForecastAgent** | Corsi HAR-RV volatility, 4-family conformal `P10/P50/P90` return cone, winsorized tails | Probabilistic scenario range |
| **6. MacroAnalysisAgent** | Dalio 4-Quadrant, Stovall sector cycle fit, De Kempenaer RRG, VIX & US 10Y yields | Macro & sector rotation |
| **7. CompetitorBenchmarkAgent** | Porter margin spread, Helmer 7-Powers ROIC spread, relative valuation, archetypes | Peer standing vs. rivals |
| **8. BacktestValidationAgent** | 2Y cost-aware test across **15 presets** + **Deflated Sharpe Ratio (DSR)** overfitting guard | Historical edge validation |
| **9. QuantHedgeFundAgent** | `3x3` Markov Matrix, Causal Forward-HMM, Jump Model, 5-Pod Carver & Almgren-Chriss | Regime odds & pod conviction |
| **10. FactCancellationEngine** | 8 corporate topic taxonomies, normalized monetary deal anchors (`5000cr`, `1.5bn`), temporal supersession & Pollock undercutting defeaters | Cancels reversed promises & applies credibility toll |
| **11. BullAdvocate / BearRedTeam / PresidingJudge** | Always-on 2-round grounded debate over surviving facts only + symmetric 4-axis rubric | Net judge score & sizing multiplier |
| **12. Meta-Evaluator Supervisor** | 5-dimension `0-100` agent health scoring, sign/unit coherence checks, citation faithfulness, SLA latency & circuit breakers | System health & safety haircuts |

</details>

### 2. TradeAI V6 Capital Protection & Institutional DSA Core
- **Phase 0 Safety (`algo/safety.py` + `algo/risk_firewall.py`):**
  - `REDUCE_ONLY` exit invariant: stop-loss, trailing-stop, and Emergency Flatten `SELL` orders **always bypass** `DAILY_MAX_LOSS` locks.
  - **Dynamic Expected-Utility Hurdle:** adapts to actual venue friction (`IN` 48 bps / `US` 14 bps), payoff ratio, volatility, timeframe, and estimation uncertainty (blocks negative-expectancy `1m` churn).
  - **Adaptive Cooldown & Turnover Cap:** scales per-symbol cooldown bars with volatility, regime drift, and loss streak (`1.6^min(k, 4)`), plus deterministic SHA-256 idempotency keys.
  - **Native `INR`/`USD` Ledgers:** isolates NSE and US holdings with consolidated `INR` equity reporting.
  - **First-Class Rejection Ledger:** records every abstained/blocked trade (`NEGATIVE_EXPECTED_UTILITY`, `ADAPTIVE_COOLDOWN_ACTIVE`, `MAX_TURNOVER_REACHED`, `DUPLICATE_IDEMPOTENT_ORDER`).
- **Phase 1 DSA Core (`algo/dsa_core.py`):**
  - `RingBuffer[T]` (`O(1)`), `WelfordOnlineStats` (`O(1)`, zero-variance safe), `FenwickTree` (`O(log N)` streaming VWAP/ADV), `UtilityMaxHeap` (`O(log K)`), `OrderBookIndex` (`O(1)` hash-indexed FIFO queue), and `RollingCorrelationGraph` (periodic DSU clustering with zero-variance-safe Pearson correlation).

### 3. Backtester (15 Institutional Presets) & Hedge Fund Quant Lab
- **15 Cost-Aware Strategy Presets:** Includes trend, mean-reversion, breakout, and 6 classic quantitative playbooks (**Connors RSI2**, **Raschke Holy Grail**, **Kaufman KAMA Trend**, **Weinstein Stage 2**, **Antonacci Dual Momentum**, **Crabel NR7 Breakout**) with **Deflated Sharpe Ratio (DSR)** multiple-testing protection.
- **6 Quant Lab Sub-Tabs (Developer Mode):** Markov & 5-Pod Lab, 360° Factor & Forensics, Alpha101 & LLM AlphaAgent, Black-Litterman/RMT/EVT Tail Risk, StatArb & Cointegration (Johansen + Kalman + OU), and GraphRAG Knowledge Base.

### 4. Grounded News & RAG Stack (Zero Headless Browser Overhead)
- **Pure Async HTTP Discovery:** Yahoo Finance News, GDELT global archive, source-aware RSS feeds (Economic Times, Mint, Moneycontrol, Business Standard, CNBC, Reuters, Google News), NSE/BSE/SEBI/SEC EDGAR XBRL filings, and Wikipedia overviews.
- **Extraction & Vector Search:** `httpx.AsyncClient` (with SSRF guard) + `trafilatura` HTML boilerplate stripping -> `BAAI/bge-m3` embeddings -> `Qdrant` vector store -> `BAAI/bge-reranker-v2-m3` cross-encoder reranking. No Chrome/Playwright/Selenium bloat.

---

## 12-Tab Dual-Mode Workspace

| Group | Tab | Mode | Key Features |
|---|---|---|---|
| **Discover** | **Opportunities** | Investor + Dev | 5,069+ NSE & US institutional cross-sectional ranker, A-Z searchable Sector dropdown, Watchlist filter, Alert Sentinel |
| **Research** | **Trade Plan** | Investor + Dev | 12-pillar `X/100` conviction ring, Price Ladder, Capital Simulator, Bull vs. Bear Judge summary, clickable 3x3 grid with readable multi-paragraph Research Drawer |
| **Research** | **News & Filings** | Investor + Dev | Streaming headlines, `All / Strategic / Market / Routine` filters, PDF upload & cited RAG Q&A Copilot |
| **Research** | **Compare Stocks** | Investor + Dev | 2 to 10 peer comparator, symmetrical score bars, expandable stock-by-stock strengths/weaknesses cards |
| **Research** | **Price Chart** | Investor + Dev | TradingView `lightweight-charts` OHLCV + 34 indicators + floating `3x3` Markov Matrix HUD + Options PCR |
| **Execution** | **Strategy Tester** | Investor + Dev | 15 strategy presets, DSR guard, Walk-Forward + Monte Carlo bands, multi-stock HRP portfolio simulator |
| **Execution** | **Algo Bots** | Investor + Dev | Visual/AI Studio, 9-agent funnel, active bots with `1m High-Fee Guard`, daily cap, native `USD`/`INR` badge, expandable **Rejection Ledger**, **Flatten**, Child Slices & TCA, HITL broker queue |
| **Execution** | **Paper Portfolio** | Investor + Dev | Persistent PostgreSQL ledger, order ticket, Concentration X-Ray, Basket Rebalancer, Kill Switch |
| **Execution** | **Settings** | Investor + Dev | Profile & password management, System/Dark/Light theme switcher, replayable **5-step Newcomer Tutorial**, gated **Developer Mode** toggle |
| **Quant & Dev** | **AI Agents** | Developer | Live per-node SSE **Flowy Pipeline DAG**, **3-Column Bull/Bear Courtroom & Fact-Cancellation Ledger**, Supervisor Health Score, latency waterfall & labeled Run History |
| **Quant & Dev** | **Quant Lab** | Developer | 6 institutional quant sub-tabs (Markov/5-Pod, Factors/Forensics, Alpha101, Black-Litterman/RMT/EVT, StatArb, GraphRAG) |
| **Quant & Dev** | **Model Lab** | Developer | Lakehouse telemetry, LightGBM/XGBoost/CatBoost/HistGB cross-exam, Champion vs. Challenger arena, Platt calibration, PSI drift & Prediction Ledger |

---

## API Surface & Repo Structure

The FastAPI backend exposes **14 modular REST/SSE routers** under `/api/v1`:
`agents` · `algo` · `auth` · `backtesting` · `health` (`/health`, `/health/deep`) · `intelligence` · `market_data` · `mlops` · `quant` · `rag` · `research` · `system` · `trading` · `users`

**Verified Codebase Scale:** `275` backend Python files (`58,500+` LOC) · `32` frontend React/TSX components · `16` quant modules · `12` agent modules · `13` algo modules · `72` automated test files.

<details>
<summary><strong>Expand repository directory tree</strong></summary>

```text
TradeAI/
├── .github/workflows/           # ci.yml, deploy-backend.yml (GHCR multi-arch + SSH), mlops-weekly.yml
├── backend/
│   ├── app/
│   │   ├── api/v1/              # 14 FastAPI REST + SSE routers (incl. real-time per-node /agents/jobs/{id}/stream)
│   │   ├── ml/                  # 52-feature PIT engine, Parquet/DuckDB lakehouse, 4-family trainer, registry
│   │   ├── security/            # SSRF guard, SHA-256 model integrity checks, Redis rate limiter
│   │   └── services/
│   │       ├── agents/          # 9 specialists, fact_cancellation, debate, supervisor, finmem, llm_router, graph
│   │       ├── algo/            # dsa_core, safety, risk_firewall, live_runner, kernel, ems_slicer, tca, compiler
│   │       ├── backtesting/     # 15-preset vector engine, walk-forward, regime router, conformal HRP
│   │       ├── decision/        # Regime-adaptive DecisionEngine & horizon builder
│   │       ├── intelligence/    # Bulk Screener + institutional cross-sectional percentile ranker
│   │       ├── llm/             # Cloud failover router (Groq -> OpenRouter -> Gemini) + local Ollama
│   │       ├── market_data/     # Global Security Master (12,997+ tickers), OHLCV sanitizer & 34 indicators
│   │       ├── quant/           # 16 quantitative engines (Markov, 5-Pod, Forensics, Forecast, Macro, StatArb, etc.)
│   │       ├── rag/             # Qdrant hybrid search, BGE-M3, BGE-Reranker, GraphRAG, TA Playbook
│   │       ├── research/        # Multi-source httpx/RSS/GDELT/XBRL providers, qualitative 10Y NLP, entity gate
│   │       └── trading/         # Persistent paper broker + HITL broker adapters (Kite, Upstox, DhanHQ, OpenAlgo, Alpaca)
│   └── tests/                   # 72 unit, integration, contradiction, DSA, Phase 0, zero-lookahead & MLOps tests
├── docs/screenshots/            # Live captured UI screenshots embedded in this README
├── frontend/
│   ├── app/                     # Next.js 15 App Router workspace (Dark & Light royal themes, live SSE client)
│   ├── components/              # 32 modular components (PipelineFlowCanvas, AgentsTab, TradePlanCard, AlgoDeskTab, etc.)
│   └── lib/                     # Typed API & Algo clients, silent JWT refresh, tearsheet exporter, theme/mode helpers
├── docker/                      # API Dockerfile, Caddyfile, Ollama init, Grafana Alloy, Prometheus & Grafana configs
├── docker-compose.yml           # Local dev stack (API, Postgres, Redis, Qdrant, Ollama, n8n, observability profile)
└── docker-compose.prod.yml      # Always-on cloud production stack (Neon + Upstash + Qdrant + Caddy/Cloudflared)
```

</details>

---

## Quickstart

### 1. Start the Local Backend Stack
```powershell
git clone https://github.com/MeetJain0170/TradeAI.git
cd TradeAI
docker compose up -d --build
```
Verify readiness:
```powershell
curl.exe -s http://127.0.0.1:8000/health
```

### 2. Start the Frontend (`http://localhost:3000`)
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:3000`**, sign in (or register), pick any NSE/BSE or US stock (e.g., `RELIANCE.NS`, `GDYN`, `NVDA`), and click **Analyze with AI**. Enable **Developer Mode** in **Settings** to unlock `AI Agents`, `Quant Lab`, and `Model Lab`.

*(Optional cloud LLM boost: add a free `GROQ_API_KEY` to `.env` for ~0.3s cloud synthesis instead of waiting on local `qwen3:8b`, which runs serialized with a 6s fail-fast timeout.)*

---

## Cloud Production & CI/CD

- **Frontend (Vercel):** Auto-deploys from `origin/main` with `NEXT_PUBLIC_API_URL` pointing to your HTTPS API endpoint.
- **Backend ([deploy-backend.yml](.github/workflows/deploy-backend.yml)):** Builds multi-arch (`linux/arm64,linux/amd64`) Docker images to GHCR on pushes to `main` and rolls out via SSH when `DEPLOY_SSH_HOST` is configured.
- **Database & Cache:** Neon Postgres (`postgresql+asyncpg://...?ssl=require`) + Upstash Redis (`rediss://...`) with local Qdrant vector storage.
- **Weekly MLOps ([mlops-weekly.yml](.github/workflows/mlops-weekly.yml)):** Every Sunday at `02:00 UTC`, grades matured predictions, trains a Shadow Challenger, checks PSI drift, and sends alerts (human-approved promotion only).

---

## Testing & Security

- **72 Test Suites (`backend/tests/`):** Includes dedicated suites for V4 Fact Cancellation & Courtroom (`test_fact_cancellation_and_courtroom.py`), Debate & Supervisor (`test_debate_and_supervisor.py`), V6 Phase 0 Capital Protection (`test_phase0_capital_protection.py`), V6 Phase 1 DSA Core (`test_v6_phase1_dsa_core.py`), zero-lookahead ML checks, RAG contracts, and backtesting.
- **1,089-Assertion Fuzz & Live API Audit:** `0` failures and `0` NumPy `RuntimeWarnings` across Algo Safety/EMS (`435/435`), Courtroom/Supervisor (`263/263`), Quant Engines (`132/132`), Backtester 15 Presets (`128/128`), Qualitative/Opportunities (`113/113`), and Live API/Redis/Qdrant (`18/18`).
- **Static Security Hygiene:** `0` hardcoded secrets across `275` Python files, SSRF URL filtering on article fetches, SHA-256 model integrity checks, Redis-backed rate limiting, `401` auth guards on protected endpoints, and explicit HITL approval before any live broker execution.

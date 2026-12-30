<div align="center">

<img src="frontend/app/icon.svg" alt="TradeAI Logo" width="72" height="72" />

# TradeAI

**Institutional AI Equity Research, Hedge Fund Quant, 24/7 Algorithmic Trading & Paper Portfolio Platform**

*Built for India (NSE / BSE) and Global (NYSE / NASDAQ) equities.*

<p>
  <a href="#why-tradeai">Overview</a> &bull;
  <a href="#architecture">Architecture</a> &bull;
  <a href="#core-capabilities">Capabilities</a> &bull;
  <a href="#11-tab-dual-mode-workspace">Workspaces</a> &bull;
  <a href="#api-surface--repo-structure">API &amp; Repo</a> &bull;
  <a href="#quickstart">Quickstart</a> &bull;
  <a href="#cloud-production--cicd">Cloud Deploy</a> &bull;
  <a href="#testing--security">Testing &amp; Security</a> &bull;
  <a href="#research-foundations">Research</a>
</p>

<p>
  <img src="https://img.shields.io/badge/Frontend-Next.js%20%2B%20TypeScript-182740?style=flat-square&logo=nextdotjs&logoColor=white" alt="Next.js" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%2B%20Python-0d7a55?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/AI%20%26%20RAG-LangGraph%20%2B%20Qdrant%20%2B%20BGE--M3-b5892e?style=flat-square" alt="AI & RAG" />
  <img src="https://img.shields.io/badge/Data-PostgreSQL%20%2B%20Redis%20%2B%20DuckDB-336791?style=flat-square&logo=postgresql&logoColor=white" alt="Data Stack" />
  <img src="https://img.shields.io/badge/Deploy-Docker%20%2B%20Vercel%20%2B%20GitHub%20Actions-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker & CI/CD" />
</p>

</div>

---

## Why TradeAI?

Retail trading tools give you isolated charts and noisy alerts; institutional desks combine **fundamental research**, **quantitative regime math**, **systematic backtesting**, and **disciplined execution** in one place. TradeAI brings all four together:

- **Zero Single-Signal Bias:** A 9-channel AI committee runs in parallel and dynamically reweights every signal to the stock's live market regime (Trending, Range, or High-Vol Chop) before a deterministic Risk Engine checks stops, targets, and position size.
- **Institutional Quant, Not Vibes:** Strictly causal $3\times 3$ Markov transition matrices, Forward-Only Gaussian HMM, Statistical Jump Models, a 5-Pod Robert Carver strategy factory, and a 52-feature Point-in-Time ML pipeline verified against look-ahead leakage.
- **24/7 Algorithmic Execution with Human-in-the-Loop Safety:** Build bots with visual Lego blocks or plain English, vet stocks through all 9 AI agents, backtest with 1:1 parity, slice orders via TWAP/VWAP/Smart-Limit, and approve live broker orders with one click (Zerodha Kite, Upstox, DhanHQ, OpenAlgo, Alpaca).
- **Two Modes, Two Themes:** Switch seamlessly between **Investor Mode** (8 calm, plain-English workspaces) and **Developer Mode** (adds Quant Lab, AI Agents, and Model Lab), styled in **Obsidian & Champagne Gold Dark** and **Royal Sovereign Light** with universal `⌘K` Quick Commands.

> **Disclaimer:** TradeAI is an educational equity research, quantitative simulation, and paper-trading platform. It is not SEBI-registered investment advice.

---

## Architecture

### 1. Unified AI, Backtest & Quant Analysis Pipeline

When you pick any stock out of **12,997+ globally indexed equities** (and **5,069 liquid NSE & US stocks** scanned live) and click **Analyze with AI**, TradeAI streams a sub-2s quick brief while executing three parallel specialist pillars:

```mermaid
flowchart LR
    U["Select Stock<br/>(NSE / BSE / US)"] --> QB["Instant Quick-Brief (< 2s)<br/>Overview + Live News Stream"]
    U --> CTX["Context & Data Layer<br/>OHLCV · 34 Indicators · 20Y XBRL · News"]

    CTX --> P1["Market & Structure<br/>1. Technicals & Options PCR<br/>2. Chart Patterns + TA RAG<br/>6. Sector & Macro Regime"]
    CTX --> P2["Business & Evidence<br/>3. Fundamentals & Forensics<br/>4. 12M Strategic News & Filings<br/>7. Live Competitor Standing"]
    CTX --> P3["Quant & Validation<br/>5. Multi-Model Price Forecast<br/>8. 2Y 9-Strategy Backtest<br/>9. Markov · HMM · Jump · 5-Pod"]

    P1 & P2 & P3 --> DE["Regime-Adaptive Decision Engine<br/>Dynamic Reliability Weights (Cap 24%)"]
    DE --> RE["Deterministic Risk Engine<br/>ATR Stops · Targets · Size Cap"]
    RE --> OUT["Investor Trade Plan<br/>Price Ladder · Capital Simulator<br/>Auto-Loaded Peers · Markov HUD"]
```

### 2. Algorithmic Trading & 24/7 Bot Execution Flow

```mermaid
flowchart LR
    IN["Plain-English Prompt<br/>or Visual Lego Blocks"] --> FUN["Opportunities -> Top N<br/>-> 9 AI Agents Funnel"]
    FUN --> AST["Editable Strategy AST<br/>Universe · IF Rules · EMS · Stops"]
    AST --> BT["1:1 Parity Backtester<br/>Equity · Sharpe · Max DD"]
    BT -->|Deploy| W["24/7 Algo Worker<br/>NSE & US Market Hours<br/>Redis Lock + Heartbeat"]
    W --> FW["Cross-Bot Netting<br/>Risk Firewall · CUSUM Drift"]
    FW --> EMS["EMS Child Slicer<br/>VWAP · TWAP · Smart Limit<br/>Post-Trade TCA Scorecard"]
    EMS -->|Paper| DB["Neon Postgres Ledger<br/>Holdings · Universe · Live Settings"]
    EMS -->|Live Broker| HITL["SEBI White-Box HITL Queue<br/>Kite · Upstox · DhanHQ · OpenAlgo · Alpaca"]
```

### 3. Always-On Cloud Production, Observability & MLOps Stack

```mermaid
flowchart TB
    Browser["Browser (60-Day Sliding Silent Refresh)"] -->|HTTPS| Vercel["Vercel Frontend (Next.js Edge CDN)"]
    Vercel -->|HTTPS / SSE| Edge["Caddy Auto-HTTPS (tradeai-api.duckdns.org)<br/>or Cloudflare Tunnel"]
    Edge --> API["FastAPI API (2 Workers · BGE-M3 · LightGBM)"]

    API & Worker["24/7 Algo Worker Daemon"] --> Neon["Neon Postgres (Never Pauses)"]
    API & Worker --> Upstash["Upstash Redis (Never Sleeps)"]
    API --> Qdrant["Local Qdrant Vector DB (<1ms RAG)"]
    API --> LLM["Cloud LLM Failover<br/>Groq -> OpenRouter -> Gemini (-> Ollama Local)"]

    API --> Alloy["Grafana Alloy -> Grafana Cloud"]
    Vercel & API --> Sentry["Sentry Error & Trace Tracking"]
    Uptime["Better Stack / UptimeRobot + Telegram"] -->|/api/v1/health/deep| Edge
```

---

## Core Capabilities

### 1. 9-Channel AI Committee & Regime-Adaptive Weighting
No single indicator is allowed to hijack the verdict. The Decision Engine (`backend/app/services/decision/engine.py`) detects the active market state (**Trending**, **Range/Sideways**, or **High-Vol Chop**), adjusts channel weights accordingly, dampens low-agreement forecasts or single-source news, normalizes to 100% (no channel exceeds 24%), and blocks `BUY` verdicts if price levels are missing or bearish specialists outnumber bullish ones.

<details>
<summary><strong>Expand all 9 specialist channels &amp; what each evaluates</strong></summary>

| # | Channel | Signals &amp; Models Evaluated | Investor Question Answered |
|---|---|---|---|
| **1** | **Technicals** | `EMA20/50`, `SMA200`, `ADX14`, `RSI14`, support/resistance, NSE Options PCR/IV | Is price momentum on your side? |
| **2** | **Chart Patterns** | 1- to 3-bar candlesticks (Engulfing, Hammer, Morning Star, VCP), Bollinger/Keltner squeeze, TA Playbook RAG | Are chart structures confirming entry or warning of reversal? |
| **3** | **Fundamentals** | Revenue growth, operating margins, ROE, debt/equity, FCF, P/E, Piotroski F, Beneish M &amp; Altman Z | Is the underlying business healthy and growing? |
| **4** | **News &amp; Filings** | Independent financial press (`CNBC TV18`, `Livemint`, `Moneycontrol`, `Business Standard`, `Reuters`) + 12M strategic query + official NSE/BSE/SEC filings | Are real strategic catalysts (orders, M&amp;A, capex, guidance) underway? |
| **5** | **Price Outlook** | ETS, Ridge, Volatility &amp; LightGBM consensus forecast with agreement check | What is the calibrated expected return range? |
| **6** | **Sector &amp; Macro** | `NIFTY 50` / `S&amp;P 500` trend, India/US VIX, `USD/INR`, US 10Y yields, 60-day relative strength | Is the macro tide helping or hurting this sector? |
| **7** | **Competitor Standing** | Live ranking against 10 to 80 same-sector peers (20D/60D alpha, percentile, top rival); auto-populates **Compare Stocks** | Is this company beating its direct rivals? |
| **8** | **Strategy Backtest** | 2-year cost-aware test across 9 systematic rules (Donchian Turtle, Mean Reversion, SuperTrend, VWAP Pullback, RSI Swing, etc.) | Have systematic trading rules historically worked on this stock? |
| **9** | **Hedge Fund Quant** | Observable $3\times 3$ Markov Matrix, Causal Forward-HMM, Statistical Jump Model, and 5-Pod Carver Factory | What are the next-day regime odds and institutional pod conviction? |

</details>

### 2. Institutional Hedge Fund Quant Engine
- **Multi-Regime Brain (`markov_regime.py`):** Volatility-normalized $3\times 3$ Markov Matrix (`BULL / SIDEWAYS / BEAR`), Chapman-Kolmogorov powers ($P^1, P^5, P^{10}, P^{20}$), regime Half-Life, diagonal Stickiness, stationary equilibrium $\pi$, strictly causal Forward-Only Gaussian HMM ($\alpha_t$), Nystrup-Bemporad Statistical Jump Model ($\lambda = 2.5$), floating Price Chart HUD, and one-click TradingView Pine Script export.
- **5-Pod Strategy Factory (`pod_engine.py`):** Robert Carver forecast scaling (`-20` to `+20`), 15% position buffering, inverse-vol risk parity + IDM, Millennium drawdown risk leash (`-3% / -5% / -7%`), and Almgren-Chriss square-root market impact (`25 bps` India / `10 bps` US).

<details>
<summary><strong>Expand the 5 Alpha Pods &amp; 6 Quant Lab sub-tabs</strong></summary>

#### 5 Alpha Pods
| Pod | Institutional Inspiration | Logic |
|---|---|---|
| **Pod 1: TSMOM** | Man AHL / Moskowitz-Ooi-Pedersen | Multi-horizon (`20/60/120d`) EWMA vol-scaled trend gated by Jump Model |
| **Pod 2: Stat-Arb** | Renaissance / Avellaneda-Lee | Ornstein-Uhlenbeck residual mean reversion in Sideways/Range regimes |
| **Pod 3: Markov + HMM** | Hamilton | Causal walk-forward $P(\text{Bull}_{t+1}) - P(\text{Bear}_{t+1})$ confirmed by Forward-HMM |
| **Pod 4: QVM Factor** | AQR / Asness-Frazzini-Pedersen | Risk-adjusted intermediate momentum (`6-1M / 12-1M`) + ROE, margin &amp; P/E quality |
| **Pod 5: PEAD &amp; Flow** | Post-Earnings Drift | Volume-confirmed institutional accumulation shock (`vol >= 1.8x`) with exponential decay |

#### 6 Quant Lab Sub-Tabs (Developer Mode)
1. **Markov &amp; 5-Pod Hedge Fund Lab:** Transition matrix heatmaps, horizon convergence, walk-forward OOS regime test, 5-pod table, Almgren-Chriss execution profile.
2. **360° Factor &amp; Forensics:** Barra structural factor decomposition, Piotroski F / Beneish M / Altman Z / ROIC-WACC EVA, GJR-GARCH / HAR-RV / Yang-Zhang volatility, CPCV OOS Sharpe, Wasserstein drift, optimal slice trajectory.
3. **Alpha101 &amp; LLM AlphaAgent:** Vectorized WorldQuant Alpha101 + Qlib Alpha158 leaderboard and AST-safe evolutionary symbolic alpha mining with crowding penalties.
4. **Black-Litterman, RMT &amp; Tail Risk:** Marchenko-Pastur eigenvalue denoising, AI view fusion, NCO / HERC / Min-CVaR weights, EVT GPD 99% daily Expected Shortfall, and CSCV PBO / Hansen SPA overfitting firewall.
5. **StatArb &amp; Cointegration:** Johansen trace/max-eigen tests, Engle-Granger ADF, Kalman dynamic hedge ratio ($\beta_t$), live Z-score, and Ornstein-Uhlenbeck half-life signals.
6. **GraphRAG &amp; Knowledge Base:** Bi-temporal supply-chain contagion graph, 12,987+ security master index, and categorized regulatory/macro/academic reference links.

</details>

### 3. 24/7 Algorithmic Trading Desk (Algo Bots)
- **Visual &amp; AI Studio:** Compile plain-English prompts (including `"3% stop loss"`, `"4-slice TWAP"`, sector themes) or assemble Blocks 1-4 visually, or click **AI Screen &amp; Vet Top Picks** to run the `Opportunities -> Top N -> 9 AI Agents` funnel.
- **Active Multi-Bot Desk:** View every bot's **Open Holdings** (qty, avg entry, live mark, unrealized P&amp;L `%`), **Tracked Universe** chips, CUSUM drift, live **Settings** editor (`PATCH /api/v1/algo/bots/{bot_id}`), and 2-step confirmed **Kill-Switch** / **Delete**.
- **Child Slices, TCA &amp; HITL Brokers:** Expand parent orders into TWAP/VWAP/Smart-Limit child slices, measure Implementation Shortfall savings vs. market dumps, and approve live broker orders with one click across Zerodha Kite, Upstox, DhanHQ, OpenAlgo, and Alpaca.

### 4. 52-Feature Point-in-Time ML Pipeline &amp; Model Lab
- **Lakehouse &amp; Leakage Guard:** 1,004+ equities (2.24M daily bars) in Parquet/DuckDB with 52 strictly causal features, 20-day purged/embargoed walk-forward splits, and `+500%` future-shock zero-lookahead tests (`atol=1e-12`).
- **Governance &amp; Telemetry:** 4-family cross-examination (LightGBM, XGBoost, CatBoost, HistGB), stacked Triple-Barrier Meta-Labeler, Platt calibration curve, PSI drift monitoring, QLoRA LLM benchmark, Three-Book Live A/B Shadow Arena, filterable Prediction-vs-Outcome Ledger, and an amber 2-step **Review Promote** guard whenever a Shadow Challenger trails the live Champion.

### 5. Multi-Source Strategic News &amp; Grounded RAG Copilot
- Parallel multi-horizon news retrieval (recent + 12-month strategic trajectory), source-diversity capping (`<= 45%` per publisher when `>= 3` sources exist), **`All / Strategic / Market / Routine`** filter chips, collapsible routine compliance notices, and drag-and-drop **PDF report upload** indexed into Qdrant (`BAAI/bge-m3` + `bge-reranker-v2-m3`) for cited AI Q&amp;A.

---

## 11-Tab Dual-Mode Workspace

<details>
<summary><strong>Expand all 11 tabs (8 Investor + 3 Developer)</strong></summary>

| Group | Tab | Mode | Key Features |
|---|---|---|---|
| **Discover** | **Opportunities** | Investor + Dev | 5,069+ NSE &amp; US bulk scanner, A-Z searchable Sector dropdown with investor aliases, Watchlist filter, Market Regime strip, Red/Orange/Yellow AI Alert Sentinel |
| **Research** | **Trade Plan** | Investor + Dev | Conviction ring, Price Ladder, Interactive Capital Simulator, Executive Thesis vs. Risks, Regime-Weighted 9-Channel Grid, Research Drawer, Markdown/PDF Tearsheet export |
| **Research** | **News &amp; Filings** | Investor + Dev | Live streaming headlines with `All / Strategic / Market / Routine` filter chips, PDF report uploader, cited AI Q&amp;A Copilot |
| **Research** | **Compare Stocks** | Investor + Dev | 2 to 10 stock peer comparator, auto-competitor discovery, symmetrical score bars, expandable stock-by-stock pros/cons cards, metrics table |
| **Research** | **Price Chart** | Investor + Dev | TradingView `lightweight-charts` OHLCV + volume, 34 backend indicators, floating $3\times 3$ Markov Matrix HUD, Technical Snapshot, NSE Options PCR |
| **Execution** | **Strategy Tester** | Investor + Dev | 9 single-stock strategy rulebooks, Walk-Forward + Monte Carlo bands, Multi-Stock Regime-Routed Portfolio Simulator (HRP, Conformal Risk, INR/USD currency warning), NL Strategy Compiler |
| **Execution** | **Algo Bots** | Investor + Dev | Visual + AI Studio, 9-Agent Opportunity Funnel, Active Bot Cards (Holdings + Tracked Universe + live Settings), Child Slices &amp; TCA Scorecard, 6 HITL Broker Gateways |
| **Execution** | **Paper Portfolio** | Investor + Dev | Persistent PostgreSQL paper ledger, HITL order ticket, Concentration &amp; Stop/Target X-Ray, Basket Rebalancer, Behavioral Reflection insights, Emergency Kill Switch |
| **Quant &amp; Dev** | **AI Agents** | Developer | Symmetric `3x3` specialist toggle grid, per-agent latency &amp; RAG trace viewer, numbered recent run history |
| **Quant &amp; Dev** | **Quant Lab** | Developer | All 6 institutional quantitative sub-tabs (Markov/5-Pod, 360° Factor/Forensics, Alpha101, Black-Litterman/RMT/EVT, StatArb, GraphRAG Knowledge Base) |
| **Quant &amp; Dev** | **Model Lab** | Developer | Lakehouse telemetry, Champion vs. Challenger governance, Multi-Model Cross-Examination, Platt Calibration SVG, QLoRA benchmark, Three-Book Shadow Arena, filterable Prediction Ledger |

</details>

---

## API Surface &amp; Repo Structure

The FastAPI backend exposes **14 modular REST/SSE routers** under `/api/v1`:
`auth` · `health` (`/health`, `/health/deep`) · `market_data` · `features` · `derivatives` · `rag` · `research` · `agents` · `trading` · `algo` · `intelligence` · `backtesting` · `mlops` · `quant`

<details>
<summary><strong>Expand full repository directory tree</strong></summary>

```text
TradeAI/
├── .github/workflows/           # ci.yml, deploy-backend.yml (GHCR multi-arch + SSH), mlops-weekly.yml
├── backend/
│   ├── app/
│   │   ├── api/v1/              # 14 FastAPI REST + SSE routers
│   │   ├── ml/                  # 52-feature PIT engine, Parquet/DuckDB lakehouse, 4-family trainer, registry
│   │   ├── security/            # SSRF guard, SHA-256 model integrity checks, Redis rate limiter
│   │   └── services/
│   │       ├── agents/          # LangGraph 9-specialist committee + Coordinator + RiskManager
│   │       ├── algo/            # Strategy AST, NL compiler, 9-agent funnel, unified kernel, EMS, TCA, 24/7 scheduler
│   │       ├── backtesting/     # 9-strategy vector engine, regime router, walk-forward, portfolio simulator
│   │       ├── decision/        # Regime-adaptive dynamic-weight DecisionEngine
│   │       ├── intelligence/    # 5,069-stock Bulk Screener + 3-tier Sector Peer Intelligence
│   │       ├── llm/             # Cloud failover router (Groq -> OpenRouter -> Gemini) + local Ollama adapter
│   │       ├── market_data/     # Global Security Master (12,997+ tickers), OHLCV sanitizer & 34 indicators
│   │       ├── quant/           # Markov/HMM/Jump Brain, 5-Pod Factory, Barra, Alpha101, StatArb, NCO/CVaR, Almgren-Chriss
│   │       ├── rag/             # Qdrant hybrid search, BGE-M3, BGE-Reranker, GraphRAG, TA Playbook
│   │       ├── research/        # Multi-source strategic news providers, entity gate, 20Y XBRL forensics
│   │       └── trading/         # Persistent paper broker + HITL broker adapters (Kite, Upstox, DhanHQ, OpenAlgo, Alpaca)
│   └── tests/                   # 57 unit, contract, algo, zero-lookahead, RAG, and MLOps test files
├── frontend/
│   ├── app/                     # Next.js App Router workspace (Investor & Developer modes, Dark & Light themes)
│   ├── components/              # 29 modular UI components (AlgoDeskTab, TradePlanCard, CandlestickChart, QuantLabTab, ModelLabTab, etc.)
│   └── lib/                     # Typed API & Algo clients, sliding silent JWT refresh, SSE streaming, tearsheet exporter
├── docker/                      # API Dockerfile, Caddyfile, Ollama GPU init, Grafana Alloy, Prometheus & Grafana configs
├── automation/n8n/              # Scheduled monitoring & alert workflows
├── docker-compose.yml           # Full local dev stack (API, Postgres, Redis, Qdrant, Ollama, n8n + observability profile)
├── docker-compose.prod.yml      # Always-on cloud production stack (API, 24/7 algo-worker, Qdrant, Caddy/Cloudflared, Alloy, MLflow)
└── .env.prod.example            # Production environment & secret hygiene template
```

</details>

---

## Quickstart

### Prerequisites &amp; Hardware Note
- **Docker Desktop** (for local Postgres, Redis, Qdrant, and API) and **Node.js 22 to 24** (for the Next.js frontend).
- **LLM Inference:** Local `ollama` (`qwen3:8b`) benefits from an 8 GB+ NVIDIA GPU; in cloud mode (`LLM_PROVIDER=cloud`), TradeAI routes to **Groq -> OpenRouter -> Gemini Flash** with zero local GPU required (~0.3s TTFT).

### 1. Start the Local Backend Stack
```powershell
git clone https://github.com/MeetJain0170/TradeAI.git
cd TradeAI
docker compose up -d --build
```
Verify readiness:
```powershell
Invoke-WebRequest http://127.0.0.1:8000/api/v1/health
```

### 2. Start the Frontend (`http://localhost:3000`)
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:3000`**, create an account, search any NSE/BSE or US stock (e.g., `RELIANCE.NS`, `BEL.NS`, `NVDA`, `AAPL`), and click **Analyze with AI**.

### 3. Optional Local Observability (MLflow, Prometheus &amp; Grafana)
```powershell
docker compose --profile observability up -d
```
- **API Docs:** `http://127.0.0.1:8000/docs`
- **MLflow:** `http://127.0.0.1:5000` · **Prometheus:** `http://127.0.0.1:9090` · **Grafana:** `http://127.0.0.1:3001`

---

## Cloud Production &amp; CI/CD

TradeAI's production stack (`docker-compose.prod.yml`) runs 24/7 with **zero sleep** and **60-day sliding silent JWT refresh**:

1. Copy `.env.prod.example` to `.env.prod` (`chmod 600 .env.prod`) and fill in your **Neon Postgres** (`postgresql+asyncpg://...?ssl=require`), **Upstash Redis** (`rediss://...`), **Groq / OpenRouter / Gemini** keys, `JWT_SECRET_KEY`, `AUTOMATION_API_KEY`, and `CORS_ALLOWED_ORIGINS`.
2. Run database migrations and launch on your ARM64/AMD64 VM (Hetzner CAX21 or Oracle Cloud Always Free):
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.prod run --rm api /app/.venv/bin/alembic upgrade head
   docker compose -f docker-compose.prod.yml --env-file .env.prod --profile observability up -d
   ```
   *(Caddy automatically provisions HTTPS for `API_DOMAIN`; add `--profile tunnel` to use Cloudflare Tunnel instead.)*
3. Verify deep readiness (PostgreSQL, Redis, 24/7 `algo-worker` heartbeat, and active LLM chain):
   ```bash
   curl -s https://tradeai-api.duckdns.org/api/v1/health/deep
   ```
4. Deploy `frontend/` on **Vercel** with `NEXT_PUBLIC_API_URL=https://tradeai-api.duckdns.org`.

<details>
<summary><strong>Expand GitHub Actions CI/CD, Weekly MLOps &amp; Required Env Vars</strong></summary>

#### Automated Workflows (`.github/workflows/`)
- **`ci.yml`:** Backend `ruff`, `mypy`, and `pytest` (including `test_algo_platform.py`) + frontend `npm ci`, `npx tsc --noEmit`, and `npm run build`.
- **`deploy-backend.yml`:** Builds multi-arch (`linux/arm64,linux/amd64`) Docker images to GHCR, pulls via SSH on your VM, runs `alembic upgrade head`, performs a rolling `docker compose -f docker-compose.prod.yml up -d`, and asserts `/api/v1/health/deep`.
- **`mlops-weekly.yml`:** Runs every Sunday at `02:00 UTC` (plus manual trigger) to grade matured predictions, train a Shadow Challenger, inspect PSI drift, and alert Telegram (never blind-promotes).

#### Key Production Environment Variables (see `.env.prod.example`)
| Variable | Purpose | Required |
|---|---|---|
| `DATABASE_URL` | Neon Postgres async URL (`postgresql+asyncpg://...?ssl=require`) | **Yes** |
| `REDIS_URL` | Upstash TLS Redis URL (`rediss://...`) for cache, locks &amp; heartbeat | **Yes** |
| `JWT_SECRET_KEY` / `AUTOMATION_API_KEY` | 64-char random hex secrets for auth &amp; MLOps automation | **Yes** |
| `GROQ_API_KEY` / `OPENROUTER_API_KEY` / `GEMINI_API_KEY` | Cloud LLM failover chain (at least one for cloud mode) | **Yes (Cloud)** |
| `CORS_ALLOWED_ORIGINS` | Your Vercel frontend origin (`https://...vercel.app`) | **Yes** |
| `GRAFANA_CLOUD_*` / `SENTRY_DSN` / `TELEGRAM_*` | Prometheus remote write, error tracking, and HITL/MLOps alerts | Optional |

</details>

---

## Testing &amp; Security

- **57 Automated Test Suites (`backend/tests/`):** Covers RAG runtime contracts, evidence selection, zero-lookahead perturbation (`+500%` future shock), 5-Pod &amp; Markov math, Algo platform (compiler, kernel, EMS slicer, TCA, risk firewall), auth/JWT rotation, and market-data validation.
- **Security &amp; Execution Guardrails:**
  - Strict SSRF URL validation, SHA-256 model integrity verification, Redis-backed rate limiting, and defensive HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` on auth).
  - **Session Persistence:** 60-day sliding refresh rotation with transient-error preservation (never wipes tokens on offline blips or rolling deploys) and silent `visibilitychange` refresh.
  - **Human-in-the-Loop Broker Safety:** Live broker adapters never execute autonomous unconfirmed orders; every live intent is staged with SEBI White-Box checks for explicit 1-click user approval.

---

## Research Foundations

<details>
<summary><strong>Expand peer-reviewed literature &amp; institutional methodology credits</strong></summary>

- **Regime Switching &amp; Jump Models:** Hamilton (1989, *Econometrica*); Guidolin &amp; Timmermann (2007, *JFQA*); Kritzman et al. (2012, *FAJ*); Bemporad et al. (2018) &amp; Nystrup, Lindstrom &amp; Madsen (2020, *Statistical Jump Models*).
- **Systematic Alpha &amp; Factor Investing:** Grinold &amp; Kahn (*Active Portfolio Management*, $\text{IR} \approx \text{IC}\sqrt{\text{BR}}$); Moskowitz, Ooi &amp; Pedersen (2012, *Time Series Momentum*); Asness, Moskowitz &amp; Pedersen (2013, *Value &amp; Momentum Everywhere*); Asness, Frazzini &amp; Pedersen (2019, *QMJ*); Avellaneda &amp; Lee (2010, *PCA Stat-Arb*); Kakushadze (2016, *101 Formulaic Alphas*).
- **Financial Machine Learning &amp; Validation:** Lopez de Prado (*Advances in Financial Machine Learning*, Triple-Barrier, Meta-Labeling, Purged CPCV, HRP/NCO, Deflated Sharpe &amp; PBO, *Causal Factor Investing*); Gu, Kelly &amp; Xiu (2020, *RFS*); Kelly, Malamud &amp; Zhou (2024, *Journal of Finance*); Microsoft Research (`Qlib` &amp; `RD-Agent(Q)`).
- **Risk Budgeting &amp; Execution:** Robert Carver (*Systematic Trading*: Forecast Scaling, Vol Targeting &amp; Position Buffering); Almgren &amp; Chriss (2000, *Optimal Execution*); Kelly (1956) / Thorp (2006).

</details>

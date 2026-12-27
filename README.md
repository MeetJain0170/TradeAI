# TradeAI — AI Stock Research, Unbounded GraphRAG, Quantitative Finance & Paper Trading Platform

**TradeAI** is a full-stack, local-first stock research, quantitative analytics, and paper-trading platform built for global equities across **India (NSE & BSE)**, **United States (NYSE & NASDAQ)**, and **major international exchanges (London, Frankfurt, Paris, Amsterdam, Zurich, Tokyo, Hong Kong, Singapore, Toronto, Sydney, and Seoul)**.

Instead of relying on a single chatbot or a static list of tickers, TradeAI combines **a live global security master**, **an 8-agent AI research committee running privately on your GPU**, **unbounded long-document filing analysis & accounting forensics**, **an institutional quantitative finance engine**, **a regime-adaptive strategy & portfolio simulator**, **custom-trained machine learning models**, and **a persistent paper-trading desk** — all inside a clean dual-mode interface designed for both everyday investors and quantitative developers.

> **Disclaimer:** TradeAI is built for education, research, and paper trading with virtual money. It is not SEBI-registered or licensed financial advice and never places autonomous real-money trades.

---

## 1. How TradeAI Works (End-to-End Architecture)

```mermaid
flowchart TB
    classDef ui fill:#1f2937,stroke:#60a5fa,stroke-width:1.5px,color:#f3f4f6
    classDef api fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc
    classDef source fill:#18181b,stroke:#71717a,stroke-width:1.5px,color:#e4e4e7
    classDef ai fill:#1e1b4b,stroke:#a78bfa,stroke-width:1.5px,color:#f5f3ff
    classDef gate fill:#14532d,stroke:#4ade80,stroke-width:2px,color:#f0fdf4
    classDef db fill:#27272a,stroke:#a1a1aa,stroke-width:1.5px,color:#fafafa

    User["1. Dual-Mode Web App & Automation\nInvestor Mode · Developer & Quant Lab · n8n Workflows"]:::ui
    API["2. Hardened FastAPI Gateway\nJWT Auth · Rate Limiter · SSRF Firewall · SSE Streaming"]:::api

    User --> API

    Market["3A. Global Market Data & Security Master\nNSE + SEC EDGAR + OpenFIGI · Multi-Currency FX · NSE Depth"]:::source
    Docs["3B. Unbounded Filings, News & Forensics\nFull Annual Reports & 10-Ks · 20-Year XBRL · Live News Stream"]:::source
    Lake[("3C. Local Data Lakehouse & Vectors\nDuckDB Parquet · Qdrant Vectors · Bi-Temporal Knowledge Graph")]:::db

    API --> Market
    API --> Docs
    API --> Lake

    Agents["4A. 8-Agent AI Research Committee\nFinMem Memory · Bull vs Bear Debate · Local GPU LLM"]:::ai
    Quant["4B. Institutional Quantitative Engine\nBarra Factors · Alpha Mining · StatArb · Black-Litterman · RMT"]:::ai
    ML["4C. Machine Learning & Regime Engine\nRegime Router · Time-Series Ensemble · LightGBM Meta-Labeler"]:::ai

    Market --> Quant
    Docs --> Agents
    Lake --> ML

    Gate["5. Deterministic Safety & Validation Firewall\nDecision Engine · Risk Engine · Overfitting Tests · Human Confirmation"]:::gate

    Agents --> Gate
    Quant --> Gate
    ML --> Gate

    Store[("6. Persistent Storage & Monitoring\nPostgreSQL Paper OMS & Ledger · Redis Cache · MLflow & Grafana")]:::db
    Gate --> Store
```

---

## 2. Two Workspaces in One App (Investor Mode vs. Developer Mode)

You can toggle between **Investor Mode** and **Developer Mode** at any time from the sidebar so everyday users never get buried in math or backend logs, while engineers and quants get full institutional telemetry.

```mermaid
flowchart LR
    Toggle["Sidebar Mode Switch"] --> Investor["Investor Mode\n(Plain English · Zero Jargon)"]
    Toggle --> Dev["Developer & Quant Mode\n(Full Telemetry & Institutional Math)"]

    Investor --> I1["Opportunities\nGlobal Scanner & AI Alert Sentinel"]
    Investor --> I2["Trade Plan\nAction, Price Ladder, Health Badges & Quick Ticket"]
    Investor --> I3["News & Filings\nOne-by-One Live News Stream & Cited Copilot"]
    Investor --> I4["Compare Stocks\nPlain-English Winner & Runner-Up Narrative"]
    Investor --> I5["Strategy Tester\nAuto-Selected Best Strategy & Plain-English Builder"]
    Investor --> I6["Price Chart\nInteractive Candlesticks & 37+ Indicators"]
    Investor --> I7["Paper Portfolio\nVirtual Orders, Thematic Baskets & Risk X-Ray"]

    Dev --> D1["All 7 Investor Tabs\n(Expanded Raw Metrics & Traces)"]
    Dev --> D2["AI Agents Inspector\nNode Timeline, Latency Waterfall & Bull/Bear Debate"]
    Dev --> D3["Quant Lab Workstation\nBarra Factors, Alpha Miner, Black-Litterman, StatArb & KB"]
    Dev --> D4["Model Lab\nChampion/Challenger ML, Calibration, Drift & Attribution"]
```

---

## 3. Inside the 8-Agent AI Research Committee

When you click **Analyze with AI**, TradeAI does not just prompt a single language model. It launches **8 specialized analysts in parallel**, streams live progress over Server-Sent Events (SSE), and passes every recommendation through deterministic math-only safety gates.

```mermaid
flowchart LR
    Start["Select Any Global Stock\n(Instant Overview + Live News SSE)"] --> Specialists

    subgraph Specialists["Parallel Specialist Committee"]
        S1["Market Data\nPrice & Liquidity Integrity"]
        S2["Technicals\nTrend, ADX, RSI & Options PCR"]
        S3["Chart Patterns\nCandlesticks & TA Playbook"]
        S4["Price Outlook\nMulti-Model Forecast Ensemble"]
        S5["Fundamentals\nGrowth, Margins, Cash & Debt"]
        S6["News & Filings\nVerified Catalysts & Risk Flags"]
        S7["Sector & Macro\nFull Industry Rank & Macro Regime"]
        S8["Strategy Backtest\n9 Historical Strategies Checked"]
    end

    Specialists --> Mem["FinMem 3-Tier Memory\n(Short, Medium & Long-Term Decay)"]
    Mem --> Debate{"Borderline Conviction\nor High Disagreement?"}
    Debate -- "Yes" --> BB["Bull vs. Bear Debate\nAdversarial Rebuttal Round"]
    Debate -- "No (Fast Path)" --> Coord["Coordinator Agent\n7-Channel Plain-English Summary"]
    BB --> Coord
    Coord --> Gate["Deterministic Decision & Risk Gate\nATR Stop-Loss, Targets, Position Cap & Veto"]
```

- **Two-Tier Local GPU Routing:** Fast extraction and classification run on a lightweight local model while final synthesis runs on your primary local GPU model (with automatic circuit-breaking and queue-depth overflow protection so analyses never hang indefinitely).
- **Why the AI Cannot Hallucinate Unsafe Trades:** Every price target, stop-loss, reward-to-risk ratio, and position size is calculated by deterministic Python code (`DecisionEngine` and `RiskEngine`), which can downgrade or veto any bullish AI narrative to `HOLD` or `NO-TRADE` when evidence is weak or downside risk is asymmetric.
- **Closed-Loop Memory & Attribution:** After paper trades close or historical predictions mature, TradeAI grades the outcome and generates verbal critiques (*FinCon*-style) so each specialist's reliability weight adapts over time by market regime.

---

## 4. Unbounded Long-Document GraphRAG & 20-Year Accounting Forensics

Traditional finance apps truncate annual reports after a few pages and lose financial tables. TradeAI removes those ceilings completely:

```mermaid
flowchart LR
    Ingest["Full Regulatory Filings\n(SEC 10-K/10-Q · NSE Ind-AS Annual Reports · SEBI DRHPs)"] --> Parser["Zero-Page-Cap Layout Parser\nPreserves Tables, Unit Multipliers & Page Anchors"]

    Parser --> Tree["Hierarchical RAPTOR + PageIndex Tree\nDocument TOC -> Section Summaries -> Contextual Leaves"]
    Parser --> Diff["Lazy Prices YoY Redline Differ\nFlags New Litigation, Covenant & Risk-Factor Wording"]
    Parser --> KG["Bi-Temporal Supply-Chain Graph\nCustomers, Suppliers, Competitors & Macro Links\n(Strict As-Of Date Filter — Zero Look-Ahead)"]

    XBRL["20-Year XBRL & Multi-Cycle Statements"] --> Forensics["Deterministic Accounting Forensics\nPiotroski F-Score (0-9) · Beneish M-Score\nAltman Z-Score · Sloan Accruals · ROIC vs WACC EVA"]

    Tree --> Rank["Hybrid Vector + Lexical Retrieval\nLong-Context Cross-Encoder Reranking\n+ Information-Gain Stopping Rule"]
    KG --> Rank
    Diff --> Out["Cited Copilot Answers (#page=N Links)\n+ Plain-English Investor Health Badges"]
    Forensics --> Out
    Rank --> Out
```

- **Zero Arbitrary Page or Article Ceilings:** Ingests multi-hundred-page filings end-to-end with clickable `#page=N` section citations, uses long-context cross-encoder reranking to keep full financial tables intact, and stops retrieval by **marginal information gain** rather than arbitrary small integer caps.
- **Authoritative Primary Knowledge Base:** Directly connects to official regulatory, central bank, identifier, and academic factor sources (SEC EDGAR Submissions/CompanyFacts/Frames, NSE Corporate Filings & Shareholding/Pledging/SAST/PIT, BSE Announcements, SEBI, FRED, RBI DBIE, MOSPI, US Treasury, ECB, IMF, World Bank, OpenFIGI, GLEIF, Kenneth French, IIMA India Factors, Global Factor Data, Open Source Asset Pricing, AQR, Damodaran, and Qlib).

---

## 5. Institutional Quantitative Finance Engine (`Quant Lab`)

Built directly into TradeAI's backend and exposed through the Developer **Quant Lab** workstation (while surfacing plain-English takeaways in Investor Mode):

```mermaid
flowchart TB
    Uni["Universal Global Equity Universe\n(NSE · BSE · US · Europe · UK · Japan · HK · APAC · Multi-Currency FX)"] --> Signals

    subgraph Signals["Alpha, Factor & Spread Engines"]
        F1["Barra Structural Multi-Factor Model\nMKT · MOM · BAB · QMJ · Reversal · Size\nSystematic vs. Specific Alpha Variance"]
        F2["Formulaic & Evolutionary Alpha Mining\nWorldQuant 101 · Qlib 158 · AST-Safe Compiler\nEvolutionary AlphaAgent (Originality & Complexity Gates)"]
        F3["Statistical Arbitrage Scanner\nEngle-Granger ADF · Johansen VECM\nKalman Dynamic Beta · Ornstein-Uhlenbeck Half-Life"]
    end

    Signals --> Risk["Covariance Cleaning & Portfolio Construction\nMarchenko-Pastur RMT Denoising + Ledoit-Wolf Shrinkage\nBlack-Litterman (Fusing AI Agent Views) · NCO · HERC · Min-CVaR · EVT Tail Guard · Quarter-Kelly"]

    Risk --> Exec["Volatility, Market Impact & Overfitting Firewall\nGJR-GARCH · HAR-RV · Yang-Zhang Vol\nAlmgren-Chriss Square-Root Impact Trajectory\nCPCV · CSCV PBO · White's Reality Check · Hansen's SPA · Wasserstein Drift"]
```

- **Black-Litterman Agent-Quant Fusion:** Converts qualitative AI committee convictions and calibrated confidence bands directly into mathematical investor views $(P, Q, \Omega)$ anchored to an RMT-denoised equilibrium prior.
- **Turing-Safe Symbolic Alpha Compiler:** Parses custom mathematical factor expressions via Python's AST against a strict operator allowlist (`rank`, `zscore`, `ts_mean`, `ts_std`, `ts_delta`, `ts_rank`, `ts_corr`, `ts_decay`, `abs`, `log`, `sign`), blocking arbitrary code execution while evaluating `500 stocks × 500 days` (`250,000` cells) in **under 1 second**.
- **Realistic Market-Impact Execution:** Replaces flat slippage assumptions with the **Square-Root Market Impact Law** and **Almgren-Chriss** multi-slice execution scheduling, estimating realistic capacity limits for both liquid large-caps and mid/small-cap equities.

---

## 6. Regime-Adaptive Backtester, Model Lab & Paper Trading

### Regime-Adaptive Strategy Engine & Portfolio Simulator
- **5-State Market Regime Classifier:** Automatically identifies whether a stock is in `TRENDING_UP`, `TRENDING_DOWN`, `RANGE`, `HIGH_VOL_CHOP`, or `BREAKOUT_COIL` using ADX, Bollinger bandwidth, Hurst exponent, realized volatility, moving-average slope, and Kaufman Efficiency Ratio.
- **9 Built-In Historical Strategies + Plain-English Custom Builder:** Evaluates Trend Momentum, Donchian Turtle Breakout, RSI Swing, Bollinger Mean Reversion, SuperTrend + ADX, Bollinger Squeeze, Volume Breakout, MACD + 200-DMA, and VWAP Pullback — auto-opening on the regime-optimal strategy and supporting unbounded plain-English strategy rules.
- **Multi-Currency Portfolio Simulator:** Runs cross-border baskets across arbitrary lookback windows (up to multi-decade `max` history) with ATR volatility sizing, correlation caps, Conformal HRP allocation, realistic country-specific statutory fees, Walk-Forward out-of-sample validation, Deflated Sharpe Ratio, and 1,000-run Monte Carlo drawdown bands.

### Model Lab (Custom Machine Learning & Honest Report Card)
- **Local Columnar Lakehouse (`DuckDB` + `Parquet`):** Stores multi-year daily OHLCV history locally for fast feature generation and zero-look-ahead time-ordered training.
- **Cooperating LightGBM Models:** Trains an **Alpha Ranker** (relative 20-day outperformance score) alongside a **Triple-Barrier Calibrated Meta-Labeler** (honest win probability before stop-loss).
- **Champion vs. Challenger Governance:** Saves every model version permanently, runs live shadow scoring on new Challengers, monitors **Population Stability Index (PSI) Feature Drift**, grades past predictions against real market outcomes in PostgreSQL, and supports zero-downtime atomic promotion.

### Paper Portfolio, Thematic Baskets & Human-in-the-Loop (HITL) Broker Staging
- **Persistent Virtual Desk:** Tracks cash, live-marked positions, P&L, stop-loss/target proximity alerts, Portfolio Risk X-Ray (sector & currency diversification), and an immutable event-sourced audit log.
- **Unbounded Thematic & Direct-Indexing Baskets:** Preview target-vs-current share diffs across arbitrarily sized custom or preset baskets with market-session guards and a one-click **Emergency Kill Switch**.
- **Human-in-the-Loop Broker Adapters:** Includes staging adapters (`Zerodha Kite`, `Upstox`, `Alpaca`) and n8n interactive approval workflows — every staged bracket order strictly requires explicit human confirmation.

---

## 7. Security & Trust Architecture

- **SSRF Outbound Firewall:** Every external article/URL fetch is screened against private LAN ranges, loopback addresses, cloud metadata endpoints, and internal Docker service hostnames.
- **Path-Safe & Integrity-Checked Model Registry:** Enforces strict version-ID regexes, canonical path containment, and optional SHA-256 verification before loading model bundles.
- **Defense-in-Depth API & Frontend:** Timing-safe automation keys, Redis sliding-window rate limiting on compute and search endpoints, AST-only formula evaluation, loopback-only (`127.0.0.1`) bindings for all internal databases/services in Docker, and strict production CSP + HSTS headers in Next.js.

---

## 8. Technology Stack at a Glance

| Layer | Technologies | Plain-English Role |
|---|---|---|
| **Frontend** | Next.js, React, TypeScript, Tailwind CSS, TradingView Lightweight Charts, Lenis | Dual Investor/Developer workspace, OKLCH dark & light themes, lazy-loaded tabs, interactive charts |
| **API & Streaming** | FastAPI, Uvicorn, Pydantic, Server-Sent Events (SSE), NDJSON | High-speed async API, real-time news & agent streams, auth, rate limiting |
| **Quant & ML** | NumPy, Pandas, SciPy, scikit-learn, LightGBM, XGBoost, CatBoost, DuckDB, PyArrow | Factor models, alpha mining, StatArb, Black-Litterman, RMT, GARCH/HAR-RV, Lakehouse ML |
| **AI Agents & RAG** | LangGraph, LangChain, Ollama (`Qwen3`), Qdrant, `BAAI/bge-m3`, `bge-reranker-v2-m3` | 8-agent committee, local GPU inference, hybrid vector search, long-context reranking |
| **Data & Persistence** | PostgreSQL, SQLAlchemy, Alembic, Redis | User accounts, watchlists, paper OMS, audit trail, prediction ledger, distributed caching |
| **Automation & Ops** | n8n, Docker Compose, MLflow, Prometheus, Grafana | Scheduled cache warming, HITL alerts, reproducible containers, experiment & latency dashboards |

---

## 9. Verified Benchmarks & Tests

| Check | Result | Key Metrics |
|---|---|---|
| **Core & Quant Unit Suite (`pytest`)** | **100% Passing** | Full coverage across RAG runtime, research signals, regime router, scaling stores, SSRF firewall, 160-page RAPTOR recall, StatArb, RMT, Black-Litterman, and Almgren-Chriss |
| **500 Equities × 500 Days (`250,000` cells)** | **`0.78s`** | Vectorized WorldQuant/Qlib alpha computation + 500×500 Marchenko-Pastur RMT denoising |
| **Live Global Security Master** | **`12,997+` equities** | Official NSE (`2,663+` with ISINs) + SEC EDGAR (`10,314+` with CIKs) + on-demand OpenFIGI global resolution |
| **Frontend Typecheck & Production Build** | **`0` errors** | Lean root bundle via lazy-loaded dynamic tab code-splitting |

---

## 10. Quickstart

### Prerequisites
- **Docker Desktop** (NVIDIA GPU recommended for fast local Ollama inference)
- **Node.js & npm** (for running the Next.js frontend)
- **Python & `uv`** (optional, for running local tests or scripts outside Docker)

### 1. Start the Backend & Core Services
```powershell
Copy-Item .env.docker .env
docker compose up -d --build
```

### 2. Apply Database Migrations
```powershell
docker compose exec api /app/.venv/bin/alembic upgrade head
```

### 3. Start the Frontend
```powershell
cd frontend
npm install
npm run dev
```

### Optional: Start Observability Dashboards (MLflow + Prometheus + Grafana)
```powershell
docker compose --profile observability up -d
```

### Local Service URLs

| Service | URL | Purpose |
|---|---|---|
| **TradeAI Web App** | http://localhost:3000 | Investor Mode & Developer / Quant Lab workspace |
| **FastAPI & Swagger Docs** | http://localhost:8000/docs | Interactive API explorer |
| **n8n Automation** | http://127.0.0.1:5678 | HITL approvals & nightly cache-warming workflows |
| **Qdrant Dashboard** | http://127.0.0.1:6333/dashboard | Vector store & quantized index browser |
| **Ollama Local LLM** | http://127.0.0.1:11434 | Local GPU inference engine |
| **MLflow / Grafana** *(observability profile)* | http://127.0.0.1:5000 / http://127.0.0.1:3001 | Experiment tracking & system dashboards |

---

## 11. Active API Modules

| Route Group | What It Powers |
|---|---|
| `auth` | User registration, JWT login/refresh, RBAC profile |
| `market-data` | Live quotes, streaming NDJSON batch quotes, global Ticker/ISIN/CIK/OpenFIGI search, OHLCV history, options |
| `quant` | 360° Factor/Forensics/Vol/Execution tearsheets, Alpha101/AlphaAgent mining, Black-Litterman/RMT/CVaR/EVT optimization, StatArb cointegration scanner, unbounded RAPTOR filing forensics, Master Knowledge Base |
| `agents` | 8-agent committee jobs with real-time SSE streaming, Bull/Bear debate, FinMem memory, and run history |
| `research` | Multi-horizon Trade Plans, instant quick-brief, live one-by-one news SSE, 20-year fundamentals, multi-model forecasts |
| `rag` | Unbounded filing ingestion, contextual chunking, long-context reranking, cited Stock Copilot Q&A |
| `backtesting` | 9-strategy simulator, regime router + Walk-Forward OOS, multi-currency portfolio simulator, plain-English Strategy DSL |
| `trading` | Persistent Paper OMS, HITL broker staging, unbounded thematic baskets, Portfolio X-Ray, Kill Switch, event-sourced audit trail |
| `intelligence` | Global market mood, opportunity scanner, full-cohort sector peer rankings, narrative comparison, AI Alert Sentinel |
| `features` & `derivatives` | 37+ technical indicators, Put/Call ratio, IV regime, OI support/resistance |
| `mlops` | Lakehouse ingestion, Champion/Challenger LightGBM training & promotion, outcome grading, PSI drift, trade attribution |

---

## 12. Repository Structure

```text
TradeAI/
├── automation/n8n/workflows/        # HITL approvals, nightly cache warmer & scheduled research flows
├── backend/
│   ├── alembic/                     # PostgreSQL schema migrations
│   ├── app/
│   │   ├── api/                     # FastAPI route modules & auth/rate-limit dependencies
│   │   ├── domain/                  # Database models & Pydantic schemas
│   │   ├── infrastructure/          # PostgreSQL, Redis job store & sliding-window rate limiter
│   │   ├── ml/                      # DuckDB Lakehouse, LightGBM trainer, path-safe registry, drift & QLoRA
│   │   ├── security/                # JWT, RBAC & SSRF outbound URL firewall
│   │   └── services/
│   │       ├── agents/              # 8 specialists, FinMem memory, conditional debate & 2-tier LLM router
│   │       ├── backtesting/         # Regime router, Walk-Forward, Portfolio engine, Conformal HRP & DSL
│   │       ├── forecasting/         # Statistical, ML & foundation time-series forecast ensemble
│   │       ├── intelligence/        # Global scanner, full-cohort sector peers, Compare & Alert Sentinel
│   │       ├── market_data/         # Universal Security Master (NSE/SEC/OpenFIGI), FX & NSE depth
│   │       ├── mlops/               # Prediction ledger & closed-loop trade attribution
│   │       ├── quant/               # Barra factors, Alpha mining, StatArb, BL/RMT/EVT, Almgren-Chriss & CPCV/SPA
│   │       ├── rag/                 # Unbounded RAPTOR GraphRAG, Bi-Temporal KG, BGE reranker & quantized Qdrant
│   │       ├── research/            # 20-year XBRL forensics, persistent corpus & live news SSE
│   │       └── trading/             # Paper OMS, HITL broker adapters, baskets & market-hour guards
│   └── tests/                       # Unit, security, scale & database integration tests
├── docker/                          # Production API Dockerfile, Ollama GPU init & observability configs
└── frontend/
    ├── DESIGN.md                    # OKLCH dual-theme design tokens & UX guidelines
    ├── app/                         # Next.js App Router workspace & global theme styles
    ├── components/                  # Investor & Developer/Quant Lab UI components
    └── lib/                         # Typed API client, SSE streams, mode toggle, watchlists & tearsheet export
```

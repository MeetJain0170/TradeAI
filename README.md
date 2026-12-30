# TradeAI: Institutional AI Equity Research, Algorithmic Trading & Quant Platform

> **Educational quantitative equity research, multi-agent RAG intelligence, 24/7 algorithmic strategy desk, and persistent paper-trading workstation for India (NSE/BSE) and Global (NYSE/NASDAQ) markets.**
> *Not SEBI-registered investment advice. Live broker integrations strictly enforce Human-in-the-Loop (HITL) approval.*

TradeAI unifies **four institutional disciplines into one platform**:
1. **9-Channel AI Analyst Committee:** Technicals, Chart Patterns, Fundamentals, Multi-Source Strategic News & Filings, Price Forecast Ensemble, Sector & Macro, Competitor Standing, Historical Strategy Backtesting, and Hedge Fund Quant.
2. **Institutional Hedge Fund Quant Engine:** Observable $3\times 3$ Markov Transition Matrix, Strictly Causal Forward-Only Gaussian HMM, Nystrup-Bemporad Statistical Jump Model, 5-Pod Robert Carver Strategy Factory, Millennium Drawdown Risk Leash, Almgren-Chriss Execution Impact, and a 52-Feature Point-in-Time ML Pipeline.
3. **Algorithmic Trading Desk (Algo Bots):** Visual Lego-block + plain-English Strategy Studio, Opportunities -> 9-Agent AI Discovery Funnel, unified 1:1 backtest/live kernel, TWAP/VWAP/Smart-Limit child order slicing, post-trade TCA scorecard, CUSUM drift detection, 24/7 market-hours worker daemon, and SEBI White-Box HITL broker staging (Zerodha Kite, Upstox, DhanHQ, OpenAlgo, Alpaca).
4. **Dual-Mode, Dual-Theme Workspace:** **Investor Mode** (8 calm, zero-jargon workspaces) and **Developer / Quant Desk Mode** (adds Quant Lab, AI Agents, and Model Lab), styled in **Obsidian & Champagne Gold Dark Mode** and **Royal Sovereign Light Mode** with universal `⌘K` Quick Commands.

---

## How TradeAI Works in 60 Seconds

Pick any stock (from **12,997+ globally indexed equities** and **5,069 liquid NSE & US stocks** scanned live) and click **Analyze with AI**. TradeAI runs **AI Agents + Backtests + Hedge Fund Quant Models + Deterministic Risk Engine** in one unified pipeline:

```mermaid
flowchart TB
    U["Select Any Stock (NSE / BSE / NYSE / NASDAQ)"] --> QB["Instant Quick-Brief (< 2s)<br/>Overview + Streaming Multi-Source News"]
    U --> AI["Click 'Analyze with AI'"]

    AI --> CTX["Unified Context Gathering<br/>OHLCV + 34 Indicators + 20Y XBRL Forensics + Multi-Horizon News & Filings"]

    subgraph COM["9-Channel Specialist Committee (Runs in Parallel)"]
        A1["1. Technicals<br/>Trend, MAs, ADX, RSI, F&O"]
        A2["2. Chart Patterns<br/>Candlesticks + TA Playbook RAG"]
        A3["3. Fundamentals<br/>Growth, ROE, Margins, Valuation"]
        A4["4. News & Filings<br/>Multi-Source + 12M Strategic Filter"]
        A5["5. Price Outlook<br/>ETS, Ridge, Vol & GBDT Ensemble"]
        A6["6. Sector & Macro<br/>NIFTY/S&P, VIX, FX, Yields"]
        A7["7. Competitor Standing<br/>Live Rank & Alpha vs Sector Rivals"]
        A8["8. Strategy Backtest<br/>2Y Cost-Aware 9-Strategy Edge"]
        A9["9. Hedge Fund Quant<br/>Markov 3x3 + HMM + Jump + 5-Pod"]
    end

    CTX --> COM
    COM --> DE["Regime-Adaptive Decision Engine<br/>Dynamic Non-Biased Weights per Market State"]
    DE --> RE["Deterministic Risk Engine<br/>ATR Stops, Targets & Position Size Cap"]
    RE --> TP["Consumer 'Worth Trading Into?' Trade Plan<br/>+ Interactive Capital Simulator & Price Ladder<br/>+ Auto-Loaded Competitor Comparison & Markov Chart HUD"]
```

---

## 1. The 9-Channel AI, Backtest & Quant Committee

Every channel answers a specific question, and **no single parameter can dominate or bias the final verdict**:

| # | Channel | What It Evaluates | Plain-English Role |
|---|---|---|---|
| **1** | **Technicals** | Moving averages (`EMA20/50`, `SMA200`), `ADX14`, `RSI14`, support/resistance levels, options PCR/IV | Is price momentum actually on your side? |
| **2** | **Chart Patterns** | 1-, 2-, and 3-bar candlesticks (Engulfing, Hammer, Morning Star, Inside Bar/VCP), Bollinger/Keltner squeeze, TA Playbook RAG | Are chart structures confirming entry or warning of reversal? |
| **3** | **Fundamentals** | Revenue growth, operating margins, ROE, debt/equity, FCF, valuation multiples, plus Piotroski F, Beneish M & Altman Z forensics | Is the underlying business actually healthy and growing? |
| **4** | **News & Filings** | Independent journalism (`CNBC TV18`, `Livemint`, `Moneycontrol`, `Business Standard`, `Reuters`, `Google News 1Y Strategic`) + official NSE/BSE/SEC filings with routine compliance noise filtered out | Are real strategic catalysts (orders, M&A, capex, expansion) happening over the past 12 months? |
| **5** | **Price Outlook** | Multi-model statistical & ML forecast consensus (ETS, Ridge, Volatility, LightGBM) with agreement check | What is the statistically calibrated expected return range? |
| **6** | **Sector & Macro** | Home benchmark trend (`NIFTY 50` / `S&P 500`), India/US VIX volatility regime, FX tailwinds (`USD/INR`), US 10Y yields, 60-day relative strength | Is the macro tide helping or hurting this sector? |
| **7** | **Competitor Standing** | Ranks the stock live against 10 to 80 same-sector peers (20D/60D alpha, industry percentile, top rival) and auto-populates **Compare Stocks** | Is this company actually beating its direct rivals? |
| **8** | **Strategy Backtest** | Runs a 2-year cost-aware backtest across 9 systematic strategies (Donchian Turtle, Mean Reversion, SuperTrend, VWAP Pullback, RSI Swing, etc.) | Have systematic trading rules historically made money on this stock? |
| **9** | **Hedge Fund Quant** | Observable $3\times 3$ Markov Matrix, Causal Forward-HMM, Nystrup-Bemporad Statistical Jump Model, and 5-Pod Robert Carver Factory | What are the mathematical next-day regime odds and multi-pod institutional conviction? |

---

## 2. Regime-Adaptive Dynamic Weighting (Zero Single-Parameter Bias)

Rigid static weights cause trend indicators to whipsaw in sideways markets and let thin 1-source news override strong fundamentals. TradeAI's **Decision Engine** (`backend/app/services/decision/engine.py`) dynamically adapts weights to both the active market regime and each channel's statistical reliability:

```mermaid
flowchart LR
    R["Detect Live Regime<br/>(Markov/Jump + ADX + VIX)"] --> T["TRENDING Market<br/>Boost: Quant, Technicals, Backtest, Peers<br/>Reduce: Short-Term Chart Reversal Noise"]
    R --> G["RANGE / SIDEWAYS Market<br/>Boost: Fundamentals, Chart Levels, News, Backtest<br/>Reduce: Trend-Chasing Indicators"]
    R --> C["HIGH-VOL CHOP / SHIFT<br/>Boost: Quant Risk, Fundamentals, Macro<br/>Reduce: Fragile Forecasts & Chart Patterns"]

    T --> D["Reliability Dampening<br/>Low-Agreement Forecast (x0.55)<br/>Single-Source News (x0.55)<br/>Negative-Sharpe Backtest (x0.65)<br/>Low-Confidence Guess (<45% scaled down)"]
    G --> D
    C --> D
    D --> N["Normalize to 100% (No Channel > 24%)<br/>Transparent Weight % Shown on Every Card"]
```

- Every channel card on **Trade Plan** shows its exact live weight (`% wt`) and a plain-English **Regime Weighting Note**.
- **Safety Gate:** A `BUY` verdict is automatically blocked if price levels are missing, risk limits fail, or bearish specialists outnumber bullish specialists.

---

## 3. Algorithmic Trading Desk (24/7 Bots, EMS Slicing & HITL Brokers)

TradeAI includes an end-to-end algorithmic trading platform with **1:1 parity** between backtesting and live paper execution:

```mermaid
flowchart LR
    P["Plain-English Prompt or<br/>Visual Lego Blocks"] --> FUN["Opportunities -> Top N -> 9 AI Agents<br/>Prompt-Matched Stock Funnel"]
    FUN --> AST["Editable Strategy AST<br/>Universe · Timeframe · IF Rules · EMS · Risk Stops"]
    AST --> BT["1:1 Parity Backtester<br/>Equity Curve · Sharpe · Max DD · Slicing Savings"]
    BT -->|"Deploy Bot"| SCHED["24/7 Market-Hours Algo Worker<br/>NSE (09:15-15:30 IST) · US (09:30-16:00 ET)<br/>Redis Distributed Lock + Heartbeat"]
    SCHED --> NET["Cross-Bot Internal Netting<br/>+ Pre-Trade Risk Firewall & CUSUM Drift"]
    NET --> EMS["EMS Child Order Slicer<br/>VWAP · TWAP · Smart Limit · Instant<br/>Post-Trade TCA Implementation Shortfall"]
    EMS -->|"Paper Route"| PAPER["Persistent Neon Postgres Paper Ledger<br/>Open Holdings · Tracked Universe · Live Settings"]
    EMS -->|"Live Broker Route"| HITL["SEBI White-Box HITL Approval Queue<br/>Kite · Upstox · DhanHQ · OpenAlgo · Alpaca<br/>1-Click Human Confirmation + Telegram Alert"]
```

- **AI Screen & Vet Top Picks:** Scans the global Opportunities universe, filters to your prompt's sector/theme, vets the top candidates across all 9 specialist AI agents, and loads qualifying winners directly into Block 1 of your bot.
- **Live Bot Controls:** Inspect every bot's **Open Holdings** (qty, avg entry, live mark, unrealized P&L `%`) and **Tracked Universe** chips, edit budget/risk/slicing live via **Settings** (`PATCH /api/v1/algo/bots/{bot_id}`), or trigger 2-step confirmed **Kill-Switch** / **Delete**.

---

## 4. Institutional Hedge Fund Quant Engine

Grounded in peer-reviewed quantitative finance literature (Hamilton 1989, Grinold & Kahn 1994, Almgren & Chriss 2000, Avellaneda & Lee 2010, Moskowitz-Ooi-Pedersen 2012, Lopez de Prado 2018, Nystrup & Bemporad 2020, and Robert Carver's *Systematic Trading*):

### A. Multi-Regime Quantitative Brain (`markov_regime.py`)
1. **Volatility-Normalized Observable $3\times 3$ Markov Matrix:** Labels daily states (`BULL`, `SIDEWAYS`, `BEAR`) using volatility-scaled 20-day Z-scores ($z_{20} = r_{20} / (\sigma_{20}\sqrt{20})$) alongside classic $\pm 5\%$ thresholds.
2. **Chapman-Kolmogorov Powers & Equilibrium:** Computes transition matrices for **1D ($P^1$)**, **5D ($P^5$)**, **10D ($P^{10}$)**, **20D ($P^{20}$)**, regime **Half-Life** ($\ln 0.5 / \ln|\lambda_2|$), diagonal **Stickiness**, and stationary equilibrium **$\pi$**.
3. **Strictly Causal Forward-Only Gaussian HMM ($\alpha_t$):** Infers hidden Bull/Sideways/Bear posteriors with zero backward smoothing (zero look-ahead bias).
4. **Nystrup-Bemporad Statistical Jump Model (SJM):** Penalizes noisy regime flips ($\lambda = 2.5$) to eliminate single-day whipsaws.
5. **Native Chart HUD & Pine Script Export:** Floats over TradeAI's Price Chart with one-click **Copy TradingView Pine Script** inside Quant Lab.

### B. 5-Pod Institutional Strategy Factory & Central Risk (`pod_engine.py`)

| Alpha Pod | Institutional Inspiration | Signal Logic |
|---|---|---|
| **Pod 1: TSMOM** | Man AHL / Moskowitz-Ooi-Pedersen (2012) | Multi-horizon (`20/60/120d`) EWMA vol-scaled trend gated by the Statistical Jump Model |
| **Pod 2: Stat-Arb** | Renaissance / Avellaneda-Lee (2010) | Ornstein-Uhlenbeck residual mean reversion active in Sideways/Range regimes |
| **Pod 3: Markov + HMM** | Hamilton (1989) | Strictly causal walk-forward $P(\text{Bull}_{t+1}) - P(\text{Bear}_{t+1})$ confirmed by Forward-HMM |
| **Pod 4: QVM Factor** | AQR / Asness-Frazzini-Pedersen (2019) | Risk-adjusted intermediate momentum (`6-1M / 12-1M`) + live ROE, margin & P/E quality overlay |
| **Pod 5: PEAD & Flow** | Post-Earnings Announcement Drift | Volume-confirmed institutional accumulation shock (`vol >= 1.8x`) with exponential drift decay |

- **Robert Carver Forecast Scaling (`-20` to `+20`) & 15% Position Buffering** + **Inverse-Vol Risk Parity + IDM** + **Millennium Drawdown Risk Leash** (`-3%` / `-5%` / `-7%`) + **Almgren-Chriss Square-Root Market Impact**.

### C. Quant Lab Workstation (6 Interactive Sub-Tabs)
1. **Markov & 5-Pod Hedge Fund Lab:** Matrix heatmaps, horizon convergence, walk-forward OOS regime test, 5-pod table, Almgren-Chriss costs.
2. **360° Factor & Forensics:** Barra structural factor decomposition, Piotroski F / Beneish M / Altman Z / ROIC-WACC EVA, GJR-GARCH / HAR-RV / Yang-Zhang volatility, CPCV OOS Sharpe, Wasserstein drift, and optimal execution slice trajectory.
3. **Alpha101 & LLM AlphaAgent:** Vectorized WorldQuant Alpha101 + Qlib Alpha158 leaderboard plus AST-safe evolutionary symbolic alpha mining with crowding penalties.
4. **Black-Litterman, RMT & Tail Risk:** Marchenko-Pastur eigenvalue denoising, Black-Litterman AI view fusion, NCO / HERC / Min-CVaR weights, EVT GPD 99% daily Expected Shortfall, and CSCV PBO / Hansen SPA overfitting firewall.
5. **StatArb & Cointegration:** Johansen trace/max-eigen tests, Engle-Granger ADF, Kalman dynamic hedge ratio ($\beta_t$), live Z-score, and Ornstein-Uhlenbeck half-life signals.
6. **GraphRAG & Knowledge Base:** Bi-temporal supply-chain contagion graph, 12,987+ indexed security master, and authoritative regulatory/macro/academic reference directory.

---

## 5. 52-Feature Point-in-Time ML Pipeline & Model Lab

```mermaid
flowchart LR
    LH["Parquet + DuckDB Lakehouse<br/>(1,004+ Equities · 2.24M Daily Bars)"] --> FE["52 Strictly Causal PIT Features<br/>34 Technical/Vol/CS + 10 Markov/HMM/Jump + 8 Microstructure"]
    FE --> CV["Purged & Embargoed Splits<br/>(20-Day Embargo · Zero Leakage)"]
    CV --> M["4-Family Cross-Examination<br/>LightGBM · XGBoost · CatBoost · HistGB"]
    M --> ML["Stacked Triple-Barrier Meta-Labeler<br/>Calibrated P(Target before Stop Net of 50 bps)"]
    ML --> GATE["Strict Champion / Challenger Gate<br/>(Platt Calibration · PSI Drift · Three-Book Shadow Arena)"]
```

- **Zero-Lookahead Verification:** Perturbation tests shock the final 60 days by `+500%` and assert that all prior Markov, Forward-HMM, Jump Model, and PIT features stay bit-for-bit identical (`atol=1e-12`).
- **Promotion Governance:** **Model Lab** compares Live Champion vs. Shadow Challenger side-by-side, flags when Challenger trails Champion on OOS Rank-IC / Brier with an amber 2-step **Review Promote** warning, tracks **PSI Feature Drift**, runs a **Three-Book Live A/B Shadow Arena** (Quant-ML vs. R:R Rules vs. Full 9-Agent Committee), and logs every live prediction in the filterable **Ground-Truth Prediction-vs-Outcome Ledger**.

---

## 6. Multi-Source Strategic News & RAG Intelligence

- **Parallel Multi-Horizon Retrieval:** Queries both recent news and a **12-month strategic trajectory window** (`expansion`, `acquisition`, `capex`, `order book`, `contract`, `guidance`, `results`) across independent publishers (`CNBC TV18`, `Livemint`, `Moneycontrol`, `Business Standard`, `Economic Times`, `Reuters`) alongside official NSE/BSE/SEC filings.
- **Strategic Materiality Filter & Chips:** Filter live headlines by **`All / Strategic / Market / Routine`**, promote high-value catalysts (`M&A`, `Order Win`, `Expansion`, `Financials`), and collapse routine compliance boilerplate.
- **PDF Upload & RAG Copilot:** Upload Annual Reports, Investor Presentations, or Con-Call Transcripts directly in **News & Filings** to index into Qdrant (`BAAI/bge-m3` + `bge-reranker-v2-m3`) and query with grounded citations.

---

## 7. Complete 11-Tab Dual-Mode Frontend

| Group | Tab | Mode | Highlights |
|---|---|---|---|
| **Discover** | **Opportunities** | Investor + Dev | 5,069+ NSE & US bulk scanner, A-Z searchable Sector dropdown with investor aliases, Watchlist filter, Market Regime strip, and Red/Orange/Yellow AI Alert Sentinel |
| **Research** | **Trade Plan** | Investor + Dev | Conviction ring, Price Ladder, Interactive Capital Simulator, Executive Thesis vs. Risks, Regime-Weighted 9-Channel Grid, Research Drawer, Markdown/PDF Tearsheet export |
| **Research** | **News & Filings** | Investor + Dev | Live streaming headlines with `All / Strategic / Market / Routine` filter chips, PDF report uploader, and cited AI Q&A Copilot |
| **Research** | **Compare Stocks** | Investor + Dev | 2 to 10 stock peer comparator, auto-competitor discovery, symmetrical score bars, expandable stock-by-stock pros/cons cards, and full comparison table |
| **Research** | **Price Chart** | Investor + Dev | TradingView `lightweight-charts` candlesticks + volume, 34 backend indicators, floating $3\times 3$ Markov Matrix HUD, Technical Snapshot, and NSE Options PCR |
| **Execution** | **Strategy Tester** | Investor + Dev | 9 single-stock strategy rulebooks, Walk-Forward + Monte Carlo bands, Multi-Stock Regime-Routed Portfolio Simulator (HRP weights, Conformal Risk, INR/USD mixed-currency guard), and NL Strategy Compiler |
| **Execution** | **Algo Bots** | Investor + Dev | Visual + AI Studio, Opportunities -> 9-Agent Funnel, Active Bot Cards (Open Holdings + Tracked Universe + live Settings modal), Child Slices & TCA Scorecard, and 6 HITL Broker Gateways |
| **Execution** | **Paper Portfolio** | Investor + Dev | Persistent PostgreSQL paper ledger, HITL order ticket, Concentration & Stop/Target X-Ray, Basket Rebalancer, Behavioral Reflection insights, and Emergency Kill Switch |
| **Quant & Dev** | **AI Agents** | Developer | Symmetric `3x3` specialist toggle grid, per-agent latency & RAG trace viewer, and numbered recent run history |
| **Quant & Dev** | **Quant Lab** | Developer | All 6 institutional quantitative sub-tabs (Markov/5-Pod, 360° Factor/Forensics, Alpha101/AlphaAgent, Black-Litterman/RMT/EVT, StatArb, GraphRAG Knowledge Base) |
| **Quant & Dev** | **Model Lab** | Developer | Lakehouse telemetry, Champion vs. Challenger governance, Multi-Model Cross-Examination, Platt Calibration SVG, QLoRA LLM benchmark, Three-Book Shadow Arena, and filterable Prediction Ledger |

---

## 8. Always-On Cloud Production Architecture, CI/CD & MLOps

TradeAI is engineered to run **24/7 with zero sleep and zero forced logouts on inactivity**:

```mermaid
flowchart TB
    User["Investor / Trader Browser<br/>60-Day Sliding Silent JWT Refresh"] -->|"HTTPS · Anycast Edge"| Vercel["Vercel (Next.js Frontend)<br/>Global CDN · PR Previews · Instant Rollback"]
    Vercel -->|"HTTPS / SSE"| Ingress["Caddy Auto-HTTPS (tradeai-api.duckdns.org)<br/>or Cloudflare Tunnel (Zero Open Ports)"]
    Ingress --> VM

    subgraph VM["24/7 ARM64 / AMD64 Cloud VM (Hetzner CAX21 or Oracle Cloud Always Free)"]
        API["FastAPI API (Uvicorn, 2 workers)<br/>BGE-M3 + LightGBM + Quant Kernel + /api/v1/health/deep"]
        Worker["24/7 Algo Bot Scheduler Daemon<br/>Market-Hours Loop · Redis Lock · Heartbeat"]
        Qdrant["Qdrant Vector DB (Localhost)<br/>Zero Suspension · <1ms RAG"]
        Alloy["Grafana Alloy Collector<br/>Scrapes /metrics every 30s"]
        MLflow["MLflow Tracking Server"]
    end

    API & Worker -->|"TLS · asyncpg"| Neon["Neon Postgres<br/>Never Pauses Account-Wide"]
    API & Worker -->|"TLS · rediss://"| Upstash["Upstash Redis<br/>Never Sleeps · Distributed Lock & Cache"]
    API -->|"AsyncOpenAI · ~0.3s TTFT"| LLM["Cloud LLM Failover Router<br/>Groq Primary -> OpenRouter -> Gemini Flash (-> Ollama Local)"]
    Alloy -->|"Remote Write"| Grafana["Grafana Cloud<br/>Metrics, Logs & PSI Drift Alerts"]
    Vercel & API --> Sentry["Sentry<br/>Frontend & Backend Error Tracking"]
    Uptime["Better Stack / UptimeRobot<br/>3-5 min /api/v1/health/deep + Telegram Alerts"] --> Ingress
```

### Automated DevOps & MLOps Workflows (`.github/workflows/`)
- **`ci.yml`:** Runs backend `ruff`, `mypy`, and `pytest` (including `test_algo_platform.py`) + frontend `npm ci`, `npx tsc --noEmit`, and `npm run build` on every push and PR.
- **`deploy-backend.yml`:** Builds multi-arch (`linux/arm64,linux/amd64`) Docker images to GHCR (`ghcr.io/meetjain0170/tradeai-api:latest`), pulls on the production VM via SSH, runs `alembic upgrade head`, performs a zero-downtime `docker compose -f docker-compose.prod.yml up -d`, and validates `/api/v1/health/deep`.
- **`mlops-weekly.yml`:** Runs every Sunday at `02:00 UTC` (plus manual trigger) to grade matured predictions, train a Shadow Challenger (never blind-promotes), inspect PSI feature drift, and send a summary to Telegram.

---

## 9. Tech Stack & Repository Layout

```text
TradeAI/
├── .github/workflows/           # ci.yml, deploy-backend.yml (multi-arch GHCR + SSH), mlops-weekly.yml
├── backend/
│   ├── app/
│   │   ├── api/v1/              # FastAPI REST + SSE routers (algo, agents, quant, intelligence, market-data, trading, mlops, health)
│   │   ├── ml/                  # 52-feature PIT engine, Parquet/DuckDB lakehouse, 4-family trainer, Champion/Challenger registry
│   │   ├── security/            # SSRF guard, SHA-256 model integrity checks, Redis rate limiter
│   │   └── services/
│   │       ├── agents/          # LangGraph 9-specialist committee + Coordinator + RiskManager
│   │       ├── algo/            # Strategy AST, NL compiler, 9-agent funnel, unified kernel, EMS slicer, TCA, risk firewall, 24/7 scheduler
│   │       ├── backtesting/     # 9-strategy vector engine, regime router, walk-forward, portfolio simulator
│   │       ├── decision/        # Regime-adaptive dynamic-weight DecisionEngine
│   │       ├── intelligence/    # 5,069-stock Bulk Screener + 3-tier Sector Peer Intelligence
│   │       ├── llm/             # Cloud failover router (Groq -> OpenRouter -> Gemini) + local Ollama adapter
│   │       ├── market_data/     # Global Security Master (12,997+ tickers), OHLCV sanitizer & 34 indicators
│   │       ├── quant/           # Markov/HMM/Jump Brain, 5-Pod Factory, Barra, Alpha101, StatArb, NCO/CVaR, Almgren-Chriss
│   │       ├── rag/             # Qdrant hybrid search, BGE-M3, BGE-Reranker, GraphRAG, TA Playbook
│   │       ├── research/        # Multi-source strategic news providers, entity gate, 20Y XBRL forensics
│   │       └── trading/         # Persistent paper broker + HITL broker adapters (Kite, Upstox, DhanHQ, OpenAlgo, Alpaca)
│   └── tests/                   # Unit, contract, algo platform, zero-lookahead perturbation, and regime-weighting tests
├── frontend/
│   ├── app/                     # Next.js App Router workspace (Investor & Developer modes, Obsidian Gold & Royal Sovereign themes)
│   ├── components/              # AlgoDeskTab, TradePlanCard, CandlestickChart, HedgeFundQuantPanel, QuantLabTab, ModelLabTab, CompareTab, EvidenceNewsTab, PaperTradingTab, BacktestTab, OpportunitiesTab, CommandPalette
│   └── lib/                     # Typed API & Algo clients, sliding silent JWT refresh, SSE streaming, tearsheet PDF/Markdown exporter
├── docker/                      # API Dockerfile, Caddyfile, Ollama GPU init, Grafana Alloy, Prometheus & Grafana configs
├── automation/n8n/              # Scheduled monitoring & alert workflows
├── docker-compose.yml           # Full local dev stack (API, Postgres, Redis, Qdrant, Ollama, n8n + observability profile)
├── docker-compose.prod.yml      # Always-on cloud production stack (API, 24/7 algo-worker, Qdrant, Caddy/Cloudflared, Alloy, MLflow)
└── .env.prod.example            # Production environment & secret hygiene template
```

---

## 10. Quickstart

### A. Run Locally (Full Dev Stack with Local Postgres, Redis, Qdrant & Ollama)
**Prerequisites:** Docker Desktop (optional NVIDIA GPU for Ollama) and Node.js 22+.

```powershell
git clone https://github.com/MeetJain0170/TradeAI.git
cd TradeAI
docker compose up -d --build
```
Start the frontend (`http://localhost:3000`):
```powershell
cd frontend
npm install
npm run dev
```
Optional local observability (MLflow `:5000`, Prometheus `:9090`, Grafana `:3001`):
```powershell
docker compose --profile observability up -d
```

### B. Deploy Always-On Cloud Production (Vercel + ARM64 VM + Neon + Upstash + Groq)
1. Copy `.env.prod.example` to `.env.prod` (`chmod 600 .env.prod`) and populate your **Neon Postgres** (`postgresql+asyncpg://...?ssl=require`), **Upstash Redis** (`rediss://...`), **Groq / OpenRouter / Gemini** keys, `JWT_SECRET_KEY`, `AUTOMATION_API_KEY`, and `CORS_ALLOWED_ORIGINS`.
2. Run database migrations and launch the 24/7 production stack (with Caddy auto-HTTPS):
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.prod run --rm api /app/.venv/bin/alembic upgrade head
   docker compose -f docker-compose.prod.yml --env-file .env.prod --profile observability up -d
   ```
   *(Add `--profile tunnel` if using Cloudflare Tunnel instead of Caddy port 80/443.)*
3. Verify deep readiness (PostgreSQL, Redis, 24/7 `algo-worker` heartbeat, and active LLM failover chain):
   ```bash
   curl -s https://tradeai-api.duckdns.org/api/v1/health/deep
   ```
4. Deploy `frontend/` on **Vercel** with `NEXT_PUBLIC_API_URL=https://tradeai-api.duckdns.org`.

---

## 11. Research Foundations & Literature Credits

TradeAI's quantitative models and risk guardrails are directly grounded in:
- **Regime Switching & Jump Models:** Hamilton (1989, *Econometrica*); Guidolin & Timmermann (2007, *JFQA*); Kritzman et al. (2012, *FAJ*); Bemporad et al. (2018) & Nystrup, Lindstrom & Madsen (2020, *Statistical Jump Models*).
- **Systematic Alpha & Factor Investing:** Grinold & Kahn (*Active Portfolio Management*, $\text{IR} \approx \text{IC}\sqrt{\text{BR}}$); Moskowitz, Ooi & Pedersen (2012, *Time Series Momentum*); Asness, Moskowitz & Pedersen (2013, *Value & Momentum Everywhere*); Asness, Frazzini & Pedersen (2019, *QMJ*); Avellaneda & Lee (2010, *PCA Stat-Arb*); Kakushadze (2016, *101 Formulaic Alphas*).
- **Financial Machine Learning & Validation:** Lopez de Prado (*Advances in Financial Machine Learning*, Triple-Barrier, Meta-Labeling, Purged CPCV, HRP/NCO, Deflated Sharpe & PBO, *Causal Factor Investing*); Gu, Kelly & Xiu (2020, *RFS*); Kelly, Malamud & Zhou (2024, *Journal of Finance*); Microsoft Research (`Qlib` & `RD-Agent(Q)`).
- **Risk Budgeting & Execution:** Robert Carver (*Systematic Trading*: Forecast Scaling, Vol Targeting & Position Buffering); Almgren & Chriss (2000, *Optimal Execution*); Kelly (1956) / Thorp (2006).

---

> **Disclaimer:** TradeAI is an educational equity research, quantitative analysis, algorithmic strategy simulation, and paper-trading platform. All signals, probability matrices, backtests, and AI summaries are for research purposes only and do not constitute investment advice.

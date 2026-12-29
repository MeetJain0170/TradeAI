# TradeAI — Institutional AI Equity Research, Hedge Fund Quant & Paper Trading Platform

> **Educational quantitative equity research, multi-agent RAG intelligence, and persistent paper-trading workstation for India (NSE/BSE) and Global (NYSE/NASDAQ) markets.**  
> *Not SEBI-registered investment advice.*

TradeAI combines **three worlds that normally live in separate silos**:
1. **A 9-Channel AI Analyst Committee** (Technicals, Chart Patterns, Fundamentals, Multi-Source Strategic News & Filings, Price Forecast Ensemble, Sector & Macro, Competitor Standing, Historical Strategy Backtesting, and Hedge Fund Quant).
2. **An Institutional Hedge Fund Quant Engine** (Observable $3\times 3$ Markov Transition Matrix, Strictly Causal Forward-Only Gaussian HMM, Nystrup–Bemporad Statistical Jump Model, 5-Pod Robert Carver Strategy Factory, Millennium Drawdown Kill-Switches, Almgren–Chriss Execution Impact, and a 52-Feature Point-in-Time ML Pipeline).
3. **A Dual-Mode Workspace** — **Investor Mode** (calm, zero-jargon *"Worth Trading Into?"* verdict, Price Ladder, Next-Day Regime Odds, 1-click Paper Trade) and **Developer / Quant Desk Mode** (full $3\times 3$ Markov Matrix Heatmaps, 5-Pod Carver Command Center, 360° Factor & Forensics Tearsheets, Alpha101 & Evolutionary Alpha Mining, Model Lab, and live RAG pipeline diagnostics).

---

## How TradeAI Works in 60 Seconds

When you pick any stock (out of **12,997+ globally indexed equities** and **5,069 liquid Mainboard stocks** scanned live) and click **Analyze with AI**, TradeAI executes a single unified pipeline across **AI Agents + Backtests + Hedge Fund Quant Models + Risk Engine**:

```mermaid
flowchart TB
    U["Select Any Stock (NSE / BSE / NYSE / NASDAQ)"] --> QB["Instant Quick-Brief (< 2s)\nOverview + Streaming Multi-Source News"]
    U --> AI["Click 'Analyze with AI'"]

    AI --> CTX["Unified Context Gathering\nOHLCV + 34 Indicators + 20Y XBRL Forensics + Multi-Horizon News & Filings"]

    subgraph COM["9-Channel Specialist Committee (Runs in Parallel)"]
        A1["1. Technicals\nTrend, MAs, ADX, RSI, F&O"]
        A2["2. Chart Patterns\nCandlesticks + TA Playbook RAG"]
        A3["3. Fundamentals\nGrowth, ROE, Margins, Valuation"]
        A4["4. News & Filings\nMulti-Source + 12M Strategic Filter"]
        A5["5. Price Outlook\nETS, Ridge, Vol & GBDT Ensemble"]
        A6["6. Sector & Macro\nNIFTY/S&P, VIX, FX, Yields"]
        A7["7. Competitor Standing\nLive Rank & Alpha vs Sector Rivals"]
        A8["8. Strategy Backtest\n2Y Cost-Aware 9-Strategy Edge"]
        A9["9. Hedge Fund Quant\nMarkov 3x3 + HMM + Jump + 5-Pod"]
    end

    CTX --> COM
    COM --> DE["Regime-Adaptive Decision Engine\nDynamic Non-Biased Weights per Market State"]
    DE --> RE["Deterministic Risk Engine\nATR Stops, Targets & Position Size Cap"]
    RE --> TP["Consumer 'Worth Trading Into?' Trade Plan\n+ Auto-Loaded Competitor Comparison\n+ Live Chart Markov HUD & Paper Ticket"]
```

---

## 1. The 9-Channel AI, Backtest & Quant Committee

Every channel answers a specific question — and **no single parameter is allowed to dominate or bias the final decision**:

| # | Channel | What It Evaluates | Plain-English Role |
|---|---|---|---|
| **1** | **Technicals** | Moving averages (`EMA20/50`, `SMA200`), `ADX14`, `RSI14`, support/resistance floors & ceilings, options PCR/IV | Is price momentum actually on your side? |
| **2** | **Chart Patterns** | 1-, 2-, and 3-bar candlesticks (Engulfing, Hammer, Morning Star, Inside Bar/VCP), Bollinger/Keltner squeeze, TA Playbook RAG (Murphy, Nison, Minervini) | Are chart structures confirming entry or warning of reversal? |
| **3** | **Fundamentals** | Revenue growth, operating margins, ROE, debt/equity, FCF, valuation multiples, plus Piotroski F, Beneish M & Altman Z forensics | Is the underlying business actually healthy and growing? |
| **4** | **News & Filings** | Independent journalism (`CNBC TV18`, `Livemint`, `Moneycontrol`, `Business Standard`, `Reuters`, `Google News 1Y Strategic`) + official NSE/BSE/SEC filings with routine compliance noise filtered out | Are real strategic catalysts (orders, M&A, capex, expansion) happening over the past 12 months? |
| **5** | **Price Outlook** | Multi-model statistical & ML forecast consensus (ETS, Ridge, Volatility, LightGBM) with agreement check | What is the statistically calibrated expected return range? |
| **6** | **Sector & Macro** | Home benchmark trend (`NIFTY 50` / `S&P 500`), India/US VIX volatility regime, FX tailwinds (`USD/INR`), US 10Y yields, 60-day relative strength | Is the macro tide helping or hurting this sector? |
| **7** | **Competitor Standing** | Ranks the stock live against 10–80 same-sector peers (20D/60D alpha, industry percentile, top rival) and auto-populates **Compare Stocks** | Is this company actually beating its direct rivals? |
| **8** | **Strategy Backtest** | Runs a 2-year cost-aware backtest across 9 systematic strategies (Donchian Turtle, Mean Reversion, SuperTrend, VWAP Pullback, RSI Swing, etc.) | Have systematic trading rules historically made money on this stock? |
| **9** | **Hedge Fund Quant** | Observable $3\times 3$ Markov Matrix, Causal Forward-HMM, Nystrup–Bemporad Statistical Jump Model, and 5-Pod Robert Carver Factory | What are the mathematical next-day regime odds and multi-pod institutional conviction? |

---

## 2. Regime-Adaptive Dynamic Weighting (Zero Single-Parameter Bias)

A classic flaw in trading apps is assigning **rigid static weights** — for example, letting trend indicators trigger false buys in a choppy sideways stock, or letting a 1-source news snippet override strong fundamentals.

TradeAI's **Decision Engine** (`backend/app/services/decision/engine.py`) dynamically adjusts channel weights based on **both the active market regime and each signal's probability/reliability**:

```mermaid
flowchart LR
    R["Detect Live Regime\n(Markov/Jump + ADX + VIX)"] --> T["TRENDING Market\nBoost: Quant, Technicals, Backtest, Peers\nReduce: Short-term Chart Reversal Noise"]
    R --> G["RANGE / SIDEWAYS Market\nBoost: Fundamentals, Chart Levels, News, Backtest\nReduce: Trend-Chasing Indicators"]
    R --> C["HIGH-VOL CHOP / SHIFT\nBoost: Quant Risk, Fundamentals, Macro\nReduce: Fragile Forecasts & Chart Patterns"]

    T --> D["Reliability Dampening\nLow-Agreement Forecast (x0.55)\nSingle-Source News (x0.55)\nNegative-Sharpe Backtest (x0.65)\nLow-Confidence Guess (<45% -> scaled down)"]
    G --> D
    C --> D
    D --> N["Normalize to 100% (No Channel > 24%)\nTransparent Weight % Shown on Every Card"]
```

- Every channel card on the Trade Plan displays its exact **live weight (`% wt`)** and a plain-English **Regime Weighting Note** explaining why those weights were chosen for that specific stock.
- **Safety Gate:** A `BUY` verdict is blocked if price levels are missing, if risk limits fail, or if bearish specialists outnumber bullish specialists.

---

## 3. Institutional Hedge Fund Quant Engine

Built on peer-reviewed quantitative finance literature (Hamilton 1989, Grinold & Kahn 1994, Almgren & Chriss 2000, Avellaneda & Lee 2010, Moskowitz–Ooi–Pedersen 2012, López de Prado 2018, Nystrup & Bemporad 2020, and Robert Carver's *Systematic Trading*):

### A. Multi-Regime Quantitative Brain (`markov_regime.py`)
1. **Volatility-Normalized Observable $3\times 3$ Markov Matrix:** Labels daily states (`BULL`, `SIDEWAYS`, `BEAR`) using volatility-scaled 20-day Z-scores ($z_{20} = r_{20} / (\sigma_{20}\sqrt{20})$) so a 15%-vol blue chip and a 55%-vol mid-cap are measured fairly (classic $\pm 5\%$ mode also supported).
2. **Chapman–Kolmogorov Powers & Stationary Equilibrium:** Computes exact transition probabilities for **Tomorrow ($P^1$)**, **1 Week ($P^5$)**, **2 Weeks ($P^{10}$)**, **1 Month ($P^{20}$)**, regime memory **Half-Life** ($\ln 0.5 / \ln|\lambda_2|$), diagonal **Stickiness**, and long-run equilibrium **$\pi$** ($\pi P = \pi$).
3. **Strictly Causal Forward-Only Gaussian HMM ($\alpha_t$):** Infers hidden Bull/Sideways/Bear probabilities over `[5d drift, 20d realized vol]` using strictly causal forward filtering (never backward Viterbi smoothing, guaranteeing **zero look-ahead leakage**).
4. **Nystrup–Bemporad Statistical Jump Model (SJM):** Penalizes state switches with an explicit jump penalty ($\lambda = 2.5$), eliminating noisy single-day HMM whipsaws.
5. **Native Chart HUD & TradingView Export:** Displayed directly as a floating **$3\times 3$ Markov Matrix HUD** over TradeAI's Price Chart, with one-click **Copy TradingView Pine Script v5** inside Quant Lab.

### B. 5-Pod Institutional Strategy Factory & Central Risk (`pod_engine.py`)
Modeled on multi-manager hedge fund platforms (**Citadel, Millennium, Man AHL, AQR, Renaissance**):

| Alpha Pod | Institutional Inspiration | Signal Logic |
|---|---|---|
| **Pod 1 — TSMOM** | Man AHL / Moskowitz–Ooi–Pedersen (2012) | Multi-horizon (`20/60/120d`) EWMA vol-scaled trend gated by the Statistical Jump Model |
| **Pod 2 — Stat-Arb** | Renaissance / Avellaneda–Lee (2010) | Ornstein–Uhlenbeck residual mean reversion active in Sideways/Range regimes |
| **Pod 3 — Markov + HMM** | Hamilton (1989) / Rowan Framework | Strictly causal walk-forward $P(\text{Bull}_{t+1}) - P(\text{Bear}_{t+1})$ confirmed by Forward-HMM |
| **Pod 4 — QVM Factor** | AQR / Asness–Frazzini–Pedersen (2019) | Risk-adjusted intermediate momentum (`6-1M / 12-1M`) + live ROE, margin & P/E quality overlay |
| **Pod 5 — PEAD & Flow** | Post-Earnings Announcement Drift | Volume-confirmed institutional accumulation shock (`vol >= 1.8x`) with exponential drift decay |

- **Robert Carver Forecast Scaling (`-20` to `+20`) & 15% Position Buffering:** Standardizes every pod onto the same conviction scale and skips wasteful daily micro-rebalances, cutting turnover drag dramatically.
- **Inverse-Vol Risk Parity + Instrument Diversification Multiplier (IDM):** Blends uncorrelated pods mathematically.
- **Millennium Drawdown Risk Leash:** Automatically flags warnings (`-6%`), slashes exposure by 50% (`-10%`), and triggers a protective kill-switch cash lock (`-14%`).
- **Almgren–Chriss Execution Impact:** Models realistic statutory taxes/fees (`25 bps` India STT/GST/Stamp; `10 bps` US SEC/FINRA), half-spread, square-root market impact ($\Delta P \propto \sigma\sqrt{Q/\text{ADV}}$), and optimal TWAP/VWAP slice count.

---

## 4. 52-Feature Point-in-Time ML Pipeline & Walk-Forward Verification

```mermaid
flowchart LR
    LH["Parquet + DuckDB Lakehouse\n(1,004+ Equities · 2.24M Daily Bars)"] --> FE["52 Strictly Causal PIT Features\n34 Technical/Vol/CS + 10 Markov/HMM/Jump + 8 Microstructure"]
    FE --> CV["Purged & Embargoed Splits\n(20-Day Embargo · Zero Leakage)"]
    CV --> M["4-Family Cross-Examination\nLightGBM · XGBoost · CatBoost · HistGB"]
    M --> ML["Stacked Triple-Barrier Meta-Labeler\nCalibrated P(Target before Stop Net of 50 bps)"]
    ML --> GATE["Strict Champion / Challenger Gate\n(MLflow + Shadow Telemetry)"]
```

- **Zero-Lookahead Verification:** Automated perturbation tests shock the final 60 days of prices by `+500%` and assert that every Markov, Forward-HMM, Jump Model, and PIT feature for all prior days remains **bit-for-bit identical (`atol=1e-12`)**.
- **Strict Promotion Discipline:** New models only replace the live Champion if they beat it on held-out Out-of-Sample metrics; otherwise they are logged safely as **Shadow Challengers** for live comparison in **Model Lab**.

---

## 5. Multi-Source, Multi-Horizon Strategic News & RAG Architecture

TradeAI prevents single-source exchange bias (e.g., relying only on routine NSE notices) and recency tunnel vision:
- **Parallel Multi-Horizon Retrieval:** Queries both recent coverage and a **12-month strategic trajectory window** (`expansion OR acquisition OR capex OR "order book" OR contract OR capacity OR guidance OR results OR growth`) across independent financial publishers (`CNBC TV18`, `Livemint`, `Moneycontrol`, `Business Standard`, `Economic Times`, `Reuters`, `Equitymaster`) alongside official NSE/BSE/SEC filings and structured financial statements.
- **Strategic Materiality Filter:** Automatically promotes high-value corporate milestones (`Strategic · M&A`, `Strategic · Order Win`, `Strategic · Expansion`, `Financials & Earnings`) to `1.8x` weight while moving routine compliance boilerplate (`General Updates`, `Scrutinizers Report`, `Trading Window Closure`, `Schedule of Meet`) into a collapsible **"Routine Exchange Notices"** drawer.
- **Source-Diversity Cap:** When `>= 3` independent publishers exist, no single feed can monopolize more than `45%` of selected evidence.
- **Unbounded PDF Upload & RAG Copilot:** Upload Annual Reports, Investor Presentations, or Con-Call Transcripts directly in **News & Filings** to index into Qdrant (`BAAI/bge-m3` + `bge-reranker-v2-m3`) and query via AI Q&A.

---

## 6. Dual-Mode Frontend Architecture

| Mode | Designed For | Key Workspaces |
|---|---|---|
| **Investor Mode** | Retail & fundamental investors who want clear, calm, zero-jargon answers | **Opportunities** (5,069-stock bulk ML screener), **Trade Plan** (*"Worth Trading Into?"* verdict, Price Ladder, Next-Day Regime Odds, 9-Channel Breakdown + Quick Paper Ticket), **News & Filings** (strategic tags + AI Q&A), **Compare Stocks** (2–10 symmetrical stock comparator with always-visible metrics table & expandable stock-by-stock pros/cons cards), **Strategy Tester**, **Price Chart** (with live Markov Matrix HUD), **Paper Portfolio** |
| **Developer Mode** | Quant researchers & engineers inspecting internals | Adds **Quant Lab** (*Markov & 5-Pod Hedge Fund Lab*, *360° Factor & Forensics*, *Alpha101 & Evolutionary Alpha*, *Black-Litterman / RMT / NCO / CVaR*, *StatArb Cointegration*, *Knowledge Base*), **AI Agents** (committee toggles, Dify-style RAG pipeline trace, per-agent latency & raw telemetry), and **Model Lab** (Champion/Challenger metrics, Brier calibration, PSI drift) |

---

## 7. Tech Stack & Repository Layout

```text
TradeAI/
├── backend/
│   ├── app/
│   │   ├── api/v1/              # FastAPI REST + SSE streaming routers (agents, quant, intelligence, market-data, trading, research)
│   │   ├── ml/                  # 52-feature PIT engine, Parquet/DuckDB lakehouse, 4-family walk-forward trainer, Champion/Challenger registry
│   │   ├── security/            # SSRF guard, SHA-256 model integrity checks, Redis rate limiter
│   │   └── services/
│   │       ├── agents/          # LangGraph 9-specialist committee + Coordinator + RiskManager
│   │       ├── backtesting/     # 9-strategy vector engine, regime router, walk-forward, portfolio sim
│   │       ├── decision/        # Regime-adaptive dynamic-weight DecisionEngine
│   │       ├── intelligence/    # 5,069-stock Bulk Screener + 3-tier Sector Peer Intelligence
│   │       ├── market_data/     # Global Security Master (12,997+ tickers), OHLCV sanitizer & indicators
│   │       ├── quant/           # Markov/HMM/Jump Brain, 5-Pod Carver/Millennium Factory, Barra, Alpha101, StatArb, NCO/CVaR
│   │       ├── rag/             # Qdrant hybrid search, BGE-M3, BGE-Reranker, Unbounded RAPTOR GraphRAG, TA Playbook
│   │       └── research/        # Multi-source strategic news providers, entity gate, 20Y XBRL forensics
│   └── tests/                   # Unit, contract, zero-lookahead perturbation, QA, and regime-weighting test suites
├── frontend/
│   ├── app/                     # Next.js App Router workspace (Investor & Developer modes)
│   ├── components/              # TradePlanCard, CandlestickChart (+ Markov HUD), HedgeFundQuantPanel, QuantLabTab, CompareTab, EvidenceNewsTab, PaperTradingTab
│   └── lib/                     # Typed API client, SSE streaming, tearsheet PDF/Markdown exporter
├── docker/                      # API Dockerfile, Ollama GPU init, Prometheus & Grafana configs
├── automation/n8n/              # Scheduled monitoring & alert workflows
└── docker-compose.yml           # Full local stack (API, Postgres, Redis, Qdrant, Ollama, n8n + observability profile)
```

---

## 8. Quickstart (Run Locally in 2 Minutes)

### Prerequisites
- Docker Desktop (with optional NVIDIA GPU passthrough for Ollama local LLM synthesis)
- Node.js 20+ (for the Next.js frontend)

### 1. Start the Backend Stack (API, Postgres, Redis, Qdrant, Ollama, n8n)
```powershell
git clone https://github.com/MeetJain0170/TradeAI.git
cd TradeAI
docker compose up -d --build
```
Verify the API is live:
```powershell
Invoke-WebRequest http://127.0.0.1:8000/health
# Expected: {"status":"ok"}
```

### 2. Start the Frontend (`http://localhost:3000`)
```powershell
cd frontend
npm install
npm run dev
```
Open **`http://localhost:3000`**, create a local account, search any NSE/BSE or US stock (e.g., `RELIANCE.NS`, `BEL.NS`, `NVDA`, `AAPL`), and click **Analyze with AI**.

### 3. Optional: Launch Observability Stack (MLflow, Prometheus & Grafana)
```powershell
docker compose --profile observability up -d
```
- **API Docs:** `http://127.0.0.1:8000/docs`
- **MLflow:** `http://127.0.0.1:5000` · **Prometheus:** `http://127.0.0.1:9090` · **Grafana:** `http://127.0.0.1:3001`

---

## 9. Research Foundations & Literature Credits

TradeAI's quantitative algorithms and guardrails are directly grounded in:
- **Regime Switching & Jump Models:** Hamilton (1989, *Econometrica*); Guidolin & Timmermann (2007, *JFQA*); Kritzman et al. (2012, *FAJ*); Bemporad et al. (2018) & Nystrup, Lindström & Madsen (2020, *Statistical Jump Models*).
- **Systematic Alpha & Factor Investing:** Grinold & Kahn (*Active Portfolio Management*, $\text{IR} \approx \text{IC}\sqrt{\text{BR}}$); Moskowitz, Ooi & Pedersen (2012, *Time Series Momentum*); Asness, Moskowitz & Pedersen (2013, *Value & Momentum Everywhere*); Asness, Frazzini & Pedersen (2019, *QMJ*); Avellaneda & Lee (2010, *PCA Stat-Arb*); Kakushadze (2016, *101 Formulaic Alphas*).
- **Financial Machine Learning & Validation:** López de Prado (*Advances in Financial Machine Learning*, Triple-Barrier, Meta-Labeling, Purged CPCV, HRP/NCO, Deflated Sharpe & PBO, *Causal Factor Investing*); Gu, Kelly & Xiu (2020, *RFS*); Kelly, Malamud & Zhou (2024, *Journal of Finance*); Microsoft Research (`Qlib` & NeurIPS 2025 `RD-Agent(Q)`).
- **Risk Budgeting & Execution:** Robert Carver (*Systematic Trading* — Forecast Scaling, Vol Targeting & Position Buffering); Almgren & Chriss (2000, *Optimal Execution*); Kelly (1956) / Thorp (2006).

---

> **Disclaimer:** TradeAI is an educational equity research, quantitative analysis, and simulated paper-trading platform. All signals, probability matrices, backtests, and AI summaries are for research purposes only and do not constitute investment advice.

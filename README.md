# TradeAI: AI-Powered Stock Research, Machine Learning & Paper Trading Platform

**TradeAI** is a full-stack, local-first stock research and decision assistant that works across global markets (India NSE/BSE, US NASDAQ/NYSE, Europe, Japan, and Canada). Instead of relying on a single chatbot or raw price feeds, TradeAI combines **custom-trained machine learning models**, **verified live news and official company filings**, **a team of 8 specialized AI agents running on your local GPU**, **37+ chart indicators backed by a technical analysis playbook**, **9 historical strategy simulators**, **an AI watchlist alert monitor**, and **a simulated practice portfolio**.

> **Disclaimer:** TradeAI is built for learning, research, and practice trading with virtual money. It is not licensed financial advice and never places real-money orders.

---

## System Architecture

```mermaid
%%{init: {"flowchart": {"curve": "stepAfter", "nodeSpacing": 40, "rankSpacing": 55}}}%%
flowchart TB
    classDef ui fill:#1f2937,stroke:#60a5fa,stroke-width:1.5px,color:#f3f4f6
    classDef api fill:#1e293b,stroke:#38bdf8,stroke-width:2px,color:#f8fafc
    classDef source fill:#18181b,stroke:#71717a,stroke-width:1.5px,color:#e4e4e7
    classDef ai fill:#1e1b4b,stroke:#a78bfa,stroke-width:1.5px,color:#f5f3ff
    classDef gate fill:#14532d,stroke:#4ade80,stroke-width:2px,color:#f0fdf4
    classDef db fill:#27272a,stroke:#a1a1aa,stroke-width:1.5px,color:#fafafa

    User["1. User & Automation\nNext.js 15 (:3000) · n8n Workflows (:5678)"]:::ui
    API["2. FastAPI Gateway (:8000)\nJWT Auth, Redis Cache & Request Routing"]:::api

    User --> API

    %% Three clean parallel tracks
    Market["3A. Live Market Data\nYahoo Finance, Upstox & Options"]:::source
    News["3B. Live News, Filings & Playbook\n7 Feeds + SEC/NSE + 14 TA Rules"]:::source
    Lake[("3C. Historical Lakehouse\nDuckDB + Parquet (368 Stocks)")]:::db

    API --> Market
    API --> News
    API --> Lake

    Quant["4A. Indicators, Forecast & Backtest\n37+ Indicators · 4 Models · 9 Strategies"]:::ai
    RAG["4B. Vector Search & Local GPU\nQdrant BGE-M3 + Ollama Qwen3-8B"]:::ai
    ML["4C. LightGBM ML Pipeline\nChampion/Challenger + Calibration"]:::ai

    Market --> Quant
    News --> RAG
    Lake --> ML

    Agents["5. 8-Agent Research Committee\nParallel Specialists + Coordinator"]:::ai
    RAG --> Agents

    Gate["6. Deterministic Decision & Risk Gate\nDecisionEngine + RiskEngine (SL, TP, Veto)"]:::gate

    Quant --> Gate
    Agents --> Gate
    ML --> Gate

    Store[("7. Output & Persistence\nPostgreSQL 16 (Watchlists, Portfolio, Ledger) + Alerts")]:::db
    Gate --> Store
```
---

## Tool Guide: What Is Used for What

Every tool in TradeAI has one clear job:

| Category | Tool / Library | What It Does in Plain English |
|---|---|---|
| **Web Interface** | **Next.js 15, React, Tailwind CSS** | Powers the 9-tab web application running at `http://localhost:3000`. |
| **Interactive Charts** | **TradingView Lightweight Charts** | Renders fast candlestick price charts with 37+ toggleable overlays and sub-panels. |
| **Backend Server** | **FastAPI (Python 3.13) + Uvicorn** | Handles all API requests, security (JWT login), caching, and connects every AI and data module. |
| **Main Database** | **PostgreSQL 16 + SQLAlchemy + Alembic** | Permanently stores user accounts, saved watchlists, cached price bars, practice portfolio orders, and past AI predictions for accuracy grading. |
| **Speed Cache** | **Redis 7** | Keeps frequently requested quotes and data fast without hammering external providers. |
| **Historical ML Storage** | **DuckDB + Apache Parquet** | Stores years of daily stock price history locally in compact files (`~13 MB` for `353,088` rows) so machine learning models train in seconds. |
| **Custom Machine Learning** | **LightGBM + scikit-learn + NumPy/Pandas** | Trains TradeAI's own stock-ranking and win-probability models directly on historical market data. |
| **Local AI Brain (LLM)** | **Ollama (`qwen3:8b`)** | Runs a private AI language model 100% on your local NVIDIA GPU (zero cloud API fees, Flash Attention enabled). |
| **Fine-Tuning (Optional)** | **PyTorch + PEFT / bitsandbytes (4-bit QLoRA)** | Trains a specialized financial analyst adapter (`Qwen2.5-7B-Instruct`) locally on an 8 GB GPU for strict JSON formatting and factual citations. |
| **Agent Orchestration** | **LangGraph + LangChain** | Coordinates the 8 specialist AI agents, passes shared context between them, and merges their reports in a predictable graph. |
| **Search & Memory (RAG)** | **Qdrant + `BAAI/bge-m3` + `bge-reranker-v2-m3`** | Turns news articles and official company filings into searchable vectors, ranks the most relevant passages, and filters out unrelated companies. |
| **Market Data Feeds** | **Yahoo Finance (`yfinance`) & Upstox** | Fetches live prices, historical bars, company financial ratios, options data, and upcoming earnings dates globally. |
| **News & Filings Feeds** | **SEC EDGAR, NSE, Google News RSS, Publisher RSS, Finnhub, Tavily, GDELT** | Pulls 20 to 25+ fresh, verified company news stories and official regulatory filings in parallel. |
| **Background Automation** | **n8n** | Runs 6 scheduled background workflows (morning summaries, news refresh, health checks, alert monitoring). |
| **MLOps & Monitoring** | **MLflow, Prometheus, Grafana** | Tracks model experiments, logs accuracy metrics, and exposes live server health dashboards (optional Docker profile). |
| **Packaging** | **Docker Compose + `uv`** | Runs the entire multi-service system reproducibly with a single command. |

---

## The 9-Tab Workspace Explained Simply

Every tab represents one step in researching a stock, testing an idea, or auditing the AI:

1. **Opportunities (Market Scanner & Live Alerts)**
   - Scans roughly **1,000 stocks** across India's NIFTY 500 and the US S&P 500.
   - Checks the overall market mood first (Calm/Healthy, Cautious, or High-Risk) using global indexes and volatility gauges.
   - Scores every stock by combining our custom LightGBM machine learning rank, price trend health, and an "anti-chase" guardrail that stops vertical 1-day spikes from wrongly appearing at the top.
   - Includes the **AI Alert Sentinel Agent** at the top to monitor your saved watchlists and flag real risks or opportunities in **Red (Urgent)**, **Orange (Warning)**, and **Yellow (Watch)** cards.
   - Results stay cached in your session so switching tabs never triggers slow re-scans unless you click refresh.

2. **Command Center (Instant Trade Plan & Quick Practice Order)**
   - Gives you a clear, rule-based plan immediately for 4 holding styles: **Intraday**, **1 to 4 Weeks**, **1 to 6 Months**, and **6 to 12+ Months**.
   - Shows suggested **Entry Zone**, **Safety Exit (Stop-Loss)**, **Profit Targets**, **Reward-to-Risk ratio**, and **Max Suggested Position Size**.
   - Splits advice into two plain cards: **If You Already Own It** vs **If You Don't Own It Yet**, so you always know whether to stay away, hold, buy, or trim.
   - Includes a **Quick Paper Ticket** right beside the plan to place a practice trade in seconds.

3. **AI Agents (8-Specialist Research Committee)**
   - Pick your time horizon in the top header (**Short** = ~2 weeks / 10 trading days, **Medium** = ~1.5 months / 30 trading days, **Long** = ~4.5 months / 90 trading days; hover over any button for a quick reminder) and click **Analyze with AI**.
   - While the committee runs (~18s warm), an interactive **Waiting Theater** displays randomized real-world stock market facts and a 14-scenario Bull/Bear chart mini-game.
   - Launches **8 independent specialist agents** in parallel, followed by a Coordinator and two strict rule-based safety engines:
     - **Market Data Agent:** Checks that live pricing and trading volume are valid.
     - **Technical Analysis Agent:** Reads moving averages, SuperTrend, trend-strength score (ADX), momentum divergence, and options market positioning.
     - **Chartist Agent (with Playbook Knowledge Base):** Spots 10 candlestick patterns (like Hammers, Engulfing bars, Morning/Evening Stars, and tight price squeezes), checks volatility bands, automatically highlights the best 5 overlays on the Price Chart, and cites matching textbook rules from our 14-rule Technical Analysis Playbook.
     - **Forecast Agent:** Runs **4 statistical & machine-learning time-series models** together (`Damped ETS`, `Ridge Regression`, `Volatility Simulation`, and `Gradient Boosted Trees`) to estimate likely price range over your chosen horizon.
     - **Fundamental Agent:** Reviews sales growth, profitability, cash generation, debt safety, and whether the stock price is fair relative to its growth speed.
     - **News & Filings Agent:** Pulls **20 to 25+ verified articles** across 7 parallel feeds, weights newer stories and official filings higher, and summarizes key catalysts and risks.
     - **Macro Agent:** Checks how the stock is performing compared to its home country's market index, interest rates, volatility, and currency exchange rates.
     - **Backtest Validation Agent:** Automatically tests **9 real-world trading strategies** on the stock's past 2 years of price history (in under 40 milliseconds) to see which approach actually worked historically and whether any strategy is active right now.
   - **Why the AI cannot hallucinate unsafe trades:** After the Coordinator writes a plain-English summary and gives 3 separate stances (**Buy**, **Sell**, and **Hold**), two strict math-only gates (**DecisionEngine** and **RiskEngine**) calculate the final verdict, enforce minimum reward-to-risk ratios, cap position size when evidence is thin, and can override the AI to `HOLD` or `NO-TRADE`.

4. **Filings & Copilot**
   - Lists every verified news article and official SEC/NSE company filing used by the AI, with direct canonical links to the actual articles (filtering out bare publisher homepages).
   - Includes an interactive **Stock Copilot** chat where you can ask follow-up questions about the company and get answers backed only by verified citations.

5. **Compare Stocks (2 to 5 Global Stocks Side-by-Side)**
   - Search by company name or ticker symbol using the live autocomplete dropdown (no need to memorize stock codes).
   - Compare **2 to 5 stocks** across momentum, sales growth, profitability, debt, cash flow, and valuation, with automatic winner highlights in each row.

6. **Backtester (9 Real-World Strategy Simulators)**
   - Test how a strategy would have performed over the past **1, 2, or 3 years** with realistic trading fees and price slippage included (`0.25%` per side).
   - Choose from **9 real-world strategies** (all 9 are also automatically evaluated inside the AI Agents tab):
     1. **Trend Momentum:** Rides rising stocks while short-term averages stay above medium-term averages.
     2. **20-Day Volume Breakout:** Buys fresh 20-day highs backed by unusually strong trading volume.
     3. **RSI Pullback Swing:** Buys temporary dips inside a healthy long-term uptrend.
     4. **Bollinger Mean Reversion:** Buys unusually steep drops expecting a snap-back toward the 20-day average.
     5. **SuperTrend + Trend Strength (ADX):** Popular trailing-trend system that only enters when trend strength confirms the market is not moving sideways.
     6. **Bollinger Volatility Squeeze:** Spots tight, quiet price coils and enters when price breaks upward on volume.
     7. **Turtle Channel Breakout (20/10 Donchian):** Classic published trend-following system that buys 20-day highs and trails exits at 10-day lows.
     8. **MACD Crossover + 200-Day Filter:** Follows momentum shifts only when the stock is in a long-term uptrend.
     9. **Institutional VWAP Pullback:** Buys dips back to the rising 20-day volume-weighted average price.

7. **Price Chart (37+ Visual Indicators)**
   - Interactive candlestick chart supporting overlays and sub-panels including `EMA 9/20/50/200`, `SMA 20/50/200`, `SuperTrend (10,3)`, `Bollinger Bands`, `Keltner Channels`, `Donchian Channel`, `Ichimoku Cloud`, `VWAP`, `RSI`, `MACD`, `ADX`, `Stochastic`, `OBV`, `ATR`, and `Volume Profile`.
   - Automatically turns on the exact indicators selected by the Chartist Agent after an AI run.

8. **Paper Portfolio (Practice Trading & Portfolio X-Ray)**
   - Starts with virtual capital (`₹10,00,000`) saved permanently in PostgreSQL so your practice trades survive restarts.
   - Requires manual human confirmation before every order, supports approving/rejecting trade proposals, and includes a one-click **Emergency Kill Switch** to close all open practice positions at once.
   - **Portfolio Risk X-Ray:** Shows sector weights, exact 100% currency split, diversification score, and live alerts if any holding approaches its stop-loss or profit target.

9. **Model Lab (Machine Learning Control Room & Accuracy Report Card)**
   - Explained in full detail in the next section!

---

## Model Lab Explained in Depth

Most stock apps only read live data and ask a generic AI for an opinion, with no way to know whether its calls actually work over time. **Model Lab** solves that by giving TradeAI **its own trained machine learning models, a real historical database, and an honest report card**.

### 1. The Historical Data Lakehouse (`DuckDB + Parquet`)
- TradeAI stores multi-year daily price and volume history for **368 global stocks (`353,088` rows)** locally on disk.
- From this history, TradeAI computes **25 clean numerical features** per stock per day (multi-period momentum, volatility, trend distance, volume surges, relative performance vs the index, and drawdown) without peeking into the future.

### 2. Two Custom LightGBM Models Inside Every Model Bundle
Whenever you train a model bundle in Model Lab, TradeAI trains **two cooperating models** using strict time-ordered validation (leaving a 5-day safety gap between training and test periods so no future prices ever leak backward):

- **Model A: Stock Ranker (Alpha Ranker)**
  - **Question it answers:** *"Out of all stocks today, which ones are most likely to outperform the market over the next 20 trading days?"*
  - Produces a `0 to 100` ranking score used in the Opportunities Scanner.
- **Model B: Win-Chance Predictor (Calibrated Meta-Labeler)**
  - **Question it answers:** *"If we buy this stock today with an automatic profit target and a safety stop-loss, what is the honest percentage chance (0% to 100%) that it hits the profit target BEFORE hitting the stop-loss?"*
  - Uses probability calibration (Platt scaling) so a predicted "45% win chance" closely matches real historical win rates.

### 3. Champion vs. Challenger & Model Versioning
TradeAI never blindly replaces a working live model when you retrain. Instead, it uses an industry-standard **Champion vs. Challenger** setup:

- **Version IDs (`vYYYYMMDD_HHMMSS`):** Every trained bundle is saved permanently under a timestamped folder (for example, `v20261202_074319` and `v20261202_132140`) inside `backend/data/models/` along with its trained weights, calibration curve, feature baselines, and evaluation metrics. You never lose older versions.
- **Champion (The Active Live Model):** The defending model currently serving live predictions across the Opportunities Scanner and Command Center.
- **Challenger (The Contender on the Bench):** A newly trained model built on fresher data or updated settings. While it sits on the bench, TradeAI runs **Shadow Scoring**: whenever the Champion makes a live prediction, the Challenger silently records what it *would* have predicted alongside it, without affecting your live UI.
- **Promotion (Zero-Downtime Swap):** In Model Lab, you inspect the Champion and Challenger side-by-side. If the Challenger achieves stronger out-of-sample ranking accuracy or cleaner probability calibration, clicking **Promote** atomically switches the pointer file (`registry.json`) so the Challenger becomes the new Champion immediately (and the previous Champion is safely kept as a rollback version).

### 4. What Every Metric & Card in Model Lab Means
- **Ranking Accuracy (`OOS Rank IC`):** Measures how well the model ranked stocks on *future data it never saw during training*. `0.00` means random guessing; positive scores (like `+0.016` to `+0.05+` across daily stocks) show real predictive sorting power.
- **Top vs. Bottom Spread (`Decile Spread`):** The average return difference between the model's top 10% picks and its bottom 10% picks. Positive spread means the top picks genuinely beat the bottom picks.
- **Probability Honesty (`Brier Score` & Calibration Curve):** Tests whether predicted percentages are truthful. On the chart, the dashed diagonal line is "perfect honesty." Dots close to that line and a lower Brier score mean you can trust the percentages.
- **Market Shift Detector (`Feature Drift / PSI`):** Markets change behavior over time (for example, shifting from a calm rally to a high-volatility sell-off). Population Stability Index (PSI) compares today's market readings against the data the Champion was trained on:
  - **Under `0.10` (Green / Healthy):** Market behavior looks normal for the current model.
  - **`0.10` to `0.25` (Yellow / Watch):** Market conditions are starting to shift.
  - **Above `0.25` (Red / Retrain Recommended):** Market regime changed noticeably; time to train a fresh Challenger.
- **Ground-Truth Prediction Report Card (`Prediction Ledger`):** Every time TradeAI issues a live BUY or SELL signal, it saves a timestamped receipt in PostgreSQL (entry price, target, stop-loss, predicted win chance). Once enough trading days pass, TradeAI checks actual market prices since that date and marks each call **WIN**, **LOSS**, or **TIMEOUT**.
- **Local QLoRA Analyst Card:** Shows the evaluation score of TradeAI's locally fine-tuned Qwen analyst adapter (`100%` valid structured output and `100%` citation faithfulness on held-out financial cases vs `91.7%` on the base model).

### 5. What the 3 Action Buttons in Model Lab Do
- **Grade Matured Outcomes:** Checks past predictions in PostgreSQL against real market prices since then, scores Wins/Losses, and refreshes the Drift detector.
- **Train Challenger:** Trains a brand-new timestamped LightGBM bundle on the latest Lakehouse history and places it in the Challenger slot for side-by-side comparison.
- **Promote `v...`:** Promotes the Challenger to become the live Champion immediately with zero restart required.

---

## Agentic Live Watchlist Alert Sentinel

Instead of relying only on a handful of rigid, hardcoded triggers, TradeAI runs a dedicated **AI Alert Sentinel Agent** (`backend/app/services/intelligence/alert_sentinel.py`):
1. Pulls batched price history, volatility spikes, drawdowns, custom ML win chances, upcoming earnings dates, and fresh news headlines for all stocks in your watchlists.
2. Feeds this structured summary to your local GPU `qwen3:8b` model to produce contextual, fact-checked warnings (grounded strictly to your actual watched tickers and real numbers, with a fast statistical fallback if the LLM is busy).
3. Groups every alert into clear traffic-light urgency levels:
   - **RED (Critical):** Urgent risks such as major trend breakdowns, heavy institutional selling volume, severe catalyst warnings, or imminent high-volatility earnings.
   - **ORANGE (Warning):** Elevated caution such as overextended rallies, sharp volatility expansion, multi-day losing streaks, or upcoming earnings risk.
   - **YELLOW (Watch):** Early signals worth tracking, such as fresh breakout attempts, oversold bounce setups, or early news/volume shifts.

---

## Quickstart (Docker Compose)

### Prerequisites
- **Docker Desktop** (with NVIDIA GPU support enabled for fast local Ollama inference)
- **Node.js 24+** (for running the Next.js frontend)
- **Python 3.13 + `uv`** (optional, for running local tests or scripts outside Docker)

### 1. Start Backend & Core Services
```powershell
Copy-Item .env.docker .env
docker compose up --build -d
```

> **Built-in GPU Optimization:** `docker-compose.yml` enables Flash Attention (`OLLAMA_FLASH_ATTENTION=1`), 8-bit KV cache quantization (`OLLAMA_KV_CACHE_TYPE=q8_0`), `OLLAMA_NUM_PARALLEL=2`, and a `4096`-token context cap so `qwen3:8b` (`5.6 GB`) fits **100% on an 8 GB GPU** (~`0.66 s` warm response time) without spilling onto the CPU.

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

### Optional: Start Monitoring Dashboards (MLflow + Prometheus + Grafana)
Kept in an optional profile by default to save ~1.2 GB of RAM during everyday use:
```powershell
docker compose --profile observability up -d
```

### Local Service URLs

| Service | URL | Purpose |
|---|---|---|
| **TradeAI Web App** | http://localhost:3000 | Main 9-tab workspace |
| **API Docs (Swagger)** | http://localhost:8000/docs | Interactive backend API explorer |
| **Prometheus Metrics** | http://localhost:8000/metrics | Raw backend & ML telemetry |
| **n8n Automation** | http://localhost:5678 | 6 scheduled workflows |
| **Qdrant Dashboard** | http://localhost:6333/dashboard | Vector database browser |
| **Ollama API** | http://localhost:11434 | Local GPU model server |
| **MLflow UI** *(optional profile)* | http://localhost:5000 | Model training & artifact history |
| **Grafana** *(optional profile)* | http://localhost:3001 | Visual dashboards (`admin / tradeai`) |

---

## Active API Endpoints (`/api/v1`)

| Prefix | What It Serves |
|---|---|
| `/api/v1/auth/*` | Account registration, JWT login, token refresh, profile |
| `/api/v1/market-data/*` | Live quotes, daily/intraday price bars, global stock search, options & futures |
| `/api/v1/features/*` | 37+ calculated chart indicators and feature schema |
| `/api/v1/derivatives/*` | Options Put/Call ratio, implied volatility, and open-interest support/resistance levels |
| `/api/v1/intelligence/*` | Global market mood, 1,000-stock opportunity scanner, 2 to 5 stock comparison, AI Alert Sentinel |
| `/api/v1/research/*` | Fast cached multi-horizon trade plans, company fundamentals, 4-model forecasts, news refresh |
| `/api/v1/rag/*` | Document ingestion, hybrid vector search + reranking, Stock Copilot Q&A |
| `/api/v1/agents/*` | Sync & background-job 8-agent committee analysis and past run history |
| `/api/v1/backtesting/*` | Cost-aware 9-strategy historical simulator |
| `/api/v1/trading/*` | Practice portfolio balance, confirmed paper orders, trade proposals, Kill Switch, Portfolio X-Ray |
| `/api/v1/mlops/*` | Model Lab summary, Lakehouse refresh, Champion/Challenger training & promotion, outcome grading, drift checks |

---

## Scheduled Automation Workflows (`automation/n8n/workflows/`)

| Workflow File | Purpose |
|---|---|
| `01_financial_news_rag_ingestion.json` | Periodically fetches and stores fresh news & filings in Qdrant |
| `02_corpus_health_guard.json` | Checks vector database and RAG pipeline health |
| `03_watchlist_morning_brief.json` | Generates a pre-market AI summary for your watched stocks |
| `04_signal_and_risk_alerts.json` | Runs scheduled risk and signal checks |
| `05_reflection_postmortem.json` | Logs post-trade review notes after trades close |
| `06_primary_filings_and_calibration.json` | Refreshes official company filings and probability calibration |

---

## Repository Structure

```text
TradeAI/
├── backend/
│   ├── alembic/                      # PostgreSQL database migrations
│   ├── app/
│   │   ├── api/v1/                   # 12 FastAPI v1 route modules
│   │   ├── domain/                   # Database tables & Pydantic data models
│   │   ├── ml/                       # Lakehouse, 25 features, LightGBM trainer, Champion/Challenger registry, drift, QLoRA
│   │   └── services/
│   │       ├── agents/               # LangGraph committee, 8 specialists, Coordinator, RiskManager
│   │       ├── backtesting/          # 9-strategy cost-aware simulator
│   │       ├── calibration/          # Historical probability calibration
│   │       ├── decision/             # Rule-based DecisionEngine & multi-horizon Trade Plan
│   │       ├── feature_engineering/  # 37+ technical indicators
│   │       ├── forecasting/          # 4-model time-series forecast ensemble
│   │       ├── intelligence/         # Market mood, 1,000-stock scanner, Compare, AI Alert Sentinel
│   │       ├── llm/                  # Local Ollama GPU client (Flash Attention, 4096 ctx)
│   │       ├── rag/                  # Qdrant search, BGE reranker, 14-rule TA Playbook
│   │       ├── research/             # 7 live news/filing feeds, entity filter, EvidenceGate
│   │       ├── risk/                 # Strict rule-based RiskEngine safety guard
│   │       └── trading/              # Persistent PostgreSQL practice broker
│   ├── config/settings.py            # Validated application settings
│   ├── data/                         # Local Parquet Lakehouse, trained models, QLoRA report, MLflow DB
│   └── tests/                        # Automated backend test suite
├── frontend/
│   ├── app/                          # Next.js 15 main workspace layout
│   ├── components/                   # 9 workspace tabs, StockSearch, CommandHeader, Sidebar
│   └── lib/                          # API client, indicator definitions, watchlists, PDF/Markdown export
├── automation/n8n/workflows/         # 6 ready-to-import n8n workflows
├── docker/                           # Dockerfiles, Ollama init, Prometheus & Grafana configs
└── docker-compose.yml                # One-command stack + optional observability profile
```

---

## Future Scope (v2 Roadmap)

The current **v1** platform delivers the full end-to-end research, RAG, 8-agent committee, backtesting, paper portfolio, and Model Lab pipeline. Planned **v2** upgrades focus on sharpening ML calibration, automating retraining, and scaling live portfolio workflows:

1. **Meta-Labeler Signal & Calibration Upgrade (`AUC` + Per-Stock `P(WIN)`):**
   - In v1, the Alpha Ranker (`OOS Rank IC +0.0193`) differentiates stocks well (`ML ALPHA`), while the Triple-Barrier Meta-Labeler (`AUC ~0.50`) and Isotonic Calibration can collapse into flat `P(WIN)` buckets across symbols.
   - **v2 plan:** Enrich Meta-Labeler features with regime, cross-sectional rank, and volatility-normalized barrier ratios, and evaluate Platt scaling / Beta calibration so `P(WIN)` cleanly separates high-probability setups from weak ones.

2. **Train-vs-Live Feature Drift Alignment (`PSI < 0.25`):**
   - In v1, `Live Feature Drift (MAX PSI)` can spike when a live inference feature differs in scale or preprocessing from the DuckDB/Parquet Lakehouse training pipeline.
   - **v2 plan:** Unify Lakehouse training and live inference through one shared feature-computation contract, add per-feature PSI breakdown in Model Lab, and trigger automated Challenger retraining alerts only on genuine market-regime shifts.

3. **Automated Scheduled Outcome Grading & Walk-Forward Retraining:**
   - Replace manual **Grade Matured Outcomes** / **Train Challenger** clicks with scheduled n8n/cron jobs that automatically grade matured 20-day Triple-Barrier receipts, deduplicate same-day repeat ledger entries, and train/benchmark fresh Challengers when drift or accuracy thresholds are crossed.

4. **Portfolio-Level Optimization & Correlation-Aware Sizing:**
   - Upgrade from per-stock position sizing (`RiskEngine`) to portfolio-wide optimization: sector concentration caps, cross-holding correlation checks, volatility parity / Kelly-fraction sizing, and automated portfolio rebalancing suggestions.

5. **Multi-Timeframe & Intraday ML Models:**
   - Extend the DuckDB/Parquet Lakehouse beyond daily (`1d`) bars to store intraday (`15m` / `1h`) history for short-term swing and intraday Alpha/Meta-Labeler models, backed by live NSE/US market-hours streams.

6. **Optional Live Broker Execution Bridge (With Human Approval Gate):**
   - Add pluggable broker adapters (e.g., Upstox / Zerodha / Alpaca) behind strict two-step confirmation, dry-run validation, daily loss limits, and the existing `RiskEngine` + Emergency Kill Switch guardrails.

7. **Cloud-Hybrid Inference & Hosted Deployment:**
   - Complement the local-first GPU (`Ollama`) setup with optional Hugging Face Hub model artifact sync, managed cloud Postgres/Qdrant profiles, and hosted GPU/API fallbacks for zero-setup web access.

---

## Running Tests & Checks

```powershell
# Backend tests, linting, and type checking
cd backend
uv run pytest tests/test_mlops_and_quant_ml.py tests/test_global_intelligence_upgrades.py -v
uv run ruff check app config tests
uv run mypy app config

# Frontend type checking, linting, and production build
cd frontend
npx tsc --noEmit
npm run lint
npm run build
```

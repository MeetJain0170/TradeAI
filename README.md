# TradeAI

Enterprise-grade, AI-native trading operating system designed to combine market-data intelligence, quantitative analysis, machine learning, RAG, and multi-agent decision-making with deterministic risk validation before paper or live execution.

TradeAI is being built as a modular trading platform that can operate in both **Docker-based environments** and **fully local development environments**, allowing development even on systems where Docker/virtualization is unavailable.

---

# Documentation

- [System Design](docs/SYSTEM_DESIGN.md) — architectural specification and source of truth
- [Implementation Roadmap](docs/IMPLEMENTATION_ROADMAP.md) — phased implementation plan
- [Architecture](ARCHITECTURE.md) — architecture status and pointers

---

# Current Capabilities

The current implementation provides the foundation for the complete TradeAI platform, including:

- FastAPI backend
- Modular service-oriented architecture
- PostgreSQL persistence
- Redis-compatible caching
- Yahoo Finance market-data integration
- Historical OHLCV market data
- Real-time quote retrieval
- Major market indices
- Options-chain retrieval
- NSE futures and options data
- Expiry-aware derivatives analysis
- Technical indicator calculation
- Versioned quantitative feature schema
- Warm-up aware feature processing
- Ichimoku Cloud analysis
- Rolling Volume Profile
- Rolling statistical features
- Volatility and z-score analysis
- Put/Call Ratio analysis
- Max Pain calculation
- Open-interest based support and resistance
- Futures positioning analysis
- Options positioning analysis
- Implied-volatility regime classification
- Derivatives unusual-activity detection
- Deterministic derivatives market-bias scoring
- Derivatives data-quality reporting
- Market-data normalization
- Market-data validation
- Database persistence and duplicate protection
- Redis caching with configurable TTLs
- JWT authentication
- User registration
- User login
- Access and refresh tokens
- Protected API endpoints
- Swagger/OpenAPI documentation
- SQLAlchemy async database layer
- Alembic database migrations
- Repository pattern
- Structured application logging
- Request IDs and error handling
- Unit testing
- Ruff linting and formatting
- Mypy type checking
- `uv` based Python environment and dependency management
- Docker Compose deployment
- Local Windows development without Docker
- Local PostgreSQL support
- Local Redis-compatible Memurai support (Docker: Redis 7.x, Windows local: Memurai 8.x)
- Environment-specific configuration
- Extensible provider architecture for future brokers and market-data providers

The architecture is intentionally designed so that additional components such as ML models, RAG, agents, broker execution, portfolio management, and advanced risk systems can be added without replacing the existing foundation.

---

# Architecture Overview

TradeAI follows a layered architecture:

```text
                        ┌─────────────────────────┐
                        │       Frontend          │
                        │ Next.js / React / UI     │
                        └────────────┬────────────┘
                                     │
                                     ▼
                        ┌─────────────────────────┐
                        │       FastAPI API       │
                        │ Authentication / REST   │
                        └────────────┬────────────┘
                                     │
                    ┌────────────────┼────────────────┐
                    │                │                │
                    ▼                ▼                ▼
             ┌────────────┐  ┌────────────┐  ┌────────────┐
             │  Services  │  │  Domain    │  │   Core     │
             │ Business   │  │ Schemas    │  │ Config /   │
             │ Logic      │  │ Validation │  │ Security   │
             └─────┬──────┘  └────────────┘  └────────────┘
                   │
                   ▼
          ┌──────────────────────┐
          │ Infrastructure Layer │
          │                      │
          │ PostgreSQL           │
          │ Redis                │
          │ External Providers   │
          └──────────┬───────────┘
                     │
                     ▼
          ┌──────────────────────┐
          │ External Providers   │
          │                      │
          │ Yahoo Finance        │
          │ Upstox               │
          │ Future Providers     │
          └──────────────────────┘
```

Future intelligence layers will plug into this foundation:

```text
Market Data
     │
     ▼
Feature Engineering
     │
     ▼
ML / Forecasting
     │
     ▼
RAG Knowledge System
     │
     ▼
Agentic Decision Engine
     │
     ▼
Risk Validation
     │
     ▼
Paper Trading / Live Execution
```

---

# Prerequisites

## Required

* Python 3.13.x recommended
* [uv](https://docs.astral.sh/uv/) Python package manager
* Git
* PostgreSQL 16.x
* Redis-compatible server

## Docker Development

For the containerized environment:

* [Docker Desktop](https://docs.docker.com/get-docker/)
* Docker Engine
* Docker Compose v2

## Frontend

* [Node.js](https://nodejs.org/) 24.x
* npm

---

# Environment Options

TradeAI supports two development modes.

## Option 1 — Docker

Docker Compose runs the infrastructure services together:

```text
TradeAI API
     │
     ├── PostgreSQL
     ├── Redis
     └── Qdrant
```

This is the recommended setup when Docker and virtualization are available.

## Option 2 — Local Development

Docker is **not required**.

The backend can run directly on Windows/Linux/macOS using:

```text
TradeAI API
     │
     ├── Local PostgreSQL
     ├── Local Redis-compatible server
     └── Optional local Qdrant
```

On Windows, [Memurai](https://www.memurai.com/) can be used as the Redis-compatible service.

This setup is particularly useful on machines where Docker Desktop cannot run because hardware virtualization is unavailable or restricted by an administrator.

---

# Docker Setup

From the repository root:

```powershell
Copy-Item .env.docker .env
```

Then start the complete stack:

```bash
docker compose up --build
```

Wait until the services are healthy.

```powershell
docker compose ps
```

Expected

```
api        Running
frontend   Running
postgres   Healthy
redis      Healthy
qdrant     Healthy
ollama     Healthy
rag-models Exited (0)
```

Run the database migrations:

```powershell
docker compose exec api uv run alembic upgrade head
```

This initializes/upgrades the PostgreSQL schema using the repository's Alembic migrations.

Verify the API:

```powershell
curl.exe http://localhost:8000/health
```

Expected response:

```json
{"status": "ok"}
```

Check the API logs:

```powershell
docker compose logs api --tail 50
```

Expected response:

```
Application startup complete.
Uvicorn running on http://0.0.0.0:8000
```

Then open Swagger at [http://localhost:8000/docs](http://localhost:8000/docs) or the frontend at [http://localhost:3000](http://localhost:3000).

## Docker Services

| Service           | URL / Port                                                   |
| ----------------- | ------------------------------------------------------------ |
| API               | [http://localhost:8000](http://localhost:8000)               |
| API Health        | [http://localhost:8000/health](http://localhost:8000/health) |
| Swagger / OpenAPI | [http://localhost:8000/docs](http://localhost:8000/docs)     |
| Frontend          | [http://localhost:3000](http://localhost:3000)               |
| PostgreSQL        | localhost:5432                                               |
| Redis             | localhost:6379                                               |
| Qdrant            | [http://localhost:6333](http://localhost:6333)               |

Stop the complete stack:

```bash
docker compose down
```

Stop and remove volumes:

```bash
docker compose down -v
```

---

# Local Backend Setup

Docker is optional for backend development.

From the repository root:

```bash
cd backend
```

Install dependencies:

```bash
uv sync --frozen
```

This creates the project's virtual environment automatically:

```text
backend/
└── .venv/
```

No manual `pip install` is required.

Run the backend:

```bash
uv run python -m uvicorn app.main:app --reload
```

Or:

```bash
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open:

```text
http://127.0.0.1:8000/docs
```

## Complete Local Backend Setup (Quick Start)

For a fully reproducible local setup without Docker, follow this exact sequence:

1. Start local PostgreSQL.
2. Create the PostgreSQL user/database using the documented `tradeai` credentials (see [Local PostgreSQL Setup](#local-postgresql-setup)).
3. Start the Redis-compatible service (see [Local Redis Setup](#local-redis-setup)).
4. Create/use the local environment configuration:

   ```powershell
   Copy-Item .env.local .env
   ```

5. Enter `backend/`:

   ```bash
   cd backend
   ```

6. Install dependencies:

   ```bash
   uv sync --frozen
   ```

7. Run the database migrations:

   ```bash
   uv run alembic upgrade head
   ```

8. Start FastAPI:

   ```bash
   uv run python -m uvicorn app.main:app --reload
   ```

9. Verify:

   ```text
   http://127.0.0.1:8000/docs
   ```

Qdrant is optional and is not required for this setup — it is only needed once the future RAG/vector functionality is in use (see [Local Qdrant](#local-qdrant)).

---

# Local PostgreSQL Setup

The local development configuration uses:

```text
localhost:5432
```

Example connection:

```text
postgresql+asyncpg://tradeai:tradeai@localhost:5432/tradeai
```

Create the PostgreSQL database and user according to the local PostgreSQL installation.

Example:

```sql
CREATE USER tradeai WITH PASSWORD 'tradeai';
CREATE DATABASE tradeai OWNER tradeai;
```

Verify the database:

```bash
psql -U tradeai -d tradeai
```

If `psql` is not available on Windows PATH, run it directly from the PostgreSQL installation directory, for example:

```powershell
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U tradeai -d tradeai
```

---

# Local Redis Setup

TradeAI requires a Redis-compatible service for caching and future asynchronous workloads.

## Windows

[Memurai](https://www.memurai.com/) can be used as a Redis-compatible replacement.

Verify that the service is running:

```powershell
Get-Service *memurai*
```

Expected:

```text
Status   Name      DisplayName
------   ----      -----------
Running  Memurai   Memurai
```

Verify that port `6379` is listening:

```powershell
netstat -ano | findstr 6379
```

TradeAI uses:

```text
redis://127.0.0.1:6379/0
```

for local caching.

---

# Local Qdrant

Qdrant is currently optional for local development.

Qdrant is required only when the future RAG/vector functionality is actually being used. It is not required for the current market-data, quantitative analytics, derivatives, and authentication functionality.

Docker already provides Qdrant at:

```text
http://qdrant:6333
```

When a local Qdrant instance is used, it is expected at:

```text
http://localhost:6333
```

---

# Environment Configuration

The repository supports environment-specific configuration.

Local

```powershell
Copy-Item .env.local .env
```

Docker

```powershell
Copy-Item .env.docker .env
```

## Docker Environment

Docker services communicate using Docker service names:

```env
DATABASE_URL=postgresql+asyncpg://tradeai:tradeai@postgres:5432/tradeai

REDIS_URL=redis://redis:6379/0

VECTOR_DB_URL=http://qdrant:6333
```

## Local Environment

Local services communicate through localhost:

```env
DATABASE_URL=postgresql+asyncpg://tradeai:tradeai@localhost:5432/tradeai

REDIS_URL=redis://127.0.0.1:6379/0

VECTOR_DB_URL=http://localhost:6333
```

The application code remains unchanged; only the environment configuration changes.

---

# Environment Variables

Example local configuration:

```env
# ============================================================
# Application
# ============================================================

APP_ENV=development
APP_DEBUG=true

# ============================================================
# Database
# ============================================================

DATABASE_URL=postgresql+asyncpg://tradeai:tradeai@localhost:5432/tradeai

# ============================================================
# Redis
# ============================================================

REDIS_URL=redis://127.0.0.1:6379/0

# ============================================================
# Vector Database
# ============================================================

VECTOR_DB_URL=http://localhost:6333

# ============================================================
# Authentication
# ============================================================

JWT_SECRET_KEY=change-me-in-production-must-be-at-least-32-bytes
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30
JWT_REFRESH_TOKEN_EXPIRE_DAYS=7

# ============================================================
# Market Data Cache
# ============================================================

MARKET_DATA_QUOTE_TTL_SECONDS=30
MARKET_DATA_HISTORY_TTL_SECONDS=300
MARKET_DATA_INDICES_TTL_SECONDS=60
MARKET_DATA_OPTIONS_TTL_SECONDS=30

# ============================================================
# LLM
# ============================================================

OPENAI_API_KEY=

# ============================================================
# Upstox
# ============================================================

UPSTOX_API_KEY=
UPSTOX_API_SECRET=
UPSTOX_ACCESS_TOKEN=

# ============================================================
# Zerodha
# ============================================================

ZERODHA_API_KEY=
ZERODHA_API_SECRET=

# ============================================================
# Celery
# ============================================================

CELERY_BROKER_URL=redis://127.0.0.1:6379/1
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/1
```

Never commit real credentials or API keys.

---

# Database Migrations

TradeAI uses Alembic for database schema management.

From `backend/`:

```bash
uv run alembic upgrade head
```

The migration system currently creates the application's core tables, including:

* Users
* User lifecycle fields
* User roles
* Audit logs
* System logs
* Stocks
* Market data

Check the current migration:

```bash
uv run alembic current
```

View migration history:

```bash
uv run alembic history
```

---

# Authentication

TradeAI provides JWT-based authentication.

## Register

```text
POST /api/v1/auth/register
```

Example:

```json
{
  "email": "user@example.com",
  "password": "StrongPassword123!",
  "password_confirm": "StrongPassword123!",
  "full_name": "User"
}
```

## Login

```text
POST /api/v1/auth/login
```

The endpoint returns:

* Access token
* Refresh token
* Token type
* Expiration information

Example:

```json
{
  "success": true,
  "data": {
    "access_token": "JWT_ACCESS_TOKEN",
    "refresh_token": "JWT_REFRESH_TOKEN",
    "token_type": "bearer",
    "expires_in": 1800
  },
  "meta": null
}
```

Protected endpoints use:

```text
Authorization: Bearer <access_token>
```

Swagger authentication can be configured through the **Authorize** button in:

```text
http://127.0.0.1:8000/docs
```

---

# Market Data

TradeAI uses a provider-independent market-data architecture.

The current system uses different providers according to the type of market data being requested.

Current providers include:

```text
Yahoo Finance
    │
    ├── Historical OHLCV
    ├── Real-time quotes
    └── Market indices

Upstox
    │
    └── NSE derivatives
         ├── Futures
         └── Options
```

The provider layer isolates external data sources from the application service layer.

This allows additional market-data and broker providers to be introduced without rewriting the core market-data services.

Current provider responsibilities:

* Yahoo Finance — equities, historical OHLCV, quotes and indices
* Upstox — NSE futures and options data

Additional providers can be integrated through the existing provider abstraction when required.

---

# Market Data Architecture

Market-data requests follow a provider-independent pipeline:

```text
API Request
     │
     ▼
MarketDataService
     │
     ├── Redis Cache
     │
     ├── Provider Selection
     │      │
     │      ├── Yahoo Finance
     │      │      ├── Historical OHLCV
     │      │      ├── Quotes
     │      │      └── Indices
     │      │
     │      └── Upstox
     │             ├── NSE Futures
     │             └── NSE Options
     │
     ├── Normalization
     │
     ├── Validation
     │
     └── PostgreSQL
```

The service layer remains independent of provider-specific response formats.

Provider-specific data is converted into TradeAI's normalized market-data models before being consumed by downstream services.

---

# Supported Market Data APIs

## Historical OHLCV

```text
GET /api/v1/market-data/history/{symbol}
```

Supported periods include:

```text
1d
5d
1mo
3mo
6mo
1y
5y
max
```

Supported intervals include:

```text
1m
5m
15m
1h
1d
1wk
```

Example:

```text
GET /api/v1/market-data/history/AAPL?period=1mo&interval=1d
```

The response contains:

* Timestamp
* Open
* High
* Low
* Close
* Volume
* Interval
* Provider
* Provider symbol

Historical candles are persisted to PostgreSQL.

---

# Real-Time Quotes

```text
GET /api/v1/market-data/quote/{symbol}
```

Example:

```text
GET /api/v1/market-data/quote/AAPL
```

Quote data includes:

* Current price
* Open
* High
* Low
* Previous close
* Volume
* Currency
* Exchange
* Company name
* Provider
* Provider symbol
* Fetch timestamp

Quotes are cached in Redis and are not persisted as historical candles.

---

# Market Indices

```text
GET /api/v1/market-data/indices
```

Current indices include:

* S&P 500
* Dow Jones
* NASDAQ
* NIFTY 50
* SENSEX

Each index provides:

* Price
* Absolute change
* Percentage change
* Provider information

---

# Options Chain

```text
GET /api/v1/market-data/options/{symbol}
```

The options service supports:

* Calls
* Puts
* Expiration
* Strike
* Last price
* Volume
* Open interest
* Provider metadata

The provider layer gracefully handles unavailable options data.

---

# Technical Analytics

TradeAI provides backend-driven quantitative technical analysis over historical OHLCV market data.

Technical calculations are performed centrally so that the frontend consumes a consistent set of computed features rather than independently recalculating indicators.

## Supported Indicators

The current analytics engine includes:

- Simple Moving Average (SMA)
- Exponential Moving Average (EMA)
- Relative Strength Index (RSI)
- Moving Average Convergence Divergence (MACD)
- Average True Range (ATR)
- Average Directional Index (ADX)
- Commodity Channel Index (CCI)
- Stochastic Oscillator
- Williams %R
- Bollinger Bands
- Rate of Change (ROC)
- Momentum
- Volume Weighted Average Price (VWAP)
- On-Balance Volume (OBV)
- Money Flow Index (MFI)
- Average Volume
- High/Low Range Percentage
- Rolling Mean
- Rolling Standard Deviation
- Rolling Volatility
- Rolling Z-Score

The analytics engine also supports:

- Ichimoku Cloud
- Rolling Volume Profile
- Point of Control (POC)
- Value Area High (VAH)
- Value Area Low (VAL)

## Feature Schema

Technical features are exposed through a versioned feature schema.

The current schema version is:

```text
1.0.0
```

The schema defines:

* Feature name
* Category
* Lookback period
* Unit
* Scope
* Availability
* Schema version

This provides a stable contract between quantitative calculations and consuming applications.

## Warm-Up Handling

Indicators requiring historical lookback periods are handled using explicit warm-up requirements.

The feature pipeline:

1. Retrieves the required OHLCV history.
2. Calculates the required warm-up period.
3. Computes the indicators.
4. Removes invalid warm-up rows where appropriate.
5. Returns the requested analysis period.

This prevents insufficient historical data from being incorrectly interpreted as valid indicator values.

## Technical Analytics Endpoint

```text
GET /api/v1/analytics/indicators/{symbol}
```

Example:

```text
GET /api/v1/analytics/indicators/RELIANCE.NS?period=1mo&interval=1d
```

The response contains:

* OHLCV data
* Calculated technical features
* Feature schema version
* Warm-up information
* Bar count
* Feature availability metadata

The calculation layer converts non-finite numerical values such as `NaN` and infinite values into JSON-safe null values.

## Feature Processing

The indicator engine validates usable OHLC data before calculation and safely handles:

* Missing values
* Non-finite numerical values
* Insufficient historical data
* Zero-volume periods
* Rolling-window warm-up periods

This keeps malformed provider data from producing invalid analytical output.

---

# NSE Derivatives and F&O Intelligence

TradeAI provides an NSE-focused derivatives analysis layer for futures and options.

The derivatives layer uses Upstox market data for NSE derivative instruments while keeping the provider isolated behind the market-data provider architecture.

The system supports both raw derivatives data and higher-level quantitative analytics.

## Futures

The futures layer retrieves available NSE futures contracts and exposes:

- Contract symbol
- Expiry date
- Last traded price
- Previous close
- Volume
- Open interest
- Previous open interest
- Open interest day high
- Open interest day low
- Lot size
- Tick size

Historical daily candle data is used as a fallback source for previous open interest when the current quote does not provide it.

This allows futures positioning analysis to distinguish between:

- Increasing open interest
- Decreasing open interest
- Price increases
- Price decreases
- Flat or insufficient price movement

Ambiguous combinations are reported as such rather than being forced into an incorrect bullish or bearish classification.

## Futures Endpoint

```text
GET /api/v1/derivatives/{symbol}/futures
```

Example:

```text
GET /api/v1/derivatives/RELIANCE.NS/futures
```

Multiple available expiries can be returned for the underlying.

## Options

The options layer provides NSE option-chain information including:

* Call and put contracts
* Expiry
* Strike
* Last traded price
* Volume
* Open interest
* Previous open interest
* Bid price
* Ask price
* Implied volatility
* Delta
* Gamma
* Theta
* Vega
* Probability of profit where provided
* Lot size
* Instrument information

The option-chain layer supports explicit expiry selection as well as relative expiry selection.

Supported relative expiry concepts include:

* Current week
* Next week
* Far week
* Current month
* Next month
* Far month

## Options Chain Endpoint

```text
GET /api/v1/derivatives/{symbol}/options
```

Example:

```text
GET /api/v1/derivatives/RELIANCE.NS/options?expiry=2026-09-29
```

## Derivatives Analytics

TradeAI derives quantitative derivatives metrics from the option chain and futures data.

Current analytics include:

* Put/Call Ratio based on open interest
* Put/Call Ratio based on volume
* Max Pain
* Highest call open interest
* Highest put open interest
* Largest call open-interest change
* Largest put open-interest change
* Open-interest derived support
* Open-interest derived resistance
* Unusual derivatives activity
* Implied-volatility regime
* Futures positioning
* Call positioning
* Put positioning
* Overall market bias
* Internal confidence score
* Data-quality status

## Put/Call Ratio

Two PCR measurements are calculated independently.

Open-interest PCR:

```text
Put OI / Call OI
```

Volume PCR:

```text
Put Volume / Call Volume
```

Both are retained because open interest and trading volume provide different views of derivatives activity.

## Max Pain

Max Pain is calculated from the available call and put open interest across strikes.

The calculation evaluates the total option-holder loss at each candidate settlement strike and identifies the strike producing the lowest aggregate loss.

Max Pain is reported only when sufficient call and put open-interest data is available.

## Open-Interest Support and Resistance

The derivatives analytics layer identifies:

* Support from significant put open interest
* Resistance from significant call open interest

These levels are derived from the observed option chain and are therefore analytical derivatives levels rather than guaranteed market support or resistance.

## Positioning Analysis

Futures positioning combines price movement and open-interest movement.

The system distinguishes between:

* Long buildup
* Short buildup
* Short covering
* Long unwinding
* OI buildup with unclear price direction
* OI unwinding with unclear price direction
* No material change

Small or flat price movements are not automatically classified as bullish or bearish positioning.

Options positioning similarly combines open-interest changes with option-premium movement.

Possible states include:

* Writing
* Long buildup
* Short covering
* Long unwinding
* OI buildup with premium direction unclear
* OI unwinding with premium direction unclear
* No material change

Premium changes are evaluated using an open-interest-weighted approach across the relevant option side.

## Implied Volatility Regime

The current system classifies the observed option-chain implied volatility into broad regimes:

```text
Low
Normal
Elevated
```

The classification is based on the observed option-chain IV distribution.

A single snapshot is intentionally not presented as IV expansion or contraction because determining expansion or contraction reliably requires comparison against historical IV observations.

## Unusual Activity

The derivatives activity engine identifies strikes showing significant activity based on:

* Volume relative to open interest
* Material open-interest changes

Each flagged activity record includes the underlying strike, side, volume, open interest, open-interest change and the reason for the activity classification.

## Derivatives Analytics Endpoint

```text
GET /api/v1/derivatives/{symbol}/analytics
```

Example:

```text
GET /api/v1/derivatives/RELIANCE.NS/analytics
```

An expiry can optionally be selected:

```text
GET /api/v1/derivatives/RELIANCE.NS/analytics?expiry=2026-09-29
```

The response combines:

```text
Underlying Price
      │
      ├── Futures
      │     ├── Price
      │     ├── Volume
      │     └── Open Interest
      │
      └── Options
            ├── Calls
            ├── Puts
            ├── PCR
            ├── Max Pain
            ├── OI Levels
            ├── Positioning
            └── IV Regime
                    │
                    ▼
             Derivatives Analysis
                    │
                    ▼
              Market Bias
```

## Data Quality

Derivatives responses expose data-quality information describing whether the available chain and futures data is:

* Complete
* Partial
* Unavailable

The response also records relevant counts and missing-field information.

This allows consumers to distinguish between a genuine analytical result and a result produced from incomplete provider data.

## Deterministic Market Bias

The current market-bias engine is deterministic and combines multiple derivatives signals rather than relying on a language model.

Inputs include:

* Put/Call Ratio
* Futures positioning
* Call positioning
* Put positioning
* Current spot price
* Open-interest levels

The resulting classification can indicate:

* Bullish
* Bearish
* Neutral

An internal confidence score accompanies the classification.

The confidence score represents the consistency and strength of the analytical inputs. It is not a probability of future returns or a guarantee of market direction.

## Derivatives Caching

Derivatives responses are cached using the existing Redis-compatible caching layer.

Option-chain cache keys include the selected expiry so that different expiry selections do not overwrite one another.

---

# Market Data Validation

TradeAI validates OHLCV data before persistence.

Validation includes:

### High / Low integrity

```text
High >= Low
```

### Open integrity

```text
Low <= Open <= High
```

### Close integrity

```text
Low <= Close <= High
```

### Volume integrity

```text
Volume >= 0
```

### Timestamp integrity

Future timestamps beyond the configured tolerance are rejected.

### Duplicate protection

Duplicate candles are detected using:

```text
(symbol, timestamp, interval)
```

and database uniqueness is enforced using:

```text
(stock_id, timestamp, interval)
```

This prevents malformed or duplicate market data from silently entering the trading database.

---

# Yahoo Finance Data Protection

The low-level Yahoo Finance client is isolated from the rest of the application.

It is responsible only for communicating with Yahoo Finance and parsing provider responses.

Invalid OHLC rows, including rows containing:

* NaN Open
* NaN High
* NaN Low
* NaN Close
* Invalid numeric values

are discarded before reaching the domain validation and persistence layers.

This prevents malformed provider data from reaching PostgreSQL.

---

# Database Persistence

TradeAI uses:

* SQLAlchemy 2.x
* AsyncSession
* asyncpg
* PostgreSQL
* Alembic

The market-data model stores:

```text
stock_id
timestamp
interval
open
high
low
close
volume
provider
provider_symbol
```

Prices use high-precision numeric database fields.

Market-data records use a unique constraint on:

```text
(stock_id, timestamp, interval)
```

The repository layer uses PostgreSQL conflict handling to prevent duplicate candle insertion.

---

# Repository Layer

TradeAI separates persistence logic from business logic.

Current repository capabilities include:

```text
get_latest()
get_history()
bulk_upsert()
```

This allows market-data services to operate independently from the underlying database implementation.

---

# Redis Caching

Market-data responses are cached through Redis-compatible infrastructure.

Current cache TTL configuration:

| Data            | Default TTL |
| --------------- | ----------: |
| Quotes          |  30 seconds |
| Historical data | 300 seconds |
| Indices         |  60 seconds |
| Options         |  30 seconds |

Cache keys are namespaced by data type and symbol.

Examples:

```text
market_data:quote:AAPL
market_data:history:AAPL:1mo:1d
market_data:indices
market_data:options:AAPL
```

For NSE derivatives, option-chain cache keys also include the selected expiry to prevent data from different expiries from being mixed.

Example:

```text
market_data:derivatives:options:RELIANCE.NS:2026-09-29
```

Futures and derivatives analytics use short-lived caching because open interest, volume and option-chain information can change rapidly during market hours.

This reduces unnecessary calls to external market-data providers.

---

# Application Configuration

TradeAI uses centralized configuration through:

* `pydantic-settings`
* Environment variables
* Environment-specific `.env` files

Configuration includes:

* Application settings
* Database connection
* Redis connection
* Vector database connection
* JWT settings
* Market-data cache settings
* LLM credentials
* Broker credentials
* Celery configuration

---

# Logging and Error Handling

The backend includes structured application logging with fields such as:

* Timestamp
* Log level
* Service
* Environment
* Logger
* Module
* Function
* Line
* Request ID
* Message

The API also uses structured error responses.

Example:

```json
{
  "success": false,
  "error": {
    "code": "AUTHENTICATION_ERROR",
    "message": "Invalid email or password.",
    "request_id": "..."
  }
}
```

This provides a consistent foundation for debugging and future observability infrastructure.

---

# Frontend Development

The frontend is built using Next.js, React, and Tailwind.

Node.js 22.x is required for the frontend.

If using nvm:

```bash
nvm use
```

The repository root contains `.nvmrc` specifying Node.js 22.

Install dependencies:

```bash
cd frontend
npm ci
```

Run the development server:

```bash
npm run dev
```

Open:

```text
http://localhost:3000
```

The frontend can communicate with:

```text
http://localhost:8000
```

whether the backend is running locally or through Docker.

---

# Quality Checks

Run from `backend/`:

```bash
uv sync --frozen
```

Lint:

```bash
uv run ruff check app config tests
```

Format check:

```bash
uv run ruff format --check app config tests
```

Type checking:

```bash
uv run mypy
```

Tests:

```bash
uv run pytest
```

Run the complete backend quality suite:

```bash
uv run ruff check app config tests
uv run ruff format --check app config tests
uv run mypy
uv run pytest
```

---

# Development Workflow

Recommended workflow:

```text
1. Pull latest code
        │
        ▼
2. Create / switch feature branch
        │
        ▼
3. uv sync --frozen
        │
        ▼
4. Start infrastructure
        │
        ├── Docker
        │
        └── Local PostgreSQL + Redis
        │
        ▼
5. Run Alembic migrations
        │
        ▼
6. Start FastAPI
        │
        ▼
7. Test through Swagger
        │
        ▼
8. Run Ruff / Mypy / Pytest
        │
        ▼
9. Commit
        │
        ▼
10. Push feature branch
```

---

# Git Branch Strategy

Branches should follow the naming convention:

```text
main
feature/<phase-name>
bugfix/<short-description>
refactor/<area>
docs/<topic>
```

Examples:

```text
feature/market-data
feature/feature-engineering
feature/ml-engine
feature/rag
feature/agents
bugfix/yahoo-parser
refactor/database
docs/architecture
```

`main` should remain deployable.

---

# Commit Convention

TradeAI follows Conventional Commits.

Examples:

```text
feat: add market data history endpoint
feat: add jwt authentication
fix: handle yahoo finance nan candles
fix: correct redis local configuration
refactor: improve market data repository
test: add yahoo client validation tests
docs: update local development setup
```

---

# Project Structure

Current repository structure. Third-party research/reference repositories live under `backend/Reference/` (`chronos-forecasting/`, `FinRL/`, `timesfm/`) and are collapsed below since their internal file trees belong to their own upstream projects, not TradeAI code. TradeAI's own external integration code (the Yahoo Finance client) lives separately under `backend/external/`:

```text
TradeAI/
│
├── .github/
│   └── workflows/
│       └── ci.yml
│
├── backend/
│   ├── alembic/
│   │   ├── versions/
│   │   │   ├── 300a3564cc60_add_user_role_column.py
│   │   │   ├── b3253645e930_add_stocks_and_market_data_tables.py
│   │   │   ├── c0a2fe1c0750_create_users_audit_logs_system_logs.py
│   │   │   └── ca5184213b3a_add_user_lifecycle_fields.py
│   │   ├── env.py
│   │   └── script.py.mako
│   │
│   ├── app/
│   │   ├── api/
│   │   │   ├── v1/
│   │   │   │   ├── agents/              # scaffolded
│   │   │   │   ├── analytics/
│   │   │   │   ├── auth/
│   │   │   │   ├── chat/                # scaffolded
│   │   │   │   ├── derivatives.py
│   │   │   │   ├── forecast/             # scaffolded
│   │   │   │   ├── health/
│   │   │   │   ├── learning/             # scaffolded
│   │   │   │   ├── market_data/
│   │   │   │   ├── notifications/        # scaffolded
│   │   │   │   ├── orders/               # scaffolded
│   │   │   │   ├── portfolio/            # scaffolded
│   │   │   │   ├── rag/                  # scaffolded
│   │   │   │   ├── research/             # scaffolded
│   │   │   │   ├── risk/                 # scaffolded
│   │   │   │   ├── system/               # scaffolded
│   │   │   │   ├── trades/               # scaffolded
│   │   │   │   ├── users/                # scaffolded
│   │   │   │   └── router.py
│   │   │   ├── dependencies.py
│   │   │   └── envelope.py
│   │   │
│   │   ├── core/
│   │   │   ├── constants.py
│   │   │   ├── exceptions.py
│   │   │   ├── lifespan.py
│   │   │   ├── middleware.py
│   │   │   ├── request_context.py
│   │   │   └── responses.py
│   │   │
│   │   ├── domain/
│   │   │   ├── enums/
│   │   │   ├── models/
│   │   │   └── schemas/
│   │   │       ├── audit_log.py
│   │   │       ├── health.py
│   │   │       ├── market_data.py
│   │   │       ├── stock.py
│   │   │       ├── system_log.py
│   │   │       └── user.py
│   │   │
│   │   ├── infrastructure/
│   │   │   ├── database/
│   │   │   │   ├── models/
│   │   │   │   │   ├── audit_log.py
│   │   │   │   │   ├── base_model.py
│   │   │   │   │   ├── market_data.py
│   │   │   │   │   ├── stock.py
│   │   │   │   │   ├── system_log.py
│   │   │   │   │   └── user.py
│   │   │   │   ├── repositories/
│   │   │   │   │   ├── base_repository.py
│   │   │   │   │   ├── market_data_repository.py
│   │   │   │   │   ├── stock_repository.py
│   │   │   │   │   └── user_repository.py
│   │   │   │   ├── base.py
│   │   │   │   ├── engine.py
│   │   │   │   └── session.py
│   │   │   ├── llm/              # scaffolded
│   │   │   ├── logging/
│   │   │   │   ├── config.py
│   │   │   │   ├── formatter.py
│   │   │   │   └── logger.py
│   │   │   ├── redis/
│   │   │   │   ├── client.py
│   │   │   │   └── market_data_cache.py
│   │   │   └── vector_db/        # scaffolded
│   │   │
│   │   ├── security/
│   │   │   ├── jwt.py
│   │   │   ├── password.py
│   │   │   ├── permissions.py
│   │   │   └── roles.py
│   │   │
│   │   ├── services/
│   │   │   ├── agents/                 # scaffolded
│   │   │   ├── broker/                 # scaffolded
│   │   │   ├── decision/               # scaffolded
│   │   │   ├── ensemble/               # scaffolded
│   │   │   ├── feature_engineering/
│   │   │   │   ├── calculator.py
│   │   │   │   ├── indicators.py
│   │   │   │   ├── options.py
│   │   │   │   ├── pipeline.py
│   │   │   │   └── schema.py
│   │   │   ├── forecasting/             # scaffolded
│   │   │   ├── market_data/
│   │   │   │   ├── providers/
│   │   │   │   │   ├── base.py
│   │   │   │   │   ├── upstox.py
│   │   │   │   │   └── yahoo.py
│   │   │   │   ├── normalizer.py
│   │   │   │   ├── service.py
│   │   │   │   ├── types.py
│   │   │   │   └── validator.py
│   │   │   ├── derivatives.py
│   │   │   ├── notification/            # scaffolded
│   │   │   ├── portfolio/               # scaffolded
│   │   │   ├── rag/                     # scaffolded
│   │   │   ├── risk/                    # scaffolded
│   │   │   ├── rlaif/                   # scaffolded
│   │   │   ├── trade_logger/            # scaffolded
│   │   │   └── auth_service.py
│   │   │
│   │   ├── tasks/
│   │   │   ├── celery_app.py
│   │   │   └── market_data_ingestion.py
│   │   │
│   │   └── main.py
│   │
│   ├── config/
│   │   └── settings.py
│   │
│   ├── Reference/
│   │   ├── chronos-forecasting/   # vendored Chronos forecasting library
│   │   ├── FinRL/                 # vendored FinRL reinforcement-learning library
│   │   └── timesfm/               # vendored TimesFM forecasting library
│   │
│   ├── external/
│   │   ├── upstox_client.py
│   │   └── yahoo_finance/
│   │       └── client.py
│   │
│   ├── tests/
│   │   ├── e2e/
│   │   ├── integration/
│   │   │   ├── conftest.py
│   │   │   ├── test_auth_api.py
│   │   │   ├── test_market_data_api.py
│   │   │   └── test_repositories.py
│   │   └── unit/
│   │       ├── test_exceptions.py
│   │       ├── test_health.py
│   │       ├── test_jwt_service.py
│   │       ├── test_logging.py
│   │       ├── test_market_data_normalizer.py
│   │       ├── test_market_data_service.py
│   │       ├── test_market_data_validator.py
│   │       ├── test_password_service.py
│   │       ├── test_roles_permissions.py
│   │       ├── test_settings.py
│   │       ├── test_yahoo_client.py
│   │       ├── test_derivatives_analytics.py
│   │       ├── test_options_provider.py
│   │       ├── test_upstox_derivatives.py
│   │       ├── test_upstox_client.py
│   │       └── test_yahoo_provider.py
│   │
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── uv.lock
│
├── docker/
│   ├── Dockerfile.api
│   └── Dockerfile.frontend
│
├── docs/
│   ├── IMPLEMENTATION_ROADMAP.md
│   └── SYSTEM_DESIGN.md
│
├── frontend/
│   ├── app/
│   │   ├── globals.css
│   │   ├── layout.tsx
│   │   └── page.tsx
│   ├── lib/
│   │   └── api.ts
│   ├── public/
│   ├── eslint.config.mjs
│   ├── next.config.ts
│   ├── package.json
│   ├── package-lock.json
│   └── tsconfig.json
│
├── .env.example
├── .gitattributes
├── .gitignore
├── .nvmrc
├── ARCHITECTURE.md
├── docker-compose.yml
└── README.md
```

`scaffolded` marks directories that currently contain only package initializers, reserved as landing points for the corresponding phase in the [Implementation Roadmap](docs/IMPLEMENTATION_ROADMAP.md) (e.g. `services/forecasting/`, `services/agents/`, `services/rag/`). They are listed here so the architecture is visible end-to-end, even though most of them are not yet implemented.

---

# API Documentation

When the backend is running, Swagger UI is available at:

```text
http://localhost:8000/docs
```

ReDoc:

```text
http://localhost:8000/redoc
```

OpenAPI schema:

```text
http://localhost:8000/openapi.json
```

---

# Health Check

The application exposes:

```text
GET /health
```

Expected response:

```json
{
  "status": "ok"
}
```

The health system verifies application readiness and infrastructure connectivity where configured.

---

# Current Data Flow

TradeAI currently supports multiple market-data paths depending on the requested data.

## Equity and Historical Market Data

```text
Yahoo Finance
      │
      ▼
YahooFinanceClient
      │
      ▼
Market Data Provider
      │
      ▼
MarketDataService
      │
      ├──────────────► Redis Cache
      │
      ▼
MarketDataValidator
      │
      ▼
MarketDataNormalizer
      │
      ▼
MarketDataRepository
      │
      ▼
PostgreSQL
      │
      ▼
FastAPI
      │
      ▼
Frontend / External Client
```

## NSE Derivatives

```text
Upstox
   │
   ├── NSE Futures
   │
   └── NSE Options
          │
          ▼
   Upstox Provider
          │
          ▼
   MarketDataService
          │
          ├──────────────► Redis Cache
          │
          ▼
   Normalized Derivatives Data
          │
          ▼
   Derivatives Analytics
          │
          ├── PCR
          ├── Max Pain
          ├── OI Levels
          ├── Positioning
          ├── IV Regime
          └── Market Bias
```

The derivatives analytics layer operates on normalized market data and does not require the frontend to perform quantitative calculations.

---

# Intelligence Pipeline

The current platform already provides the market-data and quantitative feature foundation required for the higher-level intelligence stack.

The broader intelligence pipeline is designed as:

```text
                    MARKET DATA
                         │
          ┌──────────────┴──────────────┐
          │                             │
          ▼                             ▼
 Quantitative Features          NSE Derivatives
          │                             │
          │                     ┌───────┴────────┐
          │                     │                │
          │                  Futures          Options
          │                     │                │
          │                     ├── OI          ├── PCR
          │                     ├── Positioning ├── Max Pain
          │                     └── Price/OI    ├── IV
          │                                    └── OI Levels
          │
          └──────────────┬──────────────┘
                         ▼
              ┌──────────────────────┐
              │ Quantitative Feature │
              │ Engineering          │
              │                      │
              │ RSI                  │
              │ EMA / SMA            │
              │ MACD                 │
              │ ATR                  │
              │ VWAP                 │
              │ Ichimoku             │
              │ Volume Profile       │
              │ Volatility           │
              │ Rolling Statistics   │
              │ Z-Score              │
              └──────────┬───────────┘
                         │
                         ▼
                ┌────────────────┐
                │ ML Signal Engine│
                │                │
                │ XGBoost        │
                │ Forecasting    │
                │ Classification │
                │ Explainability │
                └───────┬────────┘
                        │
                        ▼
                ┌────────────────┐
                │ RAG Knowledge  │
                │ System         │
                │                │
                │ News           │
                │ Filings        │
                │ Research       │
                │ Market Context │
                └───────┬────────┘
                        │
                        ▼
                ┌────────────────┐
                │ Agentic Layer  │
                │                │
                │ Research Agent │
                │ Analysis Agent │
                │ Risk Agent     │
                │ Decision Agent │
                └───────┬────────┘
                        │
                        ▼
                ┌────────────────┐
                │ Risk Engine    │
                │                │
                │ Position Size  │
                │ Exposure       │
                │ Stop Loss      │
                │ Limits         │
                │ Validation     │
                └───────┬────────┘
                        │
                        ▼
             ┌──────────────────────┐
             │ Execution Layer      │
             │                      │
             │ Paper Trading        │
             │ Upstox               │
             │ Zerodha              │
             │ Future Brokers       │
             └──────────────────────┘
```

The existing market-data, authentication, database, caching, configuration, and API layers are intended to remain stable while these intelligence and execution layers are added.

---

# Design Principles

TradeAI is being developed around several core principles:

### Modular

Each major capability is isolated behind a service or provider abstraction.

### Provider-independent

External market-data and broker providers can be replaced or extended without rewriting the core application.

### Data integrity first

Market data is validated before persistence.

### Cache-aware

Frequently requested market data is cached to reduce provider calls and latency.

### Async-first

The backend uses asynchronous database and API infrastructure where appropriate.

### Explainable

Future ML and agentic decisions are intended to expose the reasoning and data behind generated signals.

### Risk-first

AI-generated decisions should pass through deterministic risk validation before execution.

### Environment-independent

The application can run using Docker infrastructure or entirely local infrastructure.

### Incremental

Future phases extend the existing architecture rather than replacing already-stable components.

---

# Development Philosophy

TradeAI is intentionally being built incrementally.

The foundation is established first:

```text
Infrastructure
      ↓
Authentication
      ↓
Market Data
      ↓
Validation
      ↓
Persistence
      ↓
Caching
      ↓
Feature Engineering
      ↓
Machine Learning
      ↓
Knowledge / RAG
      ↓
Agents
      ↓
Risk
      ↓
Execution
```

Each layer should build upon the previous one while preserving backward compatibility wherever practical.

---

# License

See `LICENSE` when added.
## Phase 6 — Research Intelligence

TradeAI now includes an evidence-first research pipeline: normalized news providers (Google News RSS, GDELT and Wikipedia), deterministic deduplication, lightweight sentiment aggregation, Yahoo Finance fundamentals/events, BGE-M3/Qdrant retrieval, BGE reranking and local Qwen3-8B synthesis through Ollama. The frontend exposes this through the Research Intelligence panel.

The research API is authenticated and available at `POST /api/v1/research/analyze`; source retrieval can also be checked through `/api/v1/research/news` and `/api/v1/research/status`.


## Phase 6 Research & RAG

The Docker stack now includes the complete local research path: Google News RSS, GDELT, Wikipedia company context, normalized/deduplicated research documents, CPU BGE-M3 embeddings, Qdrant retrieval, BGE reranking, Yahoo Finance fundamentals/events, deterministic technical context, and local Qwen3-8B synthesis through Ollama. A one-shot `rag-models` service preloads the embedding and reranker models into a persistent Hugging Face cache so a fresh checkout can be started with `docker compose up --build -d`.

The browser-facing frontend is served at `http://localhost:3000`; the API is at `http://localhost:8000/docs`; Ollama is internal to Docker and exposed at `http://localhost:11434` for local diagnostics. The first clean deployment downloads the large RAG model weights and Qwen model; subsequent starts reuse Docker volumes.

## Reproducible Docker + Phase 6 RAG

A fresh checkout can be started from the repository root with:

```powershell
docker compose up --build -d
```

The Compose stack includes PostgreSQL, Redis, Qdrant, Ollama/Qwen3-8B, a one-shot Alembic migration service, a one-shot RAG model preload service, FastAPI, and the Next.js frontend. Persistent volumes retain the database, Qdrant vectors, Ollama models, and Hugging Face RAG model cache.

The first clean deployment can take significant time because PyTorch/CUDA dependencies, BGE-M3, BGE-reranker-v2-m3, and Qwen3-8B may need to be downloaded. Later starts reuse the volumes.

Open:

- Frontend: `http://localhost:3000`
- API/Swagger: `http://localhost:8000/docs`
- Ollama diagnostics: `http://localhost:11434/api/tags`
- Qdrant: `http://localhost:6333`

See [`docs/RAG_LIMITATIONS.md`](docs/RAG_LIMITATIONS.md) for the current RAG limitations and the planned retrieval improvements.

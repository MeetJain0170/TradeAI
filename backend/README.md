# TradeAI Backend

FastAPI backend for the TradeAI platform. See the root `README.md` and `docs/SYSTEM_DESIGN.md` for architecture.

## Local development

```bash
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Quality checks

```bash
uv run ruff check app config tests
uv run ruff format --check app config tests
uv run mypy
uv run pytest
```

## Tests

```bash
uv run pytest
```

Tests use `httpx2` (not `httpx`) as required by Starlette's `TestClient`.

## Phase 5 — Feature Engineering

The analytics layer now provides a versioned feature schema and a canonical `FeaturePipeline` that calculates technical, volume, volume-profile, return, and rolling-statistical features on warm-up history before trimming results to the requested period.

### Feature groups

- Trend: SMA, EMA, Ichimoku Cloud
- Momentum: RSI, Stochastic, Williams %R, ROC, CCI, MACD
- Volatility: ATR, Bollinger Bands, ATR percentage
- Trend strength: ADX, +DI, -DI
- Volume: OBV, MFI, VWAP, volume SMA
- Volume Profile: POC, VAH, VAL, value-area position
- Returns/statistics: 1/5/20-period returns, range, rolling mean/std/volatility, z-score
- Options snapshot: open-interest PCR and volume PCR

### Analytics endpoints

```text
GET /api/v1/analytics/schema
GET /api/v1/analytics/indicators/{symbol}?period=1mo&interval=1d
GET /api/v1/analytics/indicators/{symbol}?period=1y&interval=1d&include_options=true&expiry=current_month
GET /api/v1/analytics/pcr/{symbol}
```

The feature response includes OHLCV, calculated features, schema version, and the warm-up period used internally. Missing values caused by insufficient history are returned as JSON `null` rather than failing the request.

### Phase 5 validation

```bash
uv run pytest tests/unit/test_feature_engineering.py
uv run ruff check app config tests scripts
uv run mypy
python scripts/benchmark_features.py --bars 2000
```


## Futures & Options

NSE equity derivatives are sourced from Upstox market-data endpoints. The
derivatives layer resolves the underlying instrument, retrieves available
expiries, loads the selected option chain, and retrieves current futures
quotes.

### Derivatives analytics

- Futures LTP, volume, open interest, previous OI, lot size and basis
- Futures previous OI falls back to Upstox Historical Candle V3 when the REST quote snapshot does not provide it
- Calls and puts with LTP, volume, OI, OI change, bid/ask and Greeks
- IV, delta, gamma, theta, vega and probability of profit when supplied
- Aggregate OI and volume PCR
- Max pain
- Put-OI support zone and Call-OI resistance zone
- Futures long/short buildup and unwinding/covering classification, with a flat-price ambiguity state and nearest-expiry selection
- Options positioning uses OI change plus OI-weighted premium change; missing prior close never gets fabricated
- Call/put positioning from premium and OI changes
- High-activity strikes using volume-to-OI ratio and material OI-change rules
- Data-quality status reports whether derivatives inputs are complete, partial or unavailable

### Derivatives endpoints

```text
GET /api/v1/derivatives/{symbol}/futures
GET /api/v1/derivatives/{symbol}/options?expiry=2026-09-29
GET /api/v1/derivatives/{symbol}/pcr?expiry=2026-09-29
GET /api/v1/derivatives/{symbol}/analytics?expiry=2026-09-29
```

Set `UPSTOX_ACCESS_TOKEN` in `backend/.env`. The token is kept server-side
and is never sent to the frontend.

## Docker runtime

From the repository root:

```bash
docker compose up --build -d
```

The API container uses the Docker Redis hostname (`redis`) and PostgreSQL
hostname (`postgres`). Do not start a second local Uvicorn process while the
Compose API is running on port 8000.

For NSE derivatives, provide `UPSTOX_ACCESS_TOKEN` as a runtime environment
variable. Never commit the token or place it in the frontend.

## Phase 6 — RAG Foundation

The Phase 6 retrieval foundation is now wired into the backend. It provides a canonical document/chunk schema, deterministic chunk identifiers, local BGE-M3 embeddings, Qdrant REST storage/retrieval, BGE reranking, provenance-preserving evidence objects, and authenticated RAG endpoints.

### RAG endpoints

```text
POST /api/v1/rag/ingest
POST /api/v1/rag/search
GET  /api/v1/rag/status
```

The retrieval path is intentionally independent of Qwen3-8B:

```text
Document → Chunk → BGE-M3 → Qdrant → Top-K → BGE Reranker → Evidence
```

Qwen/Ollama can therefore remain unavailable while the knowledge layer is built and tested. See `RAG_SETUP.md` for local model dependency setup and configuration.

## Research Intelligence

Phase 6 combines live research sources with the existing market/technical stack. `POST /api/v1/research/analyze` orchestrates quote/history-derived technical context, Yahoo Finance fundamentals/events, RSS/GDELT/Wikipedia research, sentiment, Qdrant retrieval/reranking and local Qwen3-8B synthesis via Ollama. External documents are treated as untrusted evidence and never as instructions.

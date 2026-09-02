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
GET /api/v1/analytics/indicators/{symbol}?period=1y&interval=1d&include_options=true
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

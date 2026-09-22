/**
 * TradeAI API client.
 *
 * Every function in this file talks to the REAL FastAPI backend.
 * No market data is fabricated in the frontend.
 *
 * Backend:
 *   http://localhost:8000
 *
 * Frontend:
 *   http://localhost:3000
 */

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export type HealthStatus = {
  status: string;
};

export type IndexItem = {
  symbol: string;
  name: string;
  price: string;
  change: string | null;
  change_pct: string | null;
  provider: string;
  provider_symbol: string;
};

export type IndicesResponse = {
  indices: IndexItem[];
};

export type OHLCVBar = {
  timestamp: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: number;
  interval: string;
  provider: string;
  provider_symbol: string;
};

export type HistoryResponse = {
  symbol: string;
  interval: string;
  period: string;
  count: number;
  bars: OHLCVBar[];
};

export type IndicatorBar = {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  indicators: Record<string, number | null>;
};

export type PCRSummary = {
  put_call_ratio_oi: number | null;
  put_call_ratio_volume: number | null;
  put_open_interest: number | null;
  call_open_interest: number | null;
  put_volume: number | null;
  call_volume: number | null;
  contracts: number;
  source?: string | null;
  provider_note?: string | null;
  available?: boolean;
  max_pain?: number | null;
  expiry?: string | null;
};

export type IndicatorsResponse = {
  symbol: string;
  interval: string;
  period: string;
  count: number;
  feature_schema_version?: string;
  warmup_period?: string | null;
  bars: IndicatorBar[];
  options?: PCRSummary | null;
};

export type QuoteResponse = {
  symbol: string;
  price: string;
  open: string | null;
  high: string | null;
  low: string | null;
  prev_close: string | null;
  volume: number | null;
  currency: string | null;
  exchange: string | null;
  name: string | null;
  provider: string;
  provider_symbol: string;
  fetched_at: string;
};

export type ProfileResponse = Record<string, unknown>;

export type ApiResponse<T> = {
  success: boolean;
  data: T;
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
  } | null;
  meta?: Record<string, unknown> | null;
};

export type AuthTokenData = {
  access_token: string;
  refresh_token: string;
};

export type SymbolSearchResult = {
  symbol: string;
  name: string;
  exchange: string | null;
  quote_type: string | null;
  exchange_display: string | null;
};

export type SymbolSearchResponse = {
  query: string;
  count: number;
  results: SymbolSearchResult[];
};

// ---------------------------------------------------------------------------
// Symbol Search
// ---------------------------------------------------------------------------

export async function searchMarketSymbols(
  query: string,
  limit = 12,
): Promise<SymbolSearchResponse> {
  const trimmed = query.trim();

  if (!trimmed) {
    return {
      query: "",
      count: 0,
      results: [],
    };
  }

  const params = new URLSearchParams({
    q: trimmed,
    limit: String(limit),
  });

  return apiFetch<SymbolSearchResponse>(
    `/api/v1/market-data/search?${params.toString()}`,
  );
}

// ---------------------------------------------------------------------------
// API Error
// ---------------------------------------------------------------------------

export class ApiError extends Error {
  status?: number;
  code?: string;
  requestId?: string;

  constructor(
    message: string,
    status?: number,
    code?: string,
    requestId?: string,
  ) {
    super(message);

    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;

    Object.setPrototypeOf(this, ApiError.prototype);
  }
}

// ---------------------------------------------------------------------------
// Token Storage
// ---------------------------------------------------------------------------

let refreshPromise: Promise<string | null> | null = null;

export function getAccessToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }

  return window.localStorage.getItem("access_token");
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }

  return window.localStorage.getItem("refresh_token");
}

function storeTokens(data: AuthTokenData): void {
  if (typeof window === "undefined") {
    return;
  }

  window.localStorage.setItem(
    "access_token",
    data.access_token,
  );

  window.localStorage.setItem(
    "refresh_token",
    data.refresh_token,
  );
}

export function clearTokens(): void {
  if (typeof window === "undefined") {
    return;
  }

  window.localStorage.removeItem("access_token");
  window.localStorage.removeItem("refresh_token");
}

export function notifyAuthExpired(): void {
  if (typeof window === "undefined") {
    return;
  }

  window.dispatchEvent(
    new Event("tradeai-auth-expired"),
  );
}

// ---------------------------------------------------------------------------
// URL Helper
// ---------------------------------------------------------------------------

function buildUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) {
    return path;
  }

  if (!path.startsWith("/")) {
    return `${API_URL}/${path}`;
  }

  return `${API_URL}${path}`;
}

// ---------------------------------------------------------------------------
// Response Parsing
// ---------------------------------------------------------------------------

async function parseJson<T>(
  response: Response,
): Promise<T | null> {
  const contentType =
    response.headers.get("content-type") ?? "";

  if (
    !contentType
      .toLowerCase()
      .includes("application/json")
  ) {
    return null;
  }

  try {
    return (await response.json()) as T;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Authentication Refresh
// ---------------------------------------------------------------------------

export async function refreshAccessToken(): Promise<string | null> {
  if (typeof window === "undefined") {
    return null;
  }

  if (refreshPromise) {
    return refreshPromise;
  }

  const refreshToken = getRefreshToken();

  if (!refreshToken) {
    return null;
  }

  refreshPromise = (async () => {
    try {
      const response = await fetch(
        buildUrl("/api/v1/auth/refresh"),
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          cache: "no-store",
          body: JSON.stringify({
            refresh_token: refreshToken,
          }),
        },
      );

      const body =
        await parseJson<ApiResponse<AuthTokenData>>(
          response,
        );

      if (!response.ok) {
        clearTokens();
        notifyAuthExpired();
        return null;
      }

      if (
        !body?.success ||
        !body.data?.access_token ||
        !body.data?.refresh_token
      ) {
        clearTokens();
        notifyAuthExpired();
        return null;
      }

      storeTokens(body.data);

      return body.data.access_token;
    } catch (error) {
      if (
        error instanceof DOMException &&
        error.name === "AbortError"
      ) {
        throw error;
      }

      console.error(
        "[TradeAI] Token refresh failed:",
        error,
      );

      clearTokens();
      notifyAuthExpired();

      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

// ---------------------------------------------------------------------------
// Generic API Request
// ---------------------------------------------------------------------------

type ApiFetchOptions = RequestInit & {
  skipAuthRefresh?: boolean;
};

export async function apiFetch<T>(
  path: string,
  options: ApiFetchOptions = {},
): Promise<T> {
  const {
    skipAuthRefresh = false,
    ...requestOptions
  } = options;

  let accessToken = getAccessToken();

  const makeRequest = async (
    token: string | null,
  ): Promise<Response> => {
    const headers = new Headers(
      requestOptions.headers,
    );

    if (
      requestOptions.body != null &&
      !headers.has("Content-Type")
    ) {
      headers.set(
        "Content-Type",
        "application/json",
      );
    }

    if (token) {
      headers.set(
        "Authorization",
        `Bearer ${token}`,
      );
    } else {
      headers.delete("Authorization");
    }

    const url = buildUrl(path);

    console.log("[TradeAI] API REQUEST", {
      url,
      method: requestOptions.method ?? "GET",
      hasToken: Boolean(token),
    });

    try {
      const response = await fetch(url, {
        ...requestOptions,
        headers,
        cache: "no-store",
      });

      console.log("[TradeAI] API RESPONSE", {
        url,
        status: response.status,
        ok: response.ok,
      });

      return response;
    } catch (error: unknown) {
      /*
       * React/Next.js may cancel requests when:
       *
       * - the component unmounts
       * - the symbol changes
       * - the period changes
       * - Fast Refresh runs
       *
       * Cancellation is NOT a backend failure.
       */
      if (
        error instanceof DOMException &&
        error.name === "AbortError"
      ) {
        console.debug(
          "[TradeAI] Request cancelled:",
          url,
        );

        throw error;
      }

      /*
       * Some browsers/frameworks don't expose the
       * native error as a normal DOMException.
       */
      if (
        error instanceof Error &&
        error.name === "AbortError"
      ) {
        console.debug(
          "[TradeAI] Request cancelled:",
          url,
        );

        throw error;
      }

      /*
       * Log the actual error properties.
       *
       * Chromium often renders Error objects as {}
       * when passed directly to console.error().
       */
      console.error(
        "[TradeAI] NETWORK REQUEST FAILED",
        {
          url,
          method: requestOptions.method ?? "GET",
          hasToken: Boolean(token),
          name:
            error instanceof Error
              ? error.name
              : typeof error,
          message:
            error instanceof Error
              ? error.message
              : String(error),
          stack:
            error instanceof Error
              ? error.stack
              : undefined,
          error,
        },
      );

      throw new ApiError(
        error instanceof Error
          ? `Network request failed: ${error.message}`
          : `Unable to reach TradeAI backend at ${url}.`,
      );
    }
  };

  // -------------------------------------------------------------------------
  // First request
  // -------------------------------------------------------------------------

  let response = await makeRequest(
    accessToken,
  );

  // -------------------------------------------------------------------------
  // Refresh on 401
  // -------------------------------------------------------------------------

  if (
    response.status === 401 &&
    !skipAuthRefresh
  ) {
    accessToken = await refreshAccessToken();

    if (!accessToken) {
      throw new ApiError(
        "Authentication expired. Please log in again.",
        401,
        "AUTHENTICATION_EXPIRED",
      );
    }

    response = await makeRequest(
      accessToken,
    );
  }

  // -------------------------------------------------------------------------
  // HTTP Error
  // -------------------------------------------------------------------------

  if (!response.ok) {
    const errorBody =
      await parseJson<ApiResponse<unknown>>(
        response,
      );

    const message =
      errorBody?.error?.message ??
      `API request failed with status ${response.status}.`;

    const code =
      errorBody?.error?.code;

    const requestId =
      errorBody?.error?.request_id;

    throw new ApiError(
      message,
      response.status,
      code,
      requestId,
    );
  }

  // -------------------------------------------------------------------------
  // Successful Response
  // -------------------------------------------------------------------------

  const body =
    await parseJson<ApiResponse<T>>(
      response,
    );

  if (!body) {
    throw new ApiError(
      "Backend returned an invalid or empty JSON response.",
      response.status,
      "INVALID_RESPONSE",
    );
  }

  if (!body.success) {
    throw new ApiError(
      body.error?.message ??
      "API returned an unsuccessful response.",
      response.status,
      body.error?.code,
      body.error?.request_id,
    );
  }

  return body.data;
}

// ---------------------------------------------------------------------------
// Authentication
// ---------------------------------------------------------------------------

export async function loginUser(
  email: string,
  password: string,
): Promise<AuthTokenData> {
  let response: Response;

  try {
    response = await fetch(
      buildUrl("/api/v1/auth/login"),
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        cache: "no-store",
        body: JSON.stringify({
          email,
          password,
        }),
      },
    );
  } catch (error) {
    if (
      error instanceof DOMException &&
      error.name === "AbortError"
    ) {
      throw error;
    }

    console.error(
      "[TradeAI] Login network error:",
      error,
    );

    throw new ApiError(
      "Unable to reach the TradeAI backend.",
    );
  }

  const body =
    await parseJson<ApiResponse<AuthTokenData>>(
      response,
    );

  if (!response.ok || !body?.success) {
    throw new ApiError(
      body?.error?.message ??
      `Login failed: ${response.status}`,
      response.status,
      body?.error?.code,
      body?.error?.request_id,
    );
  }

  if (
    !body.data?.access_token ||
    !body.data?.refresh_token
  ) {
    throw new ApiError(
      "Login succeeded but the backend did not return authentication tokens.",
      response.status,
      "MISSING_AUTH_TOKENS",
    );
  }

  storeTokens(body.data);

  return body.data;
}

export async function registerUser(
  email: string,
  password: string,
  passwordConfirm: string,
): Promise<AuthTokenData> {
  let response: Response;

  try {
    response = await fetch(
      buildUrl("/api/v1/auth/register"),
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        cache: "no-store",
        body: JSON.stringify({
          email,
          password,
          password_confirm: passwordConfirm,
        }),
      },
    );
  } catch (error) {
    if (
      error instanceof DOMException &&
      error.name === "AbortError"
    ) {
      throw error;
    }

    console.error(
      "[TradeAI] Registration network error:",
      error,
    );

    throw new ApiError(
      "Unable to reach the TradeAI backend.",
    );
  }

  const body =
    await parseJson<
      ApiResponse<AuthTokenData | null>
    >(response);

  if (!response.ok || !body?.success) {
    throw new ApiError(
      body?.error?.message ??
      `Registration failed: ${response.status}`,
      response.status,
      body?.error?.code,
      body?.error?.request_id,
    );
  }

  if (
    body.data?.access_token &&
    body.data?.refresh_token
  ) {
    storeTokens(body.data);

    return body.data;
  }

  return loginUser(
    email,
    password,
  );
}

export async function logoutUser(): Promise<void> {
  const refreshToken =
    getRefreshToken();

  try {
    if (refreshToken) {
      await fetch(
        buildUrl("/api/v1/auth/logout"),
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          cache: "no-store",
          body: JSON.stringify({
            refresh_token: refreshToken,
          }),
        },
      );
    }
  } catch (error) {
    console.error(
      "[TradeAI] Backend logout failed:",
      error,
    );
  } finally {
    clearTokens();
    notifyAuthExpired();
  }
}

export async function fetchProfile(): Promise<ProfileResponse> {
  return apiFetch<ProfileResponse>(
    "/api/v1/auth/profile",
  );
}

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export async function fetchHealth(
  signal?: AbortSignal,
): Promise<HealthStatus> {
  let response: Response;

  try {
    response = await fetch(
      buildUrl("/health"),
      {
        method: "GET",
        cache: "no-store",
        signal,
      },
    );
  } catch (error) {
    if (
      error instanceof DOMException &&
      error.name === "AbortError"
    ) {
      throw error;
    }

    throw new ApiError(
      "Unable to reach the TradeAI backend health endpoint.",
    );
  }

  if (!response.ok) {
    throw new ApiError(
      "Backend health check failed.",
      response.status,
      "HEALTH_CHECK_FAILED",
    );
  }

  const body = await response.json();

  return body as HealthStatus;
}

// ---------------------------------------------------------------------------
// Market Data
// ---------------------------------------------------------------------------

export async function fetchIndices(): Promise<IndicesResponse> {
  return apiFetch<IndicesResponse>(
    "/api/v1/market-data/indices",
  );
}

export async function fetchQuote(
  symbol: string,
): Promise<QuoteResponse> {
  const trimmed = symbol.trim();

  if (!trimmed) {
    throw new ApiError(
      "A stock symbol is required.",
      400,
      "INVALID_SYMBOL",
    );
  }

  const encodedSymbol =
    encodeURIComponent(trimmed);

  return apiFetch<QuoteResponse>(
    `/api/v1/market-data/${encodedSymbol}`,
  );
}

export async function fetchHistory(
  symbol: string,
  period: string,
  interval: string = "1d",
): Promise<HistoryResponse> {
  const trimmed = symbol.trim();

  if (!trimmed) {
    throw new ApiError(
      "A stock symbol is required.",
      400,
      "INVALID_SYMBOL",
    );
  }

  const encodedSymbol =
    encodeURIComponent(trimmed);

  const params = new URLSearchParams({
    period,
    interval,
  });

  return apiFetch<HistoryResponse>(
    `/api/v1/market-data/history/${encodedSymbol}?${params.toString()}`,
  );
}

// ---------------------------------------------------------------------------
// Technical Analysis
// ---------------------------------------------------------------------------

export async function fetchIndicators(
  symbol: string,
  period: string,
  interval: string = "1d",
  signal?: AbortSignal,
): Promise<IndicatorsResponse> {
  const trimmed = symbol.trim();

  if (!trimmed) {
    throw new ApiError(
      "A stock symbol is required.",
      400,
      "INVALID_SYMBOL",
    );
  }

  const encodedSymbol =
    encodeURIComponent(trimmed);

  const params = new URLSearchParams({
    period,
    interval,
  });

  return apiFetch<IndicatorsResponse>(
    `/api/v1/analytics/indicators/${encodedSymbol}?${params.toString()}`,
    {
      signal,
    },
  );
}

export async function fetchPCR(
  symbol: string,
  signal?: AbortSignal,
): Promise<PCRSummary> {
  const trimmed = symbol.trim();

  if (!trimmed) {
    throw new ApiError(
      "A stock symbol is required.",
      400,
      "INVALID_SYMBOL",
    );
  }

  const encodedSymbol = encodeURIComponent(trimmed);

  return apiFetch<PCRSummary>(
    `/api/v1/analytics/pcr/${encodedSymbol}`,
    { signal },
  );
}

// ---------------------------------------------------------------------------
// Options
// ---------------------------------------------------------------------------

export async function fetchOptionsRaw(
  symbol: string,
): Promise<unknown> {
  const trimmed = symbol.trim();

  if (!trimmed) {
    throw new ApiError(
      "A stock symbol is required.",
      400,
      "INVALID_SYMBOL",
    );
  }

  const encodedSymbol =
    encodeURIComponent(trimmed);

  return apiFetch<unknown>(
    `/api/v1/market-data/options/${encodedSymbol}`,
  );
}
export type FutureItem = {
  symbol: string;
  expiry: string;
  last_price: number | null;
  previous_close: number | null;
  volume: number | null;
  open_interest: number | null;
  previous_open_interest: number | null;
  oi_day_high: number | null;
  oi_day_low: number | null;
  lot_size: number | null;
  tick_size: number | null;
  underlying_symbol: string;
  provider: string;
  provider_symbol: string;
};

export type FuturesResponse = {
  symbol: string;
  count: number;
  provider_note: string | null;
  futures: FutureItem[];
};

export type DerivativeOption = {
  symbol: string;
  expiry: string;
  strike: number;
  option_type: "call" | "put" | string;
  last_price: number | null;
  volume: number | null;
  open_interest: number | null;
  provider: string;
  provider_symbol: string;
  delta: number | null;
  gamma: number | null;
  theta: number | null;
  vega: number | null;
  iv: number | null;
  pop: number | null;
  bid_price: number | null;
  ask_price: number | null;
  previous_open_interest: number | null;
  previous_close: number | null;
  lot_size: number | null;
};

export type DerivativesOptionResponse = {
  symbol: string;
  count: number;
  expiry: string | null;
  expiries: string[];
  provider_note: string | null;
  options: DerivativeOption[];
};

export type DerivativeLevel = {
  strike: number;
  open_interest: number | null;
  open_interest_change: number | null;
  open_interest_change_pct: number | null;
  volume: number | null;
  iv: number | null;
};

export type DerivativeActivity = {
  strike: number;
  option_type: "call" | "put" | string;
  volume: number;
  open_interest: number;
  volume_oi_ratio: number;
  open_interest_change: number | null;
  open_interest_change_pct: number | null;
  reason: string;
};

export type DerivativeDataQuality = {
  status: "complete" | "partial" | "unavailable" | string;
  options_count: number;
  futures_count: number;
  missing_fields: string[];
};

export type DerivativeAnalyticsResponse = {
  symbol: string;
  spot_price: number | null;
  selected_expiry: string | null;
  expiries: string[];
  call_open_interest: number | null;
  put_open_interest: number | null;
  call_volume: number | null;
  put_volume: number | null;
  pcr_oi: number | null;
  pcr_volume: number | null;
  max_pain: number | null;
  highest_call_oi: DerivativeLevel | null;
  highest_put_oi: DerivativeLevel | null;
  highest_call_oi_change: DerivativeLevel | null;
  highest_put_oi_change: DerivativeLevel | null;
  highest_call_volume: DerivativeLevel | null;
  highest_put_volume: DerivativeLevel | null;
  support_strike: number | null;
  resistance_strike: number | null;
  unusual_activity: DerivativeActivity[];
  iv_regime: string | null;
  futures: FutureItem[];
  options: DerivativeOption[];
  positioning: string | null;
  call_positioning: string | null;
  put_positioning: string | null;
  market_bias: string | null;
  confidence: number | null;
  provider_note: string | null;
  data_quality: DerivativeDataQuality;
};

export async function fetchFutures(symbol: string, signal?: AbortSignal): Promise<FuturesResponse> {
  return apiFetch<FuturesResponse>(`/api/v1/derivatives/${encodeURIComponent(symbol)}/futures`, { signal });
}

export async function fetchDerivativesOptions(
  symbol: string,
  expiry?: string,
  signal?: AbortSignal,
): Promise<DerivativesOptionResponse> {
  const params = expiry ? `?expiry=${encodeURIComponent(expiry)}` : "";
  return apiFetch<DerivativesOptionResponse>(
    `/api/v1/derivatives/${encodeURIComponent(symbol)}/options${params}`,
    { signal },
  );
}

export async function fetchDerivativesAnalytics(
  symbol: string,
  expiry?: string,
  signal?: AbortSignal,
): Promise<DerivativeAnalyticsResponse> {
  const params = expiry ? `?expiry=${encodeURIComponent(expiry)}` : "";
  return apiFetch<DerivativeAnalyticsResponse>(
    `/api/v1/derivatives/${encodeURIComponent(symbol)}/analytics${params}`,
    { signal },
  );
}

// ---------------------------------------------------------------------------
// Phase 6 — RAG
// ---------------------------------------------------------------------------

export type RAGEvidence = {
  document_id: string;
  chunk_id: string;
  content: string;
  title: string;
  source: string;
  source_url: string | null;
  document_type: string;
  symbol: string | null;
  published_at: string | null;
  retrieved_at: string | null;
  retrieval_score: number;
  rerank_score: number | null;
  rank: number;
  metadata: Record<string, unknown>;
  final_evidence_score: number | null;
  source_quality: number | null;
  source_tier: number | null;
  corroboration_count: number;
  source_primary: boolean;
  freshness_score: number | null;
  entity_relevance_score: number;
  decision_relevance_score: number;
};

export type RAGSearchResponse = {
  query: string;
  candidates: number;
  evidence: RAGEvidence[];
  collection: string;
  errors: string[];
  retrieval_status: string;
  diagnostics: Record<string, unknown>;
};

export type RAGSearchRequest = {
  query: string;
  symbol?: string;
  document_type?: string;
  source?: string;
  region?: string;
  source_tier?: number;
  top_k?: number;
  top_n?: number;
  score_threshold?: number;
  published_after?: string;
  published_before?: string;
  freshness_days?: number;
  horizon?: "short" | "medium" | "long";
};

export async function searchRAG(
  request: RAGSearchRequest,
): Promise<RAGSearchResponse> {
  return apiFetch<RAGSearchResponse>("/api/v1/rag/search", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

// ---------------------------------------------------------------------------
// Phase 6 — Research Intelligence
// ---------------------------------------------------------------------------

export type ResearchRequest = {
  symbol: string;
  question: string;
  top_k?: number;
  top_n?: number;
  refresh_news?: boolean;
  news_limit?: number;
  horizon?: "short" | "medium" | "long";
};

export type ResearchEvent = {
  event_id: string;
  symbol: string;
  event_type: string;
  event_date: string | null;
  title: string;
  source: string;
  source_url: string | null;
  importance: string;
  metadata: Record<string, unknown>;
};

export type ForecastResult = {
  symbol: string;
  horizon: "short" | "medium" | "long";
  model_name: string;
  model_version: string | null;
  status: "AVAILABLE" | "PARTIAL" | "UNAVAILABLE";
  timestamps: string[];
  point_forecast: number[];
  lower_bound: number[];
  upper_bound: number[];
  expected_return: number | null;
  direction: string;
  confidence: number;
  latency_ms: number;
  context_points: number;
  error: string | null;
};

export type ForecastEnsemble = {
  symbol: string;
  horizon: "short" | "medium" | "long";
  status: "AVAILABLE" | "PARTIAL" | "UNAVAILABLE";
  models: ForecastResult[];
  point_forecast: number[];
  lower_bound: number[];
  upper_bound: number[];
  expected_return: number | null;
  direction: string;
  confidence: number;
  agreement: string;
  score: number;
  latency_ms: number;
  model_count: number;
  available_model_count: number;
};

export type ResearchAnalysis = {
  symbol: string;
  question: string;
  summary: string;
  market_view: Record<string, string | null>;
  technical_analysis: {
    trend: string | null;
    momentum: string | null;
    volatility: string | null;
    rsi: number | null;
    macd: number | null;
    moving_averages: Record<string, number | null>;
    support: number[];
    resistance: number[];
  };
  fundamentals: {
    valuation: string | null;
    growth: string | null;
    profitability: string | null;
    financial_health: string | null;
  };
  news_sentiment: {
    overall: string;
    positive: number;
    neutral: number;
    negative: number;
    average_score: number | null;
    window: string;
    confidence: number | null;
    sources: string[];
  };
  catalysts: string[];
  risks: string[];
  upcoming_events: ResearchEvent[];
  overall_assessment: string;
  signal: string;
  signal_score: number | null;
  confidence: number | null;
  signal_components: Record<string, {
    score: number;
    weight: number;
    confidence: number;
  }>;
  confidence_breakdown: Record<string, number>;
  claims: ResearchClaim[];
  validation: Record<string, unknown>;
  decision_context: ResearchDecisionContext;
  evidence: RAGEvidence[];
  generated_at: string;
  data_quality: Record<string, string>;
  rag_diagnostics: Record<string, unknown>;
  forecast: ForecastEnsemble | null;
  trade_readiness: string;
  forecast_alignment: string;
};

export type ResearchDecisionContext = {
  bullish_confirmation: string[];
  bearish_confirmation: string[];
  key_unknowns: string[];
  trade_readiness: string;
  forecast_alignment: string;
  entry_zone: number[];
  invalidation: number | null;
  risk_reward: number | null;
};

export type ResearchClaim = {
  claim: string;
  evidence_ids: string[];
  importance: string;
  direction: string | null;
};

export async function analyzeResearch(
  request: ResearchRequest,
): Promise<ResearchAnalysis> {
  return apiFetch<ResearchAnalysis>("/api/v1/research/analyze", {
    method: "POST",
    body: JSON.stringify(request),
  });
}

export type ResearchStatusResponse = {
  ollama_available: boolean;
  qwen_model: string;
  qdrant_available: boolean;
  news_providers: string[];
  fundamentals_provider: string;
  sentiment_provider: string;
};

export async function fetchResearchStatus(): Promise<ResearchStatusResponse> {
  return apiFetch<ResearchStatusResponse>("/api/v1/research/status");
}

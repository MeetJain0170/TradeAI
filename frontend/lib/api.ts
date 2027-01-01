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
const isDev = process.env.NODE_ENV === "development";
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
  isin?: string | null;
  cik?: string | null;
  currency?: string | null;
  market?: string | null;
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
  signal?: AbortSignal,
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
    { signal },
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
// Authentication Refresh (Sliding Session Persistence - Never Logs Out on Blips)
// ---------------------------------------------------------------------------

function decodeJwtExpSeconds(token: string | null): number | null {
  if (!token) return null;
  try {
    const parts = token.split(".");
    if (parts.length < 2) return null;
    const b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = b64 + "=".repeat((4 - (b64.length % 4)) % 4);
    const payload = JSON.parse(atob(padded)) as { exp?: number };
    return typeof payload.exp === "number" ? payload.exp : null;
  } catch {
    return null;
  }
}

export function isAccessTokenExpiringSoon(bufferSeconds = 300): boolean {
  const exp = decodeJwtExpSeconds(getAccessToken());
  if (exp === null) return false;
  return Date.now() / 1000 >= exp - bufferSeconds;
}

if (typeof window !== "undefined") {
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && getRefreshToken() && isAccessTokenExpiringSoon(300)) {
      void refreshAccessToken();
    }
  });
}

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
        // Only log out on genuine auth rejection (401/403), NOT on 502/503 rolling deploys!
        if (response.status === 401 || response.status === 403) {
          clearTokens();
          notifyAuthExpired();
        }
        return null;
      }

      if (
        !body?.success ||
        !body.data?.access_token ||
        !body.data?.refresh_token
      ) {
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

      // Transient offline / laptop-wake blip: preserve tokens so user is never forcibly logged out
      console.warn(
        "[TradeAI] Transient token refresh network error (preserving session):",
        error,
      );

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
  if (!skipAuthRefresh && accessToken && getRefreshToken() && isAccessTokenExpiringSoon(120)) {
    const refreshed = await refreshAccessToken();
    if (refreshed) accessToken = refreshed;
  }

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

    if (isDev) {
      console.log("[TradeAI] API REQUEST", {
        url,
        method: requestOptions.method ?? "GET",
        hasToken: Boolean(token),
      });
    }

    try {
      const response = await fetch(url, {
        ...requestOptions,
        headers,
        cache: "no-store",
      });

      if (isDev) {
        console.log("[TradeAI] API RESPONSE", {
          url,
          status: response.status,
          ok: response.ok,
        });
      }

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
      await parseJson<
        ApiResponse<unknown> & {
          detail?: string | Array<{ loc?: unknown[]; msg?: string }>;
        }
      >(response);

    let detailMessage: string | undefined;
    if (typeof errorBody?.detail === "string") {
      detailMessage = errorBody.detail;
    } else if (Array.isArray(errorBody?.detail) && errorBody.detail.length > 0) {
      detailMessage = errorBody.detail
        .map((item) => {
          const loc = Array.isArray(item.loc) ? item.loc.join(" -> ") : "";
          const msg = item.msg ?? "Invalid value";
          return loc ? `${loc}: ${msg}` : msg;
        })
        .join("; ");
    }

    const message =
      errorBody?.error?.message ??
      detailMessage ??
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

export async function updateUserProfile(
  fullName: string | null,
): Promise<ProfileResponse> {
  return apiFetch<ProfileResponse>("/api/v1/auth/profile", {
    method: "PATCH",
    body: JSON.stringify({ full_name: fullName }),
  });
}

export async function changeUserPassword(
  currentPassword: string,
  newPassword: string,
  newPasswordConfirm: string,
): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/api/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify({
      current_password: currentPassword,
      new_password: newPassword,
      new_password_confirm: newPasswordConfirm,
    }),
  });
}

export async function verifyDeveloperAccess(
  username: string,
  password: string,
): Promise<{ authorized: boolean }> {
  return apiFetch<{ authorized: boolean }>("/api/v1/auth/verify-developer-access", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export type PersistedWatchlists = {
  active_id: string;
  groups: { id: string; name: string; symbols: string[] }[];
};

export async function fetchUserWatchlists(): Promise<PersistedWatchlists | null> {
  return apiFetch<PersistedWatchlists | null>("/api/v1/auth/watchlists");
}

export async function saveUserWatchlists(
  payload: PersistedWatchlists,
): Promise<PersistedWatchlists> {
  return apiFetch<PersistedWatchlists>("/api/v1/auth/watchlists", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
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
// Phase 6 - RAG
// ---------------------------------------------------------------------------

export type RAGEvidence = {
  document_id: string;
  chunk_id: string;
  content: string;
  title: string;
  source: string;
  source_url: string | null;
  citation_id: string | null;
  canonical_source: string | null;
  canonical_url: string | null;
  citation_status: string;
  citation_domain: string | null;
  citation_type: string;
  discovery_url: string | null;
  document_type: string;
  symbol: string | null;
  published_at: string | null;
  retrieved_at: string | null;
  retrieval_score: number;
  rerank_score: number | null;
  raw_rerank_score: number | null;
  rank: number;
  metadata: Record<string, unknown>;
  final_evidence_score: number | null;
  source_quality: number | null;
  source_tier: number | null;
  corroboration_count: number;
  source_primary: boolean;
  freshness_score: number | null;
  temporal_relevance_score: number | null;
  entity_relevance_score: number;
  decision_relevance_score: number;
  content_quality_score: number;
  content_quality_status: string;
  content_hash: string | null;
  corpus_origin: string;
  event_cluster_id: string | null;
};

export type RAGCitation = {
  citation_id: string;
  document_id: string;
  chunk_id: string;
  title: string;
  canonical_source: string;
  canonical_url: string;
  discovery_url: string | null;
  published_at: string | null;
  document_type: string;
  source_tier: number | null;
  primary: boolean;
  excerpt: string;
  content_hash: string | null;
  valid: boolean;
  validation_errors: string[];
  citation_status: string;
  citation_domain: string | null;
  citation_type: string;
  site_root: boolean;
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
// Phase 6 - Research Intelligence
// ---------------------------------------------------------------------------

export type ForecastHorizon = "short" | "medium" | "long";

export type ResearchRequest = {
  symbol: string;
  question?: string; // Optional - defaults to comprehensive analysis on backend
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
  consensus_status?: string;
  single_model_only?: boolean;
  individual_confidences?: Record<string, number>;
  failed_models?: Record<string, string>;
  ensemble_confidence?: number | null;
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
  context_evidence: RAGEvidence[];
  citations: RAGCitation[];
  evidence_status: string;
  evidence_confidence: number;
  evidence_confidence_caps: string[];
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
  claim_type?: string;
  confidence?: number;
  attribution?: string | null;
  limitations?: string | null;
};

export async function analyzeResearch(
  request: ResearchRequest,
  signal?: AbortSignal,
): Promise<ResearchAnalysis> {
  return apiFetch<ResearchAnalysis>("/api/v1/research/analyze", {
    method: "POST",
    body: JSON.stringify(request),
    signal,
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

export type AgentDirection = "BULLISH" | "BEARISH" | "NEUTRAL" | "UNAVAILABLE";
export type AgentMode = "DETERMINISTIC" | "LLM_SYNTHESIZED" | "FALLBACK";

export type AgentReport = {
  agent: string;
  role: string;
  summary: string;
  direction: AgentDirection;
  confidence: number;
  signals: string[];
  supporting_data: Record<string, unknown>;
  evidence_ids: string[];
  risks: string[];
  limitations: string[];
  mode: AgentMode;
  latency_ms: number;
  prompt_version: string | null;
  error: string | null;
};

export type DecisionEngineOutput = {
  action: "BUY" | "SELL" | "HOLD" | "NO-TRADE";
  signal: AgentDirection;
  score: number;
  confidence: number;
  confidence_cap_applied: string | null;
  component_scores: Record<string, number>;
  applied_weights?: Record<string, number>;
  regime_weighting_mode?: string;
  regime_weighting_note?: string;
  rationale: string[];
  conflicts: string[];
  three_way_reasoning?: {
    buy?: string;
    sell?: string;
    hold?: string;
  };
};

export type RiskEngineOutput = {
  approved: boolean;
  decision_after_risk: "BUY" | "SELL" | "HOLD" | "NO-TRADE";
  risk_score: number;
  recommended_position_pct: number;
  entry_price: number | null;
  stop_loss: number | null;
  take_profit: number | null;
  risk_reward_ratio: number | null;
  violated_rules: string[];
  warnings: string[];
};

export type RAGPipelineStage = {
  stage: string;
  status: "DONE" | "SKIPPED" | "EMPTY" | "FAILED";
  count: number;
  detail: string;
  latency_ms: number;
};

export type RAGPipelineTrace = {
  stages: RAGPipelineStage[];
  providers_used: string[];
  ingested_to_qdrant: number;
};

export type ConvictionPillar = {
  pillar: string;
  status: "BULLISH" | "BEARISH" | "NEUTRAL" | "WEAK";
  aligned: boolean;
  detail: string;
};

export type ConvictionSummary = {
  score_0_100: number;
  grade: "A+" | "A" | "B" | "C" | "NO-TRADE";
  aligned_count: number;
  total_pillars: number;
  headline: string;
  pillars: ConvictionPillar[];
};

export type MultiAgentAnalyzeRequest = {
  symbol: string;
  question?: string;
  horizon?: ForecastHorizon;
  use_llm?: boolean;
  enabled_agents?: string[];
  portfolio_equity?: number;
  existing_position_pct?: number;
  force_refresh?: boolean;
};

export type TradeHorizon = "intraday" | "swing" | "positional" | "long_term";
export type TradeAction = "BUY" | "SELL" | "HOLD" | "AVOID";
export type ConfidenceBand = "HIGH" | "MEDIUM" | "LOW" | "UNMEASURED";
export type EvidenceQualityBand = "STRONG" | "ADEQUATE" | "WEAK";

export type ConfidenceExplanation = {
  calibrated_pct: number | null;
  band: ConfidenceBand;
  sample_size: number;
  calibration_scope: string;
  evidence_quality: EvidenceQualityBand;
  evidence_cap_applied: string | null;
  plain_english: string;
};

export type HorizonRecommendation = {
  horizon: TradeHorizon;
  label: string;
  holding_period: string;
  action: TradeAction;
  short_sell_only: boolean;
  if_you_own: string;
  if_you_dont_own: string;
  entry_zone: number[];
  stop_loss: number | null;
  target_1: number | null;
  target_2: number | null;
  risk_reward_ratio: number | null;
  max_position_pct: number;
  valid_until: string;
  pricing_basis?: string;
  downgrade_reason: string | null;
  score: number;
  confidence: ConfidenceExplanation;
  simple_reasons: string[];
  what_changes_our_mind: string[];
};

export type TradePlan = {
  symbol: string;
  canonical_name: string;
  current_price: number | null;
  currency_symbol: string;
  evidence_quality: EvidenceQualityBand;
  evidence_summary: string;
  horizons: Partial<Record<TradeHorizon, HorizonRecommendation>>;
  disclaimer: string;
  generated_at: string;
};

export type ChartAnnotations = {
  recommended_indicators: string[];
  detected_patterns: string[];
  trend_verdict: string;
  summary: string;
  support_levels: number[];
  resistance_levels: number[];
  entry_zone: number[];
  stop_loss: number | null;
  target_1: number | null;
  target_2: number | null;
};

export type MultiAgentAnalysisResponse = {
  run_id: string;
  symbol: string;
  canonical_name: string;
  horizon: ForecastHorizon;
  question: string;
  evidence_status: string;
  evidence_confidence: number;
  agent_reports: AgentReport[];
  coordinator_report: AgentReport;
  advisory_risk_report: AgentReport;
  decision: DecisionEngineOutput;
  risk_validation: RiskEngineOutput;
  trade_plan?: TradePlan | null;
  chart_annotations?: ChartAnnotations | null;
  plain_english_summary?: string | null;
  company_overview?: string | null;
  research_memory?: {
    has_prior: boolean;
    prior_action?: string;
    current_action: string;
    action_changed?: boolean;
    prior_price?: number | null;
    price_delta_pct?: number | null;
    alpha_delta?: number | null;
    prior_reviewed_at?: string | null;
    delta_summary: string;
  } | null;
  ml_prediction?: {
    model_version?: string | null;
    alpha_score_0_100?: number | null;
    calibrated_win_prob?: number | null;
    raw_win_prob?: number | null;
    challenger_version?: string | null;
    challenger_win_prob?: number | null;
    oos_brier_score?: number | null;
    oos_roc_auc?: number | null;
    top_drivers?: string[];
  } | null;
  debate_result?: {
    triggered: boolean;
    trigger_reason: string;
    rounds_completed: number;
    max_rounds: number;
    disagreement_ratio: number;
    bull_claims: {
      claim_id: string;
      side: string;
      round_num: number;
      agent: string;
      confidence: number;
      thesis: string;
      evidence_refs: string[];
      target_claim_id?: string | null;
      invalidation_level?: string | null;
      status?: string;
      grounding_verified: boolean;
    }[];
    bear_claims: {
      claim_id: string;
      side: string;
      round_num: number;
      agent: string;
      confidence: number;
      thesis: string;
      evidence_refs: string[];
      target_claim_id?: string | null;
      invalidation_level?: string | null;
      status?: string;
      grounding_verified: boolean;
    }[];
    cancelled_facts?: {
      cancelled_fact_id: string;
      cancelled_date: string;
      cancelled_claim: string;
      superseding_fact_id: string;
      superseding_date: string;
      superseding_claim: string;
      topic_category: string;
      defeat_type: string;
      shared_amount_tokens: string[];
      credibility_toll: number;
      explanation: string;
    }[];
    undercut_defeaters?: {
      target_fact_id: string;
      source_agent: string;
      defeat_type: string;
      reason: string;
      haircut_pct: number;
    }[];
    credibility_toll?: number;
    rejected_ungrounded_count: number;
    bull_strength_score: number;
    bear_strength_score: number;
    net_judge_score?: number;
    convergence_delta: number;
    rubric?: Record<string, number>;
    verdict: string;
    size_multiplier: number;
    judge_rationale: string;
    bull_thesis?: string | null;
    bear_thesis?: string | null;
    adjudication?: string | null;
    latency_ms: number;
  } | null;
  system_health?: {
    system_health_score: number;
    status_grade: string;
    monitored_agents: number;
    crashed_agents: number;
    timeout_fallbacks: number;
    recommended_size_haircut: number;
    circuit_breakers: {
      code: string;
      agent: string;
      severity: string;
      action: string;
      detail: string;
    }[];
    agents: {
      agent: string;
      health_score: number;
      status: string;
      mode: string;
      latency_ms: number;
    }[];
  } | null;
  conviction?: ConvictionSummary | null;
  rag_trace?: RAGPipelineTrace | null;
  evidence?: RAGEvidence[];
  citations: RAGCitation[];
  timings_ms: Record<string, number>;
  prompt_versions: Record<string, string>;
  generated_at: string;
};

export type PipelineNodeEvent = {
  type?: string;
  node_id: string;
  stage?: string;
  status: "queued" | "running" | "done" | "fallback" | "error";
  elapsed_ms?: number | null;
  direction?: string | null;
  confidence?: number | null;
  detail?: string;
  ts_ms?: number;
};

export type AgentJobState = {
  job_id: string;
  symbol?: string;
  status: "RUNNING" | "COMPLETED" | "FAILED";
  stage: string;
  progress_pct: number;
  created_at?: string;
  events?: PipelineNodeEvent[];
  result?: MultiAgentAnalysisResponse | null;
  error?: string | null;
};

export type AgentRunSummary = {
  run_id: string;
  symbol: string;
  canonical_name: string;
  horizon: string;
  question: string;
  evidence_status: string;
  evidence_confidence: number;
  recommended_action: string;
  risk_approved: boolean;
  decision_after_risk: string;
  decision_score: number;
  decision_confidence: number;
  risk_score: number;
  recommended_position_pct: number;
  created_at: string | null;
};

export async function runMultiAgentAnalysis(
  request: MultiAgentAnalyzeRequest,
  signal?: AbortSignal,
): Promise<MultiAgentAnalysisResponse> {
  return apiFetch<MultiAgentAnalysisResponse>("/api/v1/agents/analyze", {
    method: "POST",
    body: JSON.stringify(request),
    signal,
  });
}

export async function fetchAgentRuns(
  symbol: string,
  limit = 5,
  signal?: AbortSignal,
): Promise<AgentRunSummary[]> {
  return apiFetch<AgentRunSummary[]>(
    `/api/v1/agents/runs/${encodeURIComponent(symbol)}?limit=${limit}`,
    { signal },
  );
}

export async function startAgentJob(
  request: MultiAgentAnalyzeRequest,
  signal?: AbortSignal,
): Promise<AgentJobState> {
  return apiFetch<AgentJobState>("/api/v1/agents/jobs", {
    method: "POST",
    body: JSON.stringify(request),
    signal,
  });
}

export async function pollAgentJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<AgentJobState> {
  return apiFetch<AgentJobState>(
    `/api/v1/agents/jobs/${encodeURIComponent(jobId)}`,
    { signal },
  );
}

export async function streamAgentJob(
  jobId: string,
  onUpdate: (state: AgentJobState) => void,
  signal?: AbortSignal,
): Promise<MultiAgentAnalysisResponse | null> {
  const token = getAccessToken();
  const res = await fetch(`${API_URL}/api/v1/agents/jobs/${encodeURIComponent(jobId)}/stream`, {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    signal,
  });
  if (!res.ok || !res.body) {
    throw new Error(`SSE unavailable (${res.status})`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalResult: MultiAgentAnalysisResponse | null = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop() ?? "";
    for (const part of parts) {
      const line = part.split("\n").find((l) => l.startsWith("data: "));
      if (!line) continue;
      const state = JSON.parse(line.slice(6)) as AgentJobState;
      onUpdate(state);
      if (state.status === "COMPLETED" && state.result) {
        finalResult = state.result;
      } else if (state.status === "FAILED") {
        throw new Error(state.error || "Multi-agent analysis failed.");
      }
    }
  }
  return finalResult;
}

export type QuickBriefNewsItem = {
  title: string;
  source: string;
  url: string | null;
  published_at: string | null;
  snippet: string;
};

export type QuickBriefResponse = {
  symbol: string;
  company_name: string;
  sector: string;
  overview: string;
  news: QuickBriefNewsItem[];
};

export async function fetchQuickBrief(
  symbol: string,
  signal?: AbortSignal,
): Promise<QuickBriefResponse> {
  return apiFetch<QuickBriefResponse>(
    `/api/v1/research/${encodeURIComponent(symbol)}/quick-brief`,
    { signal },
  );
}

export async function streamStockNews(
  symbol: string,
  onArticle: (item: QuickBriefNewsItem) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getAccessToken();
  const res = await fetch(
    `${API_URL}/api/v1/research/${encodeURIComponent(symbol)}/news-stream`,
    {
      headers: token ? { Authorization: `Bearer ${token}` } : undefined,
      signal,
    },
  );
  if (!res.ok || !res.body) return;
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const ev of events) {
      if (ev.includes("event: done")) return;
      const line = ev.split("\n").find((l) => l.startsWith("data: "));
      if (!line) continue;
      try {
        const parsed = JSON.parse(line.slice(6)) as QuickBriefNewsItem;
        if (parsed.title) onArticle(parsed);
      } catch {
        /* ignore malformed frame */
      }
    }
  }
}

export async function fetchTradePlan(
  symbol: string,
  signal?: AbortSignal,
): Promise<TradePlan> {
  return apiFetch<TradePlan>(
    `/api/v1/research/${encodeURIComponent(symbol)}/trade-plan`,
    { signal },
  );
}

// ---------------------------------------------------------------------------
// RAG Document Upload & Persistent Paper Trading / HITL
// ---------------------------------------------------------------------------

export type PaperAccountSummary = {
  starting_cash: number;
  cash_balance: number;
  invested_value: number;
  market_value: number;
  unrealized_pnl: number;
  realized_pnl: number;
  total_pnl: number;
  total_pnl_pct: number;
  total_equity: number;
  currency: string;
};

export type PaperPositionItem = {
  id: string;
  symbol: string;
  quantity: number;
  avg_entry_price: number;
  current_price: number;
  invested_value: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  currency: string;
  stop_loss: number | null;
  target_price: number | null;
};

export type TradeProposalItem = {
  id: string;
  symbol: string;
  side: "BUY" | "SELL";
  proposed_price: number;
  proposed_qty: number;
  stop_loss: number | null;
  target_price: number | null;
  conviction_grade: string | null;
  rationale: string | null;
  status: string;
  created_at: string;
};

export type PaperOrderItem = {
  id: string;
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  filled_price: number;
  total_value: number;
  realized_pnl: number | null;
  stop_loss: number | null;
  target_price: number | null;
  currency: string;
  status: string;
  notes: string | null;
  executed_at: string;
};

export type PaperPortfolioSnapshot = {
  account: PaperAccountSummary;
  positions: PaperPositionItem[];
  pending_proposals: TradeProposalItem[];
  orders: PaperOrderItem[];
};

export async function uploadRagDocument(payload: {
  symbol: string;
  filename: string;
  content_base64: string;
  title?: string;
}): Promise<{
  document_id: string;
  symbol: string;
  title: string;
  pages_parsed: number;
  chunks_ingested: number;
}> {
  return apiFetch("/api/v1/rag/upload-document", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchPaperPortfolio(
  signal?: AbortSignal,
): Promise<PaperPortfolioSnapshot> {
  return apiFetch<PaperPortfolioSnapshot>("/api/v1/trading/portfolio", { signal });
}

export async function executePaperOrder(payload: {
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  price: number;
  stop_loss?: number | null;
  target_price?: number | null;
  conviction_grade?: string | null;
  notes?: string | null;
  human_confirmed: boolean;
}): Promise<{
  order_id: string;
  symbol: string;
  side: string;
  quantity: number;
  filled_price: number;
  realized_pnl: number | null;
}> {
  return apiFetch("/api/v1/trading/paper/execute", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function approveTradeProposal(
  proposalId: string,
  payload: { approved_price?: number; approved_qty?: number },
): Promise<{
  order_id: string;
  symbol: string;
  side: string;
  quantity: number;
  filled_price: number;
  realized_pnl: number | null;
}> {
  return apiFetch(`/api/v1/trading/proposals/${encodeURIComponent(proposalId)}/approve`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function rejectTradeProposal(
  proposalId: string,
): Promise<{ proposal_id: string; status: string }> {
  return apiFetch(`/api/v1/trading/proposals/${encodeURIComponent(proposalId)}/reject`, {
    method: "POST",
  });
}

// ---------------------------------------------------------------------------
// Stages 1-5: Intelligence Scanner, Backtester, Copilot, Reflection & Kill Switch
// ---------------------------------------------------------------------------

export type MarketRegimeResponse = {
  regime: "RISK_ON" | "CAUTIOUS" | "RISK_OFF";
  risk_multiplier: number;
  guidance: string;
  us_vix: number | null;
  india_vix: number | null;
  indices: {
    symbol: string;
    name: string;
    available: boolean;
    price?: number;
    day_change_pct?: number;
    trend?: string;
  }[];
  generated_at: string;
};

export type OpportunityItem = {
  symbol: string;
  name?: string;
  sector?: string;
  market: "IN" | "US";
  currency: string;
  price: number;
  day_change_pct: number;
  ret_20d_pct: number;
  relative_strength_60d: number;
  rsi: number;
  volume_ratio: number;
  conviction_score: number;
  grade: string;
  action: string;
  stop_loss: number;
  target_1: number;
  risk_reward: number;
  reasons: string[];
};

export type BacktestResponse = {
  symbol: string;
  currency: string;
  strategy: string;
  period: string;
  initial_capital: number;
  final_equity: number;
  total_return_pct: number;
  benchmark_return_pct: number;
  alpha_vs_bh_pct: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown_pct: number;
  win_rate_pct: number;
  profit_factor: number;
  total_trades: number;
  costs_bps_roundtrip: number;
  equity_curve: { date: string; strategy: number; benchmark: number }[];
  trades: {
    entry_date: string;
    exit_date: string;
    entry_price: number;
    exit_price: number;
    pnl: number;
    return_pct: number;
    reason: string;
  }[];
};

export type TradeReflectionResponse = {
  closed_trades: number;
  total_orders: number;
  win_rate_pct: number;
  profit_factor: number;
  avg_win: number;
  avg_loss: number;
  net_realized_pnl: number;
  best_symbol: { symbol: string; pnl: number } | null;
  worst_symbol: { symbol: string; pnl: number } | null;
  lessons: string[];
};

export type PortfolioRiskStatus = {
  exposure_pct: number;
  max_single_position_pct: number;
  daily_realized_pnl: number;
  daily_loss_limit: number;
  circuit_breaker_tripped: boolean;
  alerts: string[];
  brokers: {
    broker: string;
    mode: string;
    region: string;
    configured: boolean;
    active: boolean;
  }[];
};

export async function fetchMarketRegime(force = false): Promise<MarketRegimeResponse> {
  const qs = force ? "?force=true" : "";
  return apiFetch<MarketRegimeResponse>(`/api/v1/intelligence/regime${qs}`);
}

export async function fetchOpportunities(
  market: "ALL" | "IN" | "US" = "ALL",
  force = false,
): Promise<{ market: string; count: number; opportunities: OpportunityItem[] }> {
  const qs = force ? `&force=true` : "";
  return apiFetch(`/api/v1/intelligence/opportunities?market=${market}${qs}`);
}

export async function scanCustomSymbols(
  symbols: string[],
): Promise<{ market: string; count: number; opportunities: OpportunityItem[] }> {
  return apiFetch("/api/v1/intelligence/scan-symbols", {
    method: "POST",
    body: JSON.stringify({ symbols }),
  });
}

export async function runStrategyBacktest(payload: {
  symbol: string;
  strategy:
    | "trend_momentum"
    | "mean_reversion"
    | "breakout"
    | "rsi_swing"
    | "supertrend_adx"
    | "bollinger_squeeze"
    | "donchian_turtle"
    | "macd_zero_cross"
    | "vwap_pullback"
    | "connors_rsi2"
    | "raschke_holy_grail"
    | "kaufman_kama_trend"
    | "weinstein_stage2"
    | "antonacci_dual_momentum"
    | "crabel_nr7_breakout";
  period: "1y" | "2y" | "3y" | "5y" | "10y";
  initial_capital?: number;
  brokerage_bps?: number;
  slippage_bps?: number;
}): Promise<BacktestResponse> {
  return apiFetch<BacktestResponse>("/api/v1/backtesting/run", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export type DSLRule = {
  indicator:
    | "price_vs_sma200"
    | "price_vs_sma50"
    | "price_vs_sma20"
    | "rsi_14"
    | "ret_20d_pct"
    | "ret_60d_pct"
    | "vol_ratio_20d"
    | "dist_52w_high_pct"
    | "atr_pct";
  op: "gt" | "lt" | "gte" | "lte";
  threshold: number;
  label?: string;
};

export type StrategyDSL = {
  name: string;
  universe: "IN" | "US" | "ALL" | "SINGLE";
  symbol?: string | null;
  lookback_years: number;
  entry_rules: DSLRule[];
  stop_loss_atr: number;
  take_profit_atr: number;
  max_hold_days: number;
  max_positions: number;
};

export async function compileNLStrategy(payload: {
  prompt: string;
  default_symbol?: string;
  use_llm?: boolean;
}): Promise<{ dsl: StrategyDSL; compiler: string }> {
  return apiFetch("/api/v1/backtesting/compile-nl", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export type RegimeSnapshot = {
  regime: "TRENDING_UP" | "TRENDING_DOWN" | "RANGE" | "HIGH_VOL_CHOP" | "BREAKOUT_COIL";
  confidence: number;
  adx14: number;
  bb_width_pctile: number;
  hurst: number;
  vol_ratio: number;
  efficiency_ratio: number;
  sma50_slope_pct: number;
  allowed_strategies: string[];
  stop_atr_mult: number;
  target_atr_mult: number;
  reward_risk_ratio: number;
  explanation: string;
};

export type RegimeWalkForwardResponse = {
  symbol: string;
  period: string;
  current_regime: RegimeSnapshot;
  routed_backtest: {
    return_pct: number;
    buy_and_hold_pct: number;
    trades: number;
    win_rate_pct: number;
    sharpe: number;
    max_drawdown_pct: number;
  };
  walk_forward: {
    folds_count: number;
    oos_avg_return_pct: number;
    oos_avg_sharpe: number;
    oos_worst_drawdown_pct: number;
    oos_total_trades: number;
    deflated_sharpe_prob: number;
    monte_carlo: {
      n_sims: number;
      return_p05_pct: number;
      return_p50_pct: number;
      return_p95_pct: number;
      max_dd_p05_pct: number;
      max_dd_p50_pct: number;
      max_dd_p95_pct: number;
    };
  };
};

export async function fetchRegimeWalkForward(
  symbol: string,
  period: "1y" | "2y" | "3y" | "5y" | "10y" = "2y",
  signal?: AbortSignal,
): Promise<RegimeWalkForwardResponse> {
  return apiFetch<RegimeWalkForwardResponse>(
    `/api/v1/backtesting/regime/${encodeURIComponent(symbol)}?period=${period}`,
    { signal },
  );
}

export type PortfolioBacktestRequest = {
  symbols: string[];
  market: "IN" | "US";
  period: "1y" | "2y" | "3y" | "5y" | "10y";
  initial_capital?: number;
  max_positions?: number;
  max_corr?: number;
};

export type PortfolioBacktestResponse = {
  symbols: string[];
  market: "IN" | "US";
  cost_bps: number;
  initial_capital: number;
  final_equity: number;
  total_return_pct: number;
  cagr_pct: number;
  sharpe: number;
  sortino: number;
  calmar: number;
  max_drawdown_pct: number;
  trades: number;
  win_rate_pct: number;
  profit_factor: number;
  turnover: number;
  deflated_sharpe_prob: number;
  hrp_weights?: Record<string, number>;
  conformal_risk?: {
    alpha: number;
    target_coverage: number;
    quantile_radius_pct: number;
    lower_pct: number;
    upper_pct: number;
    conformal_size_scalar: number;
  };
  monte_carlo: {
    n_sims: number;
    return_p05_pct: number;
    return_p50_pct: number;
    return_p95_pct: number;
    max_dd_p05_pct: number;
    max_dd_p50_pct: number;
    max_dd_p95_pct: number;
  };
  equity_curve: { date: string; equity: number }[];
  recent_trades: {
    symbol: string;
    strategy: string;
    regime: string;
    return_pct: number;
    exit_reason: string;
    exit_date: string;
  }[];
};

export async function runPortfolioSimulation(
  payload: PortfolioBacktestRequest,
  signal?: AbortSignal,
): Promise<PortfolioBacktestResponse> {
  return apiFetch<PortfolioBacktestResponse>("/api/v1/backtesting/portfolio", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function runDSLBacktest(
  dsl: StrategyDSL
): Promise<BacktestResponse & { stocks_scanned?: number; elapsed_sec?: number }> {
  return apiFetch("/api/v1/backtesting/run-dsl", {
    method: "POST",
    body: JSON.stringify(dsl),
  });
}

export async function askStockCopilot(payload: {
  symbol: string;
  question: string;
}): Promise<{
  symbol: string;
  question: string;
  answer: string;
  evidence_count: number;
  citations: RAGCitation[];
}> {
  return apiFetch("/api/v1/rag/ask", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchTradeReflection(): Promise<TradeReflectionResponse> {
  return apiFetch<TradeReflectionResponse>("/api/v1/trading/reflection");
}

export async function fetchPortfolioRiskStatus(): Promise<PortfolioRiskStatus> {
  return apiFetch<PortfolioRiskStatus>("/api/v1/trading/risk-status");
}

export async function triggerEmergencyKillSwitch(): Promise<{
  proposals_cancelled: number;
  positions_flattened: number;
  realized_pnl_booked: number;
}> {
  return apiFetch("/api/v1/trading/kill-switch", { method: "POST" });
}

export type CompareStockItem = {
  symbol: string;
  name: string;
  currency: string;
  sector: string;
  industry: string;
  price: number | null;
  day_change_pct: number | null;
  ret_20d_pct: number | null;
  ret_60d_pct: number | null;
  ret_1y_pct: number | null;
  rsi14: number | null;
  above_sma50: boolean;
  above_sma200: boolean;
  trend: "BULLISH" | "BEARISH" | "MIXED";
  market_cap: number | null;
  pe: number | null;
  pb: number | null;
  roe_pct: number | null;
  roce_pct: number | null;
  revenue_growth_pct: number | null;
  operating_margin_pct: number | null;
  debt_to_equity: number | null;
  free_cash_flow: number | null;
  dividend_yield_pct: number | null;
  composite_score: number;
  grade: "A+" | "A" | "B" | "C";
  overview: string;
};

export type CompareStocksResponse = {
  items: CompareStockItem[];
  winners: {
    overall?: string | null;
    momentum?: string | null;
    growth?: string | null;
    profitability?: string | null;
    value?: string | null;
  };
  generated_at: string;
};

export async function compareStocks(symbols: string[]): Promise<CompareStocksResponse> {
  return apiFetch<CompareStocksResponse>("/api/v1/intelligence/compare", {
    method: "POST",
    body: JSON.stringify({ symbols }),
  });
}

export type WatchlistAlertItem = {
  symbol: string;
  type: string;
  severity: "HIGH" | "MEDIUM" | "INFO";
  severity_tier?: "RED" | "ORANGE" | "YELLOW";
  direction: "BULLISH" | "BEARISH" | "CAUTION" | "INFO";
  category?: string;
  title: string;
  detail: string;
  recommended_action?: string;
  source?: string;
};

export async function fetchWatchlistAlerts(
  symbols: string[],
  force = false,
): Promise<{
  count: number;
  mode?: string;
  summary?: string;
  tier_counts?: { RED: number; ORANGE: number; YELLOW: number };
  alerts: WatchlistAlertItem[];
  generated_at: string;
}> {
  return apiFetch("/api/v1/intelligence/alerts", {
    method: "POST",
    body: JSON.stringify({ symbols, force }),
  });
}

export type PortfolioXRayResponse = {
  positions_count: number;
  invested_total: number;
  cash_pct: number;
  diversification_score: number;
  health_grade: "A" | "B" | "C" | "D";
  sector_exposure: { sector: string; market_value: number; weight_pct: number }[];
  currency_exposure: { currency: string; market_value: number; weight_pct: number }[];
  position_weights: {
    symbol: string;
    sector: string;
    currency: string;
    market_value: number;
    weight_invested_pct: number;
    weight_equity_pct: number;
  }[];
  alerts: { severity: string; symbol: string; title: string; detail: string }[];
};

export async function fetchPortfolioXRay(): Promise<PortfolioXRayResponse> {
  return apiFetch<PortfolioXRayResponse>("/api/v1/trading/xray");
}

export type MLModelMetrics = {
  version: string;
  role: string;
  trained_at: string;
  elapsed_sec: number;
  symbols_count: number;
  rows_train: number;
  rows_val: number;
  rows_test: number;
  split?: Record<string, string>;
  mlflow_run_id?: string | null;
  alpha_ranker: {
    family?: string;
    oos_rank_ic: number;
    oos_ic_ir: number;
    oos_top_bottom_decile_spread_pct: number;
    feature_importance: { feature: string; importance_pct: number }[];
  };
  meta_labeler: {
    family?: string;
    oos_brier_raw: number | null;
    oos_brier_calibrated: number | null;
    oos_ece: number | null;
    oos_roc_auc: number;
    oos_base_hit_rate_pct: number;
    oos_top20_hit_rate_pct: number;
    calibration_bins: {
      bin_low: number;
      bin_high: number;
      mean_predicted: number;
      actual_win_rate: number;
      count: number;
    }[];
    feature_importance: { feature: string; importance_pct: number }[];
  };
  model_benchmark?: {
    alpha_models?: {
      family: string;
      val_rank_ic: number;
      oos_rank_ic: number;
      oos_ic_ir: number;
      oos_decile_spread_pct: number;
      train_sec: number;
    }[];
    meta_models?: {
      family: string;
      val_roc_auc: number;
      oos_roc_auc: number;
      oos_brier: number | null;
      oos_ece: number | null;
      train_sec: number;
    }[];
  };
};

export type MLOpsOverviewResponse = {
  lakehouse: {
    available: boolean;
    rows: number;
    symbols: number;
    date_min?: string | null;
    date_max?: string | null;
    size_mb?: number;
  };
  registry: {
    ready: boolean;
    champion_version: string | null;
    challenger_version: string | null;
    champion: MLModelMetrics | null;
    challenger: MLModelMetrics | null;
    versions: MLModelMetrics[];
  };
  ledger: {
    total_logged: number;
    graded_count: number;
    pending_count: number;
    live_hit_rate_pct: number | null;
    live_brier_score: number | null;
    drift: {
      sample_size: number;
      max_psi: number;
      mean_psi: number;
      status: string;
      features: {
        feature: string;
        psi: number;
        status: string;
        train_mean?: number;
        live_mean?: number;
      }[];
    };
    shadow_arena?: {
      book_a_ml_only: { signals_count: number; graded_count: number; win_rate_pct: number | null; avg_return_pct: number | null };
      book_b_rules_rr: { signals_count: number; graded_count: number; win_rate_pct: number | null; avg_return_pct: number | null };
      book_c_full_committee: { signals_count: number; graded_count: number; win_rate_pct: number | null; avg_return_pct: number | null };
      vetoes_count: number;
      losses_avoided_by_veto: number;
    };
    recent_predictions: {
      id: string;
      symbol: string;
      horizon: string;
      model_version: string;
      challenger_version: string | null;
      predicted_action: string;
      predicted_win_prob: number | null;
      challenger_win_prob: number | null;
      alpha_score: number | null;
      entry_price: number;
      stop_loss: number | null;
      target_1: number | null;
      actual_outcome: string;
      realized_return_pct: number | null;
      created_at: string;
      graded_at: string | null;
    }[];
  };
  lora_eval?: {
    base_model: string;
    finetuned_model: string;
    eval_samples: number;
    base_json_valid_pct: number;
    finetuned_json_valid_pct: number;
    base_citation_faithfulness_pct: number;
    finetuned_citation_faithfulness_pct: number;
    base_avg_latency_sec: number;
    finetuned_avg_latency_sec: number;
    evaluated_at: string;
  } | null;
};

export async function fetchMLOpsOverview(): Promise<MLOpsOverviewResponse> {
  return apiFetch<MLOpsOverviewResponse>("/api/v1/mlops/overview");
}

export async function triggerMLGradeOutcomes(): Promise<Record<string, unknown>> {
  return apiFetch("/api/v1/mlops/grade-outcomes", { method: "POST" });
}

export async function triggerMLRetrain(role: "champion" | "challenger" = "challenger"): Promise<MLModelMetrics> {
  return apiFetch<MLModelMetrics>("/api/v1/mlops/retrain", {
    method: "POST",
    body: JSON.stringify({ role }),
  });
}

export async function triggerMLPromote(version?: string): Promise<Record<string, unknown>> {
  return apiFetch("/api/v1/mlops/promote", {
    method: "POST",
    body: JSON.stringify({ version: version ?? null }),
  });
}

export type BasketPreset = {
  id: string;
  name: string;
  description: string;
  symbols: string[];
  weights: number[];
};

export type BasketDiffItem = {
  symbol: string;
  weight_pct: number;
  price: number;
  current_shares: number;
  target_shares: number;
  delta_shares: number;
  side: "BUY" | "SELL" | "HOLD";
  estimated_value: number;
  stop_loss: number;
  target_price: number;
  session_status: string;
  blocked: boolean;
};

export type AuditTrailEvent = {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
};

export async function fetchBasketPresets(): Promise<BasketPreset[]> {
  return apiFetch<BasketPreset[]>("/api/v1/trading/baskets/presets");
}

export async function previewBasketRebalance(payload: {
  symbols: string[];
  weights?: number[];
  capital_budget: number;
  strict_hours?: boolean;
}): Promise<{ capital_budget: number; cash_available: number; diffs: BasketDiffItem[] }> {
  return apiFetch("/api/v1/trading/baskets/preview", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function executeBasketRebalance(payload: {
  basket_name: string;
  orders: BasketDiffItem[];
  human_confirmed: boolean;
  strict_hours?: boolean;
}): Promise<{ basket_name: string; executed: Record<string, unknown>[]; skipped: Record<string, unknown>[] }> {
  return apiFetch("/api/v1/trading/baskets/execute", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchAuditTrail(limit = 100): Promise<AuditTrailEvent[]> {
  return apiFetch<AuditTrailEvent[]>(`/api/v1/trading/audit-trail?limit=${limit}`);
}

// ---------------------------------------------------------------------------
// Phase U1-U5: Institutional Quant, Unbounded GraphRAG & 20Y Forensics API
// ---------------------------------------------------------------------------

export type QuantTearsheetResponse = {
  symbol: string;
  exchange_profile: {
    market: string;
    mic: string;
    exchange: string;
    currency: string;
    round_trip_cost_bps: number;
  };
  bars_analyzed: number;
  latest_price: number;
  barra_factor_model: {
    observations: number;
    alpha_annualized_pct: number;
    alpha_t_stat: number;
    r_squared: number;
    annualized_total_vol_pct: number;
    annualized_idiosyncratic_vol_pct: number;
    systematic_risk_share_pct: number;
    idiosyncratic_alpha_share_pct: number;
    investor_summary: string;
    factor_exposures: {
      factor: string;
      beta: number;
      t_stat: number;
      p_value: number;
      variance_contribution_pct: number;
      significant: boolean;
    }[];
  };
  volatility_econometrics: {
    gjr_garch_annual_vol_pct: number;
    gjr_asymmetric_leverage_gamma: number;
    gjr_persistence: number;
    har_rv_annual_vol_pct: number;
    yang_zhang_ohlc_annual_vol_pct: number;
    blended_forecast_annual_vol_pct: number;
    downside_leverage_effect_present: boolean;
  };
  execution_and_impact: {
    order_notional: number;
    order_shares: number;
    adv_notional: number;
    adv_participation_pct: number;
    square_root_impact_bps: number;
    half_spread_bps: number;
    total_expected_one_way_cost_bps: number;
    almgren_chriss_urgency_kappa: number;
    estimated_strategy_capacity_aum: number;
    execution_schedule: {
      slice: number;
      shares: number;
      pct_of_order: number;
      notional: number;
    }[];
  };
  accounting_forensics: {
    years_available: number;
    piotroski: {
      f_score: number;
      max_score: number;
      tier: string;
      signals: Record<string, number>;
      investor_badge: string;
    };
    beneish: {
      m_score: number;
      threshold: number;
      manipulation_flag: boolean;
      components: Record<string, number>;
      investor_badge: string;
    };
    solvency_and_eva: {
      altman_z_score: number;
      solvency_zone: string;
      sloan_accrual_ratio: number;
      roic_pct: number;
      wacc_pct: number;
      eva_spread_pct: number;
      value_creator: boolean;
      investor_badge: string;
    };
  };
  cpcv_validation: {
    combinatorial_splits: number;
    median_oos_sharpe: number;
    p10_oos_sharpe: number;
    p90_oos_sharpe: number;
    prob_oos_loss_pct: number;
  };
  wasserstein_drift: {
    wasserstein_distance: number;
    drift_z_ratio: number;
    regime_break_alert: boolean;
    recommended_risk_multiplier: number;
  };
  supply_chain_knowledge_graph: {
    symbol: string;
    nodes_count: number;
    edges_count: number;
    edges: {
      hop: number;
      source: string;
      relation: string;
      target: string;
      weight: number;
      valid_period: string;
    }[];
  };
  sec_xbrl_20y?: {
    available: boolean;
    years_covered?: number;
    earliest_fy?: number | null;
    latest_fy?: number | null;
  };
  investor_badges: string[];
};

export type QuantAlphaMineResponse = {
  universe_evaluated: string[];
  observations: number;
  worldquant_qlib_leaderboard: {
    alpha: string;
    rank_ic: number;
    ic_ir: number;
    t_stat: number;
    daily_turnover: number;
    grinold_expected_ir: number;
  }[];
  evolutionary_alpha_agent: {
    accepted_count: number;
    rejected_count: number;
    accepted_alphas: {
      name: string;
      hypothesis: string;
      expression: string;
      generation: number;
      ast_nodes: number;
      ast_depth: number;
      max_ast_similarity: number;
      max_peer_corr: number;
      rank_ic: number;
      ic_ir: number;
      t_stat: number;
      daily_turnover: number;
      latest_cross_sectional_scores: Record<string, number>;
    }[];
    rejected_alphas: {
      name: string;
      expression?: string;
      reason: string;
      generation: number;
    }[];
  };
};

export type QuantPortfolioOptimizeResponse = {
  base_currency: string;
  asset_currencies: Record<string, string>;
  observations: number;
  black_litterman: {
    weights: Record<string, number>;
    prior_equilibrium_returns_pct: Record<string, number>;
    posterior_bl_returns_pct: Record<string, number>;
    views_applied: number;
    expected_annual_return_pct: number;
    expected_annual_vol_pct: number;
    expected_sharpe: number;
    rmt_diagnostics: {
      q_ratio: number;
      marchenko_pastur_upper: number;
      signal_eigenvalues: number;
      noise_eigenvalues_cleaned: number;
      condition_number_before: number;
      condition_number_after: number;
      raw_eigenvalues: number[];
      cleaned_eigenvalues: number[];
    };
  };
  nco_weights: Record<string, number>;
  herc_weights: Record<string, number>;
  cvar_and_evt_tail: {
    cvar_optimal_weights: Record<string, number>;
    daily_var_95_pct: number;
    daily_cvar_95_pct: number;
    evt_gpd_shape_xi: number;
    evt_daily_var_99_pct: number;
    evt_daily_es_99_pct: number;
    recommended_quarter_kelly_exposure: number;
  };
  overfitting_firewall: {
    cscv_pbo: {
      pbo: number;
      pbo_pct: number;
      overfit_gate_passed: boolean;
      combinations_tested: number;
      is_oos_rank_corr: number;
    };
    hansen_spa_and_whites_rc: {
      best_strategy: string;
      whites_rc_p_value: number;
      hansen_spa_p_value: number;
      statistically_superior_5pct: boolean;
    };
  };
};

export type QuantStatArbResponse = {
  universe_size: number;
  observations: number;
  johansen_trace_stat_r0: number;
  johansen_max_eig_stat_r0: number;
  johansen_eigenvalues: number[];
  top_cointegrating_basket_weights: Record<string, number>;
  cointegrated_pairs_found: number;
  pairs: {
    pair: string;
    leg_y: string;
    leg_x: string;
    adf_t_stat: number;
    mackinnon_5pct_cv: number;
    cointegrated: boolean;
    kalman_hedge_beta: number;
    kalman_z_score: number;
    half_life_days: number;
    ou_signal: string;
    optimal_entry_z: number;
  }[];
};

export type MasterKnowledgeBaseResponse = {
  security_master: {
    total_indexed_securities: number;
    isin_mapped: number;
    cik_mapped: number;
    markets_breakdown: Record<string, number>;
    supported_exchanges: string[];
  };
  knowledge_base_links: Record<
    string,
    { name: string; jurisdiction: string; url: string; purpose: string }[]
  >;
};

export async function fetchQuantTearsheet(
  symbol: string,
  period = "2y",
  orderNotional = 250000,
  signal?: AbortSignal,
): Promise<QuantTearsheetResponse> {
  const enc = encodeURIComponent(symbol.trim().toUpperCase());
  return apiFetch<QuantTearsheetResponse>(
    `/api/v1/quant/tearsheet/${enc}?period=${encodeURIComponent(period)}&order_notional=${orderNotional}`,
    { signal },
  );
}

export async function runQuantAlphaMining(
  payload: {
    symbols: string[];
    period?: string;
    custom_expression?: string;
    generations?: number;
  },
  signal?: AbortSignal,
): Promise<QuantAlphaMineResponse> {
  return apiFetch<QuantAlphaMineResponse>("/api/v1/quant/alpha-mine", {
    method: "POST",
    body: JSON.stringify(payload),
    signal,
  });
}

export async function runQuantPortfolioOptimize(payload: {
  symbols: string[];
  period?: string;
  base_currency?: string;
  agent_views?: Record<string, unknown>[];
  risk_aversion?: number;
  max_weight?: number;
}): Promise<QuantPortfolioOptimizeResponse> {
  return apiFetch<QuantPortfolioOptimizeResponse>("/api/v1/quant/portfolio-optimize", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function runQuantStatArb(payload: {
  symbols: string[];
  period?: string;
}): Promise<QuantStatArbResponse> {
  return apiFetch<QuantStatArbResponse>("/api/v1/quant/stat-arb", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchMasterKnowledgeBase(): Promise<MasterKnowledgeBaseResponse> {
  return apiFetch<MasterKnowledgeBaseResponse>("/api/v1/quant/knowledge-base");
}

export type CompetitorPeersResponse = {
  available: boolean;
  sector?: string;
  peer_count?: number;
  peers: { symbol: string; price: number; ret_20d_pct: number; ret_60d_pct: number }[];
  peer_rank_20d?: string | null;
  industry_percentile_20d?: number | null;
  top_peer?: string | null;
};

export async function fetchCompetitorPeers(symbol: string): Promise<CompetitorPeersResponse> {
  return apiFetch<CompetitorPeersResponse>(
    `/api/v1/intelligence/peers/${encodeURIComponent(symbol.trim().toUpperCase())}`,
  );
}

// ---------------------------------------------------------------------------
// Institutional Hedge Fund Markov / Forward-HMM / Jump Model & 5-Pod Factory
// ---------------------------------------------------------------------------

export type MarkovPerfMetrics = {
  total_return_pct: number;
  cagr_pct: number;
  sharpe: number;
  sortino: number;
  max_drawdown_pct: number;
  annual_turnover: number;
  avg_exposure_pct: number;
  win_day_pct?: number;
};

export type MarkovStateMap = {
  BULL: number;
  SIDEWAYS: number;
  BEAR: number;
};

export type MarkovRegimeResponse = {
  available: boolean;
  symbol: string;
  mode: "vol_normalized" | "classic_5pct";
  observations: number;
  reason?: string;
  current_state: {
    observable: "BULL" | "SIDEWAYS" | "BEAR";
    hmm_forward: "BULL" | "SIDEWAYS" | "BEAR";
    jump_model: "BULL" | "SIDEWAYS" | "BEAR";
    consensus: string;
    agreement_score: number;
    hmm_posteriors_pct: MarkovStateMap;
  };
  stickiness_pct: MarkovStateMap;
  current_stickiness_pct: number;
  regime_half_life_days: number;
  next_day_odds_pct: MarkovStateMap;
  horizon_odds_pct: {
    "1d": MarkovStateMap;
    "5d": MarkovStateMap;
    "20d": MarkovStateMap;
    stationary: MarkovStateMap;
  };
  transition_counts: Record<"BULL" | "SIDEWAYS" | "BEAR", MarkovStateMap>;
  matrices_pct: Record<"P1" | "P5" | "P10" | "P20", Record<"BULL" | "SIDEWAYS" | "BEAR", MarkovStateMap>>;
  signals: {
    markov_signal_1d: number;
    markov_signal_5d: number;
    carver_scaled_forecast: number;
  };
  plain_english_summary: string;
  walk_forward_backtest: {
    warmup_bars: number;
    cost_bps: number;
    buy_and_hold: MarkovPerfMetrics;
    markov_walk_forward: MarkovPerfMetrics;
    consensus_jump_hmm: MarkovPerfMetrics;
  };
  recent_timeline: {
    date: string;
    close: number;
    observable_state: string;
    hmm_state: string;
    jump_state: string;
    markov_signal: number;
  }[];
  pinescript_v5: string;
};

export type InstitutionalPodItem = {
  id: string;
  name: string;
  description: string;
  carver_forecast: number;
  stance: "BULLISH" | "BEARISH" | "NEUTRAL";
  kill_switch_status: "ACTIVE" | "WARN" | "DELEVERAGED_50" | "KILL_SWITCH_LOCKED";
  current_drawdown_pct: number;
  kill_switch_triggers: number;
  deleveraged_days: number;
  risk_parity_weight_pct: number;
  metrics: MarkovPerfMetrics;
};

export type InstitutionalPodsResponse = {
  available: boolean;
  symbol: string;
  observations: number;
  cost_bps: number;
  target_annual_vol_pct: number;
  diversification_multiplier_idm: number;
  combined_carver_forecast: number;
  pod_consensus: {
    bullish_pods: number;
    bearish_pods: number;
    neutral_pods: number;
    total_pods: number;
    verdict: "BULLISH" | "BEARISH" | "NEUTRAL";
  };
  pods: InstitutionalPodItem[];
  combined_portfolio_metrics: MarkovPerfMetrics;
  buy_and_hold_metrics: MarkovPerfMetrics;
  almgren_chriss_execution: {
    market: string;
    order_notional: number;
    estimated_shares: number;
    adv_participation_pct: number;
    statutory_fees_bps: number;
    half_spread_bps: number;
    temporary_impact_bps: number;
    permanent_impact_bps: number;
    total_one_way_cost_bps: number;
    recommended_algo: string;
    recommended_slices: number;
  };
  millennium_risk_policy: {
    warn_drawdown_pct: number;
    half_risk_drawdown_pct: number;
    kill_switch_drawdown_pct: number;
  };
};

export async function fetchMarkovRegime(
  symbol: string,
  period = "5y",
  mode: "vol_normalized" | "classic_5pct" = "vol_normalized",
  signal?: AbortSignal,
): Promise<MarkovRegimeResponse> {
  const enc = encodeURIComponent(symbol.trim().toUpperCase());
  return apiFetch<MarkovRegimeResponse>(
    `/api/v1/quant/markov-regime/${enc}?period=${encodeURIComponent(period)}&mode=${encodeURIComponent(mode)}`,
    { signal },
  );
}

export async function fetchInstitutionalPods(
  symbol: string,
  period = "3y",
  orderNotional = 250000,
  signal?: AbortSignal,
): Promise<InstitutionalPodsResponse> {
  const enc = encodeURIComponent(symbol.trim().toUpperCase());
  return apiFetch<InstitutionalPodsResponse>(
    `/api/v1/quant/pods/${enc}?period=${encodeURIComponent(period)}&order_notional=${orderNotional}`,
    { signal },
  );
}

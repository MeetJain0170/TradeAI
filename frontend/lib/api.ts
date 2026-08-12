/**
 * TraderAI API client.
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
  close: number;
  indicators: Record<string, number | null>;
};

export type IndicatorsResponse = {
  symbol: string;
  interval: string;
  period: string;
  count: number;
  bars: IndicatorBar[];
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
  }
}

// ---------------------------------------------------------------------------
// Token storage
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
// URL helper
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
// Response parsing
// ---------------------------------------------------------------------------

async function parseJson<T>(
  response: Response,
): Promise<T | null> {
  const contentType =
    response.headers.get("content-type") ?? "";

  if (!contentType.toLowerCase().includes("application/json")) {
    return null;
  }

  try {
    return (await response.json()) as T;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// Authentication refresh
// ---------------------------------------------------------------------------

/**
 * Refresh the access token.
 *
 * The backend rotates the refresh token, so both returned tokens
 * are stored together.
 *
 * Only one refresh request can run at a time.
 */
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
      console.error(
        "[TraderAI] Token refresh failed:",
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
// Generic API request
// ---------------------------------------------------------------------------

type ApiFetchOptions = RequestInit & {
  skipAuthRefresh?: boolean;
};

/**
 * Generic API request.
 *
 * Behaviour:
 *
 * 1. Attach access token.
 * 2. Send request.
 * 3. If 401, refresh token.
 * 4. Retry exactly once.
 * 5. Parse the standard TraderAI response envelope.
 * 6. Throw ApiError for backend errors.
 */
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

    /*
     * Most TraderAI API endpoints use JSON.
     */
    if (!headers.has("Content-Type")) {
      headers.set(
        "Content-Type",
        "application/json",
      );
    }

    /*
     * Attach authentication when available.
     */
    if (token) {
      headers.set(
        "Authorization",
        `Bearer ${token}`,
      );
    } else {
      headers.delete("Authorization");
    }

    const url = buildUrl(path);

    try {
      return await fetch(url, {
        ...requestOptions,
        headers,
        cache: "no-store",
      });
    } catch (error) {
      /*
       * Native fetch errors normally mean:
       *
       * - backend unavailable
       * - CORS failure
       * - browser/network failure
       * - invalid URL
       * - connection refused
       */
      console.error(
        "[TraderAI] Network request failed:",
        {
          url,
          error,
        },
      );

      throw new ApiError(
        `Unable to reach TraderAI backend at ${url}. ` +
          "Check that the FastAPI server is running and that CORS allows the frontend origin.",
      );
    }
  };

  /*
   * First request.
   */
  let response = await makeRequest(
    accessToken,
  );

  /*
   * Access token expired.
   *
   * Refresh and retry exactly once.
   */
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

  /*
   * Backend HTTP error.
   */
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

  /*
   * Successful HTTP response.
   */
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
    console.error(
      "[TraderAI] Login network error:",
      error,
    );

    throw new ApiError(
      "Unable to reach the TraderAI backend.",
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
        }),
      },
    );
  } catch (error) {
    console.error(
      "[TraderAI] Registration network error:",
      error,
    );

    throw new ApiError(
      "Unable to reach the TraderAI backend.",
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

  /*
   * Some backends issue tokens immediately.
   */
  if (
    body.data?.access_token &&
    body.data?.refresh_token
  ) {
    storeTokens(body.data);

    return body.data;
  }

  /*
   * Otherwise registration succeeded and
   * we perform a real login.
   */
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
    /*
     * Local logout must still happen if
     * the backend is unavailable.
     */
    console.error(
      "[TraderAI] Backend logout failed:",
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
      "Unable to reach the TraderAI backend health endpoint.",
    );
  }

  if (!response.ok) {
    throw new ApiError(
      "Backend health check failed.",
      response.status,
      "HEALTH_CHECK_FAILED",
    );
  }

  const body =
    await response.json();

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
  const encodedSymbol =
    encodeURIComponent(
      symbol.trim(),
    );

  return apiFetch<QuoteResponse>(
    `/api/v1/market-data/${encodedSymbol}`,
  );
}

export async function fetchHistory(
  symbol: string,
  period: string,
  interval: string = "1d",
): Promise<HistoryResponse> {
  const encodedSymbol =
    encodeURIComponent(
      symbol.trim(),
    );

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
): Promise<IndicatorsResponse> {
  const encodedSymbol =
    encodeURIComponent(
      symbol.trim(),
    );

  const params = new URLSearchParams({
    period,
    interval,
  });

  return apiFetch<IndicatorsResponse>(
    `/api/v1/analytics/indicators/${encodedSymbol}?${params.toString()}`,
  );
}

// ---------------------------------------------------------------------------
// Options
// ---------------------------------------------------------------------------

/**
 * The backend options response has not been pinned
 * to a frontend schema yet, so return the real response
 * without inventing fields.
 */
export async function fetchOptionsRaw(
  symbol: string,
): Promise<unknown> {
  const encodedSymbol =
    encodeURIComponent(
      symbol.trim(),
    );

  return apiFetch<unknown>(
    `/api/v1/market-data/options/${encodedSymbol}`,
  );
}
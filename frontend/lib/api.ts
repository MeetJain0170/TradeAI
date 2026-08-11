/**
 * TraderAI API client.
 *
 * Every function in this file talks to the REAL FastAPI backend.
 * Nothing here fabricates data — if the backend errors, the caller
 * gets a real error to display.
 */

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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

export class ApiError extends Error {
  status?: number;
  code?: string;

  constructor(message: string, status?: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

// ---------------------------------------------------------------------------
// Token storage
// ---------------------------------------------------------------------------

/*
 * A single refresh request is shared by all API calls.
 *
 * This matters because several protected requests are made when
 * the dashboard loads. If the access token expires, we do NOT want
 * multiple requests to simultaneously rotate the same refresh token.
 */
let refreshPromise: Promise<string | null> | null = null;

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("refresh_token");
}

function storeTokens(data: AuthTokenData): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("access_token", data.access_token);
  localStorage.setItem("refresh_token", data.refresh_token);
}

export function clearTokens(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
}

export function notifyAuthExpired(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event("tradeai-auth-expired"));
}

// ---------------------------------------------------------------------------
// Refresh + generic authenticated fetch
// ---------------------------------------------------------------------------

/**
 * Refresh the access token using the long-lived refresh token.
 * The backend rotates the refresh token, so BOTH tokens are re-stored.
 */
export async function refreshAccessToken(): Promise<string | null> {
  if (typeof window === "undefined") return null;

  if (refreshPromise) return refreshPromise;

  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;

  refreshPromise = (async () => {
    try {
      const response = await fetch(`${API_URL}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ refresh_token: refreshToken }),
      });

      if (!response.ok) {
        clearTokens();
        notifyAuthExpired();
        return null;
      }

      const body: ApiResponse<AuthTokenData> = await response.json();

      if (!body.success || !body.data?.access_token || !body.data?.refresh_token) {
        clearTokens();
        notifyAuthExpired();
        return null;
      }

      storeTokens(body.data);
      return body.data.access_token;
    } catch (error) {
      console.error("Token refresh failed:", error);
      clearTokens();
      notifyAuthExpired();
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

/**
 * Generic authenticated API request.
 *
 * 1. Send request with current access token.
 * 2. If successful, return data.
 * 3. If 401, automatically refresh the access token.
 * 4. Retry the original request exactly once.
 * 5. If refresh fails, clear the session and throw.
 */
export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let accessToken = getAccessToken();
    
    const makeRequest = async (token: string | null): Promise<Response> => {

    const headers = new Headers(options.headers);
    headers.set("Content-Type", "application/json");
    if (token) headers.set("Authorization", `Bearer ${token}`);

    return fetch(`${API_URL}${path}`, {
      ...options,
      headers,
      cache: "no-store",
    });
  };

  let response = await makeRequest(accessToken);

  if (response.status === 401) {
    accessToken = await refreshAccessToken();

    if (!accessToken) {
      throw new ApiError("Authentication expired. Please log in again.", 401);
    }

    response = await makeRequest(accessToken);
  }

  if (!response.ok) {
    let message = `API request failed: ${response.status}`;
    let code: string | undefined;

    try {
      const errorBody: ApiResponse<unknown> = await response.json();
      if (errorBody.error?.message) message = errorBody.error.message;
      code = errorBody.error?.code;
    } catch {
      // Keep the generic HTTP error.
    }

    throw new ApiError(message, response.status, code);
  }

  const body: ApiResponse<T> = await response.json();

  if (!body.success) {
    throw new ApiError(body.error?.message ?? "API returned an unsuccessful response.");
  }

  return body.data;
}

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

export async function loginUser(email: string, password: string): Promise<AuthTokenData> {
  const response = await fetch(`${API_URL}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    body: JSON.stringify({ email, password }),
  });

  const body: ApiResponse<AuthTokenData> = await response.json();

  if (!response.ok || !body.success) {
    throw new ApiError(body.error?.message ?? `Login failed: ${response.status}`, response.status);
  }

  if (!body.data?.access_token || !body.data?.refresh_token) {
    throw new ApiError("Login succeeded but the backend did not return authentication tokens.");
  }

  storeTokens(body.data);
  return body.data;
}

/**
 * Register a new account.
 *
 * The backend's exact post-registration contract (whether it returns
 * tokens directly, or requires a follow-up login) isn't fully pinned
 * down, so we handle both: if tokens come back, use them; otherwise
 * fall back to a real login call with the same credentials.
 */
export async function registerUser(email: string, password: string): Promise<AuthTokenData> {
  const response = await fetch(`${API_URL}/api/v1/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    body: JSON.stringify({ email, password }),
  });

  const body: ApiResponse<AuthTokenData | null> = await response.json();

  if (!response.ok || !body.success) {
    throw new ApiError(body.error?.message ?? `Registration failed: ${response.status}`, response.status);
  }

  if (body.data?.access_token && body.data?.refresh_token) {
    storeTokens(body.data);
    return body.data;
  }

  // Registration succeeded but no tokens were issued — log in for real.
  return loginUser(email, password);
}

export async function logoutUser(): Promise<void> {
  const refreshToken = getRefreshToken();

  /*
   * Local logout always happens even if the backend call fails —
   * the session must not appear "stuck" to the user.
   */
  try {
    if (refreshToken) {
      await fetch(`${API_URL}/api/v1/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    }
  } catch (error) {
    console.error("Backend logout call failed (clearing session locally anyway):", error);
  } finally {
    clearTokens();
    notifyAuthExpired();
  }
}

export async function fetchProfile(): Promise<ProfileResponse> {
  return apiFetch<ProfileResponse>("/api/v1/auth/profile");
}

// ---------------------------------------------------------------------------
// Market data
// ---------------------------------------------------------------------------

export async function fetchHealth(signal?: AbortSignal): Promise<HealthStatus> {
  const response = await fetch(`${API_URL}/health`, { cache: "no-store", signal });
  if (!response.ok) throw new ApiError("Backend returned an error", response.status);
  return response.json();
}

export async function fetchIndices(): Promise<IndicesResponse> {
  return apiFetch<IndicesResponse>("/api/v1/market-data/indices");
}

export async function fetchQuote(symbol: string): Promise<QuoteResponse> {
  return apiFetch<QuoteResponse>(`/api/v1/market-data/${encodeURIComponent(symbol)}`);
}

export async function fetchHistory(
  symbol: string,
  period: string,
  interval: string = "1d",
): Promise<HistoryResponse> {
  return apiFetch<HistoryResponse>(
    `/api/v1/market-data/history/${encodeURIComponent(symbol)}?period=${encodeURIComponent(
      period,
    )}&interval=${encodeURIComponent(interval)}`,
  );
}

export async function fetchIndicators(
  symbol: string,
  period: string,
  interval: string = "1d",
): Promise<IndicatorsResponse> {
  return apiFetch<IndicatorsResponse>(
    `/api/v1/analytics/indicators/${encodeURIComponent(
      symbol,
    )}?period=${encodeURIComponent(
      period,
    )}&interval=${encodeURIComponent(
      interval,
    )}`,
  );
}

/**
 * Options endpoint exists on the backend but its response schema has not
 * been verified yet, so we surface the raw response rather than assuming
 * a shape and rendering fabricated fields.
 */
export async function fetchOptionsRaw(symbol: string): Promise<unknown> {
  return apiFetch<unknown>(`/api/v1/market-data/options/${encodeURIComponent(symbol)}`);
}

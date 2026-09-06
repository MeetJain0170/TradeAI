"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  API_URL,
  ApiError,
  fetchHealth,
  fetchHistory,
  fetchIndices,
  fetchProfile,
  fetchQuote,
  getAccessToken,
  getRefreshToken,
  logoutUser,
  refreshAccessToken,
  type HistoryResponse,
  type IndexItem,
  type ProfileResponse,
  type QuoteResponse,
} from "@/lib/api";
import { useWatchlist } from "@/lib/useWatchlist";
import AuthScreen from "@/components/AuthScreen";
import TradingHeader from "@/components/TradingHeader";
import MarketOverview from "@/components/MarketOverview";
import CandlestickChart from "@/components/CandlestickChart";
import QuotePanel from "@/components/QuotePanel";
import Watchlist from "@/components/Watchlist";
import AISignalPanel from "@/components/AISignalPanel";
import PortfolioPanel from "@/components/PortfolioPanel";
import DerivativesPanel from "@/components/DerivativesPanel";
import ResearchPanel from "@/components/ResearchPanel";

const QUOTE_POLL_MS = 30_000;
const INDICES_POLL_MS = 60_000;
const DEFAULT_SYMBOL = "RELIANCE.NS";

function messageFor(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.status === 404) return "Market data unavailable for this symbol.";
    return error.message;
  }
  if (error instanceof Error) return error.message;
  return fallback;
}

export default function Home() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);

  const [health, setHealth] = useState<"checking" | "online" | "offline">("checking");

  const [indices, setIndices] = useState<IndexItem[]>([]);
  const [indicesLoading, setIndicesLoading] = useState(true);
  const [indicesError, setIndicesError] = useState<string | null>(null);

  const [selectedSymbol, setSelectedSymbol] = useState(DEFAULT_SYMBOL);
  const [period, setPeriod] = useState("1mo");

  const [quote, setQuote] = useState<QuoteResponse | null>(null);
  const [history, setHistory] = useState<HistoryResponse | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const watchlist = useWatchlist();

  // Guards against race conditions when the user rapidly switches symbols:
  // only the response matching the latest requested symbol is applied.
  const quoteRequestRef = useRef(0);
  const historyRequestRef = useRef(0);

  // ---------------------------------------------------------------------
  // Auth bootstrap
  // ---------------------------------------------------------------------
  useEffect(() => {
    let mounted = true;

    async function initializeAuthentication() {
      const accessToken = getAccessToken();

      if (accessToken) {
        try {
          await fetchProfile();
          if (mounted) setAuthenticated(true);
          return;
        } catch {
          logoutUser();
        }
      }

      const refreshToken = getRefreshToken();

      if (!refreshToken) {
        if (mounted) setAuthenticated(false);
        return;
      }

      const newAccessToken = await refreshAccessToken();
      if (mounted) setAuthenticated(Boolean(newAccessToken));
    }

    initializeAuthentication();
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    function handleAuthExpired() {
      setAuthenticated(false);
      setProfile(null);
      setQuote(null);
      setHistory(null);
      setIndices([]);
    }

    window.addEventListener("tradeai-auth-expired", handleAuthExpired);
    return () => window.removeEventListener("tradeai-auth-expired", handleAuthExpired);
  }, []);

  // ---------------------------------------------------------------------
  // Backend health — public, runs regardless of auth state
  // ---------------------------------------------------------------------
  const checkBackend = useCallback(async () => {
    setHealth("checking");
    try {
      const data = await fetchHealth();
      setHealth(data.status === "ok" ? "online" : "offline");
    } catch {
      setHealth("offline");
    }
  }, []);

  useEffect(() => {
    checkBackend();
    const interval = setInterval(checkBackend, INDICES_POLL_MS);
    return () => clearInterval(interval);
  }, [checkBackend]);

  // ---------------------------------------------------------------------
  // Profile + indices once authenticated
  // ---------------------------------------------------------------------
  useEffect(() => {
    if (!authenticated) return;

    fetchProfile()
      .then(setProfile)
      .catch((error) => console.error("Failed to load profile:", error));
  }, [authenticated]);

  const loadIndices = useCallback(async () => {
    setIndicesLoading(true);
    setIndicesError(null);
    try {
      const data = await fetchIndices();
      setIndices(data.indices);
    } catch (error) {
      setIndicesError(messageFor(error, "Unable to load market indices."));
    } finally {
      setIndicesLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    loadIndices();

    function handleVisibility() {
      if (document.visibilityState === "visible") loadIndices();
    }

    const interval = setInterval(() => {
      if (document.visibilityState === "visible") loadIndices();
    }, INDICES_POLL_MS);

    document.addEventListener("visibilitychange", handleVisibility);
    return () => {
      clearInterval(interval);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [authenticated, loadIndices]);

  // ---------------------------------------------------------------------
  // Quote + history for the selected symbol, with race-condition guards
  // and visibility-aware polling for the quote.
  // ---------------------------------------------------------------------
  const loadQuote = useCallback(async (symbol: string) => {
    const requestId = ++quoteRequestRef.current;
    setQuoteLoading(true);
    setQuoteError(null);

    try {
      const data = await fetchQuote(symbol);
      if (quoteRequestRef.current === requestId) {
        setQuote(data);
      }
    } catch (error) {
      if (quoteRequestRef.current === requestId) {
        setQuoteError(messageFor(error, "Unable to load quote."));
        setQuote(null);
      }
    } finally {
      if (quoteRequestRef.current === requestId) {
        setQuoteLoading(false);
      }
    }
  }, []);

  const loadHistory = useCallback(async (symbol: string, selectedPeriod: string) => {
    const requestId = ++historyRequestRef.current;
    setHistoryLoading(true);
    setHistoryError(null);

    try {
      const data = await fetchHistory(symbol, selectedPeriod, "1d");
      if (historyRequestRef.current === requestId) {
        setHistory(data);
      }
    } catch (error) {
      if (historyRequestRef.current === requestId) {
        setHistoryError(messageFor(error, "Unable to load historical market data."));
        setHistory(null);
      }
    } finally {
      if (historyRequestRef.current === requestId) {
        setHistoryLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    loadQuote(selectedSymbol);
    loadHistory(selectedSymbol, period);
  }, [authenticated, selectedSymbol, period, loadQuote, loadHistory]);

  useEffect(() => {
    if (!authenticated) return;

    const interval = setInterval(() => {
      if (document.visibilityState === "visible") loadQuote(selectedSymbol);
    }, QUOTE_POLL_MS);

    return () => clearInterval(interval);
  }, [authenticated, selectedSymbol, loadQuote]);

  // ---------------------------------------------------------------------
  // Handlers
  // ---------------------------------------------------------------------
  function handleLogout() {
    logoutUser();
    setAuthenticated(false);
    setProfile(null);
    setQuote(null);
    setHistory(null);
    setIndices([]);
  }

  // ---------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------
  if (authenticated === null) {
    return (
      <main className="tr-shell relative flex min-h-screen items-center justify-center text-white">
        <div className="tr-ambient" />
        <div className="relative z-10 text-center">
          <div className="mx-auto h-7 w-7 animate-spin rounded-full border-2 border-white/10 border-t-emerald-400" />
          <p className="mt-4 text-sm text-gray-500">Initializing TradeAI…</p>
        </div>
      </main>
    );
  }

  if (!authenticated) {
    return <AuthScreen apiUrl={API_URL} health={health} onAuthenticated={() => setAuthenticated(true)} />;
  }

  const currentPrice = quote ? Number(quote.price) : null;

  return (
    <main className="tr-shell relative min-h-screen text-white">
      <div className="tr-ambient" />

      <div className="relative z-10">
        <TradingHeader
          apiUrl={API_URL}
          health={health}
          profile={profile}
          onSelectSymbol={(symbol) => {
            setQuote(null);
            setQuoteError(null);
            setSelectedSymbol(symbol);
          }}
          onLogout={handleLogout}
        />

        <div className="mx-auto w-full max-w-[1500px] space-y-5 px-3 py-5 sm:px-5 sm:py-7 lg:px-8 lg:py-8">
          <MarketOverview
            indices={indices}
            loading={indicesLoading}
            error={indicesError}
            onSelect={setSelectedSymbol}
          />

          <div className="grid gap-6 lg:grid-cols-3">
            <CandlestickChart
              symbol={selectedSymbol}
              history={history}
              loading={historyLoading}
              error={historyError}
              period={period}
              onPeriodChange={setPeriod}
              currentPrice={currentPrice}
            />

            <QuotePanel
              symbol={selectedSymbol}
              quote={quote}
              loading={quoteLoading}
              error={quoteError}
              onSymbolChange={setSelectedSymbol}
              onRefresh={() => loadQuote(selectedSymbol)}
              onAddToWatchlist={() => watchlist.add(selectedSymbol)}
              isInWatchlist={watchlist.symbols.includes(selectedSymbol)}
            />
          </div>

          <DerivativesPanel symbol={selectedSymbol} spotPrice={currentPrice} />

          <Watchlist
            symbols={watchlist.symbols}
            selectedSymbol={selectedSymbol}
            onSelect={setSelectedSymbol}
            onRemove={watchlist.remove}
          />

          <ResearchPanel symbol={selectedSymbol} />

          <AISignalPanel />

          <PortfolioPanel />

          <footer className="border-t border-white/[0.06] py-6 text-center text-[10px] text-white/20">
            TradeAI • Market intelligence for active traders
          </footer>
        </div>
      </div>
    </main>
  );
}
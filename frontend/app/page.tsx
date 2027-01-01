"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import {
  API_URL,
  ApiError,
  compareStocks,
  fetchAgentRuns,
  fetchCompetitorPeers,
  fetchHealth,
  fetchHistory,
  fetchPaperPortfolio,
  fetchProfile,
  fetchQuickBrief,
  fetchQuote,
  getAccessToken,
  getRefreshToken,
  logoutUser,
  pollAgentJob,
  startAgentJob,
  streamAgentJob,
  streamStockNews,
  type AgentRunSummary,
  type CompareStocksResponse,
  type ForecastHorizon,
  type HistoryResponse,
  type MultiAgentAnalysisResponse,
  type PaperAccountSummary,
  type PipelineNodeEvent,
  type ProfileResponse,
  type QuickBriefNewsItem,
  type QuickBriefResponse,
  type QuoteResponse,
} from "@/lib/api";
import { useWatchlist } from "@/lib/useWatchlist";
import {
  getUIMode,
  hasSeenTutorial,
  isDevModeUnlocked,
  markTutorialSeen,
  setDevModeUnlocked,
  setUIMode,
  type UIMode,
} from "@/lib/uiMode";
import { getTheme, initSystemThemeListener, setTheme } from "@/lib/theme";
import AuthScreen from "@/components/AuthScreen";
import Sidebar, { type WorkspaceTab } from "@/components/Sidebar";
import CommandHeader from "@/components/CommandHeader";
import CommandPalette from "@/components/CommandPalette";
import { useToast } from "@/components/ToastProvider";
import TradePlanCard from "@/components/TradePlanCard";
import PanelErrorBoundary from "@/components/PanelErrorBoundary";
import AnalysisWaitTheater from "@/components/AnalysisWaitTheater";
import SettingsTab from "@/components/SettingsTab";
import NewcomerTutorialModal from "@/components/NewcomerTutorialModal";
import {
  downloadMarkdownTearsheet,
  printInstitutionalTearsheet,
} from "@/lib/exportTearsheet";

const TabLoadingFallback = () => (
  <div className="tr-surface p-6 space-y-3 animate-pulse">
    <div className="h-5 w-48 rounded-lg" style={{ backgroundColor: "var(--glass-tile)" }} />
    <div className="h-32 w-full rounded-xl" style={{ backgroundColor: "var(--glass-tile)" }} />
  </div>
);

const AgentsTab = dynamic(() => import("@/components/AgentsTab"), { loading: TabLoadingFallback });
const EvidenceNewsTab = dynamic(() => import("@/components/EvidenceNewsTab"), { loading: TabLoadingFallback });
const OpportunitiesTab = dynamic(() => import("@/components/OpportunitiesTab"), { loading: TabLoadingFallback });
const CompareTab = dynamic(() => import("@/components/CompareTab"), { loading: TabLoadingFallback });
const BacktestTab = dynamic(() => import("@/components/BacktestTab"), { loading: TabLoadingFallback });
const AlgoDeskTab = dynamic(() => import("@/components/AlgoDeskTab"), { loading: TabLoadingFallback });
const QuantLabTab = dynamic(() => import("@/components/QuantLabTab"), { loading: TabLoadingFallback });
const PaperTradingTab = dynamic(() => import("@/components/PaperTradingTab"), { loading: TabLoadingFallback });
const ModelLabTab = dynamic(() => import("@/components/ModelLabTab"), { loading: TabLoadingFallback });

const CandlestickChart = dynamic(() => import("@/components/CandlestickChart"), {
  ssr: false,
  loading: () => (
    <section className="tr-glass p-5">
      <div className="h-[460px] animate-pulse rounded-xl border border-white/[0.06] bg-white/[0.02]" />
    </section>
  ),
});

const DEFAULT_ENABLED_AGENTS = [
  "technical",
  "chartpattern",
  "fundamental",
  "news",
  "forecast",
  "macro",
  "competitor",
  "backtest",
  "quanthedgefund",
];
const DEFAULT_SYMBOL = "RELIANCE.NS";
const DEFAULT_PERIOD = "6mo";
const HEALTH_POLL_MS = 60_000;
const QUOTE_POLL_MS = 60_000;

function messageFor(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export default function HomePage() {
  const [health, setHealth] = useState<"checking" | "online" | "offline">("checking");
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [profile, setProfile] = useState<ProfileResponse | null>(null);

  const [selectedSymbol, setSelectedSymbol] = useState<string>(DEFAULT_SYMBOL);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>("decision");
  const [uiMode, setUiModeState] = useState<UIMode>("consumer");
  const [devUnlocked, setDevUnlockedState] = useState<boolean>(false);
  const [tutorialOpen, setTutorialOpen] = useState<boolean>(false);
  const [cmdOpen, setCmdOpen] = useState<boolean>(false);
  const { pushToast } = useToast();

  useEffect(() => {
    setDevUnlockedState(isDevModeUnlocked());
    setUiModeState(getUIMode());
    return initSystemThemeListener();
  }, []);

  useEffect(() => {
    if (authenticated && !hasSeenTutorial()) {
      setTutorialOpen(true);
    }
  }, [authenticated]);

  // Permanently sync Developer Mode unlock from the user's persisted DB account role
  useEffect(() => {
    const role = typeof profile?.role === "string" ? profile.role.toLowerCase() : "";
    const isSuper = profile?.is_superuser === true;
    if (role === "admin" || isSuper) {
      setDevModeUnlocked(true);
      setDevUnlockedState(true);
    }
  }, [profile]);

  useEffect(() => {
    if (!authenticated) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [authenticated]);

  const handleToggleTheme = useCallback(() => {
    const next = getTheme() === "dark" ? "light" : "dark";
    setTheme(next);
    pushToast(next === "dark" ? "Fey Obsidian Dark" : "Private Wealth Alabaster", {
      detail: "Theme updated across your workspace.",
      tone: "info",
    });
  }, [pushToast]);

  const handleUiModeChange = useCallback(
    (next: UIMode) => {
      setUIMode(next);
      setUiModeState(next);
      if (next === "consumer" && (activeTab === "mlops" || activeTab === "agents" || activeTab === "quant")) {
        setActiveTab("decision");
      }
      pushToast(next === "dev" ? "Developer & Quant Mode" : "Investor Mode", {
        detail:
          next === "dev"
            ? "Unlocked Quant Lab, AI Agent Traces & Model Lab."
            : "Switched to calm editorial Investor layout.",
        tone: "info",
      });
    },
    [activeTab, pushToast]
  );

  const [quote, setQuote] = useState<QuoteResponse | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);

  const [period, setPeriod] = useState<string>(DEFAULT_PERIOD);
  const [history, setHistory] = useState<HistoryResponse | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const [horizon, setHorizon] = useState<ForecastHorizon>("medium");
  const [useLlm, setUseLlm] = useState<boolean>(true);
  const [enabledAgents, setEnabledAgents] = useState<string[]>(DEFAULT_ENABLED_AGENTS);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [analysisElapsedSec, setAnalysisElapsedSec] = useState<number>(0);
  const [lastAnalysisDurationSec, setLastAnalysisDurationSec] = useState<number | null>(null);
  const [progressPct, setProgressPct] = useState<number>(0);
  const [stageText, setStageText] = useState<string>("");
  const [liveNodeEvents, setLiveNodeEvents] = useState<Record<string, PipelineNodeEvent>>({});
  const [agentResult, setAgentResult] = useState<MultiAgentAnalysisResponse | null>(null);
  const [quickBrief, setQuickBrief] = useState<QuickBriefResponse | null>(null);
  const [streamedNews, setStreamedNews] = useState<QuickBriefNewsItem[]>([]);
  const [newsStreaming, setNewsStreaming] = useState<boolean>(false);
  const [preloadedCompare, setPreloadedCompare] = useState<{
    anchor: string;
    symbols: string[];
    data: CompareStocksResponse;
  } | null>(null);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [recentRuns, setRecentRuns] = useState<AgentRunSummary[]>([]);

  // Live Paper Portfolio summary for persistent sidebar widget
  const [paperAccount, setPaperAccount] = useState<PaperAccountSummary | null>(null);
  const [openPositionsCount, setOpenPositionsCount] = useState<number>(0);

  const quoteReqRef = useRef(0);
  const historyReqRef = useRef(0);
  const analysisAbortRef = useRef<AbortController | null>(null);

  const {
    watchlists,
    activeId: activeWatchlistId,
    setActiveId: setActiveWatchlistId,
    symbols: watchlistSymbols,
    add: addToWatchlist,
    remove: removeFromWatchlist,
    createWatchlist,
    renameWatchlist,
    deleteWatchlist,
  } = useWatchlist(Boolean(authenticated));

  useEffect(() => {
    let active = true;
    const checkHealth = () =>
      fetchHealth()
        .then((ok) => {
          if (active) setHealth(ok ? "online" : "offline");
        })
        .catch(() => {
          if (active) setHealth("offline");
        });
    checkHealth();
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") checkHealth();
    }, HEALTH_POLL_MS);

    const onExpired = () => {
      logoutUser();
      setAuthenticated(false);
      setProfile(null);
    };
    window.addEventListener("tradeai-auth-expired", onExpired);
    setAuthenticated(Boolean(getAccessToken() || getRefreshToken()));
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener("tradeai-auth-expired", onExpired);
    };
  }, []);

  const refreshSidebarPortfolio = useCallback(() => {
    fetchPaperPortfolio()
      .then((snap) => {
        setPaperAccount(snap.account);
        setOpenPositionsCount(snap.positions.length);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    let active = true;
    fetchProfile()
      .then((res) => {
        if (active) setProfile(res);
      })
      .catch(() => {});
    refreshSidebarPortfolio();
    return () => {
      active = false;
    };
  }, [authenticated, refreshSidebarPortfolio]);

  const loadQuote = useCallback(async (symbol: string) => {
    const reqId = ++quoteReqRef.current;
    setQuoteLoading(true);
    try {
      const data = await fetchQuote(symbol);
      if (quoteReqRef.current === reqId) setQuote(data);
    } catch {
      if (quoteReqRef.current === reqId) setQuote(null);
    } finally {
      if (quoteReqRef.current === reqId) setQuoteLoading(false);
    }
  }, []);

  const loadHistory = useCallback(async (symbol: string, selectedPeriod: string) => {
    const reqId = ++historyReqRef.current;
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const data = await fetchHistory(symbol, selectedPeriod);
      if (historyReqRef.current === reqId) setHistory(data);
    } catch (err) {
      if (historyReqRef.current === reqId) {
        setHistoryError(messageFor(err, "Unable to load price history."));
      }
    } finally {
      if (historyReqRef.current === reqId) setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    analysisAbortRef.current?.abort();
    setAnalyzing(false);
    setAgentResult(null);
    setPreloadedCompare(null);
    setAnalysisError(null);
    setHistory(null);
    loadQuote(selectedSymbol);

    const controller = new AbortController();
    fetchAgentRuns(selectedSymbol, 4, controller.signal)
      .then(setRecentRuns)
      .catch(() => setRecentRuns([]));

    const interval = setInterval(() => {
      if (document.visibilityState === "visible") loadQuote(selectedSymbol);
    }, QUOTE_POLL_MS);

    return () => {
      controller.abort();
      clearInterval(interval);
    };
  }, [authenticated, selectedSymbol, loadQuote]);

  useEffect(() => {
    if (!authenticated || activeTab !== "chart") return;
    loadHistory(selectedSymbol, period);
  }, [authenticated, activeTab, selectedSymbol, period, loadHistory]);

  const handleSelectSymbol = useCallback((symbol: string) => {
    setQuote(null);
    setSelectedSymbol(symbol);
  }, []);

  const handleToggleWatchlist = useCallback(() => {
    if (watchlistSymbols.includes(selectedSymbol)) {
      removeFromWatchlist(selectedSymbol);
    } else {
      addToWatchlist(selectedSymbol);
    }
  }, [watchlistSymbols, selectedSymbol, addToWatchlist, removeFromWatchlist]);

  const handleLogout = useCallback(() => {
    logoutUser();
    setAuthenticated(false);
    setProfile(null);
    setQuote(null);
    setHistory(null);
    setAgentResult(null);
    setPaperAccount(null);
  }, []);

  const handleToggleAgent = useCallback((agentId: string) => {
    setEnabledAgents((prev) => {
      if (prev.includes(agentId)) {
        return prev.length > 1 ? prev.filter((id) => id !== agentId) : prev;
      }
      return [...prev, agentId];
    });
  }, []);

  useEffect(() => {
    if (!analyzing) return;
    const started = performance.now();
    setAnalysisElapsedSec(0);
    const id = window.setInterval(() => {
      setAnalysisElapsedSec(Math.floor((performance.now() - started) / 1000));
    }, 500);
    return () => window.clearInterval(id);
  }, [analyzing]);

  useEffect(() => {
    if (!authenticated) return;
    const ctrl = new AbortController();
    setQuickBrief(null);
    setStreamedNews([]);
    setNewsStreaming(true);
    fetchQuickBrief(selectedSymbol, ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted) setQuickBrief(res);
      })
      .catch(() => {});
    streamStockNews(
      selectedSymbol,
      (item) => {
        if (!ctrl.signal.aborted) {
          setStreamedNews((prev) =>
            prev.some((x) => x.title === item.title) ? prev : [...prev, item],
          );
        }
      },
      ctrl.signal,
    )
      .catch(() => {})
      .finally(() => {
        if (!ctrl.signal.aborted) setNewsStreaming(false);
      });
    return () => ctrl.abort();
  }, [authenticated, selectedSymbol]);

  const handleRunDeepAnalysis = useCallback(async (forceRefresh = false) => {
    if (analyzing) return;
    if (uiMode === "dev" && activeTab === "decision") {
      setActiveTab("agents");
    } else if (uiMode === "consumer" && activeTab === "agents") {
      setActiveTab("decision");
    }
    analysisAbortRef.current?.abort();
    const controller = new AbortController();
    analysisAbortRef.current = controller;

    setAnalyzing(true);
    const runStartMs = performance.now();
    setLastAnalysisDurationSec(null);
    setAnalysisError(null);
    setProgressPct(15);
    setLiveNodeEvents({});
    setStageText(forceRefresh ? "Forcing fresh filings, news & market signals…" : "Checking cache & fetching signals…");

    try {
      const job = await startAgentJob(
        {
          symbol: selectedSymbol,
          horizon,
          use_llm: useLlm,
          force_refresh: forceRefresh,
          enabled_agents: enabledAgents,
        },
        controller.signal,
      );
      setStageText(job.stage.replace(/_/g, " "));
      setProgressPct(job.progress_pct);

      let completed: MultiAgentAnalysisResponse | null = null;
      if (job.status !== "COMPLETED") {
        try {
          completed = await streamAgentJob(
            job.job_id,
            (state) => {
              setStageText(state.stage.replace(/_/g, " "));
              setProgressPct(state.progress_pct);
              if (state.events && state.events.length > 0) {
                setLiveNodeEvents((prev) => {
                  const next = { ...prev };
                  for (const ev of state.events ?? []) {
                    if (ev.node_id) next[ev.node_id] = ev;
                  }
                  return next;
                });
              }
            },
            controller.signal,
          );
        } catch {
          // Graceful fallback to polling if SSE stream is unavailable
        }
      }
      if (!completed) {
        for (let attempt = 0; attempt < 200; attempt += 1) {
          if (controller.signal.aborted) return;
          if (!(attempt === 0 && job.status === "COMPLETED")) {
            await new Promise((resolve) => setTimeout(resolve, 1200));
          }
          const state = await pollAgentJob(job.job_id, controller.signal);
          setStageText(state.stage.replace(/_/g, " "));
          setProgressPct(state.progress_pct);
          if (state.status === "COMPLETED" && state.result) {
            completed = state.result;
            break;
          }
          if (state.status === "FAILED") {
            throw new Error(state.error || "Multi-agent analysis failed.");
          }
        }
      }
      if (!completed) {
        throw new Error("Analysis timed out waiting for completion.");
      }
      setAgentResult(completed);
      setLastAnalysisDurationSec(Math.round(((performance.now() - runStartMs) / 1000) * 10) / 10);
      fetchAgentRuns(selectedSymbol, 4)
        .then(setRecentRuns)
        .catch(() => {});

      // Auto-preload competitor comparison right alongside AI analysis (zero extra click in Compare Stocks)
      void (async () => {
        try {
          const anchor = completed.symbol.toUpperCase();
          const compRep = completed.agent_reports?.find((r) =>
            r.agent.toLowerCase().includes("competitor"),
          );
          const rawPeers = (
            compRep?.supporting_data as { peers?: { symbol?: string }[] } | undefined
          )?.peers;
          let peerSyms: string[] = Array.isArray(rawPeers)
            ? rawPeers
                .map((p) => String(p?.symbol ?? "").trim().toUpperCase())
                .filter((s) => s && s !== anchor)
            : [];
          if (peerSyms.length === 0) {
            const peerRes = await fetchCompetitorPeers(anchor);
            peerSyms = (peerRes.peers ?? [])
              .map((p) => p.symbol.toUpperCase())
              .filter((s) => s && s !== anchor);
          }
          const merged = Array.from(new Set([anchor, ...peerSyms])).slice(0, 10);
          if (merged.length >= 2) {
            const cmp = await compareStocks(merged);
            setPreloadedCompare({ anchor, symbols: merged, data: cmp });
          }
        } catch {
          // Non-fatal: CompareTab can still fetch on demand
        }
      })();
    } catch (err) {
      if (controller.signal.aborted) return;
      if (err instanceof ApiError && err.status === 401) {
        window.dispatchEvent(new Event("tradeai-auth-expired"));
        setAnalysisError("Session expired. Please sign in again.");
      } else {
        setAnalysisError(messageFor(err, "Deep AI analysis failed."));
      }
    } finally {
      if (!controller.signal.aborted) setAnalyzing(false);
    }
  }, [activeTab, analyzing, selectedSymbol, horizon, useLlm, enabledAgents, uiMode]);

  if (authenticated === null) {
    return (
      <main
        className="flex min-h-screen items-center justify-center"
        style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}
      >
        <div className="text-center">
          <div
            className="mx-auto h-7 w-7 animate-spin rounded-full border-2 border-t-transparent"
            style={{ borderColor: "var(--accent)", borderTopColor: "transparent" }}
          />
          <p className="mt-4 text-sm" style={{ color: "var(--text-secondary)" }}>
            Initializing TradeAI…
          </p>
        </div>
        <NewcomerTutorialModal
        open={tutorialOpen}
        onClose={() => {
          markTutorialSeen();
          setTutorialOpen(false);
        }}
        onNavigateTab={(tab) => setActiveTab(tab)}
      />
    </main>
    );
  }

  if (!authenticated) {
    return (
      <AuthScreen
        apiUrl={API_URL}
        health={health}
        onAuthenticated={() => setAuthenticated(true)}
      />
    );
  }

  const currentPrice = quote ? Number(quote.price) : null;
  const canonicalName =
    agentResult?.canonical_name ??
    agentResult?.trade_plan?.canonical_name ??
    null;

  return (
    <main
      className="relative flex min-h-screen flex-col lg:flex-row"
      style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-primary)" }}
    >
      {/* Scroll-linked atmospheric ambient depth (evolves softly from dark complexity to clarity) */}
      <div className="tr-scroll-atmosphere pointer-events-none fixed inset-0 overflow-hidden" aria-hidden="true">
        <div
          className="absolute -top-48 left-1/4 h-[560px] w-[560px] max-w-[100vw] rounded-full blur-[150px]"
          style={{ background: "radial-gradient(circle, var(--accent-soft), transparent 70%)" }}
        />
        <div
          className="absolute top-1/3 right-0 h-[420px] w-[420px] max-w-[100vw] rounded-full blur-[140px]"
          style={{ background: "radial-gradient(circle, rgba(255, 255, 255, 0.028), transparent 70%)" }}
        />
      </div>

      <div className="relative z-10 flex w-full max-w-full flex-col overflow-x-clip lg:flex-row">
        <Sidebar
          health={health}
          profile={profile}
          activeTab={activeTab}
          onSelectTab={(tab) => {
            setActiveTab(tab);
            if (tab === "trading") refreshSidebarPortfolio();
          }}
          watchlist={watchlistSymbols}
          watchlists={watchlists}
          activeWatchlistId={activeWatchlistId}
          onSelectWatchlist={setActiveWatchlistId}
          onCreateWatchlist={createWatchlist}
          onRenameWatchlist={renameWatchlist}
          onDeleteWatchlist={deleteWatchlist}
          selectedSymbol={selectedSymbol}
          onSelectSymbol={handleSelectSymbol}
          onRemoveWatchlist={removeFromWatchlist}
          agentBadge={agentResult?.risk_validation.decision_after_risk ?? null}
          evidenceCount={agentResult ? (agentResult.evidence ?? []).length : null}
          paperAccount={paperAccount}
          openPositionsCount={openPositionsCount}
          onLogout={handleLogout}
          uiMode={uiMode}
          onUiModeChange={handleUiModeChange}
          devUnlocked={devUnlocked}
          onOpenCommandPalette={() => setCmdOpen(true)}
        />

        <div className="min-w-0 flex-1 overflow-x-hidden overflow-y-auto px-3.5 pt-3.5 pb-24 sm:px-6 sm:pt-5 md:pb-8 lg:px-7 lg:py-5">
          <div className="mx-auto w-full max-w-[1520px] space-y-5">
            <CommandHeader
              uiMode={uiMode}
              symbol={selectedSymbol}
              canonicalName={canonicalName}
              quote={quote}
              quoteLoading={quoteLoading}
              isInWatchlist={watchlistSymbols.includes(selectedSymbol)}
              onToggleWatchlist={handleToggleWatchlist}
              onRefreshQuote={() => void loadQuote(selectedSymbol)}
              horizon={horizon}
              onHorizonChange={setHorizon}
              useLlm={useLlm}
              onUseLlmChange={setUseLlm}
              analyzing={analyzing}
              analysisElapsedSec={analysisElapsedSec}
              lastAnalysisDurationSec={lastAnalysisDurationSec}
              progressPct={progressPct}
              stageText={stageText}
              onRunDeepAnalysis={() => void handleRunDeepAnalysis(false)}
              onOpenPaperTrade={() => setActiveTab("trading")}
              canExportTearsheet={Boolean(agentResult)}
              onExportMarkdown={
                agentResult
                  ? () => {
                      downloadMarkdownTearsheet(agentResult, quote);
                      pushToast(`Exported ${selectedSymbol} Tearsheet`, {
                        detail: "Downloaded institutional markdown report.",
                        tone: "success",
                      });
                    }
                  : undefined
              }
              onPrintTearsheet={
                agentResult ? () => printInstitutionalTearsheet(agentResult, quote) : undefined
              }
              hideProgressBar={activeTab === "decision" && uiMode === "consumer"}
            />

            <div key={activeTab} className="tr-tab-transition">
            {activeTab === "opportunities" && (
              <PanelErrorBoundary label="Opportunities">
                <OpportunitiesTab
                  uiMode={uiMode}
                  watchlists={watchlists}
                  onSelectAndAnalyze={(sym) => {
                    handleSelectSymbol(sym);
                    setActiveTab("decision");
                  }}
                  onSelectAndTrade={(sym) => {
                    handleSelectSymbol(sym);
                    setActiveTab("trading");
                  }}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "decision" && (
              <>
                {analyzing && uiMode === "consumer" && (
                  <AnalysisWaitTheater
                    symbol={selectedSymbol}
                    progressPct={progressPct}
                    stageText={stageText}
                  />
                )}
                <PanelErrorBoundary label="Command Center">
                  <TradePlanCard
                    uiMode={uiMode}
                    symbol={selectedSymbol}
                    externalPlan={agentResult?.trade_plan ?? null}
                    conviction={agentResult?.conviction ?? null}
                    agentResult={agentResult}
                    quickBrief={quickBrief}
                    onOpenBacktester={() => setActiveTab("backtest")}
                    onOpenNews={() => setActiveTab("evidence")}
                    onOpenChart={() => setActiveTab("chart")}
                    onOpenCompare={() => setActiveTab("compare")}
                    onOpenPaperTrade={() => setActiveTab("trading")}
                  />
                </PanelErrorBoundary>
              </>
            )}

            {activeTab === "agents" && uiMode === "dev" && (
              <PanelErrorBoundary label="AI Agents">
                <AgentsTab
                  uiMode={uiMode}
                  symbol={selectedSymbol}
                  result={agentResult}
                  recentRuns={recentRuns}
                  error={analysisError}
                  analyzing={analyzing}
                  progressPct={progressPct}
                  stageText={stageText}
                  liveNodeEvents={liveNodeEvents}
                  enabledAgents={enabledAgents}
                  onToggleAgent={handleToggleAgent}
                  onRunDeepAnalysis={() => void handleRunDeepAnalysis(true)}
                  onOpenBacktester={() => setActiveTab("backtest")}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "evidence" && (
              <PanelErrorBoundary label="Filings & News">
                <EvidenceNewsTab
                  uiMode={uiMode}
                  symbol={selectedSymbol}
                  agentResult={agentResult}
                  quickBrief={quickBrief}
                  streamedNews={streamedNews}
                  newsStreaming={newsStreaming}
                  error={analysisError}
                  analyzing={analyzing}
                  onRunDeepAnalysis={() => void handleRunDeepAnalysis(false)}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "compare" && (
              <PanelErrorBoundary label="Compare Stocks">
                <CompareTab
                  uiMode={uiMode}
                  initialSymbol={selectedSymbol}
                  watchlist={watchlistSymbols}
                  agentResult={agentResult}
                  preloadedCompare={preloadedCompare}
                  onSelectAndAnalyze={(sym) => {
                    handleSelectSymbol(sym);
                    setActiveTab("decision");
                  }}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "backtest" && (
              <PanelErrorBoundary label="Backtester">
                <BacktestTab
                  symbol={selectedSymbol}
                  uiMode={uiMode}
                  agentResult={agentResult}
                  watchlist={watchlistSymbols}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "algo" && (
              <PanelErrorBoundary label="Algo Bots">
                <AlgoDeskTab
                  selectedSymbol={selectedSymbol}
                  watchlist={watchlistSymbols}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "quant" && uiMode === "dev" && (
              <PanelErrorBoundary label="Quant Lab">
                <QuantLabTab
                  symbol={selectedSymbol}
                  watchlist={watchlistSymbols}
                  agentResult={agentResult}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "chart" && (
              <PanelErrorBoundary label="Price Chart">
                <CandlestickChart
                  symbol={selectedSymbol}
                  history={history}
                  loading={historyLoading}
                  error={historyError}
                  period={period}
                  onPeriodChange={setPeriod}
                  currentPrice={currentPrice}
                  agentResult={agentResult}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "trading" && (
              <PanelErrorBoundary label="Paper Portfolio">
                <PaperTradingTab
                  uiMode={uiMode}
                  selectedSymbol={selectedSymbol}
                  currentPrice={currentPrice}
                  agentResult={agentResult}
                />
              </PanelErrorBoundary>
            )}

            {activeTab === "mlops" && uiMode === "dev" && (
              <PanelErrorBoundary label="Model Lab">
                <ModelLabTab />
              </PanelErrorBoundary>
            )}

            {activeTab === "settings" && (
              <PanelErrorBoundary label="Settings">
                <SettingsTab
                  profile={profile}
                  onProfileUpdated={setProfile}
                  uiMode={uiMode}
                  onUiModeChange={handleUiModeChange}
                  devUnlocked={devUnlocked}
                  onDevUnlockedChange={(unlocked) => {
                    setDevModeUnlocked(unlocked);
                    setDevUnlockedState(unlocked);
                  }}
                  onReplayTutorial={() => setTutorialOpen(true)}
                  onLogout={handleLogout}
                  pushToast={pushToast}
                />
              </PanelErrorBoundary>
            )}
            </div>

            <footer
              className="border-t py-4 text-center text-xs"
              style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}
            >
              TradeAI · Educational research and paper trading workspace, not SEBI-registered investment advice.
            </footer>
          </div>
        </div>
      </div>
      <CommandPalette
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        selectedSymbol={selectedSymbol}
        uiMode={uiMode}
        canExportTearsheet={Boolean(agentResult)}
        onSelectSymbol={(sym) => {
          handleSelectSymbol(sym);
          setActiveTab("decision");
          pushToast(`Switched to ${sym}`, { tone: "info" });
        }}
        onSelectTab={(tab) => {
          setActiveTab(tab);
          if (tab === "trading") refreshSidebarPortfolio();
        }}
        onRunDeepAnalysis={() => void handleRunDeepAnalysis(false)}
        onToggleTheme={handleToggleTheme}
        onToggleUiMode={() => handleUiModeChange(uiMode === "consumer" ? "dev" : "consumer")}
        onExportMarkdown={
          agentResult
            ? () => {
                downloadMarkdownTearsheet(agentResult, quote);
                pushToast(`Exported ${selectedSymbol} Tearsheet`, { tone: "success" });
              }
            : undefined
        }
      />
      <NewcomerTutorialModal
        open={tutorialOpen}
        onClose={() => {
          markTutorialSeen();
          setTutorialOpen(false);
        }}
        onNavigateTab={(tab) => setActiveTab(tab)}
      />
    </main>
  );
}

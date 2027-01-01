"use client";

import { memo, startTransition, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ApiError, searchMarketSymbols, type SymbolSearchResult } from "@/lib/api";
import {
  approveBrokerOrder,
  compileAlgoPrompt,
  createAlgoBot,
  deleteAlgoBot,
  discoverAndBuildAlgo,
  emergencyStopAlgoFleet,
  fetchAlgoOverview,
  flattenAlgoBot,
  rejectBrokerOrder,
  runAlgoBacktest,
  tickAlgoFleet,
  updateAlgoBotSettings,
  updateAlgoBotStatus,
  type AlgoBacktestResponse,
  type AlgoBotItem,
  type AlgoBotsResponse,
  type AlgoBrokerApproval,
  type AlgoExecPolicy,
  type AlgoIndicator,
  type AlgoOperator,
  type AlgoParentOrder,
  type AlgoStrategyAST,
  type AlgoTCAResponse,
  type AlgoTemplate,
  type AlgoTimeframe,
  type BrokerConnectorStatus,
  type DiscoverAndBuildResponse,
} from "@/lib/algoApi";
import Glass3DCard from "@/components/Glass3DCard";
import PortalTooltip from "@/components/PortalTooltip";
import { useToast } from "@/components/ToastProvider";

// Module-level cache for instant (<5ms) tab re-entry (client-swr-dedup)
type OverviewCache = {
  templates: AlgoTemplate[];
  bots: AlgoBotItem[];
  summary: AlgoBotsResponse["summary"];
  orders: AlgoParentOrder[];
  tca: AlgoTCAResponse;
  approvals: AlgoBrokerApproval[];
  brokers: BrokerConnectorStatus[];
};
let _ALGO_CACHE: OverviewCache | null = null;

const INDICATOR_OPTIONS: { value: AlgoIndicator; label: string; hint: string }[] = [
  { value: "RSI_14", label: "RSI (14)", hint: "Oversold dip (<40) or strong momentum (>55)" },
  { value: "EMA_CROSS", label: "EMA 20 vs 50", hint: "Short trend crossing above/below medium trend" },
  { value: "SMA_TREND", label: "SMA 50 / 200 Uptrend", hint: "Price above long-term institutional trend" },
  { value: "BREAKOUT_20", label: "20-Bar High Breakout", hint: "Fresh breakout to new 20-bar high" },
  { value: "MEAN_REVERSION", label: "Bollinger Mean Reversion", hint: "Sharp pullback near lower band" },
  { value: "SUPERTREND", label: "SuperTrend (10,3)", hint: "ATR-trailing institutional trend filter" },
  { value: "MACD_CROSS", label: "MACD Crossover", hint: "Momentum line above signal line" },
  { value: "VOLUME_RATIO", label: "Volume Surge Ratio", hint: "Volume vs 20-bar normal average" },
  { value: "PRICE_VS_SMA", label: "Price % vs SMA 50", hint: "Distance from 50-bar average" },
];

const DEFAULT_AST: AlgoStrategyAST = {
  name: "NSE Quality Dip Buyer (VWAP)",
  description: "Buys oversold pullbacks inside healthy uptrends using 4-slice VWAP execution.",
  universe: {
    label: "NSE Large Caps",
    market: "IN",
    symbols: ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "BEL.NS"],
  },
  timeframe: { interval: "1d", respect_market_hours: true },
  logic: "ALL",
  conditions: [
    { id: "c1", indicator: "RSI_14", operator: "<", value: 42, lookback: 20 },
    { id: "c2", indicator: "SMA_TREND", operator: "BULLISH", value: null, lookback: 50 },
  ],
  regime_gate: { enabled: true, allowed_regimes: ["TRENDING_UP", "RANGE"], max_vix: 24 },
  allocation: { method: "INVERSE_VOLATILITY", max_positions: 4, max_single_stock_pct: 30, rebalance_bars: 2 },
  exit_risk: { stop_loss_pct: 3.5, take_profit_pct: 8.0, trailing_stop_pct: 2.5, max_hold_bars: 30, daily_max_loss_pct: 3.0 },
  execution: { algo: "VWAP", slices: 4, slice_interval_bars: 1, limit_offset_bps: 3.0 },
};

const EquitySparkline = memo(function EquitySparkline({
  points,
}: {
  points: { date: string; equity: number }[];
}) {
  if (points.length < 2) return null;
  const vals = points.map((p) => p.equity);
  const minV = Math.min(...vals);
  const maxV = Math.max(...vals);
  const span = Math.max(1e-6, maxV - minV);
  const w = 620;
  const h = 110;
  const coords = vals.map((v, idx) => {
    const x = (idx / (vals.length - 1)) * w;
    const y = h - 8 - ((v - minV) / span) * (h - 16);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const positive = vals[vals.length - 1] >= vals[0];
  const stroke = positive ? "var(--bullish)" : "var(--bearish)";
  const area = `0,${h} ${coords.join(" ")} ${w},${h}`;

  return (
    <div className="w-full overflow-hidden rounded-xl border p-3" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-[110px] w-full" preserveAspectRatio="none" aria-label="Equity curve">
        <defs>
          <linearGradient id="algoEqGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={stroke} stopOpacity="0.28" />
            <stop offset="100%" stopColor={stroke} stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <polygon points={area} fill="url(#algoEqGrad)" />
        <polyline points={coords.join(" ")} fill="none" stroke={stroke} strokeWidth="2.2" strokeLinejoin="round" />
      </svg>
    </div>
  );
});

const StatusPill = memo(function StatusPill({ status }: { status: string }) {
  const up = status.toUpperCase();
  const tone =
    up === "RUNNING_PAPER" || up === "FILLED" || up === "HEALTHY" || up.startsWith("DISPATCHED") || up === "ACTIVE" || up === "LIVE_HITL"
      ? { bg: "var(--positive-soft)", fg: "var(--positive-ink)" }
      : up.includes("DRIFT") || up.includes("RISK") || up === "REJECTED" || up === "STOPPED"
        ? { bg: "var(--negative-soft)", fg: "var(--negative-ink)" }
        : up.includes("PENDING") || up === "WATCH" || up === "PAUSED_MANUAL"
          ? { bg: "var(--caution-soft)", fg: "var(--caution-ink)" }
          : { bg: "var(--accent-soft)", fg: "var(--accent-primary)" };

  return (
    <span
      className="inline-flex items-center rounded-md px-2 py-0.5 font-mono text-[10.5px] font-bold tracking-wide"
      style={{ backgroundColor: tone.bg, color: tone.fg }}
    >
      {up.replace(/_/g, " ")}
    </span>
  );
});

function fmtMoney(val: number, market = "IN"): string {
  const cur = market === "US" ? "$" : "₹";
  return `${val < 0 ? "-" : ""}${cur}${Math.abs(val).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

export default function AlgoDeskTab({
  selectedSymbol,
  watchlist,
}: {
  selectedSymbol: string;
  watchlist: string[];
}) {
  const { pushToast } = useToast();
  const [subTab, setSubTab] = useState<"studio" | "bots" | "tca" | "brokers">("studio");
  const [loading, setLoading] = useState(!_ALGO_CACHE);
  const [templates, setTemplates] = useState<AlgoTemplate[]>(_ALGO_CACHE?.templates ?? []);
  const [bots, setBots] = useState<AlgoBotItem[]>(_ALGO_CACHE?.bots ?? []);
  const [summary, setSummary] = useState<AlgoBotsResponse["summary"]>(
    _ALGO_CACHE?.summary ?? { total_bots: 0, running_bots: 0, paused_bots: 0, total_allocated: 0, total_equity: 0, total_pnl: 0 },
  );
  const [orders, setOrders] = useState<AlgoParentOrder[]>(_ALGO_CACHE?.orders ?? []);
  const [tca, setTca] = useState<AlgoTCAResponse | null>(_ALGO_CACHE?.tca ?? null);
  const [approvals, setApprovals] = useState<AlgoBrokerApproval[]>(_ALGO_CACHE?.approvals ?? []);
  const [brokers, setBrokers] = useState<BrokerConnectorStatus[]>(_ALGO_CACHE?.brokers ?? []);

  // Strategy Studio state
  const [ast, setAst] = useState<AlgoStrategyAST>(DEFAULT_AST);
  const [prompt, setPrompt] = useState("");
  const [compiling, setCompiling] = useState(false);
  const [discovering, setDiscovering] = useState(false);
  const [discoverTopN, setDiscoverTopN] = useState<number>(5);
  const [discoverUseLlm, setDiscoverUseLlm] = useState<boolean>(false);
  const [discovery, setDiscovery] = useState<DiscoverAndBuildResponse | null>(null);
  const [expandedCandSym, setExpandedCandSym] = useState<string | null>(null);
  const [whiteBoxRules, setWhiteBoxRules] = useState<string[]>([]);
  const [btLoading, setBtLoading] = useState(false);
  const [btResult, setBtResult] = useState<AlgoBacktestResponse | null>(null);
  const [deployBudget, setDeployBudget] = useState(250000);
  const [deployBroker, setDeployBroker] = useState("paper_desk");
  const [deploying, setDeploying] = useState(false);

  // Multi-select stock picker for Studio universe
  const [symQuery, setSymQuery] = useState("");
  const [symResults, setSymResults] = useState<SymbolSearchResult[]>([]);
  const [symMenuOpen, setSymMenuOpen] = useState(false);
  const symRef = useRef<HTMLDivElement | null>(null);

  // Active Bots / Execution controls
  const [ticking, setTicking] = useState(false);
  const [expandedOrderId, setExpandedOrderId] = useState<string | null>(null);
  const [tickEvents, setTickEvents] = useState<string[]>([]);
  const [editingBot, setEditingBot] = useState<AlgoBotItem | null>(null);
  const [editSaving, setEditSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [confirmKillFleet, setConfirmKillFleet] = useState(false);
  const [confirmDeleteBotId, setConfirmDeleteBotId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<{
    name: string;
    allocated_budget: number;
    broker_target: string;
    interval: AlgoTimeframe;
    exec_algo: AlgoExecPolicy;
    slices: number;
    stop_loss_pct: number;
    take_profit_pct: number;
    trailing_stop_pct: number;
    daily_max_loss_pct: number;
    max_positions: number;
    max_single_stock_pct: number;
    reset_drift_baseline: boolean;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const pendingApprovals = useMemo(
    () => approvals.filter((a) => a.status === "PENDING_HITL_CONFIRMATION").length,
    [approvals],
  );

  const refreshAll = useCallback(async (quiet = false) => {
    if (!quiet && !_ALGO_CACHE) setLoading(true);
    try {
      const data = await fetchAlgoOverview();
      _ALGO_CACHE = data;
      setTemplates(data.templates);
      setBots(data.bots);
      setSummary(data.summary);
      setOrders(data.orders);
      setTca(data.tca);
      setApprovals(data.approvals);
      setBrokers(data.brokers);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Could not load Algo Desk.";
      if (msg.toLowerCase().includes("not found") || msg.includes("404")) {
        setError("Algo API endpoints are not live yet in your running Docker container. Run: docker compose up -d --build api");
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAll(Boolean(_ALGO_CACHE));
  }, [refreshAll]);

  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (symRef.current && !symRef.current.contains(e.target as Node)) setSymMenuOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, []);

  useEffect(() => {
    const q = symQuery.trim();
    if (!q) {
      setSymResults([]);
      return;
    }
    const ctrl = new AbortController();
    const t = window.setTimeout(async () => {
      try {
        const res = await searchMarketSymbols(q, 10, ctrl.signal);
        if (!ctrl.signal.aborted) setSymResults(res?.results ?? []);
      } catch {
        if (!ctrl.signal.aborted) setSymResults([]);
      }
    }, 200);
    return () => {
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [symQuery]);

  const switchSubTab = useCallback((next: "studio" | "bots" | "tca" | "brokers") => {
    setError(null);
    startTransition(() => setSubTab(next));
  }, []);

  const toggleSymbol = useCallback((raw: string) => {
    const up = raw.trim().toUpperCase();
    if (!up) return;
    setAst((prev) => {
      const exists = prev.universe.symbols.includes(up);
      const nextSyms = exists
        ? prev.universe.symbols.filter((s) => s !== up)
        : prev.universe.symbols.length < 25
          ? [...prev.universe.symbols, up]
          : prev.universe.symbols;
      return { ...prev, universe: { ...prev.universe, symbols: nextSyms } };
    });
  }, []);

  const handleCompile = async () => {
    if (prompt.trim().length < 3) return;
    setCompiling(true);
    setError(null);
    try {
      const mkt = selectedSymbol.endsWith(".NS") || selectedSymbol.endsWith(".BO") ? "IN" : "US";
      const res = await compileAlgoPrompt(prompt, watchlist.slice(0, 8), mkt);
      setAst(res.ast);
      setWhiteBoxRules(res.white_box_rules);
      setBtResult(null);
      pushToast("Compiled prompt into Visual Blocks", {
        detail: `${res.ast.conditions.length} rules · ${res.ast.execution.algo} (${res.ast.execution.slices} slices)`,
        tone: "success",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Prompt compilation failed.");
    } finally {
      setCompiling(false);
    }
  };

  const handleDiscoverAndVet = async () => {
    const cleanPrompt =
      prompt.trim().length >= 3
        ? prompt.trim()
        : "Find top momentum uptrend stocks with healthy RSI, buy using 4-slice VWAP with 3.5% stop loss";
    if (!prompt.trim()) setPrompt(cleanPrompt);
    setDiscovering(true);
    setError(null);
    try {
      const mkt = selectedSymbol.endsWith(".NS") || selectedSymbol.endsWith(".BO") ? "IN" : "US";
      const res = await discoverAndBuildAlgo({
        prompt: cleanPrompt,
        top_n: discoverTopN,
        use_llm: discoverUseLlm,
        default_market: mkt,
        horizon: "medium",
      });
      setDiscovery(res);
      setAst(res.ast);
      setWhiteBoxRules(res.white_box_rules);
      setBtResult(null);
      setExpandedCandSym(res.candidates[0]?.symbol ?? null);
      pushToast("Opportunities Screened & 9-Agent Vetted", {
        detail: `${res.funnel.passed_prompt_gate}/${res.funnel.top_n_analyzed} passed prompt rules in ${res.elapsed_sec}s`,
        tone: "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "AI screening pipeline failed.";
      if (msg.toLowerCase().includes("not found") || msg.includes("404")) {
        setError("Rebuild the API container to enable the AI pipeline: docker compose up -d --build api");
      } else {
        setError(msg);
      }
    } finally {
      setDiscovering(false);
    }
  };

  const handleBacktest = async () => {
    if (ast.universe.symbols.length < 1) {
      setError("Add at least 1 stock to your bot universe first.");
      return;
    }
    setBtLoading(true);
    setError(null);
    try {
      const res = await runAlgoBacktest(ast, deployBudget);
      setBtResult(res);
      setWhiteBoxRules(res.white_box_rules);
      pushToast("Unified Kernel Backtest Complete", {
        detail: `Return ${res.metrics.total_return_pct}% · Sharpe ${res.metrics.sharpe} · ${res.total_trades} trades`,
        tone: "success",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backtest failed.");
    } finally {
      setBtLoading(false);
    }
  };

  const handleDeploy = async () => {
    if (ast.universe.symbols.length < 1) {
      setError("Select at least 1 stock before deploying.");
      return;
    }
    setDeploying(true);
    setError(null);
    try {
      await createAlgoBot({
        ast,
        allocated_budget: deployBudget,
        broker_target: deployBroker,
        auto_start: true,
        backtest_baseline: btResult?.metrics ?? {},
      });
      await refreshAll(true);
      switchSubTab("bots");
      pushToast("Algo Bot Deployed to Paper Loop", {
        detail: `${ast.name} · Budget ${fmtMoney(deployBudget, ast.universe.market)}`,
        tone: "success",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Deployment failed.");
    } finally {
      setDeploying(false);
    }
  };

  const handleTickFleet = async (replayBar: boolean) => {
    setTicking(true);
    setError(null);
    try {
      const res = await tickAlgoFleet(replayBar);
      setTickEvents(res.events);
      await refreshAll(true);
      pushToast(replayBar ? "Replay Bar Executed" : "Live Tick Executed", {
        detail: `${res.bots_ticked} bots ticked · ${res.orders_created} orders · ${res.approvals_staged} HITL staged`,
        tone: "success",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fleet tick failed.");
    } finally {
      setTicking(false);
    }
  };

  const handleEmergencyStop = async () => {
    try {
      const res = await emergencyStopAlgoFleet();
      await refreshAll(true);
      pushToast("Fleet Emergency Stop Executed", {
        detail: `Paused ${res.paused_bots} running bots · Rejected ${res.rejected_approvals} pending orders`,
        tone: "error",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Emergency stop failed.");
    }
  };

  const handleBotToggle = async (bot: AlgoBotItem, nextStatus: "RUNNING_PAPER" | "PAUSED_MANUAL") => {
    try {
      await updateAlgoBotStatus(bot.id, nextStatus, nextStatus === "RUNNING_PAPER" && bot.status !== "PAUSED_MANUAL");
      await refreshAll(true);
      pushToast(`${bot.name}: ${nextStatus === "RUNNING_PAPER" ? "Resumed" : "Paused"}`, { tone: "info" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update bot.");
    }
  };

  const handleDeleteBot = async (bot: AlgoBotItem) => {
    try {
      await deleteAlgoBot(bot.id);
      await refreshAll(true);
      pushToast(`Removed ${bot.name}`, { tone: "info" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete bot.");
    }
  };

  const handleFlattenBot = async (bot: AlgoBotItem) => {
    try {
      const res = await flattenAlgoBot(bot.id);
      await refreshAll(true);
      pushToast(
        `Flattened ${res.closed_symbols.length} position(s) in ${bot.name} (${res.closed_symbols.join(", ") || "none"})`,
        { tone: "info" },
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not flatten bot positions.");
    }
  };

  const openBotSettings = (bot: AlgoBotItem) => {
    setEditError(null);
    setEditingBot(bot);
    setEditDraft({
      name: bot.name,
      allocated_budget: bot.allocated_budget,
      broker_target: bot.broker_target,
      interval: (bot.strategy_ast?.timeframe?.interval ?? bot.interval ?? "1d") as AlgoTimeframe,
      exec_algo: (bot.strategy_ast?.execution?.algo ?? "VWAP") as AlgoExecPolicy,
      slices: bot.strategy_ast?.execution?.slices ?? 4,
      stop_loss_pct: bot.strategy_ast?.exit_risk?.stop_loss_pct ?? 3.5,
      take_profit_pct: bot.strategy_ast?.exit_risk?.take_profit_pct ?? 8.0,
      trailing_stop_pct: bot.strategy_ast?.exit_risk?.trailing_stop_pct ?? 2.5,
      daily_max_loss_pct: bot.strategy_ast?.exit_risk?.daily_max_loss_pct ?? 3.0,
      max_positions: bot.strategy_ast?.allocation?.max_positions ?? 4,
      max_single_stock_pct: bot.strategy_ast?.allocation?.max_single_stock_pct ?? 30,
      reset_drift_baseline: false,
    });
  };

  const handleSaveBotSettings = async () => {
    if (!editingBot || !editDraft) return;
    setEditSaving(true);
    setEditError(null);
    setError(null);
    try {
      await updateAlgoBotSettings(editingBot.id, editDraft);
      await refreshAll(true);
      pushToast("Bot settings updated", {
        detail: `${editDraft.name} · ${editDraft.exec_algo} (${editDraft.slices} slices)`,
        tone: "success",
      });
      setEditingBot(null);
      setEditDraft(null);
    } catch (err) {
      const isMethodMissing =
        (err instanceof ApiError && err.status === 405) ||
        (err instanceof Error && /method not allowed|method not found|405/i.test(err.message));
      const msg = isMethodMissing
        ? "Backend API container is missing PATCH /api/v1/algo/bots/{id} (HTTP 405). Rebuild and restart the API container: docker compose up -d --build api"
        : err instanceof Error
          ? err.message
          : "Could not update bot settings.";
      setEditError(msg);
      setError(msg);
      pushToast("Could not save settings", { detail: msg, tone: "error" });
    } finally {
      setEditSaving(false);
    }
  };

  const handleApproveOrder = async (id: string) => {
    try {
      const res = await approveBrokerOrder(id);
      await refreshAll(true);
      pushToast("HITL Order Dispatched", { detail: `Status: ${res.status}`, tone: "success" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dispatch failed.");
    }
  };

  const handleRejectOrder = async (id: string) => {
    try {
      await rejectBrokerOrder(id);
      await refreshAll(true);
      pushToast("Staged Order Rejected", { tone: "info" });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed.");
    }
  };

  return (
    <div className="space-y-5 tr-fade-in">
      {/* Header & Fleet Summary KPI Strip */}
      <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              Event-Driven Algo Kernel · SEBI White-Box HITL Safe
            </div>
            <h2 className="tr-type-editorial mt-1 text-[28px]">Algorithmic Trading Desk</h2>
            <p className="mt-1 text-[13.5px]" style={{ color: "var(--text-secondary)" }}>
              Build bots with visual Lego blocks or plain English, backtest with 1:1 parity, slice orders via TWAP/VWAP, and approve live broker orders with one click.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleTickFleet(true)}
              disabled={ticking || summary.running_bots === 0}
              className="tr-btn-secondary px-3 py-2 text-xs font-semibold"
              title="Runs the next market bar across active bots so you can test slicing even after hours"
            >
              {ticking ? "Running…" : "Replay Bar Tick"}
            </button>
            {!confirmKillFleet ? (
              <button
                type="button"
                onClick={() => setConfirmKillFleet(true)}
                className="tr-press rounded-xl border px-3 py-2 text-xs font-semibold"
                style={{
                  borderColor: "var(--bearish)",
                  backgroundColor: "var(--negative-soft)",
                  color: "var(--negative-ink)",
                }}
              >
                Kill-Switch
              </button>
            ) : (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    setConfirmKillFleet(false);
                    void handleEmergencyStop();
                  }}
                  className="tr-press rounded-xl px-3 py-2 text-xs font-bold text-white"
                  style={{ backgroundColor: "var(--bearish)" }}
                >
                  Confirm Stop All
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmKillFleet(false)}
                  className="tr-btn-secondary px-2.5 py-2 text-xs"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>
        </div>

        {/* 4 Concise Fleet KPIs */}
        <div className="grid grid-cols-2 gap-3 border-t pt-4 lg:grid-cols-4" style={{ borderColor: "var(--glass-border)" }}>
          <div className="tr-glass-tile p-3.5">
            <div className="tr-micro-label">Active Paper Bots</div>
            <div className="mt-1 font-mono text-xl font-bold tr-tabular">
              {summary.running_bots}
              <span className="ml-1.5 text-xs font-normal" style={{ color: "var(--text-muted)" }}>
                / {summary.total_bots} total
              </span>
            </div>
          </div>
          <div className="tr-glass-tile p-3.5">
            <div className="tr-micro-label">Fleet Capital</div>
            <div className="mt-1 font-mono text-xl font-bold tr-tabular">
              ₹{Math.round(summary.total_equity).toLocaleString("en-IN")}
            </div>
          </div>
          <div className="tr-glass-tile p-3.5">
            <div className="tr-micro-label">Slippage Saved (TCA)</div>
            <div className="mt-1 font-mono text-xl font-bold tr-tabular" style={{ color: "var(--positive-ink)" }}>
              +{(tca?.avg_saved_bps ?? 0).toFixed(1)} bps
            </div>
          </div>
          <div className="tr-glass-tile p-3.5">
            <div className="tr-micro-label">HITL Approval Queue</div>
            <div className="mt-1 font-mono text-xl font-bold tr-tabular" style={{ color: pendingApprovals > 0 ? "var(--caution-ink)" : "var(--text-primary)" }}>
              {pendingApprovals} pending
            </div>
          </div>
        </div>

        {/* Clean 4-Section Switcher (horizontal swipe strip on phones) */}
        <div className="tr-no-scrollbar flex min-w-0 max-w-full flex-nowrap gap-1.5 overflow-x-auto pb-0.5 sm:flex-wrap">
          {(
            [
              { id: "studio" as const, label: "1. Visual & AI Studio" },
              { id: "bots" as const, label: `2. Active Bots (${summary.total_bots})` },
              { id: "tca" as const, label: `3. Child Slices & TCA (${orders.length})` },
              { id: "brokers" as const, label: `4. HITL Brokers${pendingApprovals > 0 ? ` (${pendingApprovals})` : ""}` },
            ]
          ).map((tab) => {
            const active = subTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => switchSubTab(tab.id)}
                className="tr-press shrink-0 rounded-xl border px-3.5 py-2 text-xs font-semibold"
                style={{
                  backgroundColor: active ? "var(--accent-soft)" : "var(--glass-tile)",
                  borderColor: active ? "var(--accent-primary)" : "var(--glass-border)",
                  color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </Glass3DCard>

      {error && (
        <div
          className="flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-xs font-medium"
          style={{ borderColor: "var(--bearish)", backgroundColor: "var(--negative-soft)", color: "var(--negative-ink)" }}
        >
          <span className="min-w-0 break-words leading-relaxed">{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            aria-label="Dismiss error"
            className="shrink-0 rounded px-1.5 py-0.5 text-sm leading-none opacity-80 hover:opacity-100"
          >
            ×
          </button>
        </div>
      )}

      {loading && !_ALGO_CACHE ? (
        <div className="tr-surface p-6 space-y-3 animate-pulse">
          <div className="h-6 w-56 rounded-lg" style={{ backgroundColor: "var(--glass-tile)" }} />
          <div className="h-44 w-full rounded-xl" style={{ backgroundColor: "var(--glass-tile)" }} />
        </div>
      ) : null}

      {/* SUB-TAB 1: VISUAL BLOCK + AI PROMPT STRATEGY STUDIO */}
      {subTab === "studio" && (
        <div className="grid items-start gap-5 xl:grid-cols-12">
          <section className="tr-surface min-w-0 p-5 sm:p-6 space-y-5 xl:col-span-8">
            {/* Prompt-to-Blocks + Opportunities -> 9-Agent AI Pipeline Bar */}
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  AI Prompt Compiler &amp; 9-Agent Opportunity Screener
                </label>
                <div className="flex flex-wrap items-center gap-2 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  <label className="inline-flex items-center gap-1.5">
                    <span>Vet Top</span>
                    <select
                      value={discoverTopN}
                      onChange={(e) => setDiscoverTopN(Number(e.target.value))}
                      className="tr-input px-1.5 py-0.5 font-mono text-[11px]"
                    >
                      <option value={3}>3</option>
                      <option value={5}>5</option>
                      <option value={8}>8</option>
                    </select>
                  </label>
                  <label className="inline-flex cursor-pointer items-center gap-1.5">
                    <input
                      type="checkbox"
                      checked={discoverUseLlm}
                      onChange={(e) => setDiscoverUseLlm(e.target.checked)}
                      className="h-3.5 w-3.5"
                      style={{ accentColor: "var(--accent-primary)" }}
                    />
                    <span>Deep Qwen3</span>
                  </label>
                </div>
              </div>
              <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                <textarea
                  ref={(el) => {
                    if (el) {
                      el.style.height = "auto";
                      el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
                    }
                  }}
                  rows={1}
                  value={prompt}
                  onChange={(e) => setPrompt(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      void handleCompile();
                    }
                  }}
                  placeholder="e.g. NSE defense stocks, RSI < 42, 4-slice VWAP, 3% SL (Shift+Enter for new line)"
                  className="tr-input max-h-[240px] min-h-[42px] flex-1 resize-none overflow-y-auto px-3.5 py-2.5 text-xs leading-relaxed"
                />
                <button
                  type="button"
                  disabled={compiling || discovering || prompt.trim().length < 3}
                  onClick={() => void handleCompile()}
                  className="tr-btn-secondary px-3.5 py-2.5 text-xs shrink-0"
                >
                  {compiling ? "Compiling…" : "Blocks Only"}
                </button>
                <button
                  type="button"
                  disabled={discovering || compiling}
                  onClick={() => void handleDiscoverAndVet()}
                  className="tr-btn-primary px-4 py-2.5 text-xs shrink-0"
                  title="Scans Opportunities top scores -> Runs all 9 specialist AI agents -> Loads prompt-matching winners directly into this bot"
                >
                  {discovering ? "Screening & 9-Agent Vetting…" : "AI Screen & Vet Top Picks"}
                </button>
              </div>
            </div>

            {/* AI Discovery Funnel Results (Opportunities -> Top N -> 9 Agents -> Loaded Into Bot) */}
            {discovery && (
              <div className="tr-glass-tile p-4 space-y-3" style={{ borderColor: "var(--accent-ring)" }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                      9-Agent Screening Funnel ({discovery.elapsed_sec}s)
                    </div>
                    <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                      Scanned <strong>{discovery.funnel.opportunities_scanned.toLocaleString()}</strong> stocks
                      {discovery.funnel.sector_label ? ` -> ${discovery.funnel.sector_matched} in ${discovery.funnel.sector_label}` : ""}
                      {" "}→ Top <strong>{discovery.funnel.top_n_analyzed}</strong> vetted by all 9 AI agents
                      {" "}→ <strong style={{ color: "var(--positive-ink)" }}>{discovery.funnel.loaded_into_bot} loaded</strong> into Block 1 below.
                    </p>
                  </div>
                  {discovery.funnel.soft_fallback_used && (
                    <span className="rounded px-2 py-0.5 text-[10.5px] font-semibold" style={{ backgroundColor: "var(--caution-soft)", color: "var(--caution-ink)" }}>
                      Strict gate matched 0; loaded top 2 for review
                    </span>
                  )}
                </div>

                <div className="space-y-2">
                  {discovery.candidates.map((cand) => {
                    const inBot = ast.universe.symbols.includes(cand.symbol);
                    const isOpen = expandedCandSym === cand.symbol;
                    const pillTone =
                      cand.decision_action === "BUY"
                        ? { bg: "var(--positive-soft)", fg: "var(--positive-ink)" }
                        : cand.decision_action === "SELL" || cand.decision_action === "AVOID" || cand.decision_action === "ERROR"
                          ? { bg: "var(--negative-soft)", fg: "var(--negative-ink)" }
                          : { bg: "var(--caution-soft)", fg: "var(--caution-ink)" };
                    return (
                      <div
                        key={cand.symbol}
                        className="rounded-xl border overflow-hidden"
                        style={{
                          borderColor: inBot ? "var(--accent-ring)" : "var(--glass-border)",
                          backgroundColor: "var(--bg-canvas)",
                        }}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs">
                          <div className="min-w-0 flex-1 space-y-0.5">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono font-bold" style={{ color: "var(--accent-primary)" }}>{cand.symbol}</span>
                              <span className="truncate font-medium" style={{ color: "var(--text-primary)" }}>{cand.name}</span>
                              <span className="rounded px-1.5 py-0.5 font-mono text-[10px] font-bold" style={{ backgroundColor: pillTone.bg, color: pillTone.fg }}>
                                {cand.decision_action} · {cand.ai_grade} ({cand.ai_conviction_score})
                              </span>
                              <span className="font-mono text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                                Opp {cand.opportunity_score} · {cand.bullish_agents}/{cand.total_agents} Bullish
                              </span>
                            </div>
                            <p className="text-[11.5px]" style={{ color: "var(--text-secondary)" }}>{cand.why}</p>
                          </div>
                          <div className="flex shrink-0 items-center gap-1.5">
                            {cand.channels.length > 0 && (
                              <button
                                type="button"
                                onClick={() => setExpandedCandSym(isOpen ? null : cand.symbol)}
                                className="tr-btn-secondary px-2 py-1 text-[11px]"
                              >
                                {isOpen ? "Hide 9" : "View 9"}
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() => toggleSymbol(cand.symbol)}
                              className="tr-press rounded-lg border px-2.5 py-1 text-[11px] font-semibold"
                              style={{
                                backgroundColor: inBot ? "var(--accent-soft)" : "var(--glass-tile)",
                                borderColor: inBot ? "var(--accent-primary)" : "var(--glass-border)",
                                color: inBot ? "var(--accent-primary)" : "var(--text-secondary)",
                              }}
                            >
                              {inBot ? "✓ In Bot" : "+ Include"}
                            </button>
                          </div>
                        </div>

                        {isOpen && cand.channels.length > 0 && (
                          <div className="grid gap-2 border-t p-3 sm:grid-cols-3" style={{ borderColor: "var(--glass-border)" }}>
                            {cand.channels.map((ch) => (
                              <div key={ch.agent} className="rounded-lg border p-2 text-[11px]" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-surface)" }}>
                                <div className="flex items-center justify-between gap-1 font-semibold">
                                  <span className="truncate">{ch.agent}</span>
                                  <span
                                    className="font-mono text-[10px]"
                                    style={{
                                      color:
                                        ch.direction === "BULLISH"
                                          ? "var(--positive-ink)"
                                          : ch.direction === "BEARISH"
                                            ? "var(--negative-ink)"
                                            : "var(--text-muted)",
                                    }}
                                  >
                                    {ch.direction}
                                  </span>
                                </div>
                                <p className="mt-1 line-clamp-2 text-[10.5px]" style={{ color: "var(--text-secondary)" }}>
                                  {ch.summary}
                                </p>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Instant Institutional Templates */}
            {templates.length > 0 && (
              <div className="space-y-2">
                <div className="tr-micro-label">Quick Institutional Templates</div>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {templates.map((tpl) => (
                    <button
                      key={tpl.id}
                      type="button"
                      onClick={() => {
                        setAst(tpl.ast);
                        setBtResult(null);
                        setWhiteBoxRules([]);
                      }}
                      className="tr-glass-tile tr-glass-tile-interactive tr-press p-3 text-left"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10.5px] font-semibold uppercase tracking-wider" style={{ color: "var(--accent-primary)" }}>
                          {tpl.tag}
                        </span>
                        <span className="rounded px-1.5 py-0.5 font-mono text-[10px]" style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-muted)" }}>
                          {tpl.badge}
                        </span>
                      </div>
                      <div className="mt-1 text-xs font-semibold">{tpl.ast.name}</div>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Block 1: Identity & Multi-Select Universe */}
            <div className="tr-glass-tile p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  Block 1 · Bot Name, Basket &amp; Timeframe
                </span>
                <div className="flex items-center gap-1.5">
                  {(["1m", "5m", "15m", "1h", "1d"] as AlgoTimeframe[]).map((tf) => (
                    <button
                      key={tf}
                      type="button"
                      onClick={() => setAst((p) => ({ ...p, timeframe: { ...p.timeframe, interval: tf } }))}
                      className="tr-press rounded-lg border px-2 py-1 font-mono text-[11px] font-semibold"
                      style={{
                        backgroundColor: ast.timeframe.interval === tf ? "var(--accent-soft)" : "var(--bg-canvas)",
                        borderColor: ast.timeframe.interval === tf ? "var(--accent-primary)" : "var(--glass-border)",
                        color: ast.timeframe.interval === tf ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {tf}
                    </button>
                  ))}
                </div>
              </div>

              <input
                type="text"
                value={ast.name}
                onChange={(e) => setAst((p) => ({ ...p, name: e.target.value }))}
                className="tr-input w-full px-3 py-2 text-xs font-semibold"
                placeholder="Bot Name"
              />

              <div className="flex flex-wrap items-center gap-1.5">
                {ast.universe.symbols.map((sym) => (
                  <span
                    key={sym}
                    className="inline-flex items-center gap-1 rounded-lg border px-2 py-0.5 font-mono text-[11px] font-semibold"
                    style={{ backgroundColor: "var(--accent-soft)", borderColor: "var(--accent-ring)", color: "var(--accent-primary)" }}
                  >
                    {sym}
                    <button type="button" onClick={() => toggleSymbol(sym)} className="opacity-75 hover:opacity-100">×</button>
                  </span>
                ))}
              </div>

              <div ref={symRef} className="relative z-30">
                <input
                  type="text"
                  value={symQuery}
                  onFocus={() => setSymMenuOpen(true)}
                  onChange={(e) => {
                    setSymQuery(e.target.value);
                    setSymMenuOpen(true);
                  }}
                  placeholder="Search and click to add multiple NSE/US tickers…"
                  className="tr-input w-full px-3 py-2 text-xs"
                />
                {symMenuOpen && (symResults.length > 0 || watchlist.length > 0) && (
                  <div
                    onWheel={(e) => e.stopPropagation()}
                    className="tr-fade-in absolute left-0 right-0 z-[90] mt-1.5 max-h-56 overflow-y-auto overscroll-contain rounded-xl border p-1.5 space-y-0.5"
                    style={{ backgroundColor: "var(--bg-surface)", borderColor: "var(--border-strong)", boxShadow: "0 20px 48px rgba(0,0,0,0.45)" }}
                  >
                    {(symQuery.trim() ? symResults : watchlist.map((s) => ({ symbol: s, name: "Watchlist Ticker", exchange: "" }))).map((item) => {
                      const up = item.symbol.toUpperCase();
                      const active = ast.universe.symbols.includes(up);
                      return (
                        <button
                          key={up}
                          type="button"
                          onClick={() => toggleSymbol(up)}
                          className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs"
                          style={{ backgroundColor: active ? "var(--accent-soft)" : "transparent" }}
                        >
                          <span className="truncate">
                            <strong className="font-mono" style={{ color: "var(--accent-primary)" }}>{up}</strong>
                            <span className="ml-2" style={{ color: "var(--text-secondary)" }}>{item.name}</span>
                          </span>
                          <span className="font-mono text-[10px]" style={{ color: active ? "var(--positive-ink)" : "var(--text-muted)" }}>
                            {active ? "✓ Added" : "+ Add"}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>

            {/* Block 2: Visual IF / THEN Rule Blocks */}
            <div className="tr-glass-tile p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  Block 2 · Entry Rules (IF)
                </span>
                <div className="flex items-center gap-2">
                  <div className="inline-flex rounded-lg border p-0.5 text-[11px]" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                    {(["ALL", "ANY"] as const).map((lg) => (
                      <button
                        key={lg}
                        type="button"
                        onClick={() => setAst((p) => ({ ...p, logic: lg }))}
                        className="rounded px-2 py-0.5 font-semibold"
                        style={{
                          backgroundColor: ast.logic === lg ? "var(--accent-soft)" : "transparent",
                          color: ast.logic === lg ? "var(--accent-primary)" : "var(--text-secondary)",
                        }}
                      >
                        {lg === "ALL" ? "Match ALL" : "Match ANY"}
                      </button>
                    ))}
                  </div>
                  {ast.conditions.length < 6 && (
                    <button
                      type="button"
                      onClick={() =>
                        setAst((p) => ({
                          ...p,
                          conditions: [
                            ...p.conditions,
                            { id: `c${Date.now()}`, indicator: "RSI_14", operator: "<", value: 45, lookback: 20 },
                          ],
                        }))
                      }
                      className="tr-btn-secondary px-2.5 py-1 text-[11px]"
                    >
                      + Add Rule
                    </button>
                  )}
                </div>
              </div>

              <div className="space-y-2">
                {ast.conditions.map((cond, idx) => (
                  <div key={cond.id} className="grid grid-cols-1 gap-2 rounded-xl border p-2.5 sm:grid-cols-12 sm:items-center" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                    <select
                      value={cond.indicator}
                      onChange={(e) => {
                        const ind = e.target.value as AlgoIndicator;
                        setAst((p) => ({
                          ...p,
                          conditions: p.conditions.map((c, i) => (i === idx ? { ...c, indicator: ind } : c)),
                        }));
                      }}
                      className="tr-input px-2.5 py-1.5 text-xs sm:col-span-5"
                    >
                      {INDICATOR_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>{o.label}</option>
                      ))}
                    </select>
                    <select
                      value={cond.operator}
                      onChange={(e) => {
                        const op = e.target.value as AlgoOperator;
                        setAst((p) => ({
                          ...p,
                          conditions: p.conditions.map((c, i) =>
                            i === idx ? { ...c, operator: op, value: op === "BULLISH" || op === "BEARISH" ? null : c.value ?? 40 } : c,
                          ),
                        }));
                      }}
                      className="tr-input px-2 py-1.5 text-xs sm:col-span-3"
                    >
                      <option value="BULLISH">is Bullish</option>
                      <option value="BEARISH">is Bearish</option>
                      <option value="<">&lt; below</option>
                      <option value="<=">&lt;= at most</option>
                      <option value=">">&gt; above</option>
                      <option value=">=">&gt;= at least</option>
                    </select>
                    <input
                      type="number"
                      disabled={cond.operator === "BULLISH" || cond.operator === "BEARISH"}
                      value={cond.value ?? ""}
                      placeholder="Auto"
                      onChange={(e) => {
                        const num = e.target.value === "" ? null : Number(e.target.value);
                        setAst((p) => ({
                          ...p,
                          conditions: p.conditions.map((c, i) => (i === idx ? { ...c, value: num } : c)),
                        }));
                      }}
                      className="tr-input px-2.5 py-1.5 font-mono text-xs disabled:opacity-40 sm:col-span-3"
                    />
                    <button
                      type="button"
                      aria-label="Remove entry rule"
                      disabled={ast.conditions.length <= 1}
                      onClick={() =>
                        setAst((p) => ({
                          ...p,
                          conditions: p.conditions.filter((_, i) => i !== idx),
                        }))
                      }
                      className="flex min-h-[36px] min-w-[36px] items-center justify-center rounded-lg border text-sm font-bold disabled:opacity-30 sm:col-span-1 sm:min-h-0 sm:min-w-0 sm:border-0 sm:text-xs"
                      style={{
                        color: "var(--negative-ink)",
                        borderColor: "var(--glass-border)",
                      }}
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            </div>

            {/* Block 3: Smart Order Slicing (TWAP / VWAP / Smart Limit) & Risk Stops */}
            <div className="grid gap-3 md:grid-cols-2">
              <div className="tr-glass-tile p-4 space-y-3">
                <div className="flex items-center gap-1.5">
                  <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                    Block 3 · Execution Slicing (EMS)
                  </span>
                  <PortalTooltip
                    title="Hedge Fund Order Slicing"
                    description="TWAP spreads buys evenly over time. VWAP weights slices like a U-curve (more at open/close liquidity). Smart Limit bids passively to reduce spread cost."
                    trigger={<span className="inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full border font-mono text-[10px]" style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}>?</span>}
                  />
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {(["VWAP", "TWAP", "SMART_LIMIT", "INSTANT"] as AlgoExecPolicy[]).map((pol) => (
                    <button
                      key={pol}
                      type="button"
                      onClick={() =>
                        setAst((p) => ({
                          ...p,
                          execution: { ...p.execution, algo: pol, slices: pol === "INSTANT" ? 1 : Math.max(2, p.execution.slices) },
                        }))
                      }
                      className="tr-press rounded-lg border py-1.5 font-mono text-[11px] font-semibold"
                      style={{
                        backgroundColor: ast.execution.algo === pol ? "var(--accent-soft)" : "var(--bg-canvas)",
                        borderColor: ast.execution.algo === pol ? "var(--accent-primary)" : "var(--glass-border)",
                        color: ast.execution.algo === pol ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {pol.replace("_", " ")}
                    </button>
                  ))}
                </div>
                {ast.execution.algo !== "INSTANT" && (
                  <div className="flex items-center justify-between gap-3 text-xs">
                    <span style={{ color: "var(--text-secondary)" }}>Child Slices: <strong>{ast.execution.slices}</strong></span>
                    <input
                      type="range"
                      min={2}
                      max={12}
                      value={ast.execution.slices}
                      onChange={(e) => setAst((p) => ({ ...p, execution: { ...p.execution, slices: Number(e.target.value) } }))}
                      className="tr-slider w-36"
                    />
                  </div>
                )}
              </div>

              <div className="tr-glass-tile flex flex-col justify-between p-4 space-y-2.5">
                <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  Block 4 · Risk Stops &amp; Auto-Pause
                </span>
                <div className="grid grid-cols-3 gap-2 text-xs">
                  <label className="space-y-1">
                    <span className="text-[10.5px]" style={{ color: "var(--negative-ink)" }}>Stop %</span>
                    <input
                      type="number"
                      step={0.5}
                      value={ast.exit_risk.stop_loss_pct}
                      onChange={(e) => setAst((p) => ({ ...p, exit_risk: { ...p.exit_risk, stop_loss_pct: Number(e.target.value) || 2 } }))}
                      className="tr-input w-full px-2 py-1.5 font-mono text-xs"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-[10.5px]" style={{ color: "var(--positive-ink)" }}>Target %</span>
                    <input
                      type="number"
                      step={0.5}
                      value={ast.exit_risk.take_profit_pct}
                      onChange={(e) => setAst((p) => ({ ...p, exit_risk: { ...p.exit_risk, take_profit_pct: Number(e.target.value) || 5 } }))}
                      className="tr-input w-full px-2 py-1.5 font-mono text-xs"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-[10.5px]" style={{ color: "var(--caution-ink)" }}>Daily Cap %</span>
                    <input
                      type="number"
                      step={0.5}
                      value={ast.exit_risk.daily_max_loss_pct}
                      onChange={(e) => setAst((p) => ({ ...p, exit_risk: { ...p.exit_risk, daily_max_loss_pct: Number(e.target.value) || 3 } }))}
                      className="tr-input w-full px-2 py-1.5 font-mono text-xs"
                    />
                  </label>
                </div>
                <p className="text-[11px] leading-snug" style={{ color: "var(--text-muted)" }}>
                  Auto-pauses bot for the day if daily drawdown hits the cap.
                </p>
              </div>
            </div>
          </section>

          {/* Right 4 Columns: 1:1 Backtest Scorecard + Deploy Bot */}
          <aside className="tr-surface min-w-0 self-start p-5 space-y-4 xl:col-span-4 xl:sticky xl:top-5">
            <div>
              <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                1:1 Parity Launchpad
              </div>
              <h3 className="mt-1 text-base font-semibold">Backtest &amp; Deploy Bot</h3>
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <label className="space-y-1">
                <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
                  Bot Wallet Budget ({ast.universe.market === "US" ? "$" : "₹"})
                </span>
                <input
                  type="number"
                  step={25000}
                  min={10000}
                  value={deployBudget}
                  onChange={(e) => setDeployBudget(Number(e.target.value) || 250000)}
                  className="tr-input w-full px-2.5 py-2 font-mono text-xs font-semibold"
                />
              </label>
              <label className="space-y-1">
                <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>Execution Route</span>
                <select
                  value={deployBroker}
                  onChange={(e) => setDeployBroker(e.target.value)}
                  className="tr-input w-full px-2 py-2 text-xs"
                >
                  <option value="paper_desk">Live Paper Loop</option>
                  <option value="zerodha_kite">Kite (HITL Queue)</option>
                  <option value="upstox_v2">Upstox (HITL Queue)</option>
                  <option value="dhan_hq">DhanHQ (HITL Queue)</option>
                  <option value="openalgo_bridge">OpenAlgo (20+ Brokers)</option>
                  <option value="alpaca">Alpaca US (HITL)</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={btLoading}
                onClick={() => void handleBacktest()}
                className="tr-btn-secondary py-2.5 text-xs font-semibold"
              >
                {btLoading ? "Testing…" : "Run Backtest"}
              </button>
              <button
                type="button"
                disabled={deploying}
                onClick={() => void handleDeploy()}
                className="tr-btn-primary py-2.5 text-xs font-semibold"
              >
                {deploying ? "Deploying…" : "Deploy Bot"}
              </button>
            </div>

            {btResult && (
              <div className="space-y-3 border-t pt-4" style={{ borderColor: "var(--glass-border)" }}>
                <EquitySparkline points={btResult.equity_curve} />
                <div className="grid grid-cols-2 gap-2.5 font-mono text-xs tr-tabular">
                  <div className="tr-glass-tile p-2.5">
                    <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>Net Return</div>
                    <div className="text-sm font-bold" style={{ color: btResult.metrics.total_return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}>
                      {btResult.metrics.total_return_pct >= 0 ? "+" : ""}{btResult.metrics.total_return_pct}%
                    </div>
                  </div>
                  <div className="tr-glass-tile p-2.5">
                    <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>Sharpe / Max DD</div>
                    <div className="text-sm font-bold">{btResult.metrics.sharpe} / {btResult.metrics.max_drawdown_pct}%</div>
                  </div>
                  <div className="tr-glass-tile p-2.5">
                    <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>Win Rate / Trades</div>
                    <div className="text-sm font-bold">{btResult.metrics.win_rate_pct}% ({btResult.total_trades})</div>
                  </div>
                  <div className="tr-glass-tile p-2.5">
                    <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>Slicing Saved</div>
                    <div className="text-sm font-bold" style={{ color: "var(--positive-ink)" }}>
                      {fmtMoney(btResult.estimated_slippage_saved, ast.universe.market)}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {whiteBoxRules.length > 0 && (
              <div className="border-t pt-3 space-y-1.5" style={{ borderColor: "var(--glass-border)" }}>
                <div className="tr-micro-label">SEBI White-Box Audit Summary</div>
                <ul className="space-y-1 text-[11.5px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  {whiteBoxRules.map((r, i) => (
                    <li key={i}>• {r}</li>
                  ))}
                </ul>
              </div>
            )}
          </aside>
        </div>
      )}

      {/* SUB-TAB 2: ACTIVE MULTI-BOT COMMAND DESK */}
      {subTab === "bots" && (
        <section className="space-y-4">
          {tickEvents.length > 0 && (
            <div className="tr-glass-tile p-3.5 text-xs space-y-1">
              <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>Latest Tick Events</div>
              {tickEvents.map((ev, i) => (
                <div key={i} className="font-mono text-[11.5px]" style={{ color: "var(--text-secondary)" }}>{ev}</div>
              ))}
            </div>
          )}

          {bots.length === 0 ? (
            <div className="tr-surface p-10 text-center space-y-3">
              <h3 className="text-base font-semibold">No active algo bots yet</h3>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                Head to Visual &amp; AI Studio to pick a template or type a strategy in plain English and deploy it in one click.
              </p>
              <button type="button" onClick={() => switchSubTab("studio")} className="tr-btn-primary px-4 py-2 text-xs">
                Open Strategy Studio
              </button>
            </div>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {bots.map((bot) => {
                const universeSymbols = (bot.strategy_ast?.universe?.symbols ?? []).map((s) => s.toUpperCase());
                const holdingEntries = Object.entries(bot.positions ?? {})
                  .map(([sym, pos]) => {
                    const qty = Number(pos?.qty ?? 0);
                    const entry = Number(pos?.entry_price ?? 0);
                    const last = Number(pos?.last_price ?? entry);
                    const value = qty * last;
                    const pnlAmt = qty * (last - entry);
                    const pnlPct = entry > 0 ? ((last - entry) / entry) * 100 : 0;
                    return { symbol: sym.toUpperCase(), qty, entry, last, value, pnlAmt, pnlPct, barsHeld: Number(pos?.bars_held ?? 0) };
                  })
                  .filter((h) => h.qty > 0)
                  .sort((a, b) => b.value - a.value);
                const heldSet = new Set(holdingEntries.map((h) => h.symbol));

                return (
                <div key={bot.id} className="tr-surface flex min-w-0 flex-col p-5 gap-3.5">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusPill status={bot.status} />
                      <StatusPill status={bot.drift_status} />
                    </div>
                    <div className="min-w-0">
                      <h3 className="truncate text-[15px] font-semibold" title={bot.name}>{bot.name}</h3>
                      <p className="mt-0.5 truncate font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {bot.interval} · {bot.strategy_ast.execution.algo} ({bot.strategy_ast.execution.slices} slices) · {bot.broker_target}
                      </p>
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-2 font-mono text-xs tr-tabular">
                    <div className="tr-glass-tile p-2.5">
                      <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>Bot Equity</div>
                      <div className="font-semibold">{fmtMoney(bot.total_equity, bot.market)}</div>
                    </div>
                    <div className="tr-glass-tile p-2.5">
                      <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>Total P&amp;L</div>
                      <div className="font-semibold" style={{ color: bot.total_pnl >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}>
                        {bot.total_pnl >= 0 ? "+" : ""}{bot.total_pnl_pct}%
                      </div>
                    </div>
                    <div className="tr-glass-tile p-2.5">
                      <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>CUSUM Drift</div>
                      <div className="font-semibold">{bot.cusum_stat.toFixed(2)}</div>
                    </div>
                  </div>

                  {/* Open Holdings & Tracked Universe */}
                  <div className="rounded-xl border p-3 space-y-2.5" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                        Open Holdings ({holdingEntries.length})
                      </span>
                      <span className="font-mono text-[10.5px] tr-tabular" style={{ color: "var(--text-muted)" }}>
                        Invested {fmtMoney(bot.invested_value, bot.market)} · Cash {fmtMoney(bot.cash_available, bot.market)}
                      </span>
                    </div>

                    {holdingEntries.length > 0 ? (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left font-mono text-[11px] tr-tabular">
                          <thead>
                            <tr style={{ color: "var(--text-muted)" }}>
                              <th className="py-1 pr-2 font-medium">Stock</th>
                              <th className="py-1 pr-2 font-medium text-right">Qty</th>
                              <th className="py-1 pr-2 font-medium text-right">Entry</th>
                              <th className="py-1 pr-2 font-medium text-right">Mark</th>
                              <th className="py-1 font-medium text-right">P&amp;L</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y" style={{ borderColor: "var(--glass-border)" }}>
                            {holdingEntries.map((h) => (
                              <tr key={h.symbol}>
                                <td className="py-1.5 pr-2 font-semibold" style={{ color: "var(--text-primary)" }}>{h.symbol}</td>
                                <td className="py-1.5 pr-2 text-right">{h.qty}</td>
                                <td className="py-1.5 pr-2 text-right" style={{ color: "var(--text-secondary)" }}>{h.entry.toFixed(2)}</td>
                                <td className="py-1.5 pr-2 text-right">{h.last.toFixed(2)}</td>
                                <td
                                  className="py-1.5 text-right font-semibold"
                                  style={{ color: h.pnlPct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}
                                >
                                  {h.pnlPct >= 0 ? "+" : ""}{h.pnlPct.toFixed(2)}%
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                        No open positions yet. Watching {universeSymbols.length} {universeSymbols.length === 1 ? "stock" : "stocks"} below.
                      </p>
                    )}

                    <div className="border-t pt-2 space-y-1.5" style={{ borderColor: "var(--glass-border)" }}>
                      <div className="flex items-center justify-between">
                        <span className="text-[10.5px] font-medium" style={{ color: "var(--text-muted)" }}>
                          Tracked Universe ({universeSymbols.length})
                        </span>
                        {holdingEntries.length > 0 && (
                          <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                            Highlighted = held
                          </span>
                        )}
                      </div>
                      {universeSymbols.length > 0 ? (
                        <div className="flex flex-wrap gap-1.5">
                          {universeSymbols.map((sym) => {
                            const isHeld = heldSet.has(sym);
                            return (
                              <span
                                key={sym}
                                className="inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[10.5px] font-semibold"
                                style={{
                                  borderColor: isHeld ? "var(--accent-primary)" : "var(--glass-border)",
                                  backgroundColor: isHeld ? "var(--accent-soft)" : "var(--glass-tile)",
                                  color: isHeld ? "var(--accent-primary)" : "var(--text-secondary)",
                                }}
                                title={isHeld ? `${sym} (currently held in open positions)` : `${sym} (monitored by this bot)`}
                              >
                                {isHeld && <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: "var(--accent-primary)" }} />}
                                {sym}
                              </span>
                            );
                          })}
                        </div>
                      ) : (
                        <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>No tickers configured</span>
                      )}
                    </div>
                  </div>

                  {/* Phase 0 Safety Telemetry: High-Fee Warning, Native FX, Turnover Cap & Rejection Ledger */}
                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px]">
                    {bot.interval === "1m" && (
                      <span className="rounded px-2 py-0.5 font-bold" style={{ backgroundColor: "var(--caution-soft)", color: "var(--caution-ink)" }}>
                        1m High-Fee Guard Active
                      </span>
                    )}
                    {bot.max_orders_per_day != null && (
                      <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-secondary)" }}>
                        Today {bot.orders_today ?? 0}/{bot.max_orders_per_day} orders
                      </span>
                    )}
                    {bot.native_ledgers?.has_usd_holdings && (
                      <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}>
                        USD ${bot.native_ledgers.USD.invested_native.toLocaleString("en-US", { maximumFractionDigits: 0 })} (@₹{bot.native_ledgers.fx_rate_usd_inr})
                      </span>
                    )}
                  {bot.rejection_counts && Object.keys(bot.rejection_counts).length > 0 && (
                    <details className="rounded-lg border px-2.5 py-1.5" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                      <summary className="cursor-pointer font-mono text-[10px] font-semibold" style={{ color: "var(--text-secondary)" }}>
                        Rejection Ledger ({Object.values(bot.rejection_counts).reduce((a, b) => a + b, 0)} abstained) ·{" "}
                        {Object.entries(bot.rejection_counts)
                          .map(([k, v]) => `${v} ${k.replace(/_ACTIVE|_REACHED/g, "").replace(/_/g, " ").toLowerCase()}`)
                          .slice(0, 2)
                          .join(" · ")}
                      </summary>
                      <div className="mt-2 space-y-1 border-t pt-2" style={{ borderColor: "var(--glass-border)" }}>
                        {(bot.recent_rejections ?? []).slice(-6).reverse().map((rej, ri) => (
                          <div key={`${rej.code}-${rej.symbol}-${ri}`} className="text-[10.5px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                            <strong className="font-mono" style={{ color: "var(--caution-ink)" }}>[{rej.code}]</strong>{" "}
                            <strong className="font-mono" style={{ color: "var(--text-primary)" }}>{rej.symbol}</strong>: {rej.reason}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                  </div>

                  {bot.last_message && (
                    <div className="rounded-lg px-3 py-2 text-xs" style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-secondary)" }}>
                      {bot.last_message}
                    </div>
                  )}

                  <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t pt-3" style={{ borderColor: "var(--glass-border)" }}>
                    <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {bot.bars_processed} bars · {bot.total_trades} orders
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {holdingEntries.length > 0 && (
                        <button
                          type="button"
                          onClick={() => void handleFlattenBot(bot)}
                          className="tr-btn-secondary px-2.5 py-1 text-xs font-semibold"
                          style={{ color: "var(--caution-ink)" }}
                          title="REDUCE_ONLY liquidate all open positions and pause this bot"
                        >
                          Flatten
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => openBotSettings(bot)}
                        className="tr-btn-secondary px-3 py-1 text-xs font-semibold"
                      >
                        Settings
                      </button>
                      {bot.status === "RUNNING_PAPER" ? (
                        <button type="button" onClick={() => void handleBotToggle(bot, "PAUSED_MANUAL")} className="tr-btn-secondary px-3 py-1 text-xs">
                          Pause
                        </button>
                      ) : (
                        <button type="button" onClick={() => void handleBotToggle(bot, "RUNNING_PAPER")} className="tr-btn-primary px-3 py-1 text-xs">
                          Resume
                        </button>
                      )}
                      {confirmDeleteBotId === bot.id ? (
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmDeleteBotId(null);
                              void handleDeleteBot(bot);
                            }}
                            className="rounded-lg px-2.5 py-1 text-xs font-bold text-white"
                            style={{ backgroundColor: "var(--bearish)" }}
                          >
                            Confirm
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteBotId(null)}
                            className="tr-btn-secondary px-2 py-1 text-xs"
                          >
                            Cancel
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteBotId(bot.id)}
                          className="tr-btn-secondary px-2.5 py-1 text-xs"
                          style={{ color: "var(--negative-ink)" }}
                        >
                          Delete
                        </button>
                      )}
                    </div>
                  </div>
                </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* SUB-TAB 3: CHILD ORDER SLICES & POST-TRADE TCA SCORECARD */}
      {subTab === "tca" && (
        <section className="tr-surface p-5 sm:p-6 space-y-5">
          {tca && (
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <div className="tr-glass-tile p-3.5">
                <div className="tr-micro-label">Parent Orders / Slices</div>
                <div className="mt-1 font-mono text-lg font-bold">{tca.total_parent_orders} / {tca.total_child_slices}</div>
              </div>
              <div className="tr-glass-tile p-3.5">
                <div className="tr-micro-label">Avg Impl. Shortfall</div>
                <div className="mt-1 font-mono text-lg font-bold">{tca.avg_implementation_shortfall_bps} bps</div>
              </div>
              <div className="tr-glass-tile p-3.5">
                <div className="tr-micro-label">Avg Saved vs Market Dump</div>
                <div className="mt-1 font-mono text-lg font-bold" style={{ color: "var(--positive-ink)" }}>
                  +{tca.avg_saved_bps} bps
                </div>
              </div>
              <div className="tr-glass-tile p-3.5">
                <div className="tr-micro-label">Total Slippage Saved</div>
                <div className="mt-1 font-mono text-lg font-bold" style={{ color: "var(--positive-ink)" }}>
                  ₹{Math.round(tca.total_slippage_saved).toLocaleString("en-IN")}
                </div>
              </div>
            </div>
          )}

          {orders.length === 0 ? (
            <div className="py-10 text-center text-xs" style={{ color: "var(--text-muted)" }}>
              No sliced orders recorded yet. Deploy a bot and click <strong>Replay Bar Tick</strong> to watch TWAP/VWAP child slicing live.
            </div>
          ) : (
            <div className="space-y-2.5">
              {orders.map((ord) => {
                const open = expandedOrderId === ord.id;
                return (
                  <div key={ord.id} className="tr-glass-tile overflow-hidden">
                    <button
                      type="button"
                      onClick={() => setExpandedOrderId(open ? null : ord.id)}
                      className="grid w-full grid-cols-2 items-center gap-3 px-4 py-3 text-left text-xs md:grid-cols-6"
                    >
                      <div>
                        <div className="font-mono font-bold">{ord.symbol} · {ord.side}</div>
                        <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{ord.bot_name}</div>
                      </div>
                      <div className="font-mono">{ord.exec_algo} ({ord.slices.length} slices)</div>
                      <div className="font-mono tr-tabular">Qty {ord.total_quantity} @ {ord.avg_fill_price.toFixed(2)}</div>
                      <div className="font-mono tr-tabular">IS {ord.implementation_shortfall_bps} bps</div>
                      <div className="font-mono font-semibold tr-tabular" style={{ color: "var(--positive-ink)" }}>
                        Saved +{ord.slippage_saved_bps} bps
                      </div>
                      <div className="text-right font-semibold" style={{ color: "var(--accent-primary)" }}>
                        {open ? "Hide slices ↑" : "View slices ↓"}
                      </div>
                    </button>
                    {open && (
                      <div className="border-t px-4 py-3 overflow-x-auto" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                        <table className="w-full text-left font-mono text-[11.5px]">
                          <thead>
                            <tr style={{ color: "var(--text-muted)" }}>
                              <th className="py-1">Slice</th>
                              <th className="py-1">Qty (Weight)</th>
                              <th className="py-1">Type</th>
                              <th className="py-1">Offset</th>
                              <th className="py-1">Limit Px</th>
                              <th className="py-1">Fill Px</th>
                              <th className="py-1 text-right">Slippage</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y" style={{ borderColor: "var(--glass-border)" }}>
                            {ord.slices.map((sl) => (
                              <tr key={sl.id}>
                                <td className="py-1.5">#{sl.slice_index}</td>
                                <td className="py-1.5">{sl.quantity} ({sl.target_weight_pct}%)</td>
                                <td className="py-1.5">{sl.order_type}</td>
                                <td className="py-1.5">+{sl.scheduled_offset_min}m</td>
                                <td className="py-1.5">{sl.limit_price.toFixed(2)}</td>
                                <td className="py-1.5">{sl.fill_price?.toFixed(2) ?? "Pending"}</td>
                                <td className="py-1.5 text-right">{sl.slippage_bps} bps</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* SUB-TAB 4: HITL BROKER APPROVAL QUEUE & CONNECTOR STATUS */}
      {subTab === "brokers" && (
        <div className="space-y-5">
          <section className="tr-surface p-5 space-y-3">
            <h3 className="text-sm font-semibold">Connected Broker Gateways (Human-in-the-Loop Only)</h3>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {brokers.map((br) => (
                <div key={br.id} className="tr-glass-tile p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold">{br.broker}</span>
                    <StatusPill status={br.mode} />
                  </div>
                  <div className="font-mono text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                    Region: {br.region} · Keys: {br.configured ? "Configured" : "Not set (Sandbox)"}
                  </div>
                  <p className="text-[11px]" style={{ color: "var(--text-secondary)" }}>{br.compliance}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="tr-surface p-5 space-y-3">
            <h3 className="text-sm font-semibold">Staged Live Broker Approval Queue (SEBI White-Box)</h3>
            {approvals.length === 0 ? (
              <div className="py-8 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                No orders staged for external brokers. Deploy a bot targeting Kite, Upstox, DhanHQ, OpenAlgo, or Alpaca to stage 1-click HITL approvals here.
              </div>
            ) : (
              <div className="space-y-3">
                {approvals.map((ap) => (
                  <div key={ap.id} className="tr-glass-tile p-4 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-bold">{ap.side} {ap.quantity} {ap.symbol}</span>
                        <span className="rounded px-2 py-0.5 font-mono text-[10.5px]" style={{ backgroundColor: "var(--bg-canvas)", color: "var(--accent-primary)" }}>
                          {ap.broker_target} · {ap.algo_id_tag}
                        </span>
                        <StatusPill status={ap.status} />
                      </div>
                      {ap.status === "PENDING_HITL_CONFIRMATION" && (
                        <div className="flex gap-2">
                          <button type="button" onClick={() => void handleRejectOrder(ap.id)} className="tr-btn-secondary px-3 py-1 text-xs">
                            Reject
                          </button>
                          <button type="button" onClick={() => void handleApproveOrder(ap.id)} className="tr-btn-primary px-3 py-1 text-xs">
                            Approve &amp; Dispatch
                          </button>
                        </div>
                      )}
                    </div>
                    <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                      Ref {ap.reference_price.toFixed(2)} · {ap.exec_algo} ({ap.slice_count} slices) · {ap.rationale}
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {ap.white_box_checks.map((chk, idx) => (
                        <span
                          key={idx}
                          className="rounded px-2 py-0.5 font-mono text-[10px]"
                          style={{
                            backgroundColor: chk.passed ? "var(--positive-soft)" : "var(--negative-soft)",
                            color: chk.passed ? "var(--positive-ink)" : "var(--negative-ink)",
                          }}
                        >
                          {chk.passed ? "✓" : "×"} {chk.check}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* Portal Modal: Safe Live Bot Settings Editor */}
      {editingBot &&
        editDraft &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed inset-0 z-[9985] flex items-center justify-center bg-black/60 px-4 backdrop-blur-sm"
            role="dialog"
            aria-modal="true"
            aria-label="Edit bot settings"
            onClick={() => {
              setEditingBot(null);
              setEditDraft(null);
            }}
          >
            <div
              onWheel={(e) => e.stopPropagation()}
              onClick={(e) => e.stopPropagation()}
              className="tr-fade-in flex max-h-[86vh] w-full max-w-[540px] flex-col overflow-hidden rounded-2xl border"
              style={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--border-strong)",
                boxShadow: "0 28px 72px rgba(0, 0, 0, 0.6)",
              }}
            >
              <div className="flex items-center justify-between border-b px-5 py-4" style={{ borderColor: "var(--glass-border)" }}>
                <div>
                  <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                    Live Bot Controls &amp; Risk Limits
                  </div>
                  <h3 className="mt-0.5 text-base font-semibold">Settings: {editingBot.name}</h3>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setEditingBot(null);
                    setEditDraft(null);
                  }}
                  className="tr-btn-secondary flex h-8 w-8 items-center justify-center text-base"
                >
                  ×
                </button>
              </div>

              <div className="flex-1 overflow-y-auto overscroll-contain p-5 space-y-4 text-xs">
                {editError && (
                  <div
                    className="rounded-xl border px-3.5 py-2.5 text-xs font-medium leading-relaxed"
                    style={{ borderColor: "var(--bearish)", backgroundColor: "var(--negative-soft)", color: "var(--negative-ink)" }}
                  >
                    {editError}
                  </div>
                )}
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="space-y-1 sm:col-span-2">
                    <span className="tr-micro-label">Bot Name</span>
                    <input
                      type="text"
                      value={editDraft.name}
                      onChange={(e) => setEditDraft((d) => (d ? { ...d, name: e.target.value } : d))}
                      className="tr-input w-full px-3 py-2 text-xs font-semibold"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="tr-micro-label">Allocated Budget</span>
                    <input
                      type="number"
                      step={25000}
                      min={10000}
                      value={editDraft.allocated_budget}
                      onChange={(e) => setEditDraft((d) => (d ? { ...d, allocated_budget: Number(e.target.value) || 0 } : d))}
                      className="tr-input w-full px-3 py-2 font-mono text-xs font-semibold"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="tr-micro-label">Execution Route</span>
                    <select
                      value={editDraft.broker_target}
                      onChange={(e) => setEditDraft((d) => (d ? { ...d, broker_target: e.target.value } : d))}
                      className="tr-input w-full px-2.5 py-2 text-xs"
                    >
                      <option value="paper_desk">Live Paper Loop</option>
                      <option value="zerodha_kite">Kite (HITL Queue)</option>
                      <option value="upstox_v2">Upstox (HITL Queue)</option>
                      <option value="dhan_hq">DhanHQ (HITL Queue)</option>
                      <option value="openalgo_bridge">OpenAlgo (20+ Brokers)</option>
                      <option value="alpaca">Alpaca US (HITL)</option>
                    </select>
                  </label>
                </div>

                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="space-y-1">
                    <span className="tr-micro-label">Timeframe</span>
                    <select
                      value={editDraft.interval}
                      onChange={(e) => setEditDraft((d) => (d ? { ...d, interval: e.target.value as AlgoTimeframe } : d))}
                      className="tr-input w-full px-2.5 py-2 font-mono text-xs"
                    >
                      <option value="1m">1m</option>
                      <option value="5m">5m</option>
                      <option value="15m">15m</option>
                      <option value="1h">1h</option>
                      <option value="1d">1d</option>
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="tr-micro-label">Execution Slicing</span>
                    <select
                      value={editDraft.exec_algo}
                      onChange={(e) => {
                        const pol = e.target.value as AlgoExecPolicy;
                        setEditDraft((d) =>
                          d ? { ...d, exec_algo: pol, slices: pol === "INSTANT" ? 1 : Math.max(2, d.slices) } : d,
                        );
                      }}
                      className="tr-input w-full px-2.5 py-2 font-mono text-xs"
                    >
                      <option value="VWAP">VWAP</option>
                      <option value="TWAP">TWAP</option>
                      <option value="SMART_LIMIT">SMART LIMIT</option>
                      <option value="INSTANT">INSTANT</option>
                    </select>
                  </label>
                  <label className="space-y-1">
                    <span className="tr-micro-label">Child Slices</span>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      disabled={editDraft.exec_algo === "INSTANT"}
                      value={editDraft.slices}
                      onChange={(e) => setEditDraft((d) => (d ? { ...d, slices: Math.max(1, Math.min(20, Number(e.target.value) || 1)) } : d))}
                      className="tr-input w-full px-2.5 py-2 font-mono text-xs disabled:opacity-40"
                    />
                  </label>
                </div>

                <div className="tr-glass-tile p-3.5 space-y-2.5">
                  <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                    Risk Guardrails &amp; Portfolio Limits
                  </span>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    <label className="space-y-1">
                      <span className="text-[11px]" style={{ color: "var(--negative-ink)" }}>Stop Loss %</span>
                      <input type="number" step={0.5} value={editDraft.stop_loss_pct} onChange={(e) => setEditDraft((d) => (d ? { ...d, stop_loss_pct: Number(e.target.value) || 2 } : d))} className="tr-input w-full px-2 py-1.5 font-mono text-xs" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px]" style={{ color: "var(--positive-ink)" }}>Take Profit %</span>
                      <input type="number" step={0.5} value={editDraft.take_profit_pct} onChange={(e) => setEditDraft((d) => (d ? { ...d, take_profit_pct: Number(e.target.value) || 5 } : d))} className="tr-input w-full px-2 py-1.5 font-mono text-xs" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>Trailing Stop %</span>
                      <input type="number" step={0.5} value={editDraft.trailing_stop_pct} onChange={(e) => setEditDraft((d) => (d ? { ...d, trailing_stop_pct: Number(e.target.value) || 1.5 } : d))} className="tr-input w-full px-2 py-1.5 font-mono text-xs" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px]" style={{ color: "var(--caution-ink)" }}>Daily Pause %</span>
                      <input type="number" step={0.5} value={editDraft.daily_max_loss_pct} onChange={(e) => setEditDraft((d) => (d ? { ...d, daily_max_loss_pct: Number(e.target.value) || 3 } : d))} className="tr-input w-full px-2 py-1.5 font-mono text-xs" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>Max Positions</span>
                      <input type="number" min={1} max={20} value={editDraft.max_positions} onChange={(e) => setEditDraft((d) => (d ? { ...d, max_positions: Number(e.target.value) || 4 } : d))} className="tr-input w-full px-2 py-1.5 font-mono text-xs" />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px]" style={{ color: "var(--text-secondary)" }}>Max Stock %</span>
                      <input type="number" min={5} max={100} value={editDraft.max_single_stock_pct} onChange={(e) => setEditDraft((d) => (d ? { ...d, max_single_stock_pct: Number(e.target.value) || 30 } : d))} className="tr-input w-full px-2 py-1.5 font-mono text-xs" />
                    </label>
                  </div>
                </div>

                <label className="flex cursor-pointer items-start gap-2.5 rounded-lg border px-3 py-2.5" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                  <input
                    type="checkbox"
                    checked={editDraft.reset_drift_baseline}
                    onChange={(e) => setEditDraft((d) => (d ? { ...d, reset_drift_baseline: e.target.checked } : d))}
                    className="mt-0.5 h-3.5 w-3.5"
                    style={{ accentColor: "var(--accent-primary)" }}
                  />
                  <span className="text-[11.5px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                    <strong style={{ color: "var(--text-primary)" }}>Reset CUSUM drift &amp; daily P&amp;L counter</strong> (recommended only when intentionally changing strategy behavior or timeframe).
                  </span>
                </label>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t px-5 py-3.5" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-elevated)" }}>
                <button
                  type="button"
                  onClick={() => {
                    setAst(editingBot.strategy_ast);
                    setDeployBudget(editingBot.allocated_budget);
                    setDeployBroker(editingBot.broker_target);
                    setEditingBot(null);
                    setEditDraft(null);
                    switchSubTab("studio");
                  }}
                  className="text-xs font-medium underline decoration-dotted"
                  style={{ color: "var(--accent-primary)" }}
                >
                  Open Rules in Studio to Re-Backtest
                </button>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setEditingBot(null);
                      setEditDraft(null);
                    }}
                    className="tr-btn-secondary px-3.5 py-2 text-xs"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={editSaving}
                    onClick={() => void handleSaveBotSettings()}
                    className="tr-btn-primary px-4 py-2 text-xs font-semibold"
                  >
                    {editSaving ? "Saving…" : "Save Settings"}
                  </button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}
    </div>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import {
  compileNLStrategy,
  fetchRegimeWalkForward,
  runDSLBacktest,
  runPortfolioSimulation,
  runStrategyBacktest,
  searchMarketSymbols,
  type BacktestResponse,
  type MultiAgentAnalysisResponse,
  type PortfolioBacktestResponse,
  type RegimeWalkForwardResponse,
  type StrategyDSL,
  type SymbolSearchResult,
} from "@/lib/api";
import type { UIMode } from "@/lib/uiMode";
import PortalTooltip from "@/components/PortalTooltip";

const STRATEGIES = [
  {
    id: "trend_momentum" as const,
    label: "Trend Momentum (SMA20/50 + RSI)",
    summary:
      "Follows stocks that are already moving higher - buys when short-term momentum beats the medium-term trend, and rides the wave until it weakens.",
    entryRule: "Buys when the 20-day average price climbs above the 50-day average and buying strength (RSI 50–70) is healthy, not overheated.",
    exitRule: "Sells automatically if the price hits your profit target, drops to your stop-loss, or closes back below the 50-day average.",
    bestFor: "Bullish trending markets & market leaders.",
  },
  {
    id: "breakout" as const,
    label: "20-Day Volume Breakout",
    summary:
      "Catches fresh breakouts - buys the moment a stock pushes above its highest price of the last 20 days with heavy trading volume behind it.",
    entryRule: "Buys when price closes above its 20-day high AND trading volume is at least 1.3x higher than normal.",
    exitRule: "Sells when the profit target is hit, stop-loss triggers, or momentum fades.",
    bestFor: "Stocks breaking out of sideways consolidation or after strong earnings.",
  },
  {
    id: "rsi_swing" as const,
    label: "RSI Pullback Swing (>200-DMA)",
    summary:
      "Buys temporary dips inside a healthy long-term uptrend - ideal for catching rebounds on strong companies after a short sell-off.",
    entryRule: "Buys when the stock is still above its 200-day long-term average, but short-term RSI dips below 38 (temporarily oversold).",
    exitRule: "Sells once the stock rebounds to your profit target or if it drops past your stop-loss.",
    bestFor: "Buying quality stocks on temporary pullbacks.",
  },
  {
    id: "mean_reversion" as const,
    label: "Bollinger + RSI Mean Reversion",
    summary:
      "Buys sharp, unusual price drops expecting the stock to snap back toward its normal 20-day average price.",
    entryRule: "Buys when price drops below its lower Bollinger Band (an unusually steep dip) and RSI is oversold (<35).",
    exitRule: "Sells once price bounces back to its 20-day average, hits target, or triggers stop-loss.",
    bestFor: "Sideways or range-bound stocks that swing up and down.",
  },
  {
    id: "supertrend_adx" as const,
    label: "SuperTrend (10,3) + ADX Trend Filter",
    summary:
      "Popular Upstox/NSE institutional momentum system - uses ATR-trailing SuperTrend filtered by Wilder's ADX (>22) to ride real trends and ignore choppy sideways noise.",
    entryRule: "Buys when SuperTrend is bullish, price is above 50-DMA, and ADX-14 >= 22 confirms genuine trend strength.",
    exitRule: "Exits automatically if SuperTrend flips bearish, stop-loss triggers, or target is hit.",
    bestFor: "Strong trending NSE & US stocks with clean directional momentum.",
  },
  {
    id: "bollinger_squeeze" as const,
    label: "Bollinger / TTM Volatility Squeeze",
    summary:
      "Based on John Bollinger's Squeeze principle - detects tight volatility compression followed by an explosive upper-band breakout on volume.",
    entryRule: "Buys when 20-day Bollinger Bandwidth compresses into its bottom 35% range and price breaks out above the upper band on >=1.1x volume.",
    exitRule: "Exits on ATR profit target or protective stop-loss.",
    bestFor: "Coiled bases & consolidation breakouts before major trend legs.",
  },
  {
    id: "donchian_turtle" as const,
    label: "Turtle Trading (20/10 Donchian Channel)",
    summary:
      "Classic Richard Dennis & William Eckhardt Turtle trend-following system - buys 20-day channel breakouts and trails stops using 10-day lows.",
    entryRule: "Buys when price breaks above its 20-day Donchian high while trending above 50-DMA.",
    exitRule: "Trails out when price breaks below its 10-day Donchian low, hits ATR stop-loss, or reaches profit target.",
    bestFor: "Multi-week trend runs and breakout leaders.",
  },
  {
    id: "macd_zero_cross" as const,
    label: "MACD Crossover + 200-DMA Trend Filter",
    summary:
      "Gerald Appel's momentum crossover filtered by the 200-day moving average so you only take bullish MACD shifts inside primary uptrends.",
    entryRule: "Buys when the MACD line crosses above the Signal line while price holds above its 200-DMA.",
    exitRule: "Exits on bearish MACD cross, stop-loss, or profit target.",
    bestFor: "Positional swing trades aligned with the primary market tide.",
  },
  {
    id: "vwap_pullback" as const,
    label: "Institutional Rolling-VWAP Pullback",
    summary:
      "Based on Brian Shannon's Anchored VWAP methodology - enters when an uptrending stock pulls back to institutional average cost (rising 20-day VWAP) and holds.",
    entryRule: "Buys when price pulls back to a rising 20-day VWAP inside an uptrend (>50-DMA) with calm RSI (40-62).",
    exitRule: "Exits at ATR profit target or protective stop-loss.",
    bestFor: "High-reward pullbacks in institutional growth leaders.",
  },
  {
    id: "connors_rsi2" as const,
    label: "Larry Connors RSI(2) Mean Reversion",
    summary:
      "Classic high-win-rate mean reversion from Short Term Trading Strategies That Work - buys extreme 2-day oversold dips inside a primary uptrend.",
    entryRule: "Buys when price is above 200-DMA and 2-period RSI drops below 10.",
    exitRule: "Exits quickly when price closes back above its 5-day SMA or hits stop-loss.",
    bestFor: "High-probability 2-5 day snapbacks on liquid large-cap leaders.",
  },
  {
    id: "raschke_holy_grail" as const,
    label: "Linda Raschke Holy Grail (ADX + 20-EMA)",
    summary:
      "From Street Smarts - catches the first clean pullback to the 20-EMA inside a powerful, confirmed directional trend.",
    entryRule: "Buys when ADX(14) >= 28 confirms strong trend strength, price is above 50-DMA, and price pulls back to touch the 20-EMA.",
    exitRule: "Exits on ATR profit target or protective stop-loss.",
    bestFor: "Strong momentum leaders experiencing their first healthy pullback.",
  },
  {
    id: "kaufman_kama_trend" as const,
    label: "Perry Kaufman KAMA Adaptive Trend",
    summary:
      "Uses Kaufman's Efficiency Ratio to automatically slow down during sideways chop and speed up during clean directional trends.",
    entryRule: "Buys when price crosses above a rising Kaufman Adaptive Moving Average (KAMA).",
    exitRule: "Exits when price closes below KAMA or hits ATR stop-loss.",
    bestFor: "Reducing whipsaws across mixed trending and choppy regimes.",
  },
  {
    id: "weinstein_stage2" as const,
    label: "Stan Weinstein Stage 2 (30-Week Breakout)",
    summary:
      "Classic institutional lifecycle system - buys fresh Stage 2 advancing breakouts above a rising 30-week (150-day) moving average on volume.",
    entryRule: "Buys when price breaks above a rising 150-DMA on >= 1.2x average volume.",
    exitRule: "Exits if price closes back below the 150-DMA or hits stop-loss.",
    bestFor: "Multi-month institutional accumulation breakouts.",
  },
  {
    id: "antonacci_dual_momentum" as const,
    label: "Gary Antonacci Dual Momentum",
    summary:
      "Combines 60-day and 120-day absolute momentum with trend filtering to ride sustained bull cycles and rotate to cash during crashes.",
    entryRule: "Buys when both 60-day and 120-day returns are positive and price holds above 50-DMA.",
    exitRule: "Rotates to cash when 60-day momentum turns negative or stop-loss triggers.",
    bestFor: "Crash-protected medium-to-long term trend compounding.",
  },
  {
    id: "crabel_nr7_breakout" as const,
    label: "Toby Crabel NR7 Volatility Breakout",
    summary:
      "Classic range-contraction breakout - detects the narrowest daily range of the past 7 sessions and enters on the expansion breakout.",
    entryRule: "Buys when yesterday was an NR7 bar inside an uptrend (>50-DMA) and today breaks above yesterday's high.",
    exitRule: "Exits at ATR target or protective stop-loss.",
    bestFor: "Explosive short-term swing breakouts from tight coiling bars.",
  },
];

function EquityCurveSvg({
  curve,
}: {
  curve: { date: string; strategy: number; benchmark: number }[];
}) {
  if (curve.length < 2) return null;
  const w = 960;
  const h = 210;
  const pad = 14;
  const allVals = curve.flatMap((c) => [c.strategy, c.benchmark]);
  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const span = Math.max(1, maxV - minV);

  const toPoints = (key: "strategy" | "benchmark") =>
    curve
      .map((pt, idx) => {
        const x = pad + (idx / (curve.length - 1)) * (w - pad * 2);
        const y = h - pad - ((pt[key] - minV) / span) * (h - pad * 2);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  return (
    <div className="border-y py-4" style={{ borderColor: "var(--border-subtle)" }}>
      <div
        className="mb-2 flex items-center justify-between text-xs"
        style={{ color: "var(--text-secondary)" }}
      >
        <span className="font-mono">
          {curve[0].date} → {curve[curve.length - 1].date}
        </span>
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5" style={{ color: "var(--positive-ink)" }}>
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--positive)" }} />
            Strategy Equity
          </span>
          <span className="flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--text-muted)" }} />
            Buy &amp; Hold Benchmark
          </span>
        </div>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-52 w-full">
        <polyline
          fill="none"
          stroke="var(--text-muted)"
          strokeOpacity="0.5"
          strokeWidth="1.6"
          strokeDasharray="4 3"
          points={toPoints("benchmark")}
        />
        <polyline
          fill="none"
          stroke="var(--positive)"
          strokeWidth="2.4"
          points={toPoints("strategy")}
        />
      </svg>
    </div>
  );
}

type BacktestStrategyId = (typeof STRATEGIES)[number]["id"];

const BEGINNER_GOALS: {
  id: string;
  title: string;
  desc: string;
  prompt: string;
}[] = [
  {
    id: "dip_uptrend",
    title: "Buy Dips in Strong Stocks",
    desc: "Invest in healthy uptrending companies when they pull back temporarily.",
    prompt: "Buy stocks in a long-term uptrend above 200-DMA with RSI < 38 and volume > 1.2x, hold 20 days",
  },
  {
    id: "breakout",
    title: "Catch Fresh Breakouts",
    desc: "Enter when a stock pushes to a new 20-day high backed by strong buying.",
    prompt: "Buy stocks breaking above 20-day high with volume > 1.3x, hold 20 days",
  },
  {
    id: "rebound",
    title: "Oversold Rebound",
    desc: "Spot sharp, unusual sell-offs that tend to snap back toward normal prices.",
    prompt: "Buy oversold stocks with RSI < 35 below lower Bollinger band, hold 15 days",
  },
  {
    id: "steady_trend",
    title: "Steady Trend Riders",
    desc: "Follow established market leaders moving smoothly higher.",
    prompt: "Buy stocks above 50-DMA and 200-DMA with steady momentum and RSI between 50 and 68, hold 30 days",
  },
];

function detectBestStrategyFromAgent(
  agentResult?: MultiAgentAnalysisResponse | null,
): BacktestStrategyId | null {
  if (!agentResult) return null;
  const btReport = agentResult.agent_reports.find((r) =>
    r.agent.toLowerCase().includes("backtest"),
  );
  if (!btReport) return null;
  const haystack = `${btReport.summary} ${btReport.signals.join(" ")}`.toLowerCase();
  const aliasMap: [string, BacktestStrategyId][] = [
    ["donchian", "donchian_turtle"],
    ["turtle", "donchian_turtle"],
    ["supertrend", "supertrend_adx"],
    ["bollinger squeeze", "bollinger_squeeze"],
    ["squeeze", "bollinger_squeeze"],
    ["vwap", "vwap_pullback"],
    ["macd", "macd_zero_cross"],
    ["mean reversion", "mean_reversion"],
    ["rsi pullback", "rsi_swing"],
    ["rsi swing", "rsi_swing"],
    ["breakout", "breakout"],
    ["trend momentum", "trend_momentum"],
  ];
  for (const [needle, id] of aliasMap) {
    if (haystack.includes(needle)) return id;
  }
  return null;
}

export default function BacktestTab({
  symbol,
  uiMode = "consumer",
  agentResult = null,
  watchlist = [],
}: {
  symbol: string;
  uiMode?: UIMode;
  agentResult?: MultiAgentAnalysisResponse | null;
  watchlist?: string[];
}) {
  const detectedBest = detectBestStrategyFromAgent(agentResult);
  const [subTab, setSubTab] = useState<"single" | "portfolio" | "builder">("single");
  const [portSymbols, setPortSymbols] = useState<string[]>(
    watchlist.length >= 2
      ? watchlist.slice(0, 6).map((s) => s.toUpperCase())
      : ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "BEL.NS"],
  );
  const [portSearchQuery, setPortSearchQuery] = useState("");
  const [portSearchResults, setPortSearchResults] = useState<SymbolSearchResult[]>([]);
  const [portSearchOpen, setPortSearchOpen] = useState(false);
  const [portSearchLoading, setPortSearchLoading] = useState(false);
  const portSearchRef = useRef<HTMLDivElement | null>(null);
  const [portMarket, setPortMarket] = useState<"IN" | "US">(
    symbol.toUpperCase().endsWith(".NS") || symbol.toUpperCase().endsWith(".BO") ? "IN" : "US",
  );
  const [portMaxCorr, setPortMaxCorr] = useState<number>(0.75);
  const [portRunning, setPortRunning] = useState(false);
  const [portResult, setPortResult] = useState<PortfolioBacktestResponse | null>(null);

  useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      if (portSearchRef.current && !portSearchRef.current.contains(e.target as Node)) {
        setPortSearchOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPortSearchOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  useEffect(() => {
    const trimmed = portSearchQuery.trim();
    if (!trimmed) {
      setPortSearchResults([]);
      setPortSearchLoading(false);
      return;
    }
    const ctrl = new AbortController();
    const timer = window.setTimeout(async () => {
      setPortSearchLoading(true);
      try {
        const res = await searchMarketSymbols(trimmed, 15, ctrl.signal);
        if (!ctrl.signal.aborted) {
          setPortSearchResults(res?.results ?? []);
        }
      } catch {
        if (!ctrl.signal.aborted) setPortSearchResults([]);
      } finally {
        if (!ctrl.signal.aborted) setPortSearchLoading(false);
      }
    }, 220);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [portSearchQuery]);

  const togglePortSymbol = (rawSym: string) => {
    const up = rawSym.trim().toUpperCase();
    if (!up) return;
    setPortSymbols((prev) =>
      prev.includes(up) ? prev.filter((s) => s !== up) : prev.length < 30 ? [...prev, up] : prev,
    );
  };
  const [strategy, setStrategy] = useState<BacktestStrategyId>(
    detectedBest ?? "trend_momentum",
  );
  const [strategyOpen, setStrategyOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);
  const [period, setPeriod] = useState<"1y" | "2y" | "3y" | "5y" | "10y">("3y");
  const [result, setResult] = useState<BacktestResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nlPrompt, setNlPrompt] = useState(
    BEGINNER_GOALS[0].prompt
  );
  const [guidedStyle, setGuidedStyle] = useState<"uptrend" | "dip" | "breakout">("dip");
  const [guidedHold, setGuidedHold] = useState<10 | 20 | 45>(20);
  const [guidedRisk, setGuidedRisk] = useState<"tight" | "balanced" | "wide">("balanced");
  const [compiledDSL, setCompiledDSL] = useState<StrategyDSL | null>(null);
  const [compilerTag, setCompilerTag] = useState<string | null>(null);
  const [compiling, setCompiling] = useState(false);
  const [runningDSL, setRunningDSL] = useState(false);
  const [regimeData, setRegimeData] = useState<RegimeWalkForwardResponse | null>(null);
  const lastAutoRunKeyRef = useRef<string>("");

  useEffect(() => {
    const ctrl = new AbortController();
    setRegimeData(null);
    fetchRegimeWalkForward(symbol, period, ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted) setRegimeData(res);
      })
      .catch(() => {});
    return () => ctrl.abort();
  }, [symbol, period]);

  useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setStrategyOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setStrategyOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const activeStrategy = STRATEGIES.find((s) => s.id === strategy) ?? STRATEGIES[0];

  const runWithStrategy = async (stratId: BacktestStrategyId, per: "1y" | "2y" | "3y" | "5y" | "10y" = period) => {
    setRunning(true);
    setError(null);
    try {
      const data = await runStrategyBacktest({
        symbol,
        strategy: stratId,
        period: per,
        initial_capital: 100_000,
        brokerage_bps: 15,
        slippage_bps: 10,
      });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backtest failed.");
    } finally {
      setRunning(false);
    }
  };

  useEffect(() => {
    const best = detectBestStrategyFromAgent(agentResult);
    const targetStrat = best ?? strategy;
    if (best && best !== strategy) {
      setStrategy(best);
    }
    const autoKey = `${symbol}:${agentResult?.run_id ?? "none"}:${targetStrat}`;
    if (lastAutoRunKeyRef.current === autoKey) return;
    lastAutoRunKeyRef.current = autoKey;
    void runWithStrategy(targetStrat, period);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, agentResult?.run_id]);

  const handleRun = async () => {
    await runWithStrategy(strategy, period);
  };

  const handleGuidedBuildAndRun = async (customPromptOverride?: string) => {
    const styleClause =
      guidedStyle === "uptrend"
        ? "above 50-DMA and 200-DMA with RSI between 50 and 68"
        : guidedStyle === "dip"
          ? "above 200-DMA with RSI < 38 and volume > 1.2x"
          : "breaking above 20-day high with volume > 1.3x";
    const promptToRun =
      customPromptOverride ??
      `Buy stocks ${styleClause}, hold ${guidedHold} days`;
    setNlPrompt(promptToRun);
    setCompiling(true);
    setError(null);
    try {
      const res = await compileNLStrategy({
        prompt: promptToRun,
        default_symbol: symbol,
        use_llm: true,
      });
      const stopAtr = guidedRisk === "tight" ? 1.5 : guidedRisk === "wide" ? 3.0 : 2.0;
      const takeAtr = guidedRisk === "tight" ? 3.0 : guidedRisk === "wide" ? 5.5 : 4.0;
      const tunedDsl: StrategyDSL = {
        ...res.dsl,
        stop_loss_atr: stopAtr,
        take_profit_atr: takeAtr,
      };
      setCompiledDSL(tunedDsl);
      setCompilerTag(res.compiler);
      setRunningDSL(true);
      const bt = await runDSLBacktest(tunedDsl);
      setResult(bt);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Strategy test failed.");
    } finally {
      setCompiling(false);
      setRunningDSL(false);
    }
  };

  const handleCompileNL = async () => {
    if (!nlPrompt.trim()) return;
    setCompiling(true);
    setError(null);
    try {
      const res = await compileNLStrategy({ prompt: nlPrompt, default_symbol: symbol, use_llm: true });
      setCompiledDSL(res.dsl);
      setCompilerTag(res.compiler);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Strategy compilation failed.");
    } finally {
      setCompiling(false);
    }
  };

  const handleRunDSL = async () => {
    if (!compiledDSL) return;
    setRunningDSL(true);
    setError(null);
    try {
      const data = await runDSLBacktest(compiledDSL);
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lakehouse DSL backtest failed.");
    } finally {
      setRunningDSL(false);
    }
  };

  const handleRunPortfolio = async () => {
    const syms = portSymbols.map((s) => s.trim().toUpperCase()).filter(Boolean).slice(0, 100);
    if (syms.length < 2) {
      setError("Select at least 2 stocks from the search dropdown to run a portfolio simulation.");
      return;
    }
    setPortRunning(true);
    setError(null);
    try {
      const res = await runPortfolioSimulation({
        symbols: syms,
        market: portMarket,
        period,
        initial_capital: portMarket === "IN" ? 1_000_000 : 100_000,
        max_positions: Math.min(8, syms.length),
        max_corr: portMaxCorr,
      });
      setPortResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Portfolio simulation failed.");
    } finally {
      setPortRunning(false);
    }
  };

  return (
    <section className="tr-surface p-6 space-y-6 tr-fade-in">
      {/* Clean 3-Sub-Tab Switcher (Progressive Disclosure) */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          className="inline-flex rounded-xl border p-1"
          style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
        >
          {(
            [
              { id: "single" as const, label: "Single Stock & Regime" },
              { id: "portfolio" as const, label: "Portfolio Simulator" },
              { id: "builder" as const, label: uiMode === "dev" ? "NL Strategy Compiler" : "Custom Idea Builder" },
            ]
          ).map((t) => {
            const active = subTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setSubTab(t.id)}
                className="tr-press rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all"
                style={{
                  backgroundColor: active ? "var(--accent-soft)" : "transparent",
                  color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Phase 2: Multi-Stock Portfolio Simulator */}
      {subTab === "portfolio" && (
        <div className="space-y-4">
          <div className="tr-glass-tile p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-[15px] font-semibold">Multi-Stock Regime-Routed Portfolio Simulator</h3>
                <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                  Pick multiple stocks below to simulate volatility-balanced sizing, diversification rules, and real trading fees.
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {watchlist.length >= 2 && (
                  <button
                    type="button"
                    onClick={() => {
                      const list = watchlist.slice(0, 12).map((s) => s.toUpperCase());
                      setPortSymbols(list);
                      setPortMarket(list.some((s) => s.endsWith(".NS") || s.endsWith(".BO")) ? "IN" : "US");
                    }}
                    className="tr-btn-secondary px-2.5 py-1 text-[11px]"
                  >
                    Use My Watchlist ({watchlist.length})
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setPortMarket("IN");
                    setPortSymbols(["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "BEL.NS"]);
                  }}
                  className="tr-btn-secondary px-2.5 py-1 text-[11px]"
                >
                  India 6-Stock Preset
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPortMarket("US");
                    setPortSymbols(["NVDA", "AAPL", "MSFT", "AMZN", "META", "AVGO"]);
                  }}
                  className="tr-btn-secondary px-2.5 py-1 text-[11px]"
                >
                  US 6-Stock Preset
                </button>
              </div>
            </div>

            {/* Selected Stock Pills + Multi-Select Live Search Dropdown */}
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center gap-1.5">
                {portSymbols.map((sym) => (
                  <span
                    key={sym}
                    className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-xs font-semibold"
                    style={{
                      backgroundColor: "var(--accent-soft)",
                      borderColor: "var(--accent-ring)",
                      color: "var(--accent-primary)",
                    }}
                  >
                    {sym}
                    <button
                      type="button"
                      onClick={() => togglePortSymbol(sym)}
                      aria-label={`Remove ${sym}`}
                      className="rounded px-0.5 opacity-75 hover:opacity-100"
                    >
                      ×
                    </button>
                  </span>
                ))}
                {portSymbols.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setPortSymbols([])}
                    className="tr-btn-secondary px-2 py-1 text-[11px]"
                    style={{ color: "var(--text-muted)" }}
                  >
                    Clear ({portSymbols.length})
                  </button>
                )}
              </div>

              <div className="grid gap-3 lg:grid-cols-12 lg:items-end">
                {/* Multi-select Search Dropdown */}
                <div ref={portSearchRef} className="relative z-30 lg:col-span-5">
                  <label className="tr-micro-label mb-1 block">
                    Add Stocks (Multi-Select)
                  </label>
                  <div className="relative">
                    <input
                      type="text"
                      value={portSearchQuery}
                      onFocus={() => setPortSearchOpen(true)}
                      onChange={(e) => {
                        setPortSearchQuery(e.target.value);
                        setPortSearchOpen(true);
                      }}
                      placeholder="Search company or ticker (e.g. Tata, Nvidia, HDFC)…"
                      className="tr-input w-full px-3 py-2 text-xs"
                    />
                    {portSearchLoading && (
                      <span
                        className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 font-mono text-[10px]"
                        style={{ color: "var(--text-muted)" }}
                      >
                        Searching…
                      </span>
                    )}
                  </div>

                  {portSearchOpen && (
                    <div
                      onWheel={(e) => e.stopPropagation()}
                      className="tr-fade-in absolute left-0 right-0 z-[90] mt-1.5 max-h-64 overflow-y-auto overscroll-contain rounded-xl border p-1.5 space-y-0.5"
                      style={{
                        backgroundColor: "var(--bg-surface)",
                        borderColor: "var(--border-strong)",
                        boxShadow: "0 22px 52px rgba(0, 0, 0, 0.50)",
                      }}
                    >
                      {!portSearchQuery.trim() ? (
                        <div className="p-2 space-y-1.5">
                          <div className="px-1.5 text-[10.5px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                            Quick Add Popular Picks (click multiple)
                          </div>
                          {[
                            { symbol: "RELIANCE.NS", name: "Reliance Industries", exchange: "NSE" },
                            { symbol: "TCS.NS", name: "Tata Consultancy Services", exchange: "NSE" },
                            { symbol: "HDFCBANK.NS", name: "HDFC Bank", exchange: "NSE" },
                            { symbol: "BEL.NS", name: "Bharat Electronics", exchange: "NSE" },
                            { symbol: "INFY.NS", name: "Infosys", exchange: "NSE" },
                            { symbol: "NVDA", name: "NVIDIA Corporation", exchange: "US" },
                            { symbol: "AAPL", name: "Apple Inc.", exchange: "US" },
                            { symbol: "MSFT", name: "Microsoft Corporation", exchange: "US" },
                          ].map((item) => {
                            const selected = portSymbols.includes(item.symbol);
                            return (
                              <button
                                key={item.symbol}
                                type="button"
                                onClick={() => togglePortSymbol(item.symbol)}
                                className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition-colors"
                                style={{
                                  backgroundColor: selected ? "var(--accent-soft)" : "transparent",
                                }}
                              >
                                <div className="min-w-0">
                                  <span className="font-mono font-semibold" style={{ color: "var(--accent-primary)" }}>
                                    {item.symbol}
                                  </span>
                                  <span className="ml-2 truncate" style={{ color: "var(--text-secondary)" }}>
                                    {item.name}
                                  </span>
                                </div>
                                <span
                                  className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                                  style={{
                                    backgroundColor: selected ? "var(--positive-soft)" : "var(--glass-tile)",
                                    color: selected ? "var(--positive-ink)" : "var(--text-muted)",
                                  }}
                                >
                                  {selected ? "✓ Added" : "+ Add"}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      ) : portSearchResults.length === 0 && !portSearchLoading ? (
                        <div className="px-3 py-4 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                          No stocks found for &ldquo;{portSearchQuery}&rdquo;.
                        </div>
                      ) : (
                        portSearchResults.map((item) => {
                          const symUp = item.symbol.toUpperCase();
                          const selected = portSymbols.includes(symUp);
                          return (
                            <button
                              key={`${symUp}-${item.exchange ?? ""}`}
                              type="button"
                              onClick={() => togglePortSymbol(symUp)}
                              className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors"
                              style={{
                                backgroundColor: selected ? "var(--accent-soft)" : "transparent",
                              }}
                            >
                              <div className="min-w-0">
                                <div className="flex items-center gap-2">
                                  <span className="font-mono font-semibold" style={{ color: "var(--accent-primary)" }}>
                                    {symUp}
                                  </span>
                                  <span className="truncate font-medium" style={{ color: "var(--text-primary)" }}>
                                    {item.name}
                                  </span>
                                </div>
                              </div>
                              <span
                                className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                                style={{
                                  backgroundColor: selected ? "var(--positive-soft)" : "var(--glass-tile)",
                                  color: selected ? "var(--positive-ink)" : "var(--text-muted)",
                                }}
                              >
                                {selected ? "✓ Added" : "+ Add"}
                              </span>
                            </button>
                          );
                        })
                      )}
                    </div>
                  )}
                </div>

                {/* Cost Model Selector + Explainer */}
                <div className="lg:col-span-3">
                  <div className="mb-1 flex items-center gap-1.5">
                    <span className="tr-micro-label">Trading Fees Model</span>
                    <PortalTooltip
                      title="India NSE (26 bps) vs US (9 bps)"
                      description="100 bps = 1%. India NSE deducts 0.26% per trade (STT, NSE charges, SEBI fee, stamp duty, GST & slippage). US deducts 0.09% (SEC/FINRA fees & spread)."
                      trigger={
                        <span
                          tabIndex={0}
                          className="inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full border font-mono text-[10px]"
                          style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}
                        >
                          ?
                        </span>
                      }
                    />
                  </div>
                  <div
                    className="grid grid-cols-2 rounded-xl border p-0.5"
                    style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--glass-border)" }}
                  >
                    {(
                      [
                        { id: "IN" as const, label: "India · 26 bps" },
                        { id: "US" as const, label: "US · 9 bps" },
                      ]
                    ).map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setPortMarket(opt.id)}
                        className="tr-press rounded-lg py-1.5 text-xs font-semibold"
                        style={{
                          backgroundColor: portMarket === opt.id ? "var(--accent-soft)" : "transparent",
                          color: portMarket === opt.id ? "var(--accent-primary)" : "var(--text-secondary)",
                        }}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Correlation Cap + Explainer */}
                <div className="lg:col-span-2">
                  <div className="mb-1 flex items-center gap-1.5">
                    <span className="tr-micro-label">Max Correlation</span>
                    <PortalTooltip
                      title="60-Day Correlation Cap (0.75)"
                      description="Prevents holding stocks that move like clones. At 0.75, if a new stock moves >75% in lockstep with your current holdings, it is skipped to protect diversification. Lower (0.55) = stricter; Higher (0.90) = looser."
                      trigger={
                        <span
                          tabIndex={0}
                          className="inline-flex h-4 w-4 cursor-help items-center justify-center rounded-full border font-mono text-[10px]"
                          style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}
                        >
                          ?
                        </span>
                      }
                    />
                  </div>
                  <input
                    type="number"
                    step={0.05}
                    min={0.3}
                    max={1.0}
                    value={portMaxCorr}
                    onChange={(e) => setPortMaxCorr(Number(e.target.value) || 0.75)}
                    className="tr-input w-full px-3 py-1.5 font-mono text-xs font-semibold tr-tabular"
                  />
                </div>

                {/* Run Button */}
                <div className="lg:col-span-2">
                  <button
                    type="button"
                    disabled={portRunning || portSymbols.length < 2}
                    onClick={() => void handleRunPortfolio()}
                    className="tr-btn-primary w-full py-2 text-xs"
                  >
                    {portRunning ? "Simulating…" : `Run (${portSymbols.length})`}
                  </button>
                </div>
              </div>

              {/* Always-visible 1-line quick legend explaining fees & correlation */}
              <div
                className="flex flex-wrap gap-x-5 gap-y-1 border-t pt-2.5 text-[11.5px]"
                style={{ borderColor: "var(--glass-border)", color: "var(--text-muted)" }}
              >
                <span>
                  <strong style={{ color: "var(--text-secondary)" }}>Fees:</strong>{" "}
                  {portMarket === "IN"
                    ? "India NSE 26 bps (0.26%/trade: STT, stamp duty, GST & slippage)"
                    : "US 9 bps (0.09%/trade: SEC/FINRA fees & spread slippage)"}
                </span>
                <span>
                  <strong style={{ color: "var(--text-secondary)" }}>Max Correlation ({portMaxCorr}):</strong>{" "}
                  Skips entries moving &gt;{Math.round(portMaxCorr * 100)}% in lockstep with existing holdings
                </span>
              </div>

              {(() => {
                const hasIN = portSymbols.some((s) => /\.(NS|BO)$/i.test(s));
                const hasUS = portSymbols.some((s) => !/\.(NS|BO)$/i.test(s));
                if (!hasIN || !hasUS) return null;
                return (
                  <div
                    className="rounded-lg border px-3 py-2 text-[11.5px]"
                    style={{ borderColor: "var(--caution)", backgroundColor: "var(--caution-soft)", color: "var(--caution-ink)" }}
                  >
                    <strong>Mixed currency basket:</strong> Combining INR (<code>.NS/.BO</code>) and USD stocks applies one fee schedule ({portMarket === "IN" ? "India 26 bps" : "US 9 bps"}) and mixes FX returns without conversion.
                  </div>
                );
              })()}
            </div>
          </div>

          {portResult && (
            <div className="tr-glass-tile p-5 space-y-4">
              <div className="grid grid-cols-2 gap-4 text-xs sm:grid-cols-3 lg:grid-cols-6">
                <div>
                  <PortalTooltip
                    title="Total Return"
                    description="Cumulative percentage profit or loss over the entire test window after deducting realistic brokerage, tax, and slippage fees."
                    trigger={
                      <span className="cursor-help underline decoration-dotted" style={{ color: "var(--text-muted)" }}>
                        Total Return
                      </span>
                    }
                  />
                  <div
                    className="mt-1 font-mono text-base font-bold tr-tabular"
                    style={{
                      color:
                        typeof portResult.total_return_pct === "number" && Number.isFinite(portResult.total_return_pct)
                          ? portResult.total_return_pct >= 0
                            ? "var(--positive-ink)"
                            : "var(--negative-ink)"
                          : "var(--text-muted)",
                    }}
                  >
                    {typeof portResult.total_return_pct === "number" && Number.isFinite(portResult.total_return_pct)
                      ? `${portResult.total_return_pct >= 0 ? "+" : ""}${portResult.total_return_pct.toFixed(2)}%`
                      : "N/A"}
                  </div>
                </div>
                <div>
                  <PortalTooltip
                    title="CAGR (Annualized Return)"
                    description="Compound Annual Growth Rate: your smoothed yearly return percentage so you can compare directly against NIFTY 50, S&P 500, or fixed deposits."
                    trigger={
                      <span className="cursor-help underline decoration-dotted" style={{ color: "var(--text-muted)" }}>
                        CAGR
                      </span>
                    }
                  />
                  <div className="mt-1 font-mono text-base font-bold tr-tabular">
                    {typeof portResult.cagr_pct === "number" && Number.isFinite(portResult.cagr_pct)
                      ? `${portResult.cagr_pct.toFixed(2)}%`
                      : "N/A"}
                  </div>
                </div>
                <div>
                  <PortalTooltip
                    title="Sharpe / Sortino Ratio"
                    description="Reward earned per unit of risk. Sharpe penalizes all ups and downs (>1.0 is solid). Sortino only penalizes downside drops (>1.5 is strong)."
                    trigger={
                      <span className="cursor-help underline decoration-dotted" style={{ color: "var(--text-muted)" }}>
                        Sharpe / Sortino
                      </span>
                    }
                  />
                  <div className="mt-1 font-mono text-base font-bold tr-tabular">
                    {typeof portResult.sharpe === "number" && Number.isFinite(portResult.sharpe) ? portResult.sharpe.toFixed(2) : "N/A"}{" "}
                    /{" "}
                    {typeof portResult.sortino === "number" && Number.isFinite(portResult.sortino) ? portResult.sortino.toFixed(2) : "N/A"}
                  </div>
                </div>
                <div>
                  <PortalTooltip
                    title="Max Drawdown"
                    description="Worst peak-to-trough drop during the test period. Shows the deepest temporary decline your portfolio had to endure."
                    trigger={
                      <span className="cursor-help underline decoration-dotted" style={{ color: "var(--text-muted)" }}>
                        Max Drawdown
                      </span>
                    }
                  />
                  <div className="mt-1 font-mono text-base font-bold tr-tabular" style={{ color: "var(--negative-ink)" }}>
                    {typeof portResult.max_drawdown_pct === "number" && Number.isFinite(portResult.max_drawdown_pct)
                      ? `${portResult.max_drawdown_pct.toFixed(2)}%`
                      : "N/A"}
                  </div>
                </div>
                <div>
                  <PortalTooltip
                    title="Win Rate & Profit Factor"
                    description="Win Rate is % of profitable trades. Profit Factor (PF) = Gross Wins / Gross Losses (>1.5x shows healthy strategy edge)."
                    trigger={
                      <span className="cursor-help underline decoration-dotted" style={{ color: "var(--text-muted)" }}>
                        Win Rate / PF
                      </span>
                    }
                  />
                  <div className="mt-1 font-mono text-base font-bold tr-tabular">
                    {portResult.win_rate_pct}% · {portResult.profit_factor}x
                  </div>
                </div>
                <div>
                  <PortalTooltip
                    title="Monte Carlo Return (5-95%)"
                    description="Shuffles your trade sequence 1,000 times to show plausible unlucky (5th percentile) to lucky (95th percentile) cumulative returns."
                    trigger={
                      <span className="cursor-help underline decoration-dotted" style={{ color: "var(--text-muted)" }}>
                        MC Return (5-95%)
                      </span>
                    }
                  />
                  <div className="mt-1 font-mono text-sm font-semibold tr-tabular">
                    {portResult.monte_carlo.return_p05_pct}% to {portResult.monte_carlo.return_p95_pct}%
                  </div>
                </div>
              </div>

              {/* Wave 2: HRP Optimal Weights & Conformal Risk Control */}
              {(portResult.hrp_weights || portResult.conformal_risk) && (
                <div
                  className="grid gap-3 border-t pt-3 text-xs md:grid-cols-2"
                  style={{ borderColor: "var(--glass-border)" }}
                >
                  {portResult.hrp_weights && Object.keys(portResult.hrp_weights).length > 0 && (
                    <div className="space-y-1.5">
                      <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                        {uiMode === "dev"
                          ? "HRP Hierarchical Risk Parity Weights"
                          : "Suggested Risk-Balanced Weights"}
                      </span>
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(portResult.hrp_weights)
                          .sort((a, b) => b[1] - a[1])
                          .map(([sym, w]) => (
                            <span
                              key={sym}
                              className="rounded-md border px-2 py-0.5 font-mono text-[11px] tr-tabular"
                              style={{
                                borderColor: "var(--glass-border)",
                                backgroundColor: "var(--glass-bg)",
                                color: "var(--text-primary)",
                              }}
                            >
                              {sym}: {(w * 100).toFixed(1)}%
                            </span>
                          ))}
                      </div>
                    </div>
                  )}
                  {portResult.conformal_risk && (
                    <div className="space-y-1">
                      <span className="tr-micro-label" style={{ color: "var(--caution-ink)" }}>
                        {uiMode === "dev"
                          ? `Conformal Risk Control (${Math.round(portResult.conformal_risk.target_coverage * 100)}% Coverage)`
                          : "Risk-Adjusted Return Range (90% Confidence)"}
                      </span>
                      <div className="font-mono text-xs tr-tabular" style={{ color: "var(--text-secondary)" }}>
                        Interval:{" "}
                        <strong style={{ color: "var(--text-primary)" }}>
                          {portResult.conformal_risk.lower_pct}% to +{portResult.conformal_risk.upper_pct}%
                        </strong>{" "}
                        · Size Scalar:{" "}
                        <strong style={{ color: "var(--accent-primary)" }}>
                          {Math.round(portResult.conformal_risk.conformal_size_scalar * 100)}%
                        </strong>
                        {uiMode === "dev" && (
                          <span> · DSR {Math.round(portResult.deflated_sharpe_prob * 100)}%</span>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}
              {portResult.recent_trades.length > 0 && (
                <div className="overflow-x-auto border-t pt-3" style={{ borderColor: "var(--glass-border)" }}>
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr style={{ color: "var(--text-muted)" }}>
                        <th className="py-1.5">Exit Date</th>
                        <th className="py-1.5">Symbol</th>
                        <th className="py-1.5">Strategy</th>
                        <th className="py-1.5">Regime</th>
                        <th className="py-1.5">Exit</th>
                        <th className="py-1.5 text-right">Return</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y" style={{ borderColor: "var(--glass-border)" }}>
                      {portResult.recent_trades.slice(-10).reverse().map((tr, i) => (
                        <tr key={i} className="font-mono">
                          <td className="py-1.5">{tr.exit_date}</td>
                          <td className="py-1.5 font-semibold">{tr.symbol}</td>
                          <td className="py-1.5">{tr.strategy}</td>
                          <td className="py-1.5">{tr.regime}</td>
                          <td className="py-1.5">{tr.exit_reason}</td>
                          <td
                            className="py-1.5 text-right font-semibold tr-tabular"
                            style={{ color: tr.return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}
                          >
                            {tr.return_pct >= 0 ? "+" : ""}{tr.return_pct}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {subTab !== "portfolio" && (
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="tr-section-title">
            Strategy Backtester · {symbol}
          </h2>
          <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Tests how this trading rule would have performed on past daily prices (including ~0.5% total fees &amp; slippage per trade) compared to simply buying and holding.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div ref={dropdownRef} className="relative z-30">
            <button
              type="button"
              onClick={() => setStrategyOpen((o) => !o)}
              aria-haspopup="listbox"
              aria-expanded={strategyOpen}
              className="tr-input tr-press flex min-w-[260px] items-center justify-between gap-3 px-3.5 py-2 text-xs font-semibold"
              style={{
                borderColor: strategyOpen ? "var(--accent-primary)" : "var(--glass-border)",
                boxShadow: strategyOpen ? "0 0 0 3px var(--accent-soft)" : "none",
              }}
            >
              <span>{activeStrategy.label}</span>
              <svg
                className={`h-3.5 w-3.5 shrink-0 transition-transform duration-200 ${strategyOpen ? "rotate-180" : ""}`}
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={2}
                style={{ color: "var(--text-secondary)" }}
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            {strategyOpen && (
              <div
                role="listbox"
                className="tr-fade-in absolute right-0 z-[90] mt-2 w-80 overflow-hidden rounded-2xl border p-1.5"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-strong)",
                  boxShadow: "0 22px 52px rgba(0, 0, 0, 0.52)",
                }}
              >
                {STRATEGIES.map((s) => {
                  const active = s.id === strategy;
                  return (
                    <button
                      key={s.id}
                      type="button"
                      role="option"
                      aria-selected={active}
                      onClick={() => {
                        setStrategy(s.id);
                        setStrategyOpen(false);
                      }}
                      className="tr-press flex w-full flex-col rounded-xl px-3 py-2.5 text-left transition-colors"
                      style={{
                        backgroundColor: active ? "var(--accent-soft)" : "transparent",
                        color: active ? "var(--text-primary)" : "var(--text-secondary)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className="text-xs font-semibold"
                          style={{ color: active ? "var(--accent-primary)" : "var(--text-primary)" }}
                        >
                          {s.label}
                        </span>
                        {active && (
                          <span
                            className="h-1.5 w-1.5 rounded-full"
                            style={{ backgroundColor: "var(--accent-primary)" }}
                          />
                        )}
                      </div>
                      <span className="mt-0.5 text-[11px] leading-snug" style={{ color: "var(--text-muted)" }}>
                        {s.bestFor}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div
            className="inline-flex rounded-xl border p-0.5"
            style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
          >
            {(["1y", "2y", "3y", "5y", "10y"] as const).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPeriod(p)}
                className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold uppercase"
                style={{
                  backgroundColor: period === p ? "var(--accent-soft)" : "transparent",
                  color: period === p ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {p}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => void handleRun()}
            disabled={running}
            className="tr-btn-primary px-4 py-2 text-xs"
          >
            {running ? "Running…" : "Run Backtest"}
          </button>
        </div>
      </div>
      )}

      {/* Explicit Strategy Playbook Explanation */}
      {subTab === "single" && (
      <div className="tr-glass-tile p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold" style={{ color: "var(--accent-primary)" }}>
            Selected Rulebook: {activeStrategy.label}
          </span>
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            Best for: {activeStrategy.bestFor}
          </span>
        </div>
        <p className="mt-1.5 text-[13.5px] leading-[1.6]" style={{ color: "var(--text-primary)" }}>
          {activeStrategy.summary}
        </p>
        <div className="mt-3 grid gap-3 text-[13px] md:grid-cols-2">
          <div>
            <span className="font-semibold" style={{ color: "var(--positive-ink)" }}>
              Entry Trigger:{" "}
            </span>
            <span style={{ color: "var(--text-secondary)" }}>{activeStrategy.entryRule}</span>
          </div>
          <div>
            <span className="font-semibold" style={{ color: "var(--negative-ink)" }}>
              Exit &amp; Risk Rule:{" "}
            </span>
            <span style={{ color: "var(--text-secondary)" }}>{activeStrategy.exitRule}</span>
          </div>
        </div>
      </div>
      )}

      {error && (
        <div
          className="rounded-lg border p-3 text-xs"
          style={{
            borderColor: "var(--negative)",
            backgroundColor: "var(--negative-soft)",
            color: "var(--negative-ink)",
          }}
        >
          {error}
        </div>
      )}

      {/* Phase 1 & 2: Market Regime Badge + Walk-Forward OOS & Monte Carlo Validation */}
      {subTab === "single" && regimeData && (
        <div className="tr-glass-tile p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                Market Regime
              </span>
              <span
                className="rounded-md px-2 py-0.5 font-mono text-xs font-bold"
                style={{
                  backgroundColor:
                    regimeData.current_regime.regime === "TRENDING_UP" ||
                    regimeData.current_regime.regime === "BREAKOUT_COIL"
                      ? "var(--positive-soft)"
                      : regimeData.current_regime.regime === "RANGE"
                        ? "var(--accent-soft)"
                        : "var(--caution-soft)",
                  color:
                    regimeData.current_regime.regime === "TRENDING_UP" ||
                    regimeData.current_regime.regime === "BREAKOUT_COIL"
                      ? "var(--positive-ink)"
                      : regimeData.current_regime.regime === "RANGE"
                        ? "var(--accent-primary)"
                        : "var(--caution-ink)",
                }}
              >
                {regimeData.current_regime.regime.replace(/_/g, " ")}
              </span>
              <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
                {regimeData.current_regime.explanation}
              </span>
            </div>
            <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
              Dynamic R:R {regimeData.current_regime.reward_risk_ratio}x
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3 border-t pt-3 text-xs sm:grid-cols-4" style={{ borderColor: "var(--glass-border)" }}>
            <div>
              <div style={{ color: "var(--text-muted)" }}>Regime-Routed Return</div>
              <div
                className="mt-0.5 font-mono text-sm font-semibold"
                style={{
                  color:
                    regimeData.routed_backtest.return_pct >= 0
                      ? "var(--positive-ink)"
                      : "var(--negative-ink)",
                }}
              >
                {regimeData.routed_backtest.return_pct >= 0 ? "+" : ""}
                {regimeData.routed_backtest.return_pct}% ({regimeData.routed_backtest.win_rate_pct}% win)
              </div>
            </div>
            <div>
              <div style={{ color: "var(--text-muted)" }}>Walk-Forward OOS Avg</div>
              <div className="mt-0.5 font-mono text-sm font-semibold">
                {regimeData.walk_forward.oos_avg_return_pct >= 0 ? "+" : ""}
                {regimeData.walk_forward.oos_avg_return_pct}% · SR {regimeData.walk_forward.oos_avg_sharpe}
              </div>
            </div>
            <div>
              <div style={{ color: "var(--text-muted)" }}>Monte Carlo Return (5–95%)</div>
              <div className="mt-0.5 font-mono text-sm font-semibold">
                {regimeData.walk_forward.monte_carlo.return_p05_pct}% to {regimeData.walk_forward.monte_carlo.return_p95_pct}%
              </div>
            </div>
            <div>
              <div style={{ color: "var(--text-muted)" }}>
                {uiMode === "dev" ? "Deflated Sharpe Prob" : "Worst-Case Drawdown (95%)"}
              </div>
              <div className="mt-0.5 font-mono text-sm font-semibold" style={{ color: "var(--caution-ink)" }}>
                {uiMode === "dev"
                  ? `${Math.round(regimeData.walk_forward.deflated_sharpe_prob * 100)}%`
                  : `${regimeData.walk_forward.monte_carlo.max_dd_p05_pct}%`}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Pillar 1: Beginner-Friendly Strategy Builder (Consumer) / NL Compiler (Dev) */}
      {subTab === "builder" && (
      <div className="tr-glass-tile p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              {uiMode === "dev"
                ? "Custom Natural-Language Strategy Compiler · 1,004-Stock Lakehouse"
                : "Design Your Own Idea - No Jargon Needed"}
            </span>
            <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
              {uiMode === "dev"
                ? "Describe any trading thesis in plain English, inspect/tweak the compiled JSON rules, then simulate across 1,004 global equities."
                : "Pick a goal below or describe what you look for in plain English - we'll translate and test it across 1,000+ stocks automatically."}
            </p>
          </div>
          {uiMode === "dev" && compilerTag && (
            <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
              Compiled via {compilerTag}
            </span>
          )}
          {detectedBest && (
            <span
              className="rounded-md px-2 py-0.5 text-[11px] font-semibold"
              style={{ backgroundColor: "var(--positive-soft)", color: "var(--positive-ink)" }}
            >
              ★ Best strategy auto-loaded from AI analysis
            </span>
          )}
        </div>

        {uiMode === "consumer" && (
          <div className="space-y-3">
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {BEGINNER_GOALS.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  disabled={compiling || runningDSL}
                  onClick={() => void handleGuidedBuildAndRun(g.prompt)}
                  className="tr-glass-tile tr-press p-3 text-left transition hover:border-white/25"
                >
                  <div className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                    {g.title}
                  </div>
                  <p className="mt-1 text-[11px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                    {g.desc}
                  </p>
                </button>
              ))}
            </div>

            <div className="grid gap-3 rounded-xl border p-3 sm:grid-cols-4" style={{ borderColor: "var(--glass-border)" }}>
              <div className="space-y-1">
                <span className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>1. Buying Style</span>
                <div className="flex flex-wrap gap-1">
                  {(
                    [
                      { id: "dip", label: "Buy Dips" },
                      { id: "uptrend", label: "Uptrends" },
                      { id: "breakout", label: "Breakouts" },
                    ] as const
                  ).map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setGuidedStyle(opt.id)}
                      className="rounded-md px-2 py-1 text-[11px] font-medium"
                      style={{
                        backgroundColor: guidedStyle === opt.id ? "var(--accent-soft)" : "var(--glass-bg)",
                        color: guidedStyle === opt.id ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-1">
                <span className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>2. Hold Period</span>
                <div className="flex flex-wrap gap-1">
                  {([10, 20, 45] as const).map((d) => (
                    <button
                      key={d}
                      type="button"
                      onClick={() => setGuidedHold(d)}
                      className="rounded-md px-2 py-1 text-[11px] font-medium"
                      style={{
                        backgroundColor: guidedHold === d ? "var(--accent-soft)" : "var(--glass-bg)",
                        color: guidedHold === d ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {d} days
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-1">
                <span className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>3. Risk Cushion</span>
                <div className="flex flex-wrap gap-1">
                  {(
                    [
                      { id: "tight", label: "Tight" },
                      { id: "balanced", label: "Balanced" },
                      { id: "wide", label: "Wide" },
                    ] as const
                  ).map((r) => (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setGuidedRisk(r.id)}
                      className="rounded-md px-2 py-1 text-[11px] font-medium"
                      style={{
                        backgroundColor: guidedRisk === r.id ? "var(--accent-soft)" : "var(--glass-bg)",
                        color: guidedRisk === r.id ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {r.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="flex items-end">
                <button
                  type="button"
                  disabled={compiling || runningDSL}
                  onClick={() => void handleGuidedBuildAndRun()}
                  className="tr-btn-primary w-full py-2 text-xs"
                >
                  {compiling || runningDSL ? "Testing Idea…" : "Build & Test Idea"}
                </button>
              </div>
            </div>
          </div>
        )}
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={nlPrompt}
            onChange={(e) => setNlPrompt(e.target.value)}
            placeholder="e.g., Buy US stocks above 200-DMA with RSI < 38 and volume > 1.3x, hold 20 days"
            className="tr-input flex-1 px-3 py-2 text-xs"
          />
          <button
            type="button"
            onClick={() => void handleCompileNL()}
            disabled={compiling}
            className="tr-btn-secondary px-4 py-2 text-xs font-semibold"
          >
            {compiling
              ? "Building…"
              : uiMode === "dev"
                ? "1. Compile Rules"
                : "1. Build Rules"}
          </button>
          {compiledDSL && (
            <button
              type="button"
              onClick={() => void handleRunDSL()}
              disabled={runningDSL}
              className="tr-btn-primary px-4 py-2 text-xs"
            >
              {runningDSL
                ? "Simulating…"
                : uiMode === "dev"
                  ? `2. Run (${compiledDSL.universe})`
                  : "2. Test Strategy"}
            </button>
          )}
        </div>

        {compiledDSL && (
          <div className="grid gap-3 border-t pt-3 text-xs md:grid-cols-4" style={{ borderColor: "var(--border-subtle)" }}>
            <label className="space-y-1">
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>Universe</span>
              <select
                value={compiledDSL.universe}
                onChange={(e) => setCompiledDSL({ ...compiledDSL, universe: e.target.value as StrategyDSL["universe"] })}
                className="tr-input w-full px-2.5 py-1.5 text-xs"
              >
                <option value="ALL">All 1,004 Stocks (IN+US)</option>
                <option value="IN">India NSE (IN)</option>
                <option value="US">US Equities (US)</option>
                <option value="SINGLE">Single Stock ({symbol})</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>Hold Horizon (Days)</span>
              <input
                type="number"
                min={5}
                max={90}
                value={compiledDSL.max_hold_days}
                onChange={(e) => setCompiledDSL({ ...compiledDSL, max_hold_days: Number(e.target.value) || 20 })}
                className="tr-input w-full px-2.5 py-1.5 text-xs font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                {uiMode === "dev" ? "Stop-Loss (ATR×)" : "Stop-Loss (Volatility ×)"}
              </span>
              <input
                type="number"
                step={0.1}
                min={0.8}
                max={6}
                value={compiledDSL.stop_loss_atr}
                onChange={(e) => setCompiledDSL({ ...compiledDSL, stop_loss_atr: Number(e.target.value) || 2.0 })}
                className="tr-input w-full px-2.5 py-1.5 text-xs font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                {uiMode === "dev" ? "Take-Profit (ATR×)" : "Take-Profit (Volatility ×)"}
              </span>
              <input
                type="number"
                step={0.1}
                min={1.2}
                max={10}
                value={compiledDSL.take_profit_atr}
                onChange={(e) => setCompiledDSL({ ...compiledDSL, take_profit_atr: Number(e.target.value) || 4.0 })}
                className="tr-input w-full px-2.5 py-1.5 text-xs font-mono"
              />
            </label>
            <div className="md:col-span-4 flex flex-wrap gap-2">
              {compiledDSL.entry_rules.map((r, i) => (
                <span key={i} className="tr-pill font-mono text-[11px]">
                  {r.label || `${r.indicator} ${r.op} ${r.threshold}`}
                </span>
              ))}
            </div>
          </div>
        )}
      </div>
      )}

      {subTab === "single" && result && (
        <div className="space-y-5">
          {/* Plain-English Money Verdict */}
          {(() => {
            const startCap = 100_000;
            const stratEnd = Math.round(startCap * (1 + result.total_return_pct / 100));
            const bhEnd = Math.round(startCap * (1 + result.benchmark_return_pct / 100));
            const beatBenchmark = result.total_return_pct >= result.benchmark_return_pct;
            const diff = Math.abs(result.total_return_pct - result.benchmark_return_pct).toFixed(1);
            return (
              <div
                className="tr-glass-tile border-l-2 p-4"
                style={{
                  borderLeftColor: beatBenchmark ? "var(--bullish)" : "var(--cautious)",
                }}
              >
                <div className="tr-micro-label" style={{ color: beatBenchmark ? "var(--positive-ink)" : "var(--caution-ink)" }}>
                  Plain-English Verdict
                </div>
                <p className="mt-1 text-[13.5px] leading-[1.6]">
                  If you started with{" "}
                  <strong className="font-mono">
                    {result.currency}
                    {startCap.toLocaleString("en-IN")}
                  </strong>{" "}
                  over the last <strong className="uppercase">{period}</strong>, following{" "}
                  <strong>{activeStrategy.label}</strong> would leave you with{" "}
                  <strong className="font-mono" style={{ color: result.total_return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}>
                    {result.currency}
                    {stratEnd.toLocaleString("en-IN")} ({result.total_return_pct >= 0 ? "+" : ""}
                    {result.total_return_pct}%)
                  </strong>{" "}
                  after fees - compared to{" "}
                  <strong className="font-mono">
                    {result.currency}
                    {bhEnd.toLocaleString("en-IN")} ({result.benchmark_return_pct >= 0 ? "+" : ""}
                    {result.benchmark_return_pct}%)
                  </strong>{" "}
                  if you had simply bought and held.{" "}
                  <span style={{ color: "var(--text-secondary)" }}>
                    {beatBenchmark
                      ? `This strategy beat Buy & Hold by +${diff}%.`
                      : `Simply buying and holding beat this strategy by ${diff}% (though the strategy avoided staying invested during drops).`}
                  </span>
                </p>
              </div>
            );
          })()}

          <div
            className="grid grid-cols-1 gap-4 border-t pt-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            {[
              {
                label: "Strategy Return",
                val: `${result.total_return_pct >= 0 ? "+" : ""}${result.total_return_pct}%`,
                color: result.total_return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
                hint: "Net return after brokerage & slippage.",
              },
              {
                label: "Buy & Hold",
                val: `${result.benchmark_return_pct >= 0 ? "+" : ""}${result.benchmark_return_pct}%`,
                color: "var(--text-primary)",
                hint: "Passive return if held the entire period.",
              },
              {
                label: "Sharpe / Sortino",
                val: `${result.sharpe_ratio} / ${result.sortino_ratio}`,
                color: result.sharpe_ratio >= 1 ? "var(--positive-ink)" : "var(--accent)",
                hint: "Risk-adjusted return (>1.0 is strong).",
              },
              {
                label: "Max Drawdown",
                val: `${result.max_drawdown_pct}%`,
                color: "var(--negative-ink)",
                hint: "Worst peak-to-trough equity drop.",
              },
              {
                label: "Win Rate",
                val: `${result.win_rate_pct}% (${result.total_trades})`,
                color: "var(--text-primary)",
                hint: "Percent of closed trades profitable.",
              },
              {
                label: "Profit Factor",
                val: `${result.profit_factor}x`,
                color: result.profit_factor >= 1.5 ? "var(--positive-ink)" : "var(--caution-ink)",
                hint: "Gross profit ÷ gross loss (>1.5x ideal).",
              },
            ].map((m) => (
              <div key={m.label} className="pr-2">
                <div className="tr-micro-label">{m.label}</div>
                <div
                  className="mt-1 font-mono text-lg font-semibold tr-tabular"
                  style={{ color: m.color }}
                >
                  {m.val}
                </div>
                <div className="mt-0.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {m.hint}
                </div>
              </div>
            ))}
          </div>

          <EquityCurveSvg curve={result.equity_curve} />

          {result.trades.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead
                  className="border-b text-[11px] font-medium"
                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                >
                  <tr>
                    <th className="py-2 pr-4">Entry</th>
                    <th className="py-2 pr-4">Exit</th>
                    <th className="py-2 pr-4">Entry Px</th>
                    <th className="py-2 pr-4">Exit Px</th>
                    <th className="py-2 pr-4">Return</th>
                    <th className="py-2 text-right">Exit Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                  {result.trades.slice(0, 14).map((t, i) => (
                    <tr key={i} style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="py-2 pr-4 font-mono" style={{ color: "var(--text-secondary)" }}>
                        {t.entry_date}
                      </td>
                      <td className="py-2 pr-4 font-mono" style={{ color: "var(--text-secondary)" }}>
                        {t.exit_date}
                      </td>
                      <td className="py-2 pr-4 font-mono tr-tabular">
                        {result.currency}
                        {t.entry_price}
                      </td>
                      <td className="py-2 pr-4 font-mono tr-tabular">
                        {result.currency}
                        {t.exit_price}
                      </td>
                      <td
                        className="py-2 pr-4 font-mono font-semibold tr-tabular"
                        style={{
                          color: t.return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
                        }}
                      >
                        {t.return_pct >= 0 ? "+" : ""}
                        {t.return_pct}%
                      </td>
                      <td className="py-2 text-right" style={{ color: "var(--text-secondary)" }}>
                        {t.reason}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

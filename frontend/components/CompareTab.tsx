"use client";

import { useCallback, useEffect, useState } from "react";
import {
  compareStocks,
  fetchCompetitorPeers,
  type CompareStockItem,
  type CompareStocksResponse,
  type MultiAgentAnalysisResponse,
} from "@/lib/api";
import StockSearch from "@/components/StockSearch";
import type { UIMode } from "@/lib/uiMode";

type ComparisonNarrative = {
  headline: string;
  bullets: string[];
  devBreakdown: { dimension: string; winner: string; margin: string }[];
};

function buildComparisonNarrative(data: CompareStocksResponse): ComparisonNarrative {
  const items = [...data.items].sort((a, b) => b.composite_score - a.composite_score);
  if (items.length < 2) {
    return { headline: "", bullets: [], devBreakdown: [] };
  }
  const top = items[0];
  const runner = items[1];
  const scoreGap = top.composite_score - runner.composite_score;

  const strengthOf = (it: CompareStockItem): string[] => {
    const out: string[] = [];
    if (it.ret_60d_pct != null && it.ret_60d_pct > 2) out.push(`strong 60-day trend (${fmtPct(it.ret_60d_pct)})`);
    if (it.roe_pct != null && it.roe_pct >= 15) out.push(`healthy ${it.roe_pct.toFixed(1)}% ROE`);
    if (it.revenue_growth_pct != null && it.revenue_growth_pct >= 10) out.push(`${fmtPct(it.revenue_growth_pct)} revenue growth`);
    if (it.debt_to_equity != null && it.debt_to_equity <= 0.6) out.push(`low debt (${it.debt_to_equity.toFixed(2)}x)`);
    if (it.pe != null && it.pe > 0 && it.pe <= 22) out.push(`reasonable ${it.pe.toFixed(1)}x P/E`);
    return out;
  };

  let headline = "";
  if (scoreGap <= 4) {
    const topStr = strengthOf(top).slice(0, 2).join(" and ") || `an overall score of ${top.composite_score}/100`;
    const runStr = strengthOf(runner).slice(0, 1)[0] || `${runner.composite_score}/100 score`;
    headline = `${top.symbol} (${top.composite_score}/100) and ${runner.symbol} (${runner.composite_score}/100) are in a very close race, separated by just ${scoreGap} point${scoreGap === 1 ? "" : "s"}. ${top.symbol} edges ahead thanks to ${topStr}, while ${runner.symbol} remains highly competitive with ${runStr}.`;
  } else {
    const topStr = strengthOf(top).slice(0, 2).join(" and ") || `a ${top.composite_score}/100 composite score`;
    headline = `${top.symbol} leads this comparison at ${top.composite_score}/100 (${top.grade}), standing out on ${topStr} ahead of ${runner.symbol} (${runner.composite_score}/100).`;
  }

  const bullets: string[] = [];
  const devBreakdown: { dimension: string; winner: string; margin: string }[] = [];

  // 1. Momentum comparison (with near-tie detection)
  const withMom = items.filter((i) => i.ret_60d_pct != null).sort((a, b) => (b.ret_60d_pct ?? -999) - (a.ret_60d_pct ?? -999));
  if (withMom.length >= 2) {
    const m1 = withMom[0];
    const m2 = withMom[1];
    const diff = Math.abs((m1.ret_60d_pct ?? 0) - (m2.ret_60d_pct ?? 0));
    devBreakdown.push({
      dimension: "60D Momentum",
      winner: m1.symbol,
      margin: `${diff.toFixed(1)}% ahead of ${m2.symbol}`,
    });
    if (diff <= 2.5) {
      bullets.push(
        `Momentum is nearly neck-and-neck: ${m1.symbol} (${fmtPct(m1.ret_60d_pct)}) and ${m2.symbol} (${fmtPct(m2.ret_60d_pct)}) are within ${diff.toFixed(1)}% over the past 60 trading days.`
      );
    } else {
      bullets.push(
        `Momentum leader: ${m1.symbol} (${fmtPct(m1.ret_60d_pct)}) outpaced ${m2.symbol} (${fmtPct(m2.ret_60d_pct)}) by ${diff.toFixed(1)} percentage points over 60 days.`
      );
    }
  }

  // 2. Profitability & Growth (with near-tie detection)
  const withRoe = items.filter((i) => i.roe_pct != null).sort((a, b) => (b.roe_pct ?? -999) - (a.roe_pct ?? -999));
  if (withRoe.length >= 2) {
    const r1 = withRoe[0];
    const r2 = withRoe[1];
    const diff = Math.abs((r1.roe_pct ?? 0) - (r2.roe_pct ?? 0));
    devBreakdown.push({
      dimension: "Profitability (ROE)",
      winner: r1.symbol,
      margin: `${diff.toFixed(1)}% ahead of ${r2.symbol}`,
    });
    if (diff <= 2.5) {
      bullets.push(
        `Profitability is closely matched: ${r1.symbol} (${r1.roe_pct?.toFixed(1)}% ROE) and ${r2.symbol} (${r2.roe_pct?.toFixed(1)}% ROE) deliver nearly identical capital efficiency.`
      );
    } else {
      bullets.push(
        `Business quality leader: ${r1.symbol} generates ${r1.roe_pct?.toFixed(1)}% ROE${r1.operating_margin_pct != null ? ` (${r1.operating_margin_pct.toFixed(1)}% operating margin)` : ""}, ahead of ${r2.symbol} (${r2.roe_pct?.toFixed(1)}% ROE).`
      );
    }
  }

  // 3. Valuation
  const withPe = items.filter((i) => i.pe != null && i.pe > 0).sort((a, b) => (a.pe ?? 9999) - (b.pe ?? 9999));
  if (withPe.length >= 2) {
    const v1 = withPe[0];
    const v2 = withPe[1];
    const peDiff = Math.abs((v2.pe ?? 0) - (v1.pe ?? 0));
    devBreakdown.push({
      dimension: "Valuation (P/E)",
      winner: v1.symbol,
      margin: `${peDiff.toFixed(1)}x cheaper than ${v2.symbol}`,
    });
    if (peDiff <= 2.5) {
      bullets.push(
        `Valuation is tightly clustered: ${v1.symbol} (${v1.pe?.toFixed(1)}x P/E) and ${v2.symbol} (${v2.pe?.toFixed(1)}x P/E) trade at nearly the same earnings multiple.`
      );
    } else {
      bullets.push(
        `Best value multiple: ${v1.symbol} trades at ${v1.pe?.toFixed(1)}x P/E, noticeably cheaper than ${v2.symbol} (${v2.pe?.toFixed(1)}x).`
      );
    }
  }

  // 4. Explain every runner-up / non-winner (what it did well + why it trailed)
  for (const other of items.slice(1)) {
    const pros = strengthOf(other);
    const cons: string[] = [];
    if (top.ret_60d_pct != null && other.ret_60d_pct != null && top.ret_60d_pct - other.ret_60d_pct > 2.5) {
      cons.push(`weaker 60D momentum (${fmtPct(other.ret_60d_pct)} vs ${fmtPct(top.ret_60d_pct)})`);
    }
    if (top.roe_pct != null && other.roe_pct != null && top.roe_pct - other.roe_pct > 3) {
      cons.push(`lower ROE (${other.roe_pct.toFixed(1)}% vs ${top.roe_pct.toFixed(1)}%)`);
    }
    if (top.revenue_growth_pct != null && other.revenue_growth_pct != null && top.revenue_growth_pct - other.revenue_growth_pct > 4) {
      cons.push(`slower revenue growth (${fmtPct(other.revenue_growth_pct)} vs ${fmtPct(top.revenue_growth_pct)})`);
    }
    if (top.pe != null && other.pe != null && other.pe - top.pe > 5) {
      cons.push(`a higher P/E (${other.pe.toFixed(1)}x vs ${top.pe.toFixed(1)}x)`);
    }
    if (other.debt_to_equity != null && other.debt_to_equity > 1.5) {
      cons.push(`higher debt (${other.debt_to_equity.toFixed(2)}x D/E)`);
    }

    const proText = pros.length > 0 ? `showed ${pros.slice(0, 2).join(" and ")}` : `scored ${other.composite_score}/100`;
    const conText =
      cons.length > 0
        ? `but trailed ${top.symbol} due to ${cons.slice(0, 2).join(" and ")}.`
        : `remaining just behind ${top.symbol} on overall balance (${other.composite_score} vs ${top.composite_score}).`;
    bullets.push(`Why ${other.symbol} didn't take #1: ${other.symbol} ${proText}, ${conText}`);
  }

  return { headline, bullets, devBreakdown };
}

const PRESETS: { label: string; symbols: string[] }[] = [
  { label: "India Mid-Caps", symbols: ["CAMS.NS", "KPRMILL.NS", "SUPREMEIND.NS"] },
  { label: "India IT Giants", symbols: ["TCS.NS", "INFY.NS", "HCLTECH.NS"] },
  { label: "US AI Chips", symbols: ["NVDA", "AMD", "AVGO"] },
  { label: "Global Tech", symbols: ["ASML.AS", "SAP.DE", "SHOP.TO"] },
];

function fmtCompactMcap(val: number | null, cur: string): string {
  if (val == null || !Number.isFinite(val)) return "—";
  const abs = Math.abs(val);
  if (abs >= 1e12) return `${cur}${(val / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${cur}${(val / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${cur}${(val / 1e6).toFixed(1)}M`;
  return `${cur}${val.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

function fmtPct(val: number | null): string {
  if (val == null || !Number.isFinite(val)) return "—";
  return `${val >= 0 ? "+" : ""}${val.toFixed(1)}%`;
}

export default function CompareTab({
  uiMode = "consumer",
  initialSymbol,
  watchlist,
  agentResult = null,
  preloadedCompare = null,
  onSelectAndAnalyze,
}: {
  uiMode?: UIMode;
  initialSymbol: string;
  watchlist: string[];
  agentResult?: MultiAgentAnalysisResponse | null;
  preloadedCompare?: {
    anchor: string;
    symbols: string[];
    data: CompareStocksResponse;
  } | null;
  onSelectAndAnalyze: (symbol: string) => void;
}) {
  const matchesPreloaded =
    preloadedCompare != null &&
    preloadedCompare.anchor === initialSymbol.toUpperCase() &&
    preloadedCompare.symbols.length >= 2;

  const defaultPair = (() => {
    if (matchesPreloaded) return preloadedCompare.symbols;
    const base = [initialSymbol.toUpperCase()];
    for (const s of watchlist) {
      const up = s.toUpperCase();
      if (!base.includes(up)) base.push(up);
      if (base.length >= 3) break;
    }
    if (base.length < 2) {
      base.push(initialSymbol.endsWith(".NS") ? "TCS.NS" : "AAPL");
    }
    return base;
  })();

  const [symbols, setSymbols] = useState<string[]>(defaultPair);
  const [data, setData] = useState<CompareStocksResponse | null>(
    matchesPreloaded ? preloadedCompare.data : null,
  );
  const [loading, setLoading] = useState(false);
  const [peersLoading, setPeersLoading] = useState(false);
  const [showMetricTable, setShowMetricTable] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runCompare = useCallback(async (list: string[]) => {
    const clean = list.map((s) => s.trim().toUpperCase()).filter(Boolean).slice(0, 10);
    if (clean.length < 2) {
      setData(null);
      setError(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await compareStocks(clean);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setLoading(false);
    }
  }, []);

  const handleLoadCompetitors = useCallback(async () => {
    const anchor = (symbols[0] || initialSymbol).trim().toUpperCase();
    if (!anchor) return;
    setPeersLoading(true);
    setError(null);
    try {
      const res = await fetchCompetitorPeers(anchor);
      const peerSyms = (res.peers ?? []).map((p) => p.symbol.toUpperCase()).filter((s) => s !== anchor);
      const merged = Array.from(new Set([anchor, ...peerSyms])).slice(0, 10);
      if (merged.length >= 2) {
        setSymbols(merged);
        await runCompare(merged);
      } else {
        setError(`Could not find additional industry competitors for ${anchor}.`);
      }
    } catch {
      setError(`Could not fetch competitors for ${anchor}.`);
    } finally {
      setPeersLoading(false);
    }
  }, [symbols, initialSymbol, runCompare]);

  const competitorReport = agentResult?.agent_reports?.find((r) =>
    r.agent.toLowerCase().includes("competitor"),
  );

  // Sync immediately if page.tsx already preloaded competitor comparison alongside Analyze with AI
  useEffect(() => {
    if (
      preloadedCompare &&
      preloadedCompare.anchor === initialSymbol.toUpperCase() &&
      preloadedCompare.symbols.length >= 2
    ) {
      setSymbols(preloadedCompare.symbols);
      setData(preloadedCompare.data);
      setError(null);
      return;
    }
    if (!agentResult || !competitorReport) return;
    const rawPeers = (competitorReport.supporting_data as { peers?: { symbol?: string }[] } | undefined)?.peers;
    if (!Array.isArray(rawPeers) || rawPeers.length === 0) return;
    const anchor = agentResult.symbol.toUpperCase();
    const peerSyms = rawPeers
      .map((p) => String(p?.symbol ?? "").trim().toUpperCase())
      .filter((s) => s && s !== anchor);
    const merged = Array.from(new Set([anchor, ...peerSyms])).slice(0, 10);
    if (merged.length >= 2) {
      setSymbols(merged);
      void runCompare(merged);
    }
  }, [preloadedCompare, initialSymbol, agentResult?.run_id, agentResult, competitorReport, runCompare]);

  useEffect(() => {
    if (matchesPreloaded) return;
    void runCompare(symbols);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addSymbolByCode = (rawSym: string) => {
    const sym = rawSym.trim().toUpperCase();
    if (!sym) return;
    if (symbols.includes(sym) || symbols.length >= 10) {
      return;
    }
    const next = [...symbols, sym];
    setSymbols(next);
    if (next.length >= 2) {
      void runCompare(next);
    }
  };

  const removeSymbol = (sym: string) => {
    const next = symbols.filter((s) => s !== sym);
    setSymbols(next);
    if (next.length >= 2) {
      void runCompare(next);
    } else {
      setData(null);
      setError(null);
    }
  };

  const rows: {
    label: string;
    devOnly?: boolean;
    winnerKey?: keyof CompareStocksResponse["winners"];
    render: (item: CompareStockItem) => { text: string; tone?: "pos" | "neg" | "muted" };
  }[] = [
    {
      label: "Composite Score",
      winnerKey: "overall",
      render: (it) => ({ text: `${it.composite_score} / 100 (${it.grade})`, tone: it.composite_score >= 70 ? "pos" : undefined }),
    },
    {
      label: "Last Price",
      render: (it) => ({
        text: it.price != null ? `${it.currency}${it.price.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—",
      }),
    },
    {
      label: "60-Day Momentum",
      winnerKey: "momentum",
      render: (it) => ({
        text: fmtPct(it.ret_60d_pct),
        tone: it.ret_60d_pct != null ? (it.ret_60d_pct >= 0 ? "pos" : "neg") : "muted",
      }),
    },
    {
      label: "1-Year Return",
      render: (it) => ({
        text: fmtPct(it.ret_1y_pct),
        tone: it.ret_1y_pct != null ? (it.ret_1y_pct >= 0 ? "pos" : "neg") : "muted",
      }),
    },
    {
      label: "Trend & RSI-14",
      devOnly: true,
      render: (it) => ({
        text: `${it.trend} · RSI ${it.rsi14 != null ? it.rsi14.toFixed(1) : "—"}`,
        tone: it.trend === "BULLISH" ? "pos" : it.trend === "BEARISH" ? "neg" : "muted",
      }),
    },
    {
      label: "Market Cap",
      devOnly: true,
      render: (it) => ({ text: fmtCompactMcap(it.market_cap, it.currency) }),
    },
    {
      label: "P/E Ratio",
      winnerKey: "value",
      render: (it) => ({ text: it.pe != null ? `${it.pe.toFixed(1)}x` : "—" }),
    },
    {
      label: "Price / Book",
      devOnly: true,
      render: (it) => ({ text: it.pb != null ? `${it.pb.toFixed(2)}x` : "—" }),
    },
    {
      label: "Revenue Growth",
      winnerKey: "growth",
      render: (it) => ({
        text: fmtPct(it.revenue_growth_pct),
        tone: it.revenue_growth_pct != null ? (it.revenue_growth_pct >= 0 ? "pos" : "neg") : "muted",
      }),
    },
    {
      label: "ROE",
      winnerKey: "profitability",
      render: (it) => ({
        text: it.roe_pct != null ? `${it.roe_pct.toFixed(1)}%` : "—",
        tone: it.roe_pct != null && it.roe_pct >= 15 ? "pos" : undefined,
      }),
    },
    {
      label: "Operating Margin",
      devOnly: true,
      render: (it) => ({
        text: it.operating_margin_pct != null ? `${it.operating_margin_pct.toFixed(1)}%` : "—",
      }),
    },
    {
      label: "Debt / Equity",
      devOnly: true,
      render: (it) => ({
        text: it.debt_to_equity != null ? it.debt_to_equity.toFixed(2) : "—",
        tone: it.debt_to_equity != null && it.debt_to_equity > 1.5 ? "neg" : undefined,
      }),
    },
    {
      label: "Free Cash Flow",
      devOnly: true,
      render: (it) => ({
        text: fmtCompactMcap(it.free_cash_flow, it.currency),
        tone: it.free_cash_flow != null ? (it.free_cash_flow >= 0 ? "pos" : "neg") : "muted",
      }),
    },
  ];

  return (
    <div className="space-y-5">
      <section className="tr-surface p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-[17px] font-semibold tracking-[-0.02em]">
              Competitor &amp; Peer Comparator (2 to 10 Stocks)
            </h2>
            <p className="mt-1 text-[13.5px]" style={{ color: "var(--text-secondary)" }}>
              Benchmark any stock against up to 9 competitors to see clear winners, close contenders, and why others trailed.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => void handleLoadCompetitors()}
              disabled={peersLoading || loading}
              className="tr-btn-primary px-3 py-1 text-xs font-semibold disabled:opacity-50"
            >
              {peersLoading ? "Finding Peers…" : `Auto-Compare ${symbols[0] || initialSymbol} vs Competitors`}
            </button>
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => {
                  setSymbols(p.symbols);
                  void runCompare(p.symbols);
                }}
                className="tr-btn-secondary px-2.5 py-1 text-xs"
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Active tickers + Live Stock Search Dropdown (supports 2-5 stocks) */}
        <div className="mt-4 flex flex-wrap items-center gap-2.5">
          {symbols.map((sym) => (
            <span
              key={sym}
              className="inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 font-mono text-xs font-semibold"
              style={{
                backgroundColor: "var(--accent-soft)",
                borderColor: "var(--accent-primary)",
                color: "var(--accent-primary)",
              }}
            >
              {sym}
              <button
                type="button"
                onClick={() => removeSymbol(sym)}
                className="rounded px-1 opacity-75 transition-opacity hover:opacity-100"
                aria-label={`Remove ${sym}`}
                title={`Remove ${sym}`}
              >
                ×
              </button>
            </span>
          ))}
          {symbols.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setSymbols([]);
                setData(null);
                setError(null);
              }}
              className="tr-btn-secondary px-2.5 py-1.5 text-xs"
              style={{ color: "var(--text-muted)" }}
            >
              Clear
            </button>
          )}
          {symbols.length < 10 && (
            <div className="w-72 max-w-full">
              <StockSearch
                onSelect={(sym) => addSymbolByCode(sym)}
                placeholder={`Add stock to compare (${symbols.length}/10)…`}
              />
            </div>
          )}
          <button
            type="button"
            onClick={() => void runCompare(symbols)}
            disabled={loading || symbols.length < 2}
            className="tr-btn-secondary ml-auto px-3.5 py-1.5 text-xs disabled:opacity-40"
          >
            {loading ? "Comparing…" : "Refresh Comparison"}
          </button>
        </div>

        {symbols.length < 2 && (
          <div
            className="mt-4 rounded-xl border px-4 py-3 text-xs"
            style={{
              borderColor: "var(--glass-border)",
              backgroundColor: "var(--glass-tile)",
              color: "var(--text-secondary)",
            }}
          >
            Search and add {2 - symbols.length} more stock{2 - symbols.length === 1 ? "" : "s"} above (up to 10 total) to run a live side-by-side comparison.
          </div>
        )}

        {error && (
          <p className="mt-3 text-xs" style={{ color: "var(--negative-ink)" }}>
            {error}
          </p>
        )}

        {/* Linked CompetitorBenchmarkAgent Standing Banner (populated automatically by Analyze with AI) */}
        {competitorReport && (
          <div
            className="tr-glass-tile mt-4 border-l-2 px-4 py-3"
            style={{
              borderLeftColor:
                competitorReport.direction === "BULLISH"
                  ? "var(--bullish)"
                  : competitorReport.direction === "BEARISH"
                    ? "var(--bearish)"
                    : "var(--accent-primary)",
            }}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                AI Competitor Standing · {agentResult?.symbol}
              </span>
              <span className="font-mono text-[11px] font-bold" style={{ color: "var(--text-secondary)" }}>
                {competitorReport.direction} · {Math.round(competitorReport.confidence * 100)}%
              </span>
            </div>
            <p className="mt-1 text-[13px] leading-relaxed" style={{ color: "var(--text-primary)" }}>
              {competitorReport.summary}
            </p>
          </div>
        )}

        {/* Comparison Table */}
        {loading && !data ? (
          <div className="mt-6 space-y-2">
            {[1, 2, 3, 4, 5].map((n) => (
              <div key={n} className="h-10 animate-pulse rounded-lg" style={{ backgroundColor: "var(--glass-tile)" }} />
            ))}
          </div>
        ) : data && data.items.length > 0 ? (
          <>
            {/* Competitor Standing Ranked Leaderboard (scales cleanly from 2 to 10 stocks) */}
            <div className="mt-5 space-y-2">
              {[...data.items]
                .sort((a, b) => b.composite_score - a.composite_score)
                .map((item, rankIdx) => {
                  const isLeader = rankIdx === 0;
                  return (
                    <div
                      key={item.symbol}
                      className="tr-glass-tile flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                      style={{
                        borderColor: isLeader ? "var(--positive)" : "var(--glass-border)",
                      }}
                    >
                      <div className="flex min-w-[200px] items-center gap-3">
                        <span
                          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg font-mono text-xs font-bold"
                          style={{
                            backgroundColor: isLeader ? "var(--positive-soft)" : "var(--glass-bg)",
                            color: isLeader ? "var(--positive-ink)" : "var(--text-secondary)",
                          }}
                        >
                          #{rankIdx + 1}
                        </span>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-mono text-sm font-bold">{item.symbol}</span>
                            <span
                              className="rounded px-1.5 py-0.5 font-mono text-[10px] font-bold"
                              style={{
                                backgroundColor: isLeader ? "var(--positive-soft)" : "var(--glass-bg)",
                                color: isLeader ? "var(--positive-ink)" : "var(--text-secondary)",
                              }}
                            >
                              {isLeader ? `★ Leader · ${item.grade}` : item.grade}
                            </span>
                          </div>
                          <p className="truncate text-xs" style={{ color: "var(--text-muted)" }}>
                            {item.name} · {item.sector}
                          </p>
                        </div>
                      </div>

                      <div className="flex flex-1 items-center gap-3 min-w-[160px] max-w-[320px]">
                        <div className="h-2 flex-1 overflow-hidden rounded-full" style={{ backgroundColor: "var(--glass-bg)" }}>
                          <div
                            className="h-full rounded-full transition-all duration-300"
                            style={{
                              width: `${Math.min(100, Math.max(8, item.composite_score))}%`,
                              backgroundColor: isLeader ? "var(--bullish)" : "var(--accent-primary)",
                            }}
                          />
                        </div>
                        <span className="w-16 text-right font-mono text-xs font-bold tr-tabular">
                          {item.composite_score}/100
                        </span>
                      </div>

                      <button
                        type="button"
                        onClick={() => onSelectAndAnalyze(item.symbol)}
                        className="tr-btn-secondary px-3 py-1.5 text-xs font-medium"
                      >
                        Analyze →
                      </button>
                    </div>
                  );
                })}
            </div>

            {/* Plain-English Narrative Verdict & Runner-Up Breakdown */}
            {(() => {
              const narrative = buildComparisonNarrative(data);
              if (!narrative.headline) return null;
              return (
                <div className="tr-glass-tile mt-5 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                      How These Stocks Compare
                    </span>
                    <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {data.items.length} stocks evaluated
                    </span>
                  </div>
                  <p className="text-[13.5px] leading-relaxed font-medium" style={{ color: "var(--text-primary)" }}>
                    {narrative.headline}
                  </p>
                  <ul className="space-y-1.5 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                    {narrative.bullets.map((b, idx) => (
                      <li key={idx} className="flex items-start gap-2">
                        <span
                          className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full"
                          style={{ backgroundColor: "var(--accent-primary)" }}
                        />
                        <span>{b}</span>
                      </li>
                    ))}
                  </ul>
                  {uiMode === "dev" && narrative.devBreakdown.length > 0 && (
                    <div
                      className="flex flex-wrap gap-2 border-t pt-2.5"
                      style={{ borderColor: "var(--glass-border)" }}
                    >
                      {narrative.devBreakdown.map((d) => (
                        <span
                          key={d.dimension}
                          className="rounded-md px-2 py-1 font-mono text-[11px]"
                          style={{ backgroundColor: "var(--glass-bg)", color: "var(--text-secondary)" }}
                        >
                          {d.dimension}: <strong style={{ color: "var(--positive-ink)" }}>{d.winner}</strong> ({d.margin})
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })()}

            {/* Progressive Disclosure Toggle for Raw Metric Matrix in Consumer Mode */}
            {uiMode === "consumer" && (
              <div className="mt-4">
                <button
                  type="button"
                  onClick={() => setShowMetricTable((v) => !v)}
                  className="tr-btn-secondary px-3.5 py-1.5 text-xs font-semibold"
                >
                  {showMetricTable ? "Hide full metrics table ↑" : `Show side-by-side numbers (${data.items.length} stocks) ↓`}
                </button>
              </div>
            )}

            {/* Side-by-Side Metric Matrix */}
            {(uiMode === "dev" || showMetricTable) && (
            <div className="mt-4 overflow-x-auto rounded-xl border" style={{ borderColor: "var(--glass-border)" }}>
              <table className="w-full text-left text-xs">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--glass-border)", backgroundColor: "var(--glass-tile)" }}>
                    <th className="tr-micro-label px-4 py-3">Metric</th>
                    {data.items.map((item) => (
                      <th key={item.symbol} className="px-4 py-3 font-mono text-xs font-bold">
                        {item.symbol}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows
                    .filter((row) => uiMode === "dev" || !row.devOnly)
                    .map((row) => (
                    <tr
                      key={row.label}
                      className="transition-colors hover:bg-white/[0.03]"
                      style={{ borderBottom: "1px solid var(--glass-border)" }}
                    >
                      <td className="px-4 py-2.5 font-medium" style={{ color: "var(--text-secondary)" }}>
                        {row.label}
                      </td>
                      {data.items.map((item) => {
                        const cell = row.render(item);
                        const isWin = Boolean(row.winnerKey && data.winners[row.winnerKey] === item.symbol);
                        const color =
                          cell.tone === "pos"
                            ? "var(--positive-ink)"
                            : cell.tone === "neg"
                              ? "var(--negative-ink)"
                              : cell.tone === "muted"
                                ? "var(--text-muted)"
                                : "var(--text-primary)";
                        return (
                          <td key={item.symbol} className="px-4 py-2.5 font-mono tr-tabular" style={{ color }}>
                            <span className="inline-flex items-center gap-1.5">
                              <span>{cell.text}</span>
                              {isWin && (
                                <span
                                  className="rounded px-1.5 py-0.5 text-[10px] font-bold"
                                  style={{ backgroundColor: "var(--positive-soft)", color: "var(--positive-ink)" }}
                                >
                                  Best
                                </span>
                              )}
                            </span>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            )}
          </>
        ) : null}
      </section>
    </div>
  );
}

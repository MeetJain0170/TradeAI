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
import Glass3DCard from "@/components/Glass3DCard";

type StockComparisonBlock = {
  symbol: string;
  name: string;
  rank: number;
  score: number;
  grade: string;
  strengths: string[];
  weaknesses: string[];
};

type ComparisonNarrative = {
  headline: string;
  categoryHighlights: string[];
  stockBlocks: StockComparisonBlock[];
  devBreakdown: { dimension: string; winner: string; margin: string }[];
};

function buildComparisonNarrative(data: CompareStocksResponse): ComparisonNarrative {
  const items = [...data.items].sort((a, b) => b.composite_score - a.composite_score);
  if (items.length < 2) {
    return { headline: "", categoryHighlights: [], stockBlocks: [], devBreakdown: [] };
  }
  const top = items[0];
  const runner = items[1];
  const scoreGap = Math.round((top.composite_score - runner.composite_score) * 10) / 10;

  const avgOf = (vals: (number | null | undefined)[]): number | null => {
    const clean = vals.filter((v): v is number => v != null && Number.isFinite(v));
    if (clean.length === 0) return null;
    return clean.reduce((a, b) => a + b, 0) / clean.length;
  };

  const avgMom = avgOf(items.map((i) => i.ret_60d_pct));
  const avgRoe = avgOf(items.map((i) => i.roe_pct));
  const avgRev = avgOf(items.map((i) => i.revenue_growth_pct));
  const avgPe = avgOf(items.map((i) => (i.pe != null && i.pe >= 2 ? i.pe : null)));

  const strengthOf = (it: CompareStockItem): string[] => {
    const out: string[] = [];
    if (it.ret_60d_pct != null && it.ret_60d_pct > 2) out.push(`strong 60-day trend (${fmtPct(it.ret_60d_pct)})`);
    if (it.roe_pct != null && it.roe_pct >= 15) out.push(`healthy ${it.roe_pct.toFixed(1)}% ROE`);
    if (it.revenue_growth_pct != null && it.revenue_growth_pct >= 10) out.push(`${fmtPct(it.revenue_growth_pct)} revenue growth`);
    if (it.debt_to_equity != null && it.debt_to_equity <= 0.6) out.push(`low debt (${it.debt_to_equity.toFixed(2)}x)`);
    if (it.pe != null && it.pe >= 2 && it.pe <= 22) out.push(`reasonable ${it.pe.toFixed(1)}x P/E`);
    return out;
  };

  let headline = "";
  if (scoreGap <= 4) {
    const topStr = strengthOf(top).slice(0, 2).join(" and ") || `an overall score of ${top.composite_score}/100`;
    const runStr = strengthOf(runner).slice(0, 1)[0] || `${runner.composite_score}/100 score`;
    headline = `${top.symbol} (${top.composite_score}/100) and ${runner.symbol} (${runner.composite_score}/100) are in a very close race, separated by just ${scoreGap} point${scoreGap === 1 ? "" : "s"}. ${top.symbol} edges ahead on ${topStr}, while ${runner.symbol} stays right behind with ${runStr}.`;
  } else {
    const topStr = strengthOf(top).slice(0, 2).join(" and ") || `a ${top.composite_score}/100 composite score`;
    headline = `${top.symbol} leads this ${items.length}-stock group at ${top.composite_score}/100 (${top.grade}), standing out on ${topStr} ahead of #2 ${runner.symbol} (${runner.composite_score}/100).`;
  }

  const categoryHighlights: string[] = [];
  const devBreakdown: { dimension: string; winner: string; margin: string }[] = [];

  const withMom = items.filter((i) => i.ret_60d_pct != null).sort((a, b) => (b.ret_60d_pct ?? -999) - (a.ret_60d_pct ?? -999));
  if (withMom.length >= 2) {
    const m1 = withMom[0];
    const m2 = withMom[1];
    const diff = Math.abs((m1.ret_60d_pct ?? 0) - (m2.ret_60d_pct ?? 0));
    devBreakdown.push({ dimension: "60D Momentum", winner: m1.symbol, margin: `${diff.toFixed(1)}% ahead of ${m2.symbol}` });
    categoryHighlights.push(
      diff <= 2.5
        ? `Momentum is neck-and-neck: ${m1.symbol} (${fmtPct(m1.ret_60d_pct)}) and ${m2.symbol} (${fmtPct(m2.ret_60d_pct)}) are within ${diff.toFixed(1)}% over 60 days.`
        : `Momentum leader: ${m1.symbol} (${fmtPct(m1.ret_60d_pct)}) outpaced ${m2.symbol} (${fmtPct(m2.ret_60d_pct)}) by ${diff.toFixed(1)} pts over 60 days.`,
    );
  }

  const withRoe = items.filter((i) => i.roe_pct != null).sort((a, b) => (b.roe_pct ?? -999) - (a.roe_pct ?? -999));
  if (withRoe.length >= 2) {
    const r1 = withRoe[0];
    const r2 = withRoe[1];
    const diff = Math.abs((r1.roe_pct ?? 0) - (r2.roe_pct ?? 0));
    devBreakdown.push({ dimension: "Profitability (ROE)", winner: r1.symbol, margin: `${diff.toFixed(1)}% ahead of ${r2.symbol}` });
    categoryHighlights.push(
      diff <= 2.5
        ? `Profitability is closely matched: ${r1.symbol} (${r1.roe_pct?.toFixed(1)}% ROE) and ${r2.symbol} (${r2.roe_pct?.toFixed(1)}% ROE).`
        : `Business quality leader: ${r1.symbol} delivers ${r1.roe_pct?.toFixed(1)}% ROE${r1.operating_margin_pct != null ? ` (${r1.operating_margin_pct.toFixed(1)}% op. margin)` : ""}, ahead of ${r2.symbol} (${r2.roe_pct?.toFixed(1)}% ROE).`,
    );
  }

  // Guard against anomalous <2.0x P/E outliers (often one-off accounting gains)
  const withPe = items.filter((i) => i.pe != null && i.pe >= 2.0).sort((a, b) => (a.pe ?? 9999) - (b.pe ?? 9999));
  if (withPe.length >= 2) {
    const v1 = withPe[0];
    const v2 = withPe[1];
    const peDiff = Math.abs((v2.pe ?? 0) - (v1.pe ?? 0));
    devBreakdown.push({ dimension: "Valuation (P/E)", winner: v1.symbol, margin: `${peDiff.toFixed(1)}x cheaper than ${v2.symbol}` });
    categoryHighlights.push(
      peDiff <= 2.5
        ? `Valuation is tightly clustered: ${v1.symbol} (${v1.pe?.toFixed(1)}x P/E) and ${v2.symbol} (${v2.pe?.toFixed(1)}x P/E).`
        : `Best value multiple: ${v1.symbol} trades at ${v1.pe?.toFixed(1)}x P/E, more attractively priced than ${v2.symbol} (${v2.pe?.toFixed(1)}x).`,
    );
  }

  // Dedicated per-stock block explaining BOTH where each stock is better and where it lacks
  const stockBlocks: StockComparisonBlock[] = items.map((it, idx) => {
    const strengths: string[] = [];
    const weaknesses: string[] = [];

    if (it.ret_60d_pct != null) {
      if (avgMom != null && it.ret_60d_pct >= avgMom + 2) {
        strengths.push(`Stronger 60-day momentum (${fmtPct(it.ret_60d_pct)}) vs peer average (${fmtPct(avgMom)})`);
      } else if (top.ret_60d_pct != null && idx > 0 && top.ret_60d_pct - it.ret_60d_pct > 3) {
        weaknesses.push(`Weaker 60-day trend (${fmtPct(it.ret_60d_pct)} vs leader ${top.symbol} at ${fmtPct(top.ret_60d_pct)})`);
      }
    }
    if (it.revenue_growth_pct != null) {
      if (avgRev != null && it.revenue_growth_pct >= avgRev + 3) {
        strengths.push(`Faster revenue growth (${fmtPct(it.revenue_growth_pct)}) than group average (${fmtPct(avgRev)})`);
      } else if (it.revenue_growth_pct < 0) {
        weaknesses.push(`Shrinking revenue (${fmtPct(it.revenue_growth_pct)})`);
      } else if (top.revenue_growth_pct != null && idx > 0 && top.revenue_growth_pct - it.revenue_growth_pct > 6) {
        weaknesses.push(`Slower sales growth (${fmtPct(it.revenue_growth_pct)} vs ${top.symbol}'s ${fmtPct(top.revenue_growth_pct)})`);
      }
    }
    if (it.roe_pct != null) {
      if (it.roe_pct >= 15 || (avgRoe != null && it.roe_pct >= avgRoe + 2.5)) {
        strengths.push(`Superior capital efficiency (${it.roe_pct.toFixed(1)}% ROE${it.operating_margin_pct != null ? `, ${it.operating_margin_pct.toFixed(1)}% margin` : ""})`);
      } else if (it.roe_pct < 8) {
        weaknesses.push(`Modest profitability (${it.roe_pct.toFixed(1)}% ROE${avgRoe != null ? ` vs ${avgRoe.toFixed(1)}% group avg` : ""})`);
      }
    }
    if (it.pe != null && it.pe > 0) {
      if (it.pe < 2.0) {
        weaknesses.push(`Unusually low ${it.pe.toFixed(1)}x P/E — verify for one-off earnings distortion`);
      } else if (avgPe != null && it.pe <= avgPe - 2.5) {
        strengths.push(`More attractive valuation (${it.pe.toFixed(1)}x P/E vs ${avgPe.toFixed(1)}x group avg)`);
      } else if (avgPe != null && it.pe >= avgPe + 6) {
        weaknesses.push(`Richer valuation multiple (${it.pe.toFixed(1)}x P/E vs ${avgPe.toFixed(1)}x group avg)`);
      }
    }
    if (it.debt_to_equity != null) {
      if (it.debt_to_equity <= 0.5) {
        strengths.push(`Clean balance sheet (${it.debt_to_equity.toFixed(2)}x debt/equity)`);
      } else if (it.debt_to_equity >= 1.5) {
        weaknesses.push(`Elevated leverage (${it.debt_to_equity.toFixed(2)}x debt/equity)`);
      }
    }

    if (strengths.length === 0) {
      strengths.push(`Balanced composite score of ${it.composite_score}/100 (${it.grade}) within the ${it.sector} cohort`);
    }
    if (weaknesses.length === 0) {
      weaknesses.push(
        idx === 0
          ? `Leads the group overall — monitor valuation (${it.pe != null ? `${it.pe.toFixed(1)}x P/E` : "multiple"}) and near-term pullbacks`
          : `Trails #1 ${top.symbol} on overall composite balance (${it.composite_score} vs ${top.composite_score})`,
      );
    }

    return {
      symbol: it.symbol,
      name: it.name,
      rank: idx + 1,
      score: it.composite_score,
      grade: it.grade,
      strengths: strengths.slice(0, 3),
      weaknesses: weaknesses.slice(0, 3),
    };
  });

  return { headline, categoryHighlights, stockBlocks, devBreakdown };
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
  const [showDetailedBreakdown, setShowDetailedBreakdown] = useState(false);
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
      render: (it) => ({
        text:
          it.pe != null
            ? it.pe > 0 && it.pe < 2.0
              ? `${it.pe.toFixed(1)}x*`
              : `${it.pe.toFixed(1)}x`
            : "—",
        tone: it.pe != null && it.pe > 0 && it.pe < 2.0 ? "muted" : undefined,
      }),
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
      <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6">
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
            {/* Symmetrical Ranked Leaderboard — strict CSS grid locks every score bar identically vertically */}
            <div className="mt-5 space-y-2">
              {[...data.items]
                .sort((a, b) => b.composite_score - a.composite_score)
                .map((item, rankIdx) => {
                  const isLeader = rankIdx === 0;
                  return (
                    <div
                      key={item.symbol}
                      className="tr-glass-tile tr-glass-tile-interactive grid grid-cols-1 items-center gap-3 px-4 py-3 md:grid-cols-[minmax(250px,1.25fr)_minmax(220px,1.15fr)_84px_104px]"
                      style={{
                        borderColor: isLeader ? "var(--positive)" : "var(--glass-border)",
                      }}
                    >
                      <div className="flex min-w-0 items-center gap-3">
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

                      <div className="w-full">
                        <div className="h-2.5 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--glass-bg)" }}>
                          <div
                            className="h-full rounded-full transition-all duration-300"
                            style={{
                              width: `${Math.min(100, Math.max(8, item.composite_score))}%`,
                              backgroundColor: isLeader ? "var(--bullish)" : "var(--accent-primary)",
                            }}
                          />
                        </div>
                      </div>

                      <span className="text-right font-mono text-[13px] font-bold tr-tabular">
                        {item.composite_score}/100
                      </span>

                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={() => onSelectAndAnalyze(item.symbol)}
                          className="tr-btn-secondary px-3 py-1.5 text-xs font-medium"
                        >
                          Analyze →
                        </button>
                      </div>
                    </div>
                  );
                })}
            </div>

            {/* Always-Visible Side-by-Side Comparison Metrics Table */}
            <div className="mt-5 overflow-x-auto rounded-xl border" style={{ borderColor: "var(--glass-border)" }}>
              <table className="w-full text-left text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--glass-border)", backgroundColor: "var(--glass-tile)" }}>
                    <th className="tr-micro-label sticky left-0 z-10 px-4 py-3" style={{ backgroundColor: "var(--glass-tile)" }}>
                      Metric
                    </th>
                    {data.items.map((item) => (
                      <th key={item.symbol} className="whitespace-nowrap px-4 py-3 font-mono text-[13px] font-bold">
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
                      <td
                        className="sticky left-0 z-10 whitespace-nowrap px-4 py-2.5 font-medium"
                        style={{ color: "var(--text-secondary)", backgroundColor: "var(--bg-surface)" }}
                      >
                        {row.label}
                      </td>
                      {data.items.map((item) => {
                        const cell = row.render(item);
                        const isAnomalousPe = row.winnerKey === "value" && item.pe != null && item.pe > 0 && item.pe < 2.0;
                        const isWin = Boolean(row.winnerKey && !isAnomalousPe && data.winners[row.winnerKey] === item.symbol);
                        const color =
                          cell.tone === "pos"
                            ? "var(--positive-ink)"
                            : cell.tone === "neg"
                              ? "var(--negative-ink)"
                              : cell.tone === "muted"
                                ? "var(--text-muted)"
                                : "var(--text-primary)";
                        return (
                          <td
                            key={item.symbol}
                            className="whitespace-nowrap px-4 py-2.5 font-mono tr-tabular"
                            style={{ color }}
                            title={isAnomalousPe ? "Unusually low P/E (<2x) — check for one-off earnings distortion" : undefined}
                          >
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

            {/* Headline Summary + Expandable Per-Stock Strengths & Weaknesses Cards */}
            {(() => {
              const narrative = buildComparisonNarrative(data);
              if (!narrative.headline) return null;
              return (
                <div className="tr-glass-tile mt-5 p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="space-y-1">
                      <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                        How These Stocks Compare · {data.items.length} Stocks
                      </span>
                      <p className="text-[15px] leading-relaxed font-semibold" style={{ color: "var(--text-primary)" }}>
                        {narrative.headline}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowDetailedBreakdown((v) => !v)}
                      className="tr-btn-secondary shrink-0 px-4 py-2 text-[13px] font-semibold"
                    >
                      {showDetailedBreakdown
                        ? "Hide Stock-by-Stock Breakdown ↑"
                        : `Expand Stock-by-Stock Breakdown (${narrative.stockBlocks.length}) ↓`}
                    </button>
                  </div>

                  {showDetailedBreakdown && (
                    <div className="space-y-4 border-t pt-4" style={{ borderColor: "var(--glass-border)" }}>
                      {narrative.categoryHighlights.length > 0 && (
                        <div className="rounded-xl border p-4 space-y-2" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                          <div className="tr-micro-label" style={{ color: "var(--text-secondary)" }}>
                            Key Category Leaders
                          </div>
                          <ul className="space-y-1.5 text-[14px] leading-relaxed" style={{ color: "var(--text-primary)" }}>
                            {narrative.categoryHighlights.map((h, idx) => (
                              <li key={idx} className="flex items-start gap-2.5">
                                <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full" style={{ backgroundColor: "var(--accent-primary)" }} />
                                <span>{h}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <div className="grid gap-4 md:grid-cols-2">
                        {narrative.stockBlocks.map((blk) => (
                          <div
                            key={blk.symbol}
                            className="rounded-xl border p-4 space-y-3"
                            style={{
                              borderColor: blk.rank === 1 ? "var(--positive)" : "var(--glass-border)",
                              backgroundColor: "var(--bg-canvas)",
                            }}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <div className="min-w-0">
                                <div className="flex items-center gap-2">
                                  <span className="font-mono text-[15px] font-bold" style={{ color: "var(--text-primary)" }}>
                                    #{blk.rank} {blk.symbol}
                                  </span>
                                  <span
                                    className="rounded px-2 py-0.5 font-mono text-[11px] font-bold"
                                    style={{
                                      backgroundColor: blk.rank === 1 ? "var(--positive-soft)" : "var(--glass-tile)",
                                      color: blk.rank === 1 ? "var(--positive-ink)" : "var(--text-secondary)",
                                    }}
                                  >
                                    {blk.score}/100 · {blk.grade}
                                  </span>
                                </div>
                                <p className="truncate text-[13px]" style={{ color: "var(--text-muted)" }}>
                                  {blk.name}
                                </p>
                              </div>
                            </div>

                            <div className="space-y-2.5 text-[14px] leading-relaxed">
                              <div>
                                <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: "var(--positive-ink)" }}>
                                  Where it&apos;s better
                                </div>
                                <ul className="mt-1 space-y-1" style={{ color: "var(--text-primary)" }}>
                                  {blk.strengths.map((s, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                      <span className="mt-0.5 shrink-0 font-bold" style={{ color: "var(--positive-ink)" }}>+</span>
                                      <span>{s}</span>
                                    </li>
                                  ))}
                                </ul>
                              </div>

                              <div>
                                <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: "var(--caution-ink)" }}>
                                  Where it lacks
                                </div>
                                <ul className="mt-1 space-y-1" style={{ color: "var(--text-secondary)" }}>
                                  {blk.weaknesses.map((w, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                      <span className="mt-0.5 shrink-0 font-bold" style={{ color: "var(--caution-ink)" }}>−</span>
                                      <span>{w}</span>
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>

                      {uiMode === "dev" && narrative.devBreakdown.length > 0 && (
                        <div className="flex flex-wrap gap-2 border-t pt-3" style={{ borderColor: "var(--glass-border)" }}>
                          {narrative.devBreakdown.map((d) => (
                            <span
                              key={d.dimension}
                              className="rounded-md px-2.5 py-1 font-mono text-xs"
                              style={{ backgroundColor: "var(--glass-bg)", color: "var(--text-secondary)" }}
                            >
                              {d.dimension}: <strong style={{ color: "var(--positive-ink)" }}>{d.winner}</strong> ({d.margin})
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })()}
          </>
        ) : null}
      </Glass3DCard>
    </div>
  );
}

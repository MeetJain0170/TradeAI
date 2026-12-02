"use client";

import { useCallback, useEffect, useState } from "react";
import {
  compareStocks,
  type CompareStockItem,
  type CompareStocksResponse,
} from "@/lib/api";
import StockSearch from "@/components/StockSearch";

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
  initialSymbol,
  watchlist,
  onSelectAndAnalyze,
}: {
  initialSymbol: string;
  watchlist: string[];
  onSelectAndAnalyze: (symbol: string) => void;
}) {
  const defaultPair = (() => {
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
  const [data, setData] = useState<CompareStocksResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runCompare = useCallback(async (list: string[]) => {
    const clean = list.map((s) => s.trim().toUpperCase()).filter(Boolean).slice(0, 5);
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

  useEffect(() => {
    void runCompare(symbols);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addSymbolByCode = (rawSym: string) => {
    const sym = rawSym.trim().toUpperCase();
    if (!sym) return;
    if (symbols.includes(sym) || symbols.length >= 5) {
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
      render: (it) => ({
        text: `${it.trend} · RSI ${it.rsi14 != null ? it.rsi14.toFixed(1) : "—"}`,
        tone: it.trend === "BULLISH" ? "pos" : it.trend === "BEARISH" ? "neg" : "muted",
      }),
    },
    {
      label: "Market Cap",
      render: (it) => ({ text: fmtCompactMcap(it.market_cap, it.currency) }),
    },
    {
      label: "P/E Ratio",
      winnerKey: "value",
      render: (it) => ({ text: it.pe != null ? `${it.pe.toFixed(1)}x` : "—" }),
    },
    {
      label: "Price / Book",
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
      render: (it) => ({
        text: it.operating_margin_pct != null ? `${it.operating_margin_pct.toFixed(1)}%` : "—",
      }),
    },
    {
      label: "Debt / Equity",
      render: (it) => ({
        text: it.debt_to_equity != null ? it.debt_to_equity.toFixed(2) : "—",
        tone: it.debt_to_equity != null && it.debt_to_equity > 1.5 ? "neg" : undefined,
      }),
    },
    {
      label: "Free Cash Flow",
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
              Side-by-Side Equity Comparator
            </h2>
            <p className="mt-1 text-[13.5px]" style={{ color: "var(--text-secondary)" }}>
              Compare 2 to 5 global stocks across momentum, profitability, cash flow, and valuation with automatic metric leaders.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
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
          {symbols.length < 5 && (
            <div className="w-72 max-w-full">
              <StockSearch
                onSelect={(sym) => addSymbolByCode(sym)}
                placeholder={`Search stock by name or ticker (${symbols.length}/5)…`}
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
            Search and add {2 - symbols.length} more stock{2 - symbols.length === 1 ? "" : "s"} above (up to 5 total) to run a live side-by-side comparison.
          </div>
        )}

        {error && (
          <p className="mt-3 text-xs" style={{ color: "var(--negative-ink)" }}>
            {error}
          </p>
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
            {/* Top summary cards */}
            <div
              className={`mt-5 grid gap-3 sm:grid-cols-2 ${
                data.items.length >= 5
                  ? "lg:grid-cols-5"
                  : data.items.length === 4
                    ? "lg:grid-cols-4"
                    : "lg:grid-cols-3"
              }`}
            >
              {data.items.map((item) => {
                const isOverallWinner = data.winners.overall === item.symbol;
                return (
                  <div
                    key={item.symbol}
                    className="tr-glass-tile flex flex-col justify-between p-4"
                    style={{
                      borderColor: isOverallWinner ? "var(--positive)" : "var(--glass-border)",
                    }}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono text-sm font-bold">{item.symbol}</span>
                        <span
                          className="rounded-md px-2 py-0.5 font-mono text-[11px] font-bold"
                          style={{
                            backgroundColor: isOverallWinner ? "var(--positive-soft)" : "var(--glass-bg)",
                            color: isOverallWinner ? "var(--positive-ink)" : "var(--text-secondary)",
                          }}
                        >
                          {isOverallWinner ? `★ Leader · ${item.grade}` : item.grade}
                        </span>
                      </div>
                      <p className="mt-1 truncate text-xs font-medium" style={{ color: "var(--text-primary)" }}>
                        {item.name}
                      </p>
                      <p className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {item.sector}
                      </p>
                      {item.overview && (
                        <p className="mt-2 line-clamp-3 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                          {item.overview}
                        </p>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => onSelectAndAnalyze(item.symbol)}
                      className="tr-btn-secondary mt-3 w-full py-1.5 text-xs font-medium"
                    >
                      Open & Analyze
                    </button>
                  </div>
                );
              })}
            </div>

            {/* Side-by-Side Metric Matrix */}
            <div className="mt-5 overflow-x-auto rounded-xl border" style={{ borderColor: "var(--glass-border)" }}>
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
                  {rows.map((row) => (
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
          </>
        ) : null}
      </section>
    </div>
  );
}

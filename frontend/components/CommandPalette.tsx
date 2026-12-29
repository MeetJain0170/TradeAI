"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { searchMarketSymbols, type SymbolSearchResult } from "@/lib/api";
import type { WorkspaceTab } from "@/components/Sidebar";
import type { UIMode } from "@/lib/uiMode";

interface CommandAction {
  id: string;
  group: "Actions" | "Navigate" | "Workspace";
  label: string;
  hint?: string;
  keywords: string;
  run: () => void;
}

export default function CommandPalette({
  open,
  onClose,
  selectedSymbol,
  uiMode,
  canExportTearsheet,
  onSelectSymbol,
  onSelectTab,
  onRunDeepAnalysis,
  onToggleTheme,
  onToggleUiMode,
  onExportMarkdown,
}: {
  open: boolean;
  onClose: () => void;
  selectedSymbol: string;
  uiMode: UIMode;
  canExportTearsheet: boolean;
  onSelectSymbol: (symbol: string) => void;
  onSelectTab: (tab: WorkspaceTab) => void;
  onRunDeepAnalysis: () => void;
  onToggleTheme: () => void;
  onToggleUiMode: () => void;
  onExportMarkdown?: () => void;
}) {
  const [query, setQuery] = useState("");
  const [symbols, setSymbols] = useState<SymbolSearchResult[]>([]);
  const [searching, setSearching] = useState(false);
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setSymbols([]);
    setActiveIdx(0);
    window.setTimeout(() => inputRef.current?.focus(), 20);
  }, [open]);

  // Live debounced symbol search across NSE/BSE/US universe
  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setSymbols([]);
      setSearching(false);
      return;
    }
    const ctrl = new AbortController();
    const timer = window.setTimeout(async () => {
      setSearching(true);
      try {
        const res = await searchMarketSymbols(trimmed, 8, ctrl.signal);
        if (!ctrl.signal.aborted) {
          setSymbols(res?.results ?? []);
        }
      } catch {
        if (!ctrl.signal.aborted) setSymbols([]);
      } finally {
        if (!ctrl.signal.aborted) setSearching(false);
      }
    }, 180);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [open, query]);

  const actions = useMemo<CommandAction[]>(() => {
    const list: CommandAction[] = [
      {
        id: "analyze-current",
        group: "Actions",
        label: `Analyze ${selectedSymbol} with 9-Channel AI`,
        hint: "Full committee + Markov quant",
        keywords: `analyze ai deep research ${selectedSymbol}`,
        run: () => onRunDeepAnalysis(),
      },
      {
        id: "nav-decision",
        group: "Navigate",
        label: uiMode === "consumer" ? "Trade Plan" : "Command Center",
        hint: "Verdict, ladder & quick paper ticket",
        keywords: "trade plan verdict command center home",
        run: () => onSelectTab("decision"),
      },
      {
        id: "nav-opportunities",
        group: "Navigate",
        label: "Opportunities Scanner",
        hint: "5,069+ NSE & US stocks + AI Sentinel",
        keywords: "opportunities scanner screener market regime alerts",
        run: () => onSelectTab("opportunities"),
      },
      {
        id: "nav-evidence",
        group: "Navigate",
        label: "News, Filings & AI Q&A",
        hint: "Verified NSE/SEC filings & RAG copilot",
        keywords: "news filings rag copilot pdf earnings",
        run: () => onSelectTab("evidence"),
      },
      {
        id: "nav-compare",
        group: "Navigate",
        label: "Compare Stocks & Competitors",
        hint: "Benchmark 2 to 10 peers",
        keywords: "compare stocks competitors peers benchmark",
        run: () => onSelectTab("compare"),
      },
      {
        id: "nav-backtest",
        group: "Navigate",
        label: "Strategy Tester",
        hint: "Auto-routed backtester & custom rules",
        keywords: "backtest strategy tester walk forward",
        run: () => onSelectTab("backtest"),
      },
      {
        id: "nav-chart",
        group: "Navigate",
        label: "Interactive Price Chart",
        hint: "OHLCV candlesticks, 34 indicators & Markov HUD",
        keywords: "price chart candlestick technical indicators",
        run: () => onSelectTab("chart"),
      },
      {
        id: "nav-algo",
        group: "Navigate",
        label: "Algo Bots Desk (Visual Blocks, TWAP/VWAP & HITL Brokers)",
        hint: "Deploy multi-bot loops, inspect child slices & TCA savings",
        keywords: "algo bots automated twap vwap broker kite upstox dhan openalgo alpaca",
        run: () => onSelectTab("algo"),
      },
      {
        id: "nav-trading",
        group: "Navigate",
        label: "Paper Portfolio",
        hint: "Positions, risk x-ray & baskets",
        keywords: "paper portfolio trading orders positions pnl",
        run: () => onSelectTab("trading"),
      },
    ];

    if (uiMode === "dev") {
      list.push(
        {
          id: "nav-agents",
          group: "Navigate",
          label: "AI Agents Trace Inspector",
          hint: "Developer mode · per-agent traces",
          keywords: "agents trace dev inspector llm",
          run: () => onSelectTab("agents"),
        },
        {
          id: "nav-quant",
          group: "Navigate",
          label: "Quant Lab (Markov, HMM & 5-Pod)",
          hint: "Developer mode · Pine Script v5 & Barra factors",
          keywords: "quant lab markov hmm jump pods carver",
          run: () => onSelectTab("quant"),
        },
        {
          id: "nav-mlops",
          group: "Navigate",
          label: "Model Lab (MLOps & Calibration)",
          hint: "Developer mode · challenger models & Brier",
          keywords: "model lab mlops calibration brier",
          run: () => onSelectTab("mlops"),
        },
      );
    }

    if (canExportTearsheet && onExportMarkdown) {
      list.push({
        id: "export-md",
        group: "Actions",
        label: `Export ${selectedSymbol} Research Tearsheet (.md)`,
        hint: "Download institutional markdown report",
        keywords: "export download tearsheet markdown report",
        run: () => onExportMarkdown(),
      });
    }

    list.push(
      {
        id: "toggle-theme",
        group: "Workspace",
        label: "Switch Dark / Light Theme",
        hint: "Obsidian Gold ↔ Alabaster Paper",
        keywords: "theme dark light obsidian alabaster appearance",
        run: () => onToggleTheme(),
      },
      {
        id: "toggle-mode",
        group: "Workspace",
        label: uiMode === "consumer" ? "Switch to Developer Mode" : "Switch to Investor Mode",
        hint: uiMode === "consumer" ? "Unlock Quant Lab, Agent Traces & Model Lab" : "Return to calm editorial Investor view",
        keywords: "mode investor developer quant toggle",
        run: () => onToggleUiMode(),
      },
    );

    return list;
  }, [
    selectedSymbol,
    uiMode,
    canExportTearsheet,
    onRunDeepAnalysis,
    onSelectTab,
    onExportMarkdown,
    onToggleTheme,
    onToggleUiMode,
  ]);

  const q = query.trim().toLowerCase();
  const filteredActions = useMemo(() => {
    if (!q) return actions;
    return actions.filter(
      (a) =>
        a.label.toLowerCase().includes(q) ||
        (a.hint && a.hint.toLowerCase().includes(q)) ||
        a.keywords.toLowerCase().includes(q),
    );
  }, [actions, q]);

  type FlatEntry =
    | { kind: "symbol"; item: SymbolSearchResult }
    | { kind: "action"; item: CommandAction };

  const entries = useMemo<FlatEntry[]>(() => {
    const out: FlatEntry[] = [];
    for (const s of symbols) out.push({ kind: "symbol", item: s });
    for (const a of filteredActions) out.push({ kind: "action", item: a });
    return out;
  }, [symbols, filteredActions]);

  useEffect(() => {
    setActiveIdx(0);
  }, [entries.length, q]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIdx((i) => (entries.length ? (i + 1) % entries.length : 0));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIdx((i) => (entries.length ? (i - 1 + entries.length) % entries.length : 0));
      } else if (e.key === "Enter" && entries[activeIdx]) {
        e.preventDefault();
        const chosen = entries[activeIdx];
        if (chosen.kind === "symbol") {
          onSelectSymbol(chosen.item.symbol);
        } else {
          chosen.item.run();
        }
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, entries, activeIdx, onClose, onSelectSymbol]);

  if (!open || typeof document === "undefined") return null;

  return createPortal(
    <div
      className="fixed inset-0 z-[9990] flex items-start justify-center bg-black/60 px-4 pt-[11vh] backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      onClick={onClose}
    >
      <div
        className="tr-fade-in flex max-h-[72vh] w-full max-w-[600px] flex-col overflow-hidden rounded-2xl border"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-strong)",
          boxShadow: "0 28px 72px rgba(0, 0, 0, 0.65)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex items-center gap-3 border-b px-4 py-3.5"
          style={{ borderColor: "var(--glass-border)" }}
        >
          <svg
            className="h-4 w-4 shrink-0"
            style={{ color: "var(--accent-primary)" }}
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35M10.5 18a7.5 7.5 0 100-15 7.5 7.5 0 000 15z" />
          </svg>
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search any NSE/US stock, jump to a tab, or run an action…"
            className="w-full bg-transparent text-sm outline-none"
            style={{ color: "var(--text-primary)" }}
          />
          {searching && (
            <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
              Searching…
            </span>
          )}
          <kbd
            className="rounded-md border px-1.5 py-0.5 font-mono text-[10px]"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
              color: "var(--text-muted)",
            }}
          >
            ESC
          </kbd>
        </div>

        <div
          data-lenis-prevent
          onWheel={(e) => e.stopPropagation()}
          className="flex-1 overflow-y-auto overscroll-contain p-2 space-y-1"
        >
          {entries.length === 0 ? (
            <div className="py-10 text-center text-xs" style={{ color: "var(--text-muted)" }}>
              No matching stocks or commands for &ldquo;{query}&rdquo;.
            </div>
          ) : (
            entries.map((entry, idx) => {
              const active = idx === activeIdx;
              const prev = idx > 0 ? entries[idx - 1] : null;
              const sectionHeading =
                entry.kind === "symbol"
                  ? !prev || prev.kind !== "symbol"
                    ? "Live Stocks (NSE · BSE · Global)"
                    : null
                  : !prev || prev.kind === "symbol" || prev.item.group !== entry.item.group
                    ? entry.item.group
                    : null;

              return (
                <div key={entry.kind === "symbol" ? `sym-${entry.item.symbol}` : entry.item.id}>
                  {sectionHeading && (
                    <div className="tr-micro-label px-3 pt-2.5 pb-1">{sectionHeading}</div>
                  )}
                  <button
                    type="button"
                    onMouseEnter={() => setActiveIdx(idx)}
                    onClick={() => {
                      if (entry.kind === "symbol") {
                        onSelectSymbol(entry.item.symbol);
                      } else {
                        entry.item.run();
                      }
                      onClose();
                    }}
                    className="flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left transition-colors duration-75"
                    style={{
                      backgroundColor: active ? "var(--accent-soft)" : "transparent",
                      color: active ? "var(--text-primary)" : "var(--text-secondary)",
                    }}
                  >
                    {entry.kind === "symbol" ? (
                      <>
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span
                              className="font-mono text-xs font-bold"
                              style={{ color: "var(--accent-primary)" }}
                            >
                              {entry.item.symbol}
                            </span>
                            <span className="truncate text-[13px] font-medium" style={{ color: "var(--text-primary)" }}>
                              {entry.item.name}
                            </span>
                          </div>
                        </div>
                        <span
                          className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px]"
                          style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-muted)" }}
                        >
                          {entry.item.exchange || "EQUITY"}
                        </span>
                      </>
                    ) : (
                      <>
                        <div className="min-w-0">
                          <div className="text-[13px] font-medium" style={{ color: "var(--text-primary)" }}>
                            {entry.item.label}
                          </div>
                          {entry.item.hint && (
                            <div className="text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                              {entry.item.hint}
                            </div>
                          )}
                        </div>
                        {active && (
                          <span className="font-mono text-[11px]" style={{ color: "var(--accent-primary)" }}>
                            ↵
                          </span>
                        )}
                      </>
                    )}
                  </button>
                </div>
              );
            })
          )}
        </div>

        <div
          className="flex items-center justify-between border-t px-4 py-2 text-[11px]"
          style={{
            borderColor: "var(--glass-border)",
            backgroundColor: "var(--bg-elevated)",
            color: "var(--text-muted)",
          }}
        >
          <span>Use ↑↓ to navigate · ↵ to run</span>
          <span className="font-mono">⌘K / Ctrl+K</span>
        </div>
      </div>
    </div>,
    document.body,
  );
}

"use client";

import { useEffect, useState } from "react";
import StockSearch from "@/components/StockSearch";
import type { PaperAccountSummary, ProfileResponse } from "@/lib/api";
import { applyTheme, getStoredTheme, type TradeAITheme } from "@/lib/theme";

export type WorkspaceTab =
  | "opportunities"
  | "decision"
  | "agents"
  | "evidence"
  | "backtest"
  | "chart"
  | "trading";

const NAV_ITEMS: { key: WorkspaceTab; label: string; icon: string }[] = [
  { key: "opportunities", label: "Opportunities", icon: "M13 10V3L4 14h7v7l9-11h-7z" },
  { key: "decision", label: "Command Center", icon: "M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" },
  { key: "agents", label: "AI Agents", icon: "M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" },
  { key: "evidence", label: "Filings & Copilot", icon: "M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z" },
  { key: "backtest", label: "Backtester", icon: "M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" },
  { key: "chart", label: "Price Chart", icon: "M7 12l3-3 3 3 4-4M8 21l4-4 4 4M3 4h18M4 4h16v12a1 1 0 01-1 1H5a1 1 0 01-1-1V4z" },
  { key: "trading", label: "Paper Portfolio", icon: "M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" },
];

export default function Sidebar({
  health,
  profile,
  activeTab,
  onSelectTab,
  watchlist,
  selectedSymbol,
  onSelectSymbol,
  onRemoveWatchlist,
  agentBadge,
  evidenceCount,
  paperAccount,
  openPositionsCount,
  onLogout,
}: {
  health: "checking" | "online" | "offline";
  profile: ProfileResponse | null;
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  watchlist: string[];
  selectedSymbol: string;
  onSelectSymbol: (symbol: string) => void;
  onRemoveWatchlist: (symbol: string) => void;
  agentBadge: string | null;
  evidenceCount: number | null;
  paperAccount: PaperAccountSummary | null;
  openPositionsCount: number;
  onLogout: () => void;
}) {
  const [theme, setTheme] = useState<TradeAITheme>("dark");
  const email = typeof profile?.email === "string" ? profile.email : "Trader";

  useEffect(() => {
    setTheme(getStoredTheme());
  }, []);

  const toggleTheme = () => {
    const next: TradeAITheme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };

  return (
    <aside
      className="flex w-full shrink-0 flex-col border-b lg:sticky lg:top-0 lg:h-screen lg:w-[224px] lg:border-b-0 lg:border-r"
      style={{
        backgroundColor: "var(--bg-surface)",
        borderColor: "var(--border-subtle)",
      }}
    >
      {/* Brand + Theme Toggle */}
      <div
        className="flex items-center justify-between border-b px-4 py-3.5"
        style={{ borderColor: "var(--border-subtle)" }}
      >
        <div className="flex items-center gap-2">
          <div
            className="flex h-7 w-7 items-center justify-center rounded-md text-xs font-bold"
            style={{ backgroundColor: "var(--accent)", color: "var(--accent-ink)" }}
          >
            TA
          </div>
          <span className="font-editorial text-lg font-semibold tracking-tight">
            TradeAI
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Switch to Cream Light Mode" : "Switch to Espresso Dark Mode"}
            className="flex h-7 w-7 items-center justify-center rounded-md border transition"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-subtle)",
              color: "var(--text-secondary)",
            }}
          >
            {theme === "dark" ? (
              <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v2.25m6.364.386l-1.591 1.591M21 12h-2.25m-.386 6.364l-1.591-1.591M12 18.75V21m-4.773-4.227l-1.591 1.591M5.25 12H3m4.227-4.773L5.636 5.636M15.75 12a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0z" />
              </svg>
            ) : (
              <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21.752 15.002A9.718 9.718 0 0118 15.75c-5.385 0-9.75-4.365-9.75-9.75 0-1.33.266-2.597.748-3.752A9.753 9.753 0 003 11.25C3 16.635 7.365 21 12.75 21a9.753 9.753 0 009.002-5.998z" />
              </svg>
            )}
          </button>
          <span
            className="h-2 w-2 rounded-full"
            title={health === "online" ? "API Online" : "API Offline"}
            style={{
              backgroundColor:
                health === "online"
                  ? "var(--positive)"
                  : health === "offline"
                    ? "var(--negative)"
                    : "var(--caution)",
            }}
          />
        </div>
      </div>

      {/* Stock Search */}
      <div
        className="border-b px-3 py-2.5"
        style={{ borderColor: "var(--border-subtle)" }}
      >
        <StockSearch onSelect={onSelectSymbol} />
      </div>

      {/* Navigation */}
      <nav className="space-y-0.5 px-2.5 py-2.5" aria-label="Workspace navigation">
        {NAV_ITEMS.map((item) => {
          const active = activeTab === item.key;
          const badge =
            item.key === "agents" && agentBadge
              ? agentBadge
              : item.key === "evidence" && evidenceCount != null
                ? String(evidenceCount)
                : item.key === "trading" && openPositionsCount > 0
                  ? String(openPositionsCount)
                  : null;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => onSelectTab(item.key)}
              className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-xs font-medium transition"
              style={{
                backgroundColor: active ? "var(--accent-soft)" : "transparent",
                color: active ? "var(--text-primary)" : "var(--text-secondary)",
              }}
            >
              <span className="flex items-center gap-2.5">
                <svg
                  className="h-4 w-4 shrink-0"
                  style={{ color: active ? "var(--accent)" : "var(--text-muted)" }}
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  strokeWidth={1.75}
                >
                  <path strokeLinecap="round" strokeLinejoin="round" d={item.icon} />
                </svg>
                <span>{item.label}</span>
              </span>
              {badge && (
                <span
                  className="rounded px-1.5 py-0.5 font-mono text-[11px] font-medium"
                  style={{
                    backgroundColor: "var(--bg-elevated)",
                    color: active ? "var(--accent)" : "var(--text-secondary)",
                  }}
                >
                  {badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Watchlist */}
      <div
        className="flex-1 overflow-y-auto border-t px-3 py-3"
        style={{ borderColor: "var(--border-subtle)" }}
      >
        <div
          className="px-2 pb-1.5 text-xs font-medium"
          style={{ color: "var(--text-muted)" }}
        >
          Watchlist ({watchlist.length})
        </div>
        <div className="space-y-0.5">
          {watchlist.map((sym) => {
            const active = sym === selectedSymbol;
            return (
              <div
                key={sym}
                className="group flex items-center justify-between rounded-md px-2 py-1.5 text-xs transition"
                style={{
                  backgroundColor: active ? "var(--bg-elevated)" : "transparent",
                  color: active ? "var(--text-primary)" : "var(--text-secondary)",
                  fontWeight: active ? 600 : 400,
                }}
              >
                <button
                  type="button"
                  onClick={() => onSelectSymbol(sym)}
                  className="flex flex-1 items-center gap-2 text-left"
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{
                      backgroundColor: active ? "var(--accent)" : "var(--border-strong)",
                    }}
                  />
                  <span className="truncate font-mono text-xs">{sym}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onRemoveWatchlist(sym)}
                  aria-label={`Remove ${sym}`}
                  className="opacity-0 transition group-hover:opacity-100"
                  style={{ color: "var(--text-muted)" }}
                >
                  <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
            );
          })}
        </div>
      </div>

      {/* Paper Equity + Sign out */}
      <div
        className="border-t px-3.5 py-3 space-y-2.5"
        style={{ borderColor: "var(--border-subtle)" }}
      >
        <button
          type="button"
          onClick={() => onSelectTab("trading")}
          className="w-full text-left transition hover:opacity-90"
        >
          <div
            className="flex items-center justify-between text-xs"
            style={{ color: "var(--text-secondary)" }}
          >
            <span>Paper Equity</span>
            <span
              className="font-mono font-medium tr-tabular"
              style={{
                color:
                  (paperAccount?.total_pnl ?? 0) >= 0
                    ? "var(--positive-ink)"
                    : "var(--negative-ink)",
              }}
            >
              {paperAccount
                ? `${paperAccount.total_pnl_pct >= 0 ? "+" : ""}${paperAccount.total_pnl_pct}%`
                : "0.0%"}
            </span>
          </div>
          <div className="mt-0.5 font-mono text-sm font-semibold tr-tabular">
            {paperAccount
              ? `₹${paperAccount.total_equity.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
              : "₹10,00,000"}
          </div>
        </button>

        <div
          className="flex items-center justify-between border-t pt-2 text-xs"
          style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
        >
          <span className="truncate max-w-[125px]">{email}</span>
          <button
            type="button"
            onClick={onLogout}
            className="font-medium hover:underline"
            style={{ color: "var(--text-secondary)" }}
          >
            Sign out
          </button>
        </div>
      </div>
    </aside>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import StockSearch from "@/components/StockSearch";
import TradeAILogo from "@/components/TradeAILogo";
import type { PaperAccountSummary, ProfileResponse } from "@/lib/api";
import { getTheme, setTheme, type ThemeMode } from "@/lib/theme";
import type { UIMode } from "@/lib/uiMode";
import type { WatchlistGroup } from "@/lib/useWatchlist";

export type WorkspaceTab =
  | "opportunities"
  | "decision"
  | "agents"
  | "evidence"
  | "compare"
  | "backtest"
  | "algo"
  | "quant"
  | "chart"
  | "trading"
  | "mlops"
  | "settings";

const NAV_ITEMS: {
  key: WorkspaceTab;
  label: string;
  consumerLabel: string;
  group: "Discover" | "Research" | "Execution" | "Quant & Dev";
  devOnly?: boolean;
  icon: string;
}[] = [
  { key: "opportunities", label: "Opportunities", consumerLabel: "Opportunities", group: "Discover", icon: "M13 10V3L4 14h7v7l9-11h-7z" },
  { key: "decision", label: "Command Center", consumerLabel: "Trade Plan", group: "Research", icon: "M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" },
  { key: "evidence", label: "Filings & Copilot", consumerLabel: "News & Filings", group: "Research", icon: "M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z" },
  { key: "compare", label: "Compare Stocks", consumerLabel: "Compare Stocks", group: "Research", icon: "M9 17V7m0 10a2 2 0 01-2 2H5a2 2 0 01-2-2V7a2 2 0 012-2h2a2 2 0 012 2m0 10a2 2 0 002 2h2a2 2 0 002-2M9 7a2 2 0 012-2h2a2 2 0 012 2m0 10V7m0 10a2 2 0 002 2h2a2 2 0 002-2V7a2 2 0 00-2-2h-2a2 2 0 00-2 2" },
  { key: "chart", label: "Price Chart", consumerLabel: "Price Chart", group: "Research", icon: "M7 12l3-3 3 3 4-4M8 21l4-4 4 4M3 4h18M4 4h16v12a1 1 0 01-1 1H5a1 1 0 01-1-1V4z" },
  { key: "backtest", label: "Backtester", consumerLabel: "Strategy Tester", group: "Execution", icon: "M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" },
  { key: "algo", label: "Algo Bots", consumerLabel: "Algo Bots", group: "Execution", icon: "M13 10V3L4 14h7v7l9-11h-7zM4 4h6M4 20h16" },
  { key: "trading", label: "Paper Portfolio", consumerLabel: "Paper Portfolio", group: "Execution", icon: "M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z" },
  { key: "settings", label: "Settings", consumerLabel: "Settings", group: "Execution", icon: "M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z M15 12a3 3 0 11-6 0 3 3 0 016 0z" },
  { key: "agents", label: "AI Agents", consumerLabel: "AI Research", group: "Quant & Dev", devOnly: true, icon: "M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" },
  { key: "quant", label: "Quant Lab", consumerLabel: "Quant Lab", group: "Quant & Dev", devOnly: true, icon: "M4 7h4m-2-2v4m8-2h6M4 17l4-4m0 4l-4-4m10 1h6m-6 3h6" },
  { key: "mlops", label: "Model Lab", consumerLabel: "Model Lab", group: "Quant & Dev", devOnly: true, icon: "M19.428 15.428a2 2 0 00-1.022-.547l-2.387-.477a6 6 0 00-3.86.517l-.318.158a6 6 0 01-3.86.517L6.05 15.21a2 2 0 00-1.806.547M8 4h8l-1 1v5.172a2 2 0 00.586 1.414l5 5c1.26 1.26.367 3.414-1.415 3.414H4.828c-1.782 0-2.674-2.154-1.414-3.414l5-5A2 2 0 009 10.172V5L8 4z" },
];

export default function Sidebar({
  health,
  profile,
  activeTab,
  onSelectTab,
  watchlist,
  watchlists,
  activeWatchlistId,
  onSelectWatchlist,
  onCreateWatchlist,
  onRenameWatchlist,
  onDeleteWatchlist,
  selectedSymbol,
  onSelectSymbol,
  onRemoveWatchlist,
  agentBadge,
  evidenceCount,
  paperAccount,
  openPositionsCount,
  uiMode,
  onUiModeChange,
  devUnlocked = false,
  onLogout,
  onOpenCommandPalette,
}: {
  health: "checking" | "online" | "offline";
  profile: ProfileResponse | null;
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  watchlist: string[];
  watchlists: WatchlistGroup[];
  activeWatchlistId: string;
  onSelectWatchlist: (id: string) => void;
  onCreateWatchlist: (name: string) => void;
  onRenameWatchlist: (id: string, name: string) => void;
  onDeleteWatchlist: (id: string) => void;
  selectedSymbol: string;
  onSelectSymbol: (symbol: string) => void;
  onRemoveWatchlist: (symbol: string) => void;
  agentBadge: string | null;
  evidenceCount: number | null;
  paperAccount: PaperAccountSummary | null;
  openPositionsCount: number;
  uiMode: UIMode;
  onUiModeChange: (mode: UIMode) => void;
  devUnlocked?: boolean;
  onLogout: () => void;
  onOpenCommandPalette?: () => void;
}) {
  const [theme, setThemeState] = useState<ThemeMode>("dark");
  const [wlMenuOpen, setWlMenuOpen] = useState(false);
  const [wlDraftMode, setWlDraftMode] = useState<"none" | "create" | "rename">("none");
  const [wlDraftName, setWlDraftName] = useState("");
  const [confirmDeleteWl, setConfirmDeleteWl] = useState<WatchlistGroup | null>(null);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [moreSheetOpen, setMoreSheetOpen] = useState(false);
  const wlMenuRef = useRef<HTMLDivElement | null>(null);
  const email = typeof profile?.email === "string" ? profile.email : "Trader";
  const currentWl = watchlists.find((w) => w.id === activeWatchlistId) ?? watchlists[0];

  useEffect(() => {
    setThemeState(getTheme());
  }, []);

  useEffect(() => {
    if (!wlMenuOpen && !confirmDeleteWl && !mobileDrawerOpen && !moreSheetOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (wlMenuOpen && wlMenuRef.current && !wlMenuRef.current.contains(e.target as Node)) {
        setWlMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setWlMenuOpen(false);
        setConfirmDeleteWl(null);
        setMobileDrawerOpen(false);
        setMoreSheetOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [wlMenuOpen, confirmDeleteWl, mobileDrawerOpen, moreSheetOpen]);

  const handleToggleTheme = () => {
    const next: ThemeMode = theme === "dark" ? "light" : "dark";
    setTheme(next);
    setThemeState(next);
  };

  const visibleNavItems = NAV_ITEMS.filter((item) => uiMode === "dev" || !item.devOnly);
  const primaryMobileTabs: { key: WorkspaceTab; shortLabel: string; icon: string }[] = [
    { key: "opportunities", shortLabel: "Discover", icon: "M13 10V3L4 14h7v7l9-11h-7z" },
    { key: "decision", shortLabel: "Plan", icon: "M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" },
    { key: "chart", shortLabel: "Chart", icon: "M7 12l3-3 3 3 4-4M8 21l4-4 4 4M3 4h18M4 4h16v12a1 1 0 01-1 1H5a1 1 0 01-1-1V4z" },
    { key: "algo", shortLabel: "Algo", icon: "M13 10V3L4 14h7v7l9-11h-7zM4 4h6M4 20h16" },
  ];
  const secondaryMobileItems = visibleNavItems.filter(
    (item) => !primaryMobileTabs.some((p) => p.key === item.key),
  );
  const isMoreTabActive = secondaryMobileItems.some((item) => item.key === activeTab);

  const handleNavPick = (tab: WorkspaceTab) => {
    onSelectTab(tab);
    setMobileDrawerOpen(false);
    setMoreSheetOpen(false);
  };

  return (
    <>
      {/* Mobile & Tablet Sticky App Header (<1024px) - replaces stacked desktop sidebar */}
      <div
        className="tr-safe-top sticky top-0 z-40 flex h-14 w-full items-center justify-between gap-2 border-b px-3 backdrop-blur-2xl sm:px-4 lg:hidden"
        style={{
          background: "var(--glass-bg)",
          borderColor: "var(--glass-border)",
        }}
      >
        <div className="flex min-w-0 items-center gap-2">
          <button
            type="button"
            onClick={() => setMobileDrawerOpen(true)}
            aria-label="Open navigation and watchlists"
            className="tr-press flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
              color: "var(--text-primary)",
            }}
          >
            <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.85}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5M3.75 17.25h16.5" />
            </svg>
          </button>
          <TradeAILogo size={28} className="shrink-0" />
          <span className="text-[15px] font-bold tracking-tight">TradeAI</span>
          <button
            type="button"
            onClick={() => onOpenCommandPalette?.()}
            className="tr-press ml-1 hidden max-w-[120px] truncate rounded-lg border px-2 py-1 font-mono text-[11px] font-semibold xs:inline-block sm:inline-block"
            style={{
              backgroundColor: "var(--accent-soft)",
              borderColor: "var(--accent-ring)",
              color: "var(--accent-primary)",
            }}
          >
            {selectedSymbol}
          </button>
        </div>

        {/* Tablet Quick Workspace Pills (768px - 1023px): all workspaces reachable in swipe strip */}
        <div className="tr-no-scrollbar hidden min-w-0 flex-1 items-center gap-1 overflow-x-auto px-2 md:flex">
          {visibleNavItems.map((item) => {
            const active = activeTab === item.key;
            const label = uiMode === "consumer" ? item.consumerLabel : item.label;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => handleNavPick(item.key)}
                className="tr-press shrink-0 rounded-lg border px-2 py-1.5 text-[11.5px] font-semibold"
                style={{
                  backgroundColor: active ? "var(--accent-soft)" : "transparent",
                  borderColor: active ? "var(--accent-ring)" : "transparent",
                  color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {label}
              </button>
            );
          })}
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {onOpenCommandPalette && (
            <button
              type="button"
              onClick={onOpenCommandPalette}
              aria-label="Search stocks or commands"
              className="tr-press flex h-10 w-10 items-center justify-center rounded-xl border"
              style={{
                backgroundColor: "var(--glass-tile)",
                borderColor: "var(--glass-border)",
                color: "var(--text-secondary)",
              }}
            >
              <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-4.35-4.35m0 0A7.5 7.5 0 104.5 4.5a7.5 7.5 0 0012.15 12.15z" />
              </svg>
            </button>
          )}
          <button
            type="button"
            onClick={handleToggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="tr-press flex h-10 w-10 items-center justify-center rounded-xl border"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
              color: "var(--text-secondary)",
            }}
          >
            {theme === "dark" ? (
              <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v2.25m6.364.386l-1.591 1.591M21 12h-2.25m-.386 6.364l-1.591-1.591M12 18.75V21m-4.773-4.227l-1.591 1.591M5.25 12H3m4.227-4.773L5.636 5.636M15.75 12a3.75 3.75 0 11-7.5 0 3.75 3.75 0 017.5 0z" />
              </svg>
            ) : (
              <svg className="h-4 w-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21.752 15.002A9.718 9.718 0 0118 15.75c-5.385 0-9.75-4.365-9.75-9.75 0-1.33.266-2.597.748-3.752A9.753 9.753 0 003 11.25C3 16.635 7.365 21 12.75 21a9.753 9.753 0 009.002-5.998z" />
              </svg>
            )}
          </button>
          <span
            className="h-2.5 w-2.5 rounded-full"
            title={health === "online" ? "API Online" : "API Offline"}
            style={{
              backgroundColor:
                health === "online"
                  ? "var(--bullish)"
                  : health === "offline"
                    ? "var(--bearish)"
                    : "var(--cautious)",
            }}
          />
        </div>
      </div>

      {/* Mobile Native Bottom Tab Bar (<768px) */}
      <nav
        aria-label="Mobile navigation"
        className="tr-safe-bottom fixed inset-x-0 bottom-0 z-50 grid grid-cols-5 border-t px-1 pt-1.5 backdrop-blur-2xl md:hidden"
        style={{
          background: "var(--glass-bg-solid)",
          borderColor: "var(--glass-border)",
          boxShadow: "0 -10px 30px rgba(0, 0, 0, 0.22)",
        }}
      >
        {primaryMobileTabs.map((tab) => {
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => handleNavPick(tab.key)}
              className="tr-press flex min-h-[48px] flex-col items-center justify-center gap-0.5 rounded-xl py-1 text-[10.5px] font-semibold"
              style={{
                color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                backgroundColor: active ? "var(--accent-soft)" : "transparent",
              }}
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={active ? 2.1 : 1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d={tab.icon} />
              </svg>
              <span>{tab.shortLabel}</span>
            </button>
          );
        })}
        <button
          type="button"
          onClick={() => setMoreSheetOpen((o) => !o)}
          className="tr-press flex min-h-[48px] flex-col items-center justify-center gap-0.5 rounded-xl py-1 text-[10.5px] font-semibold"
          style={{
            color: isMoreTabActive || moreSheetOpen ? "var(--accent-primary)" : "var(--text-secondary)",
            backgroundColor: isMoreTabActive || moreSheetOpen ? "var(--accent-soft)" : "transparent",
          }}
        >
          <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.85}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h10" />
          </svg>
          <span>More</span>
        </button>
      </nav>

      {/* Mobile "More" Bottom Sheet (<768px) */}
      {moreSheetOpen &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed inset-0 z-[9975] flex items-end bg-black/55 backdrop-blur-sm md:hidden"
            role="dialog"
            aria-modal="true"
            aria-label="More workspaces"
            onClick={() => setMoreSheetOpen(false)}
          >
            <div
              onClick={(e) => e.stopPropagation()}
              className="tr-fade-in tr-safe-bottom w-full rounded-t-2xl border-t p-4 space-y-3"
              style={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--border-strong)",
                boxShadow: "0 -18px 48px rgba(0, 0, 0, 0.45)",
              }}
            >
              <div className="mx-auto h-1 w-10 rounded-full" style={{ backgroundColor: "var(--border-strong)" }} />
              <div className="flex items-center justify-between gap-2">
                <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  Workspaces &amp; Tools
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      setMoreSheetOpen(false);
                      setMobileDrawerOpen(true);
                    }}
                    className="min-h-[36px] px-1 text-xs font-semibold"
                    style={{ color: "var(--accent-primary)" }}
                  >
                    Watchlists &amp; Account &rarr;
                  </button>
                  <button
                    type="button"
                    onClick={() => setMoreSheetOpen(false)}
                    aria-label="Close workspaces sheet"
                    className="tr-btn-secondary flex h-9 w-9 items-center justify-center text-base"
                  >
                    ×
                  </button>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {secondaryMobileItems.map((item) => {
                  const active = activeTab === item.key;
                  const label = uiMode === "consumer" ? item.consumerLabel : item.label;
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => handleNavPick(item.key)}
                      className="tr-press flex min-h-[48px] items-center gap-2.5 rounded-xl border px-3 py-2.5 text-left text-xs font-semibold"
                      style={{
                        backgroundColor: active ? "var(--accent-soft)" : "var(--glass-tile)",
                        borderColor: active ? "var(--accent-primary)" : "var(--glass-border)",
                        color: active ? "var(--accent-primary)" : "var(--text-primary)",
                      }}
                    >
                      <svg className="h-4 w-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
                        <path strokeLinecap="round" strokeLinejoin="round" d={item.icon} />
                      </svg>
                      <span className="truncate">{label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>,
          document.body,
        )}

      {/* Mobile & Tablet Slide-Over Drawer (Watchlists, Full Nav, Paper Equity, Mode Switch) */}
      {mobileDrawerOpen &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            className="fixed inset-0 z-[9980] flex bg-black/55 backdrop-blur-sm lg:hidden"
            role="dialog"
            aria-modal="true"
            aria-label="Workspace menu"
            onClick={() => setMobileDrawerOpen(false)}
          >
            <div
              onClick={(e) => e.stopPropagation()}
              className="tr-fade-in flex h-full w-[86vw] max-w-[320px] flex-col border-r"
              style={{
                backgroundColor: "var(--bg-surface)",
                borderColor: "var(--border-strong)",
                boxShadow: "24px 0 64px rgba(0, 0, 0, 0.55)",
              }}
            >
              <div className="flex items-center justify-between border-b px-4 py-3.5" style={{ borderColor: "var(--glass-border)" }}>
                <div className="flex items-center gap-2.5">
                  <TradeAILogo size={30} className="shrink-0" />
                  <span className="text-[16px] font-bold tracking-tight">TradeAI</span>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileDrawerOpen(false)}
                  aria-label="Close menu"
                  className="tr-btn-secondary flex h-9 w-9 items-center justify-center text-lg"
                >
                  ×
                </button>
              </div>

              <div className="border-b px-3 py-2.5" style={{ borderColor: "var(--glass-border)" }}>
                <StockSearch
                  onSelect={(sym) => {
                    onSelectSymbol(sym);
                    setMobileDrawerOpen(false);
                  }}
                />
              </div>

              <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2.5 py-2.5 space-y-3">
                <div className="space-y-0.5">
                  {visibleNavItems.map((item) => {
                    const active = activeTab === item.key;
                    const displayLabel = uiMode === "consumer" ? item.consumerLabel : item.label;
                    return (
                      <button
                        key={item.key}
                        type="button"
                        onClick={() => handleNavPick(item.key)}
                        className="tr-press flex min-h-[42px] w-full items-center gap-2.5 rounded-xl border px-3 py-2 text-left text-[13.5px] font-medium"
                        style={{
                          backgroundColor: active ? "var(--accent-soft)" : "transparent",
                          borderColor: active ? "var(--accent-ring)" : "transparent",
                          color: active ? "var(--accent-primary)" : "var(--text-primary)",
                        }}
                      >
                        <svg className="h-4 w-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.75}>
                          <path strokeLinecap="round" strokeLinejoin="round" d={item.icon} />
                        </svg>
                        <span>{displayLabel}</span>
                      </button>
                    );
                  })}
                </div>

                <div className="border-t pt-3 px-1 space-y-2" style={{ borderColor: "var(--glass-border)" }}>
                  <div className="flex items-center justify-between">
                    <span className="tr-micro-label">{currentWl?.name ?? "Watchlist"} ({watchlist.length})</span>
                    {watchlists.length > 1 && (
                      <select
                        aria-label="Switch watchlist"
                        value={activeWatchlistId}
                        onChange={(e) => onSelectWatchlist(e.target.value)}
                        className="tr-input rounded-lg px-2 py-1 text-xs"
                      >
                        {watchlists.map((w) => (
                          <option key={w.id} value={w.id}>{w.name}</option>
                        ))}
                      </select>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {watchlist.map((sym) => {
                      const active = sym === selectedSymbol;
                      return (
                        <button
                          key={sym}
                          type="button"
                          onClick={() => {
                            onSelectSymbol(sym);
                            setMobileDrawerOpen(false);
                          }}
                          className="tr-press rounded-lg border px-2.5 py-1.5 font-mono text-xs font-semibold"
                          style={{
                            backgroundColor: active ? "var(--accent-soft)" : "var(--glass-tile)",
                            borderColor: active ? "var(--accent-primary)" : "var(--glass-border)",
                            color: active ? "var(--accent-primary)" : "var(--text-primary)",
                          }}
                        >
                          {sym}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              <div className="tr-safe-bottom shrink-0 border-t px-3.5 py-3 space-y-2.5" style={{ borderColor: "var(--glass-border)" }}>
                <button
                  type="button"
                  onClick={() => handleNavPick("trading")}
                  className="tr-glass-tile flex w-full items-center justify-between px-3 py-2.5 text-left"
                >
                  <div>
                    <div className="tr-micro-label">Paper Equity</div>
                    <div className="font-mono text-sm font-semibold tr-tabular">
                      {paperAccount ? `₹${paperAccount.total_equity.toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : "₹10,00,000"}
                    </div>
                  </div>
                  <span
                    className="font-mono text-xs font-semibold tr-tabular"
                    style={{ color: (paperAccount?.total_pnl ?? 0) >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}
                  >
                    {paperAccount ? `${paperAccount.total_pnl_pct >= 0 ? "+" : ""}${paperAccount.total_pnl_pct}%` : "0.0%"}
                  </span>
                </button>
                {devUnlocked && (
                  <div className="grid grid-cols-2 rounded-xl border p-0.5 text-xs font-semibold" style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}>
                    {(["consumer", "dev"] as const).map((m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => onUiModeChange(m)}
                        className="tr-press min-h-[36px] rounded-lg text-center"
                        style={{
                          backgroundColor: uiMode === m ? "var(--accent-soft)" : "transparent",
                          color: uiMode === m ? "var(--accent-primary)" : "var(--text-secondary)",
                        }}
                      >
                        {m === "consumer" ? "Investor" : "Developer"}
                      </button>
                    ))}
                  </div>
                )}
                <div className="flex items-center justify-between px-1 text-xs" style={{ color: "var(--text-secondary)" }}>
                  <span className="truncate max-w-[180px]">
                    {typeof profile?.full_name === "string" && profile.full_name ? profile.full_name : email}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setMobileDrawerOpen(false);
                      onLogout();
                    }}
                    className="font-semibold hover:underline"
                  >
                    Sign out
                  </button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}

      {/* Desktop Persistent Sidebar (>=1024px) */}
      <aside
        className="relative z-40 hidden w-full shrink-0 flex-col border-b backdrop-blur-2xl lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-[244px] lg:border-b-0 lg:border-r"
        style={{
          background: "var(--glass-bg)",
          borderColor: "var(--glass-border)",
        }}
      >
      {/* Brand + Theme Toggle */}
      <div
        className="flex items-center justify-between border-b px-4 py-3.5"
        style={{ borderColor: "var(--glass-border)" }}
      >
        <div className="flex items-center gap-2.5">
          <TradeAILogo size={34} className="shrink-0" />
          <span className="text-[17px] font-bold tracking-tight">TradeAI</span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleToggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Switch to Frosted Quartz Light" : "Switch to Obsidian Dark"}
            className="tr-press flex h-7 w-7 items-center justify-center rounded-lg border"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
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
                  ? "var(--bullish)"
                  : health === "offline"
                    ? "var(--bearish)"
                    : "var(--cautious)",
            }}
          />
        </div>
      </div>

      {/* Stock Search + Universal ⌘K Command Trigger */}
      <div
        className="space-y-2 border-b px-3 py-2.5"
        style={{ borderColor: "var(--glass-border)" }}
      >
        <StockSearch onSelect={onSelectSymbol} />
        {onOpenCommandPalette && (
          <button
            type="button"
            data-tour="sidebar-search"
            onClick={onOpenCommandPalette}
            className="tr-press flex w-full items-center justify-between rounded-lg border px-2.5 py-1.5 text-[11.5px] font-medium hover:border-[var(--border-strong)]"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
              color: "var(--text-secondary)",
            }}
          >
            <span className="flex items-center gap-1.5">
              <span style={{ color: "var(--accent-primary)" }}>✦</span>
              <span>Quick Commands</span>
            </span>
            <kbd
              className="rounded border px-1.5 py-0.5 font-mono text-[10px]"
              style={{
                borderColor: "var(--glass-border)",
                backgroundColor: "var(--bg-canvas)",
                color: "var(--text-muted)",
              }}
            >
              ⌘K
            </kbd>
          </button>
        )}
      </div>

      {/* Grouped Calm Editorial Navigation + Watchlists share scrollable region so Dev mode never clips */}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
      <nav className="space-y-0.5 px-2.5 py-2" aria-label="Workspace navigation">
        {(() => {
          const visibleItems = NAV_ITEMS.filter((item) => uiMode === "dev" || !item.devOnly);
          return visibleItems.map((item, idx) => {
            const prevGroup = idx > 0 ? visibleItems[idx - 1].group : null;
            const showGroupHeader = item.group !== prevGroup;
            const active = activeTab === item.key;
            const badge =
              item.key === "agents" && agentBadge
                ? agentBadge
                : item.key === "evidence" && evidenceCount != null && evidenceCount > 0
                  ? String(evidenceCount)
                  : item.key === "trading" && openPositionsCount > 0
                    ? String(openPositionsCount)
                    : null;
            const displayLabel = uiMode === "consumer" ? item.consumerLabel : item.label;
            return (
              <div key={item.key}>
                {showGroupHeader && (
                  <div
                    className={`px-3 text-[10px] font-semibold uppercase tracking-[0.09em] ${
                      idx > 0 ? "mt-2.5 mb-1" : "mb-1"
                    }`}
                    style={{ color: "var(--text-muted)" }}
                  >
                    {item.group}
                  </div>
                )}
                <button
                  type="button"
                  data-tour={`tab-${item.key}`}
                  onClick={() => onSelectTab(item.key)}
                  className={`tr-press flex w-full items-center justify-between rounded-xl border px-3 py-1.5 text-[13px] font-medium ${
                    active ? "tr-nav-active" : "border-transparent hover:border-[var(--glass-border)]"
                  }`}
                  style={
                    active
                      ? undefined
                      : {
                          backgroundColor: "transparent",
                          color: "var(--text-secondary)",
                        }
                  }
                >
                  <span className="flex items-center gap-2.5">
                    <svg
                      className="h-4 w-4 shrink-0"
                      style={{ color: active ? "var(--accent-primary)" : "var(--text-muted)" }}
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                      strokeWidth={1.75}
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" d={item.icon} />
                    </svg>
                    <span>{displayLabel}</span>
                  </span>
                  {badge && (
                    <span
                      className="rounded-md px-1.5 py-0.5 font-mono text-[11px] font-semibold tr-tabular"
                      style={{
                        backgroundColor: "var(--glass-tile)",
                        color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {badge}
                    </span>
                  )}
                </button>
              </div>
            );
          });
        })()}
      </nav>

      {/* Multiple Named Watchlists */}
      <div
        className="border-t px-3 py-2.5"
        style={{ borderColor: "var(--glass-border)" }}
      >
        {/* Custom Glass Watchlist Dropdown */}
        <div ref={wlMenuRef} data-tour="sidebar-watchlist" className="relative pb-2">
          <button
            type="button"
            onClick={() => setWlMenuOpen((o) => !o)}
            className="tr-input tr-press flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-xs font-semibold"
          >
            <span className="truncate">
              {currentWl?.name ?? "Watchlist"} ({currentWl?.symbols.length ?? 0})
            </span>
            <svg
              className={`h-3.5 w-3.5 shrink-0 transition-transform duration-200 ${wlMenuOpen ? "rotate-180" : ""}`}
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              style={{ color: "var(--text-secondary)" }}
            >
              <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
            </svg>
          </button>

          {wlMenuOpen && (
            <div
              className="tr-fade-in absolute left-0 right-0 z-[70] mt-1.5 overflow-hidden rounded-xl border p-1"
              style={{
                backgroundColor: "var(--bg-canvas)",
                borderColor: "var(--border-strong)",
                boxShadow: "var(--glass-shadow)",
              }}
            >
              {watchlists.map((w) => {
                const active = w.id === activeWatchlistId;
                return (
                  <button
                    key={w.id}
                    type="button"
                    onClick={() => {
                      onSelectWatchlist(w.id);
                      setWlMenuOpen(false);
                    }}
                    className="tr-press flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs font-medium"
                    style={{
                      backgroundColor: active ? "var(--accent-soft)" : "transparent",
                      color: active ? "var(--accent-primary)" : "var(--text-primary)",
                    }}
                  >
                    <span className="truncate">{w.name}</span>
                    <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                      {w.symbols.length}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Proper Labeled Action Buttons */}
        <div className="grid grid-cols-3 gap-1 pb-2.5">
          <button
            type="button"
            onClick={() => {
              setWlDraftName("");
              setWlDraftMode((m) => (m === "create" ? "none" : "create"));
            }}
            className="tr-btn-secondary py-1 text-[11px]"
            style={{ color: "var(--accent-primary)" }}
          >
            + New
          </button>
          <button
            type="button"
            onClick={() => {
              setWlDraftName(currentWl?.name ?? "");
              setWlDraftMode((m) => (m === "rename" ? "none" : "rename"));
            }}
            className="tr-btn-secondary py-1 text-[11px]"
          >
            Rename
          </button>
          <button
            type="button"
            disabled={watchlists.length <= 1}
            onClick={() => {
              if (currentWl && watchlists.length > 1) {
                setConfirmDeleteWl(currentWl);
              }
            }}
            className="tr-btn-secondary py-1 text-[11px] disabled:opacity-35"
            style={{ color: "var(--negative-ink)" }}
          >
            Delete
          </button>
        </div>

        {/* Delete Confirmation Popup Modal (portalized to body to escape backdrop-blur containing block) */}
        {confirmDeleteWl &&
          typeof document !== "undefined" &&
          createPortal(
            <div
              className="fixed inset-0 z-[9995] flex items-center justify-center bg-black/60 px-4 backdrop-blur-sm"
              role="dialog"
              aria-modal="true"
              aria-label={`Delete ${confirmDeleteWl.name}`}
              onClick={() => setConfirmDeleteWl(null)}
            >
              <div
                className="tr-fade-in w-full max-w-sm rounded-2xl border p-5"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-strong)",
                  boxShadow: "var(--glass-shadow)",
                }}
                onClick={(e) => e.stopPropagation()}
              >
                <h3 className="text-[16px] font-semibold">
                  Delete &ldquo;{confirmDeleteWl.name}&rdquo;?
                </h3>
                <p className="mt-1.5 text-[13px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  This will permanently remove this watchlist and its {confirmDeleteWl.symbols.length} saved ticker(s).
                </p>
                <div className="mt-4 flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteWl(null)}
                    className="tr-btn-secondary px-3.5 py-1.5 text-xs"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      onDeleteWatchlist(confirmDeleteWl.id);
                      setConfirmDeleteWl(null);
                    }}
                    className="tr-press rounded-xl px-3.5 py-1.5 text-xs font-semibold"
                    style={{
                      backgroundColor: "var(--bearish)",
                      color: "#ffffff",
                    }}
                  >
                    Yes, Delete
                  </button>
                </div>
              </div>
            </div>,
            document.body,
          )}

        {wlDraftMode !== "none" && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!wlDraftName.trim()) return;
              if (wlDraftMode === "create") {
                onCreateWatchlist(wlDraftName);
              } else {
                onRenameWatchlist(activeWatchlistId, wlDraftName);
              }
              setWlDraftMode("none");
              setWlDraftName("");
            }}
            className="mb-2 flex gap-1"
          >
            <input
              type="text"
              autoFocus
              value={wlDraftName}
              onChange={(e) => setWlDraftName(e.target.value)}
              placeholder={wlDraftMode === "create" ? "Watchlist name…" : "New name…"}
              className="tr-input min-w-0 flex-1 px-2 py-1 text-xs"
            />
            <button type="submit" className="tr-btn-primary px-2 py-1 text-[11px]">
              Save
            </button>
          </form>
        )}
        <div className="space-y-0.5">
          {watchlist.map((sym) => {
            const active = sym === selectedSymbol;
            return (
              <div
                key={sym}
                className="group flex items-center justify-between rounded-lg px-2 py-1.5 text-[13px] transition"
                style={{
                  backgroundColor: active ? "var(--glass-tile)" : "transparent",
                  color: active ? "var(--text-primary)" : "var(--text-secondary)",
                  fontWeight: active ? 600 : 400,
                }}
              >
                <button
                  type="button"
                  onClick={() => onSelectSymbol(sym)}
                  className="tr-press flex flex-1 items-center gap-2 text-left"
                >
                  <span
                    className="h-1.5 w-1.5 rounded-full"
                    style={{
                      backgroundColor: active ? "var(--accent-primary)" : "var(--border-strong)",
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
      </div>

      {/* Paper Equity + Sign out with safe bottom spacing */}
      <div
        className="shrink-0 border-t px-3.5 pt-3 pb-4 space-y-2.5"
        style={{ borderColor: "var(--glass-border)" }}
      >
        <button
          type="button"
          onClick={() => onSelectTab("trading")}
          className="tr-glass-tile tr-glass-tile-interactive tr-press w-full p-3 text-left"
        >
          <div
            className="flex items-center justify-between text-[11px] font-semibold uppercase tracking-[0.06em]"
            style={{ color: "var(--text-secondary)" }}
          >
            <span>Paper Equity</span>
            <span
              className="font-mono font-semibold tr-tabular"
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
          <div className="mt-1 font-mono text-[15px] font-semibold tr-tabular">
            {paperAccount
              ? `₹${paperAccount.total_equity.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
              : "₹10,00,000"}
          </div>
        </button>

        {/* Consumer / Developer Mode Switch (only visible when Developer Access is unlocked in Settings) */}
        {devUnlocked && (
          <div
            className="grid grid-cols-2 rounded-xl border p-0.5 text-[11px] font-semibold"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
            }}
          >
            {(["consumer", "dev"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => onUiModeChange(m)}
                className="tr-press rounded-lg py-1 text-center transition-colors"
                style={{
                  backgroundColor: uiMode === m ? "var(--accent-soft)" : "transparent",
                  color: uiMode === m ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {m === "consumer" ? "Investor" : "Developer"}
              </button>
            ))}
          </div>
        )}

        <div
          className="flex items-center justify-between px-1 pt-1 text-xs"
          style={{ color: "var(--text-secondary)" }}
        >
          <span className="truncate max-w-[130px]">
            {typeof profile?.full_name === "string" && profile.full_name ? profile.full_name : email}
          </span>
          <button
            type="button"
            onClick={onLogout}
            className="tr-press font-medium hover:underline"
            style={{ color: "var(--text-secondary)" }}
          >
            Sign out
          </button>
        </div>
      </div>
      </aside>
    </>
  );
}

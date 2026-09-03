"use client";

import { useEffect, useState } from "react";
import StockSearch from "./StockSearch";
import type { ProfileResponse } from "@/lib/api";
import { applyTheme, getStoredTheme, type TraderAITheme } from "@/lib/theme";

function useMarketSessionEstimate() {
  const [isLikelyOpen, setIsLikelyOpen] = useState(false);

  useEffect(() => {
    function update() {
      const now = new Date();
      const ist = new Date(now.toLocaleString("en-US", { timeZone: "Asia/Kolkata" }));
      const day = ist.getDay();
      const minutes = ist.getHours() * 60 + ist.getMinutes();
      const withinHours = minutes >= 9 * 60 + 15 && minutes <= 15 * 60 + 30;
      setIsLikelyOpen(withinHours && day >= 1 && day <= 5);
    }

    update();
    const interval = window.setInterval(update, 60_000);
    return () => window.clearInterval(interval);
  }, []);

  return isLikelyOpen;
}

function ThemeGlyph({ theme }: { theme: TraderAITheme }) {
  return (
    <span className="relative flex h-7 w-7 items-center justify-center overflow-hidden">
      <svg
        width="15"
        height="15"
        viewBox="0 0 24 24"
        fill="none"
        className={`absolute transition-all duration-500 ease-out ${
          theme === "dark" ? "rotate-0 scale-100 opacity-100" : "rotate-90 scale-50 opacity-0"
        }`}
      >
        <path
          d="M20.5 14.8A8.5 8.5 0 0 1 9.2 3.5 8.5 8.5 0 1 0 20.5 14.8Z"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>

      <svg
        width="15"
        height="15"
        viewBox="0 0 24 24"
        fill="none"
        className={`absolute transition-all duration-500 ease-out ${
          theme === "light" ? "rotate-0 scale-100 opacity-100" : "-rotate-90 scale-50 opacity-0"
        }`}
      >
        <circle cx="12" cy="12" r="4" stroke="currentColor" strokeWidth="1.7" />
        <path
          d="M12 2V4M12 20V22M4.93 4.93L6.34 6.34M17.66 17.66L19.07 19.07M2 12H4M20 12H22M4.93 19.07L6.34 17.66M17.66 6.34L19.07 4.93"
          stroke="currentColor"
          strokeWidth="1.7"
          strokeLinecap="round"
        />
      </svg>
    </span>
  );
}

export default function TradingHeader({
  apiUrl,
  health,
  profile,
  onSelectSymbol,
  onLogout,
}: {
  apiUrl: string;
  health: "checking" | "online" | "offline";
  profile: ProfileResponse | null;
  onSelectSymbol: (symbol: string) => void;
  onLogout: () => void;
}) {
  const isLikelyOpen = useMarketSessionEstimate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [theme, setTheme] = useState<TraderAITheme>("dark");

  const profileLabel =
    (profile?.["email"] as string | undefined) ??
    (profile?.["username"] as string | undefined) ??
    "Account";

  useEffect(() => {
    const stored = getStoredTheme();
    setTheme(stored);
    document.documentElement.dataset.theme = stored;
  }, []);

  function toggleTheme() {
    const next: TraderAITheme = theme === "dark" ? "light" : "dark";
    setTheme(next);
    applyTheme(next);
  }

  const apiStatusClass =
    health === "online"
      ? "border-emerald-400/[0.12] bg-emerald-400/[0.035]"
      : health === "checking"
        ? "border-amber-400/[0.12] bg-amber-400/[0.035]"
        : "border-red-400/[0.12] bg-red-400/[0.035]";

  return (
    <header className="sticky top-0 z-30 border-b border-[var(--tr-border)] bg-[var(--tr-bg)]/90 backdrop-blur-xl">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[var(--tr-border-strong)] to-transparent" />

      <div className="mx-auto flex max-w-[1500px] flex-wrap items-center gap-2.5 px-3 py-2.5 sm:gap-3 sm:px-6 sm:py-3 lg:px-8">

        {/* Brand */}
        <div className="flex min-w-0 shrink-0 items-center gap-2.5 sm:gap-3">
          <div className="relative flex h-9 w-9 shrink-0 items-center justify-center sm:h-10 sm:w-10">
            <div className="absolute inset-0 rounded-xl bg-emerald-400/[0.07]" />
            <div className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-emerald-400/[0.18] bg-[var(--tr-panel)] sm:h-10 sm:w-10">
              <svg width="21" height="21" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M4 17L8 13L12 15L19 7" stroke="#34d399" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M16 7H19V10" stroke="#34d399" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
                <circle cx="8" cy="13" r="1.35" fill="#34d399" />
                <circle cx="12" cy="15" r="1.35" fill="#34d399" />
              </svg>
            </div>
          </div>

          <div className="hidden min-w-0 sm:block">
            <div className="flex items-center gap-2">
              <h1 className="text-[17px] font-semibold tracking-tight text-[var(--tr-text)]">TraderAI</h1>
              <span className="rounded-md border border-[var(--tr-border)] bg-[var(--tr-panel)] px-1.5 py-[3px] text-[8px] font-semibold tracking-[0.12em] text-[var(--tr-text-muted)]">
                DEV
              </span>
            </div>
            <p className="mt-0.5 text-[10px] text-[var(--tr-text-muted)]">AI-powered market intelligence</p>
          </div>
        </div>

        {/* Search */}
        <div className="order-last basis-full min-w-0 lg:order-none lg:basis-auto lg:mx-3 lg:flex-1 lg:max-w-2xl xl:mx-5">
          <StockSearch onSelect={onSelectSymbol} />
        </div>

        {/* Controls */}
        <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">

          {/* Connection */}
          <div className={`hidden h-9 items-center gap-2 rounded-lg border px-3 sm:flex ${apiStatusClass}`} title={apiUrl}>
            <span className="relative flex h-1.5 w-1.5">
              {health === "online" && <span className="absolute inset-0 animate-ping rounded-full bg-emerald-400/50" />}
              <span className={`relative h-1.5 w-1.5 rounded-full ${
                health === "online" ? "bg-emerald-400" : health === "checking" ? "bg-amber-400" : "bg-red-400"
              }`} />
            </span>
            <span className="text-[10px] font-medium text-[var(--tr-text-muted)]">
              {health === "online" ? "Market data online" : health === "checking" ? "Checking" : "Market data offline"}
            </span>
          </div>

          {/* NSE / BSE */}
          <div
            className={`hidden h-9 items-center gap-1.5 rounded-lg border px-2.5 md:flex ${
              isLikelyOpen
                ? "border-emerald-400/[0.12] bg-emerald-400/[0.035]"
                : "border-[var(--tr-border)] bg-[var(--tr-panel)]"
            }`}
            title="Estimated from a fixed 09:15–15:30 IST window — not confirmed by the exchange."
          >
            <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${
              isLikelyOpen ? "bg-emerald-400" : "bg-[var(--tr-text-subtle)]"
            }`} />
            <span className="text-[10px] font-medium text-[var(--tr-text-muted)]">NSE/BSE</span>
            <span className={`text-[9px] font-medium ${
              isLikelyOpen ? "text-emerald-400/80" : "text-[var(--tr-text-muted)]"
            }`}>
              {isLikelyOpen ? "OPEN" : "CLOSED"}
            </span>
          </div>

          {/* Theme */}
          <button
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            className="group relative flex h-9 w-9 items-center justify-center rounded-full border border-[var(--tr-border)] bg-[var(--tr-panel)] text-[var(--tr-text-muted)] transition-all duration-300 hover:border-emerald-400/20 hover:bg-emerald-400/[0.05] hover:text-emerald-300 focus:outline-none focus-visible:ring-1 focus-visible:ring-emerald-400/40"
          >
            <span className="absolute inset-[3px] rounded-full border border-transparent bg-emerald-400/[0.03] transition-all duration-300 group-hover:scale-90 group-hover:border-emerald-400/[0.08]" />
            <ThemeGlyph theme={theme} />
          </button>

          <div className="mx-0.5 hidden h-6 w-px bg-[var(--tr-border)] lg:block" />

          {/* Account */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuOpen(value => !value)}
              className={`group flex h-9 items-center gap-2 rounded-lg border px-2 transition-all duration-200 sm:px-2.5 ${
                menuOpen
                  ? "border-[var(--tr-border-strong)] bg-[var(--tr-panel-hover)]"
                  : "border-[var(--tr-border)] bg-[var(--tr-panel)] hover:border-[var(--tr-border-strong)] hover:bg-[var(--tr-panel-hover)]"
              }`}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md border border-[var(--tr-border)] bg-[var(--tr-panel)] text-[9px] font-semibold text-[var(--tr-text-muted)]">
                {profileLabel.charAt(0).toUpperCase()}
              </span>

              <span className="hidden max-w-[130px] truncate text-[10px] font-medium text-[var(--tr-text-muted)] lg:block">
                {profileLabel}
              </span>

              <svg
                width="11"
                height="11"
                viewBox="0 0 12 12"
                fill="none"
                aria-hidden="true"
                className={`text-[var(--tr-text-muted)] transition-transform duration-200 ${menuOpen ? "rotate-180" : ""}`}
              >
                <path d="M2 4L6 8L10 4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>

            {menuOpen && (
              <div className="tr-glass tr-slide-up !absolute right-0 top-full z-[100] mt-2 w-[min(14rem,calc(100vw-1.5rem))] overflow-hidden rounded-xl p-1.5" role="menu">
                <div className="rounded-lg bg-[var(--tr-panel)] px-3 py-2.5">
                  <div className="text-[9px] font-semibold uppercase tracking-[0.12em] text-[var(--tr-text-subtle)]">Signed in as</div>
                  <div className="mt-1 truncate text-[11px] font-medium text-[var(--tr-text)]">{profileLabel}</div>
                </div>

                <div className="my-1.5 h-px bg-[var(--tr-border)]" />

                <button
                  type="button"
                  onClick={onLogout}
                  className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left text-[11px] text-rose-300/80 transition-colors hover:bg-rose-400/[0.07] hover:text-rose-300"
                  role="menuitem"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                    <path d="M10 17L15 12L10 7" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                    <path d="M15 12H3" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                    <path d="M20 4V20" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                  </svg>
                  Logout
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
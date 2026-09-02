"use client";

import { useEffect, useState } from "react";
import StockSearch from "./StockSearch";
import type { ProfileResponse } from "@/lib/api";

function useMarketSessionEstimate() {
  const [isLikelyOpen, setIsLikelyOpen] = useState(false);

  useEffect(() => {
    function update() {
      const now = new Date();

      const istString = now.toLocaleString("en-US", {
        timeZone: "Asia/Kolkata",
      });

      const ist = new Date(istString);

      const day = ist.getDay();
      const minutes = ist.getHours() * 60 + ist.getMinutes();

      const withinHours =
        minutes >= 9 * 60 + 15 && minutes <= 15 * 60 + 30;

      setIsLikelyOpen(withinHours && day >= 1 && day <= 5);
    }

    update();

    const interval = window.setInterval(update, 60_000);

    return () => window.clearInterval(interval);
  }, []);

  return isLikelyOpen;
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

  const profileLabel =
    (profile && (profile["email"] as string | undefined)) ??
    (profile && (profile["username"] as string | undefined)) ??
    "Account";

  const apiOnline = health === "online";

  return (
    <header className="sticky top-0 z-30 border-b border-white/[0.07] bg-[#05070a]/85 backdrop-blur-xl">
      {/* subtle top highlight */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/[0.12] to-transparent" />

      <div className="mx-auto flex max-w-[1500px] items-center gap-4 px-4 py-3 sm:px-6 lg:px-8">
        {/* ============================================================
            BRAND
        ============================================================= */}
        <div className="flex shrink-0 items-center gap-3">
          {/* Logo */}
          <div className="relative flex h-10 w-10 items-center justify-center">
            <div className="absolute inset-0 rounded-xl bg-emerald-400/[0.08]" />

            <div className="relative flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-400/[0.18] bg-white/[0.035] shadow-[inset_0_1px_0_rgba(255,255,255,0.05)]">
              <svg
                width="22"
                height="22"
                viewBox="0 0 24 24"
                fill="none"
                aria-hidden="true"
              >
                <path
                  d="M4 17L8 13L12 15L19 7"
                  stroke="#34d399"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />

                <path
                  d="M16 7H19V10"
                  stroke="#34d399"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />

                <circle
                  cx="8"
                  cy="13"
                  r="1.35"
                  fill="#34d399"
                />

                <circle
                  cx="12"
                  cy="15"
                  r="1.35"
                  fill="#34d399"
                />
              </svg>
            </div>
          </div>

          {/* Brand text */}
          <div className="hidden sm:block">
            <div className="flex items-center gap-2">
              <h1 className="text-[17px] font-semibold tracking-[-0.02em] text-white">
                TraderAI
              </h1>

              <span className="rounded-md border border-white/[0.08] bg-white/[0.035] px-1.5 py-[3px] text-[8px] font-semibold tracking-[0.12em] text-white/35">
                DEV
              </span>
            </div>

            <p className="mt-0.5 text-[10px] text-white/30">
              AI-powered market intelligence
            </p>
          </div>
        </div>

        {/* ============================================================
            SEARCH
        ============================================================= */}
        <div className="min-w-0 flex-1 lg:mx-4 lg:max-w-2xl">
          <StockSearch onSelect={onSelectSymbol} />
        </div>

        {/* ============================================================
            STATUS + ACCOUNT
        ============================================================= */}
        <div className="flex shrink-0 items-center gap-2">
          {/* API STATUS */}
          <div
            className={`hidden h-9 items-center gap-2 rounded-lg border px-3 sm:flex ${apiOnline
                ? "border-emerald-400/[0.12] bg-emerald-400/[0.035]"
                : health === "checking"
                  ? "border-amber-400/[0.12] bg-amber-400/[0.035]"
                  : "border-red-400/[0.12] bg-red-400/[0.035]"
              }`}
          >
            <span className="relative flex h-1.5 w-1.5">
              {apiOnline && (
                <span className="absolute inset-0 animate-ping rounded-full bg-emerald-400/50" />
              )}

              <span
                className={`relative h-1.5 w-1.5 rounded-full ${apiOnline
                    ? "bg-emerald-400"
                    : health === "checking"
                      ? "bg-amber-400"
                      : "bg-red-400"
                  }`}
              />
            </span>

            <span className="text-[10px] font-medium text-white/50">
              {health === "online"
                ? "API online"
                : health === "checking"
                  ? "Checking"
                  : "API offline"}
            </span>
          </div>

          {/* MARKET STATUS */}
          <div
            className={`hidden h-9 items-center gap-2 rounded-lg border px-3 md:flex ${isLikelyOpen
                ? "border-emerald-400/[0.12] bg-emerald-400/[0.035]"
                : "border-white/[0.07] bg-white/[0.025]"
              }`}
            title="Estimated from a fixed 09:15–15:30 IST window — not confirmed by the exchange."
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${isLikelyOpen
                  ? "bg-emerald-400"
                  : "bg-white/20"
                }`}
            />

            <div className="flex items-center gap-1.5">
              <span className="text-[10px] font-medium text-white/50">
                NSE/BSE
              </span>

              <span
                className={`text-[9px] ${isLikelyOpen
                    ? "text-emerald-300/70"
                    : "text-white/25"
                  }`}
              >
                {isLikelyOpen ? "OPEN" : "CLOSED"}
              </span>
            </div>
          </div>

          {/* DIVIDER */}
          <div className="mx-1 hidden h-6 w-px bg-white/[0.07] lg:block" />

          {/* ACCOUNT */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setMenuOpen((value) => !value)}
              className={`group flex h-9 items-center gap-2 rounded-lg border px-2.5 transition-all duration-200 ${menuOpen
                  ? "border-white/[0.13] bg-white/[0.06]"
                  : "border-white/[0.07] bg-white/[0.025] hover:border-white/[0.11] hover:bg-white/[0.045]"
                }`}
              aria-expanded={menuOpen}
              aria-haspopup="menu"
            >
              <span className="flex h-6 w-6 items-center justify-center rounded-md border border-white/[0.08] bg-white/[0.05] text-[9px] font-semibold text-white/55">
                {profileLabel.charAt(0).toUpperCase()}
              </span>

              <span className="hidden max-w-[130px] truncate text-[10px] font-medium text-white/55 lg:block">
                {profileLabel}
              </span>

              <svg
                width="11"
                height="11"
                viewBox="0 0 12 12"
                fill="none"
                aria-hidden="true"
                className={`text-white/30 transition-transform duration-200 ${menuOpen ? "rotate-180" : ""
                  }`}
              >
                <path
                  d="M2 4L6 8L10 4"
                  stroke="currentColor"
                  strokeWidth="1.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>

            {menuOpen && (
              <div
                className="tr-glass tr-slide-up !absolute right-0 top-full z-[100] mt-2 w-56 overflow-hidden rounded-xl p-1.5"
                role="menu"
              >
                <div className="rounded-lg bg-white/[0.025] px-3 py-2.5">
                  <div className="text-[9px] font-semibold uppercase tracking-[0.12em] text-white/25">
                    Signed in as
                  </div>

                  <div className="mt-1 truncate text-[11px] font-medium text-white/65">
                    {profileLabel}
                  </div>
                </div>

                <div className="my-1.5 h-px bg-white/[0.06]" />

                <button
                  type="button"
                  onClick={onLogout}
                  className="flex w-full items-center gap-2 rounded-lg px-3 py-2.5 text-left text-[11px] text-rose-300/80 transition-colors duration-150 hover:bg-rose-400/[0.07] hover:text-rose-300"
                  role="menuitem"
                >
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    aria-hidden="true"
                  >
                    <path
                      d="M10 17L15 12L10 7"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                    <path
                      d="M15 12H3"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinecap="round"
                    />
                    <path
                      d="M20 4V20"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinecap="round"
                    />
                  </svg>

                  Logout
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ================================================================
          API URL — subtle developer information
      ================================================================= */}
      <div className="mx-auto hidden max-w-[1500px] px-6 pb-2 lg:px-8">
        <p className="truncate font-mono text-[9px] text-white/[0.16]">
          {apiUrl}
        </p>
      </div>
    </header>
  );
}
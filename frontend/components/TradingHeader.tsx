"use client";

import { useEffect, useState } from "react";
import StockSearch from "./StockSearch";
import type { ProfileResponse } from "@/lib/api";

function useMarketSessionEstimate() {
  const [label, setLabel] = useState("—");
  const [isLikelyOpen, setIsLikelyOpen] = useState(false);

  useEffect(() => {
    function update() {
      // NSE/BSE session estimate only — not exchange-confirmed status.
      const now = new Date();
      const istString = now.toLocaleString("en-US", { timeZone: "Asia/Kolkata" });
      const ist = new Date(istString);

      const day = ist.getDay(); // 0 = Sunday, 6 = Saturday
      const minutes = ist.getHours() * 60 + ist.getMinutes();
      const openMinutes = 9 * 60 + 15;
      const closeMinutes = 15 * 60 + 30;

      const withinHours = minutes >= openMinutes && minutes <= closeMinutes;
      const isWeekday = day >= 1 && day <= 5;
      const likelyOpen = withinHours && isWeekday;

      setIsLikelyOpen(likelyOpen);
      setLabel(likelyOpen ? "NSE/BSE" : "NSE/BSE");
    }

    update();
    const interval = setInterval(update, 60_000);
    return () => clearInterval(interval);
  }, []);

  return { label, isLikelyOpen };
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
  const { label: sessionLabel, isLikelyOpen } = useMarketSessionEstimate();
  const [menuOpen, setMenuOpen] = useState(false);

  const profileLabel =
    (profile && (profile["email"] as string | undefined)) ??
    (profile && (profile["username"] as string | undefined)) ??
    "Account";

  return (
    <header className="sticky top-0 z-30 border-b border-white/10 bg-[#05070a]/80 backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl flex-col gap-4 px-6 py-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 via-violet-500 to-cyan-400 text-sm font-extrabold text-black">
            T
          </span>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-extrabold tracking-tight">TraderAI</h1>
              <span className="rounded-full border border-blue-400/30 bg-blue-400/10 px-2 py-0.5 text-[10px] text-blue-300">
                DEV
              </span>
            </div>
            <p className="eyebrow">AI-powered market intelligence</p>
          </div>
        </div>

        <div className="w-full max-w-md lg:mx-4">
          <StockSearch onSelect={onSelectSymbol} />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2">
            <span
              className={`status-dot ${health === "online" ? "live" : ""} ${
                health === "online"
                  ? "bg-emerald-400"
                  : health === "checking"
                    ? "bg-amber-400"
                    : "bg-red-400"
              }`}
            />
            <span className="text-xs text-gray-300">
              {health === "online" ? "API online" : health === "checking" ? "Checking…" : "API offline"}
            </span>
          </div>

          <div
            className="flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2"
            title="Estimated from a fixed 09:15–15:30 IST window — not confirmed by the exchange."
          >
            <span className={`status-dot ${isLikelyOpen ? "bg-emerald-400" : "bg-gray-500"}`} />
            <span className="text-xs text-gray-300">{sessionLabel}</span>
          </div>

          <div className="relative">
            <button
              onClick={() => setMenuOpen((v) => !v)}
              className="flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-gray-300 transition hover:bg-white/5 hover:text-white"
            >
              <span className="max-w-[140px] truncate">{profileLabel}</span>
              <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                <path d="M2 4l4 4 4-4" stroke="currentColor" strokeWidth="1.5" />
              </svg>
            </button>

            {menuOpen && (
              <div
                className="glass-panel absolute right-0 z-40 mt-2 w-48 overflow-hidden p-1 text-sm"
                onMouseLeave={() => setMenuOpen(false)}
              >
                <div className="px-3 py-2 text-xs text-gray-500">Signed in as</div>
                <div className="truncate px-3 pb-2 text-gray-300">{profileLabel}</div>
                <div className="border-t border-white/5" />
                <button
                  onClick={onLogout}
                  className="w-full px-3 py-2 text-left text-red-300 transition hover:bg-red-400/10"
                >
                  Logout
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <p className="mx-auto max-w-7xl px-6 pb-3 text-[11px] text-gray-700">{apiUrl}</p>
    </header>
  );
}

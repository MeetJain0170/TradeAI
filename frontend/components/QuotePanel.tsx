"use client";

import { useState } from "react";
import type { QuoteResponse } from "@/lib/api";

function formatNumber(
  value: string | number | null | undefined,
): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  const number = Number(value);

  if (Number.isNaN(number)) {
    return String(value);
  }

  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(number);
}

function QuoteRow({
  label,
  value,
  accent = false,
}: {
  label: string;
  value: string;
  accent?: boolean;
}) {
  return (
    <div className="group flex items-center justify-between border-b border-white/[0.055] py-3 transition-colors first:pt-0 last:border-b-0 hover:border-white/[0.10]">
      <span className="text-[11px] uppercase tracking-wider text-gray-500 transition-colors group-hover:text-gray-400">
        {label}
      </span>

      <span
        className={`mono-num max-w-[60%] truncate text-right text-xs font-medium ${
          accent
            ? "text-cyan-300"
            : "text-gray-300"
        }`}
      >
        {value}
      </span>
    </div>
  );
}

export default function QuotePanel({
  symbol,
  quote,
  loading,
  error,
  onSymbolChange,
  onRefresh,
  onAddToWatchlist,
  isInWatchlist,
}: {
  symbol: string;
  quote: QuoteResponse | null;
  loading: boolean;
  error: string | null;
  onSymbolChange: (symbol: string) => void;
  onRefresh: () => void;
  onAddToWatchlist: () => void;
  isInWatchlist: boolean;
}) {
  const [draft, setDraft] = useState(symbol);

  return (
    <section className="glass-panel relative w-full overflow-hidden p-5">
      {/* Ambient glow */}
      <div className="pointer-events-none absolute -right-24 -top-24 h-56 w-56 rounded-full bg-cyan-400/[0.07] blur-3xl" />

      <div className="pointer-events-none absolute -bottom-32 -left-24 h-56 w-56 rounded-full bg-blue-500/[0.06] blur-3xl" />

      <div className="relative">
        {/* Header */}
        <div className="flex items-start justify-between">
          <div>
            <div className="flex items-center gap-2">
              <span className="status-dot live bg-emerald-400" />

              <span className="eyebrow text-emerald-400/80">
                Live quote
              </span>
            </div>

            <div className="mt-3">
              <h2 className="text-lg font-semibold tracking-tight text-white">
                Market Data
              </h2>

              <p className="mt-1 text-xs text-gray-500">
                Real-time quote from the market-data API
              </p>
            </div>
          </div>

          <div className="rounded-full border border-blue-400/15 bg-blue-400/[0.07] px-2.5 py-1 text-[10px] font-medium uppercase tracking-wider text-blue-300">
            API
          </div>
        </div>

        {/* Symbol input */}
        <div className="mt-6">
          <label className="eyebrow block">
            Symbol
          </label>

          <div className="group relative mt-2">
            <div className="pointer-events-none absolute inset-0 rounded-xl bg-blue-500/[0.04] opacity-0 blur-md transition-opacity group-focus-within:opacity-100" />

            <input
              value={draft}
              onChange={(e) =>
                setDraft(
                  e.target.value.toUpperCase(),
                )
              }
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  onSymbolChange(draft);
                }
              }}
              className="relative w-full rounded-xl border border-white/[0.08] bg-black/20 px-3.5 py-3 pr-16 font-mono text-sm text-white outline-none backdrop-blur-xl transition-all placeholder:text-gray-700 focus:border-blue-400/40 focus:bg-white/[0.035] focus:ring-1 focus:ring-blue-400/10"
              placeholder="RELIANCE.NS"
            />

            <span className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 rounded-md border border-white/[0.06] bg-white/[0.025] px-2 py-1 text-[9px] uppercase tracking-wider text-gray-600">
              Enter
            </span>
          </div>
        </div>

        {/* Actions */}
        <div className="mt-3 flex gap-2">
          <button
            type="button"
            onClick={() => onSymbolChange(draft)}
            className="group relative flex-1 overflow-hidden rounded-xl border border-blue-400/20 bg-blue-500/10 px-4 py-2.5 text-xs font-medium text-blue-300 transition-all duration-200 hover:border-blue-400/35 hover:bg-blue-500/15 hover:text-blue-200"
          >
            <span className="relative z-10">
              Refresh market data
            </span>

            <span className="pointer-events-none absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/[0.06] to-transparent transition-transform duration-500 group-hover:translate-x-full" />
          </button>

          <button
            type="button"
            onClick={onAddToWatchlist}
            disabled={isInWatchlist}
            title={
              isInWatchlist
                ? "Already on your watchlist"
                : "Add to watchlist"
            }
            className={`flex h-10 w-11 items-center justify-center rounded-xl border text-lg transition-all duration-200 ${
              isInWatchlist
                ? "border-amber-400/20 bg-amber-400/[0.08] text-amber-300"
                : "border-white/[0.08] bg-white/[0.025] text-gray-400 hover:border-amber-400/20 hover:bg-amber-400/[0.06] hover:text-amber-300"
            } disabled:cursor-not-allowed`}
          >
            {isInWatchlist ? "★" : "☆"}
          </button>
        </div>

        {/* Divider */}
        <div className="my-6 h-px bg-gradient-to-r from-transparent via-white/[0.08] to-transparent" />

        {/* Loading */}
        {loading && (
          <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-6">
            <div className="flex flex-col items-center justify-center">
              <div className="h-7 w-7 animate-spin rounded-full border-2 border-white/10 border-t-blue-400" />

              <p className="mt-4 text-xs text-gray-500">
                Fetching market data…
              </p>

              <p className="mt-1 text-[10px] text-gray-700">
                Requesting live quote from backend
              </p>
            </div>
          </div>
        )}

        {/* Error */}
        {!loading && error && (
          <div className="rounded-xl border border-red-400/15 bg-red-400/[0.045] p-4">
            <div className="flex items-start gap-3">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-red-400/15 bg-red-400/[0.08] text-xs text-red-400">
                !
              </div>

              <div>
                <p className="text-xs font-medium text-red-300">
                  Unable to load quote
                </p>

                <p className="mt-1 text-[11px] leading-5 text-red-300/60">
                  {error ===
                  "Market data unavailable for this symbol."
                    ? error
                    : error}
                </p>
              </div>
            </div>
          </div>
        )}

        {/* Quote */}
        {!loading && !error && quote && (
          <div>
            {/* Current price */}
            <div className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-4">
              <div className="flex items-start justify-between">
                <div>
                  <p className="eyebrow">
                    Current price
                  </p>

                  <p className="mono-num mt-2 text-3xl font-semibold tracking-tight text-white">
                    {formatNumber(
                      quote.price,
                    )}
                  </p>
                </div>

                <div className="rounded-lg border border-emerald-400/10 bg-emerald-400/[0.05] px-2 py-1">
                  <span className="text-[9px] uppercase tracking-wider text-emerald-400/80">
                    Live
                  </span>
                </div>
              </div>

              {quote.name && (
                <p className="mt-2 truncate text-xs text-gray-500">
                  {quote.name}
                </p>
              )}
            </div>

            {/* Quote details */}
            <div className="mt-5">
              <QuoteRow
                label="Open"
                value={formatNumber(
                  quote.open,
                )}
              />

              <QuoteRow
                label="High"
                value={formatNumber(
                  quote.high,
                )}
                accent
              />

              <QuoteRow
                label="Low"
                value={formatNumber(
                  quote.low,
                )}
              />

              <QuoteRow
                label="Previous close"
                value={formatNumber(
                  quote.prev_close,
                )}
              />

              <QuoteRow
                label="Volume"
                value={
                  quote.volume === null ||
                  quote.volume === undefined
                    ? "—"
                    : formatNumber(
                        quote.volume,
                      )
                }
              />

              <QuoteRow
                label="Currency"
                value={
                  quote.currency ?? "—"
                }
              />

              <QuoteRow
                label="Exchange"
                value={
                  quote.exchange ?? "—"
                }
              />

              <QuoteRow
                label="Provider"
                value={quote.provider}
              />

              <QuoteRow
                label="Provider symbol"
                value={
                  quote.provider_symbol
                }
              />

              <QuoteRow
                label="Fetched"
                value={new Date(
                  quote.fetched_at,
                ).toLocaleTimeString()}
              />
            </div>

            {/* Refresh */}
            <button
              type="button"
              onClick={onRefresh}
              className="mt-5 w-full rounded-xl border border-white/[0.08] bg-white/[0.025] py-2.5 text-xs font-medium text-gray-400 transition-all duration-200 hover:border-blue-400/20 hover:bg-blue-400/[0.05] hover:text-blue-300"
            >
              ↻ &nbsp; Force refresh
            </button>
          </div>
        )}

        {/* Empty */}
        {!loading && !error && !quote && (
          <div className="rounded-xl border border-dashed border-white/[0.08] bg-white/[0.015] p-6 text-center">
            <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.07] bg-white/[0.025] text-gray-600">
              $
            </div>

            <p className="mt-3 text-sm text-gray-500">
              No market data selected
            </p>

            <p className="mt-1 text-[11px] text-gray-700">
              Enter a symbol above to retrieve
              live market data.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
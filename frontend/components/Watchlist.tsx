"use client";

import { useEffect, useState } from "react";
import { fetchQuote, type QuoteResponse } from "@/lib/api";

type ItemState = {
  quote: QuoteResponse | null;
  loading: boolean;
  error: string | null;
};

function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(number);
}

function WatchlistCard({
  symbol,
  state,
  change,
  positive,
  isSelected,
  onSelect,
  onRemove,
}: {
  symbol: string;
  state: ItemState | undefined;
  change: number | null;
  positive: boolean;
  isSelected: boolean;
  onSelect: () => void;
  onRemove: () => void;
}) {
  const negative = change !== null && change < 0;
  const neutral = change === null || change === 0;

  const trendBorder = positive
    ? "border-emerald-400/25"
    : negative
      ? "border-rose-400/25"
      : "border-white/[0.08]";

  const trendBackground = positive
    ? "bg-emerald-400/[0.035]"
    : negative
      ? "bg-rose-400/[0.035]"
      : "bg-white/[0.025]";

  const trendGlow = positive
    ? "hover:shadow-[0_8px_30px_-18px_rgba(52,211,153,0.5)]"
    : negative
      ? "hover:shadow-[0_8px_30px_-18px_rgba(251,113,133,0.45)]"
      : "hover:shadow-[0_8px_30px_-18px_rgba(255,255,255,0.12)]";

  return (
    <div
      className={`tr-panel tr-panel-hover group relative overflow-hidden p-4 transition-all duration-200 ${isSelected
          ? `border-emerald-400/35 ${trendBackground}`
          : `${trendBorder} ${trendBackground}`
        } ${trendGlow}`}
    >
      {/* Very subtle trend accent */}
      {!neutral && (
        <div
          className={`pointer-events-none absolute left-0 top-0 h-full w-[2px] ${positive ? "bg-emerald-400/60" : "bg-rose-400/60"
            }`}
        />
      )}

      <button
        type="button"
        onClick={onSelect}
        className="block w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/30"
      >
        {/* =========================================================
            HEADER
        ========================================================= */}
        <div className="flex items-start justify-between gap-2 pr-5">
          <div className="min-w-0">
            <p className="mono-num truncate text-xs font-semibold tracking-wide text-white/85">
              {symbol}
            </p>

            {isSelected && (
              <div className="mt-1 flex items-center gap-1.5">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                <span className="text-[8px] uppercase tracking-wider text-emerald-300/60">
                  Selected
                </span>
              </div>
            )}
          </div>

          {state?.quote?.exchange && (
            <span className="rounded border border-white/[0.06] bg-white/[0.02] px-1.5 py-0.5 text-[8px] uppercase tracking-wider text-white/25">
              {state.quote.exchange}
            </span>
          )}
        </div>

        {/* =========================================================
            LOADING
        ========================================================= */}
        {state?.loading && (
          <div className="mt-5">
            <div className="tr-skeleton h-6 w-20 rounded-md" />
            <div className="tr-skeleton mt-2 h-3 w-12 rounded" />
          </div>
        )}

        {/* =========================================================
            ERROR
        ========================================================= */}
        {!state?.loading && state?.error && (
          <div className="mt-4">
            <div className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-rose-400" />

              <p className="text-[10px] uppercase tracking-wider text-rose-300/75">
                Unavailable
              </p>
            </div>

            <p className="mt-1 text-[9px] text-white/20">
              Market data unavailable
            </p>
          </div>
        )}

        {/* =========================================================
            PRICE + TREND
        ========================================================= */}
        {!state?.loading && !state?.error && state?.quote && (
          <div className="mt-4">
            <p className="mono-num text-xl font-semibold tracking-tight text-white">
              {formatNumber(state.quote.price)}
            </p>

            {change !== null && (
              <div className="mt-1.5 flex items-center gap-2">
                {/* Proper SVG trend arrow */}
                <span
                  className={`flex h-5 w-5 items-center justify-center rounded-md ${positive
                      ? "bg-emerald-400/10 text-emerald-400"
                      : negative
                        ? "bg-rose-400/10 text-rose-400"
                        : "bg-white/[0.05] text-white/40"
                    }`}
                >
                  {positive ? (
                    <svg
                      width="13"
                      height="13"
                      viewBox="0 0 24 24"
                      fill="none"
                      xmlns="http://www.w3.org/2000/svg"
                      aria-hidden="true"
                    >
                      <path
                        d="M5 19L19 5"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                      />
                      <path
                        d="M10 5H19V14"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  ) : negative ? (
                    <svg
                      width="13"
                      height="13"
                      viewBox="0 0 24 24"
                      fill="none"
                      xmlns="http://www.w3.org/2000/svg"
                      aria-hidden="true"
                    >
                      <path
                        d="M5 5L19 19"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                      />
                      <path
                        d="M10 19H19V10"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                      />
                    </svg>
                  ) : (
                    <svg
                      width="13"
                      height="13"
                      viewBox="0 0 24 24"
                      fill="none"
                      xmlns="http://www.w3.org/2000/svg"
                      aria-hidden="true"
                    >
                      <path
                        d="M5 12H19"
                        stroke="currentColor"
                        strokeWidth="2"
                        strokeLinecap="round"
                      />
                    </svg>
                  )}
                </span>

                <span
                  className={`mono-num text-[11px] font-medium ${positive
                      ? "text-emerald-400"
                      : negative
                        ? "text-rose-400"
                        : "text-white/40"
                    }`}
                >
                  {positive ? "+" : ""}
                  {formatNumber(change)}
                </span>
              </div>
            )}

            {state.quote.name && (
              <p className="mt-3 truncate text-[10px] text-white/25">
                {state.quote.name}
              </p>
            )}
          </div>
        )}
      </button>

      {/* ===========================================================
          REMOVE
      =========================================================== */}
      <button
        type="button"
        onClick={onRemove}
        className="absolute right-2 top-2 flex h-6 w-6 items-center justify-center rounded-md text-[10px] text-white/20 opacity-0 transition-all duration-150 hover:bg-rose-400/[0.07] hover:text-rose-300 group-hover:opacity-100 focus-visible:opacity-100"
        title="Remove from watchlist"
        aria-label={`Remove ${symbol} from watchlist`}
      >
        ×
      </button>

      {/* ===========================================================
          FOOTER
      =========================================================== */}
      <div className="mt-4 flex items-center justify-between border-t border-white/[0.05] pt-3">
        <span className="eyebrow text-[8px]">
          {state?.quote?.provider ?? "Market API"}
        </span>

        {state?.quote && (
          <span
            className={`flex items-center gap-1.5 text-[8px] uppercase tracking-wider ${positive
                ? "text-emerald-400/65"
                : negative
                  ? "text-rose-400/65"
                  : "text-white/30"
              }`}
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${positive
                  ? "bg-emerald-400"
                  : negative
                    ? "bg-rose-400"
                    : "bg-white/30"
                }`}
            />

            Live
          </span>
        )}
      </div>
    </div>
  );
}

export default function Watchlist({
  symbols,
  selectedSymbol,
  onSelect,
  onRemove,
}: {
  symbols: string[];
  selectedSymbol: string;
  onSelect: (symbol: string) => void;
  onRemove: (symbol: string) => void;
}) {
  const [items, setItems] = useState<Record<string, ItemState>>({});
  const symbolsKey = symbols.join(",");

  useEffect(() => {
    let cancelled = false;

    async function loadAll() {
      setItems((previous) => {
        const next = { ...previous };
        for (const symbol of symbols) {
          next[symbol] = {
            quote: next[symbol]?.quote ?? null,
            loading: true,
            error: null,
          };
        }
        return next;
      });

      for (const symbol of symbols) {
        if (cancelled) return;
        try {
          const data = await fetchQuote(symbol);
          if (!cancelled) {
            setItems((previous) => ({
              ...previous,
              [symbol]: { quote: data, loading: false, error: null },
            }));
          }
        } catch (error) {
          if (!cancelled) {
            setItems((previous) => ({
              ...previous,
              [symbol]: {
                quote: null,
                loading: false,
                error: error instanceof Error ? error.message : "Unavailable",
              },
            }));
          }
        }
      }
    }

    if (symbols.length > 0) loadAll();

    return () => {
      cancelled = true;
    };
  }, [symbolsKey]);

  return (
    <section className="tr-glass w-full p-5 tr-fade-in">
      <div className="mb-5 flex items-start justify-between">
        <div>
          <div className="flex items-center gap-2">
            <span className="status-dot live bg-emerald-400" />
            <span className="eyebrow text-emerald-300/65">Watchlist</span>
          </div>
          <h2 className="mt-2 text-base font-semibold tracking-tight text-white">Your markets</h2>
          <p className="mt-1 text-xs text-white/30">Live prices · symbols saved locally</p>
        </div>

        <span className="rounded-full border border-white/[0.07] bg-white/[0.02] px-2.5 py-1">
          <span className="mono-num text-[9px] text-white/30">
            {symbols.length} {symbols.length === 1 ? "SYMBOL" : "SYMBOLS"}
          </span>
        </span>
      </div>

      {symbols.length === 0 ? (
        <div className="tr-panel p-7 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.07] bg-white/[0.02] text-lg text-white/20">☆</div>
          <p className="mt-3 text-sm text-white/40">Your watchlist is empty</p>
          <p className="mt-1 text-xs text-white/20">Use the ☆ button on a quote to add a stock.</p>
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {symbols.map((symbol) => {
            const state = items[symbol];
            const change = state?.quote
              ? Number(state.quote.price) - Number(state.quote.prev_close ?? state.quote.price)
              : null;
            const positive = change !== null && change >= 0;

            return (
              <WatchlistCard
                key={symbol}
                symbol={symbol}
                state={state}
                change={change}
                positive={positive}
                isSelected={selectedSymbol === symbol}
                onSelect={() => onSelect(symbol)}
                onRemove={() => onRemove(symbol)}
              />
            );
          })}
        </div>
      )}
    </section>
  );
}

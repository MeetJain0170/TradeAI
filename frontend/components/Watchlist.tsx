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

  return Number.isNaN(number)
    ? String(value)
    : new Intl.NumberFormat("en-IN", {
      maximumFractionDigits: 2,
    }).format(number);
}

function WatchlistCard({
  symbol,
  state,
  change,
  isSelected,
  onSelect,
  onRemove,
}: {
  symbol: string;
  state: ItemState | undefined;
  change: number | null;
  isSelected: boolean;
  onSelect: () => void;
  onRemove: () => void;
}) {
  const positive = change !== null && change > 0;
  const negative = change !== null && change < 0;

  const trendClass = positive
    ? "tr-watch-positive"
    : negative
      ? "tr-watch-negative"
      : "tr-watch-neutral";

  return (
    <div
      className={`tr-watch-card tr-panel-hover group relative ${trendClass} ${isSelected ? "tr-watch-selected" : ""
        }`}
    >
      <button
        type="button"
        onClick={onSelect}
        className="block h-full w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/30"
      >
        <div className="flex h-full flex-col p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-1.5">
              <span
                className={`h-1.5 w-1.5 shrink-0 rounded-full ${positive
                  ? "bg-emerald-400"
                  : negative
                    ? "bg-rose-400"
                    : "bg-white/25"
                  } ${state?.loading ? "animate-pulse" : ""}`}
              />

              <p className="mono-num truncate text-[10px] font-semibold tracking-wide text-white/80">
                {symbol}
              </p>
            </div>

            {isSelected && (
              <span className="shrink-0 text-[7px] font-medium uppercase tracking-widest text-emerald-300/70">
                Selected
              </span>
            )}
          </div>

          {state?.quote ? (
            <div className="mt-auto flex items-end justify-between gap-2 pt-3">
              <p className="mono-num text-[17px] font-semibold tracking-tight text-white">
                {formatNumber(state.quote.price)}
              </p>

              {change !== null && (
                <div className="text-right">
                  <p
                    className={`mono-num text-[10px] font-semibold ${positive
                      ? "text-emerald-400"
                      : negative
                        ? "text-rose-400"
                        : "text-white/40"
                      }`}
                  >
                    {positive ? "+" : ""}
                    {formatNumber(change)}
                  </p>

                  <p
                    className={`mono-num mt-0.5 text-[7px] uppercase tracking-wider ${positive
                      ? "text-emerald-400/55"
                      : negative
                        ? "text-rose-400/55"
                        : "text-white/25"
                      }`}
                  >
                    {positive ? "Up" : negative ? "Down" : "Flat"}
                  </p>
                </div>
              )}
            </div>
          ) : state?.loading ? (
            <div className="mt-auto flex items-end justify-between pt-3">
              <div className="tr-skeleton h-5 w-20 rounded-md" />
              <div className="tr-skeleton h-2.5 w-8 rounded" />
            </div>
          ) : (
            <p className="mt-auto pt-3 text-[9px] text-rose-300/70">
              Data unavailable
            </p>
          )}

          <div className="mt-2.5 h-px w-full bg-white/[0.05]" />
        </div>
      </button>

      <button
        type="button"
        onClick={onRemove}
        className="absolute right-1.5 top-1.5 flex h-5 w-5 items-center justify-center rounded-md text-[11px] text-white/20 opacity-0 transition-all duration-150 hover:bg-rose-400/[0.07] hover:text-rose-300 group-hover:opacity-100 focus-visible:opacity-100"
        title="Remove from watchlist"
        aria-label={`Remove ${symbol} from watchlist`}
      >
        ×
      </button>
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
    const currentSymbols = symbolsKey ? symbolsKey.split(",") : [];

    async function loadAll() {
      setItems((previous) => {
        const next = { ...previous };

        for (const symbol of currentSymbols) {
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
              [symbol]: {
                quote: data,
                loading: false,
                error: null,
              },
            }));
          }
        } catch (error) {
          if (!cancelled) {
            setItems((previous) => ({
              ...previous,
              [symbol]: {
                quote: previous[symbol]?.quote ?? null,
                loading: false,
                error:
                  error instanceof Error
                    ? error.message
                    : "Unavailable",
              },
            }));
          }
        }
      }
    }

    if (symbols.length > 0) {
      loadAll();
    }

    return () => {
      cancelled = true;
    };
  }, [symbolsKey]);

  return (
    <section className="tr-glass w-full p-3.5 sm:p-4 tr-fade-in">
      <div className="mb-3 flex items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <span className="status-dot live bg-emerald-400" />

          <span className="eyebrow text-emerald-400/80">
            WatchList
          </span>
        </div>

        <span className="tr-count-badge shrink-0">
          <span className="mono-num text-sm font-semibold">
            {symbols.length}
          </span>
          <span className="text-[12px] font-medium uppercase tracking-[0.16em]">
            {symbols.length === 1 ? "Symbol" : "Symbols"}
          </span>
        </span>
      </div>

      {symbols.length === 0 ? (
        <div className="tr-panel p-6 text-center">
          <div className="mx-auto flex h-9 w-9 items-center justify-center rounded-lg border border-white/[0.07] bg-white/[0.02] text-lg text-white/20">
            ☆
          </div>

          <p className="mt-3 text-sm text-white/40">
            Your watchlist is empty
          </p>

          <p className="mt-1 text-xs text-white/20">
            Use the ☆ button on a quote to add a stock.
          </p>
        </div>
      ) : (
        <div className="tr-watch-grid">
          {symbols.map((symbol) => {
            const state = items[symbol];

            const change = state?.quote
              ? Number(state.quote.price) -
              Number(state.quote.prev_close ?? state.quote.price)
              : null;

            return (
              <WatchlistCard
                key={symbol}
                symbol={symbol}
                state={state}
                change={change}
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
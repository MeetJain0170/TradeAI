"use client";

import { useEffect, useState } from "react";
import { fetchQuote, type QuoteResponse } from "@/lib/api";

type ItemState = {
  quote: QuoteResponse | null;
  loading: boolean;
  error: string | null;
};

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
  const [items, setItems] =
    useState<Record<string, ItemState>>({});

  const symbolsKey = symbols.join(",");

  useEffect(() => {
    let cancelled = false;

    async function loadAll() {
      setItems((prev) => {
        const next = { ...prev };

        for (const symbol of symbols) {
          next[symbol] = {
            quote: next[symbol]?.quote ?? null,
            loading: true,
            error: null,
          };
        }

        return next;
      });

      // Fetch sequentially to avoid hammering the backend.
      for (const symbol of symbols) {
        if (cancelled) return;

        try {
          const data = await fetchQuote(symbol);

          if (!cancelled) {
            setItems((prev) => ({
              ...prev,
              [symbol]: {
                quote: data,
                loading: false,
                error: null,
              },
            }));
          }
        } catch (error) {
          if (!cancelled) {
            setItems((prev) => ({
              ...prev,
              [symbol]: {
                quote: null,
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

    // symbolsKey intentionally controls the refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbolsKey]);

  return (
    <section className="glass-panel relative w-full overflow-hidden p-5">
      {/* Ambient glow */}
      <div className="pointer-events-none absolute -right-32 -top-32 h-64 w-64 rounded-full bg-blue-500/[0.06] blur-3xl" />

      <div className="pointer-events-none absolute -bottom-32 left-1/3 h-56 w-56 rounded-full bg-violet-500/[0.045] blur-3xl" />

      <div className="relative">
        {/* Header */}
        <div className="mb-5 flex items-start justify-between">
          <div>
            <div className="flex items-center gap-2">
              <span className="status-dot live bg-blue-400" />

              <span className="eyebrow text-blue-300/80">
                Watchlist
              </span>
            </div>

            <h2 className="mt-2 text-lg font-semibold tracking-tight text-white">
              Your Markets
            </h2>

            <p className="mt-1 text-xs text-gray-500">
              Live prices · symbols saved locally
            </p>
          </div>

          <div className="rounded-full border border-white/[0.07] bg-white/[0.025] px-2.5 py-1">
            <span className="mono-num text-[10px] text-gray-500">
              {symbols.length}{" "}
              {symbols.length === 1
                ? "SYMBOL"
                : "SYMBOLS"}
            </span>
          </div>
        </div>

        {symbols.length === 0 ? (
          <div className="rounded-xl border border-dashed border-white/[0.08] bg-white/[0.015] p-8 text-center">
            <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl border border-white/[0.07] bg-white/[0.025] text-xl text-gray-600">
              ☆
            </div>

            <p className="mt-4 text-sm text-gray-500">
              Your watchlist is empty
            </p>

            <p className="mt-1 text-xs text-gray-700">
              Use the ☆ button on a quote to add
              a stock.
            </p>
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {symbols.map((symbol) => {
              const state = items[symbol];

              const change = state?.quote
                ? Number(state.quote.price) -
                  Number(
                    state.quote.prev_close ??
                      state.quote.price,
                  )
                : null;

              const positive =
                change !== null && change >= 0;

              const isSelected =
                selectedSymbol === symbol;

              return (
                <WatchlistCard
                  key={symbol}
                  symbol={symbol}
                  state={state}
                  change={change}
                  positive={positive}
                  isSelected={isSelected}
                  onSelect={() =>
                    onSelect(symbol)
                  }
                  onRemove={() =>
                    onRemove(symbol)
                  }
                />
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}

/* -------------------------------------------------------------------------- */
/* Individual glass card with mouse-following 3D tilt                         */
/* -------------------------------------------------------------------------- */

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
  function handleMouseMove(
    event: React.MouseEvent<HTMLDivElement>,
  ) {
    const card = event.currentTarget;

    const rect = card.getBoundingClientRect();

    const x =
      event.clientX -
      rect.left -
      rect.width / 2;

    const y =
      event.clientY -
      rect.top -
      rect.height / 2;

    const rotateX =
      -(y / (rect.height / 2)) * 6;

    const rotateY =
      (x / (rect.width / 2)) * 6;

    card.style.transform = `
      perspective(800px)
      rotateX(${rotateX}deg)
      rotateY(${rotateY}deg)
      translateZ(8px)
    `;

    card.style.setProperty(
      "--mouse-x",
      `${event.clientX - rect.left}px`,
    );

    card.style.setProperty(
      "--mouse-y",
      `${event.clientY - rect.top}px`,
    );
  }

  function handleMouseLeave(
    event: React.MouseEvent<HTMLDivElement>,
  ) {
    const card = event.currentTarget;

    card.style.transform =
      "perspective(800px) rotateX(0deg) rotateY(0deg) translateZ(0px)";
  }

  return (
    <div
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={`group relative overflow-hidden rounded-2xl border p-4 text-left transition-[transform,border-color,background,box-shadow] duration-200 ease-out ${
        isSelected
          ? "border-blue-400/35 bg-blue-400/[0.08] shadow-[0_0_30px_rgba(59,130,246,0.08)]"
          : "border-white/[0.07] bg-white/[0.02] hover:border-blue-400/20 hover:bg-white/[0.035]"
      }`}
      style={{
        transformStyle: "preserve-3d",
        willChange: "transform",
      }}
    >
      {/* Mouse-following light */}
      <div
        className="pointer-events-none absolute -inset-px opacity-0 transition-opacity duration-200 group-hover:opacity-100"
        style={{
          background:
            "radial-gradient(180px circle at var(--mouse-x) var(--mouse-y), rgba(59,130,246,0.12), transparent 65%)",
        }}
      />

      {/* Top highlight */}
      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/[0.12] to-transparent" />

      {/* Remove button */}
      <button
        type="button"
        onClick={(event) => {
          event.stopPropagation();
          onRemove();
        }}
        className="absolute right-2 top-2 z-20 hidden h-6 w-6 items-center justify-center rounded-full border border-white/[0.07] bg-black/20 text-[9px] text-gray-600 backdrop-blur-md transition-all hover:border-red-400/20 hover:bg-red-400/[0.08] hover:text-red-300 group-hover:flex"
        title="Remove from watchlist"
      >
        ✕
      </button>

      {/* Clickable stock area */}
      <button
        type="button"
        onClick={onSelect}
        className="relative z-10 block w-full text-left"
      >
        {/* Symbol */}
        <div className="flex items-center justify-between pr-5">
          <div className="min-w-0">
            <p className="mono-num truncate text-xs font-semibold tracking-wide text-white">
              {symbol}
            </p>

            {isSelected && (
              <div className="mt-1 flex items-center gap-1.5">
                <span className="status-dot bg-blue-400" />

                <span className="text-[9px] uppercase tracking-wider text-blue-300/70">
                  Selected
                </span>
              </div>
            )}
          </div>

          {state?.quote?.exchange && (
            <span className="rounded-md border border-white/[0.06] bg-white/[0.025] px-1.5 py-0.5 text-[8px] uppercase tracking-wider text-gray-600">
              {state.quote.exchange}
            </span>
          )}
        </div>

        {/* Loading */}
        {state?.loading && (
          <div className="mt-5">
            <div className="h-6 w-20 animate-pulse rounded-md bg-white/[0.06]" />

            <div className="mt-2 h-3 w-12 animate-pulse rounded bg-white/[0.04]" />
          </div>
        )}

        {/* Error */}
        {!state?.loading && state?.error && (
          <div className="mt-4">
            <div className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-rose-400" />

              <p className="text-[10px] uppercase tracking-wider text-rose-400/80">
                Unavailable
              </p>
            </div>

            <p className="mt-1 truncate text-[9px] text-gray-700">
              Market data unavailable
            </p>
          </div>
        )}

        {/* Live quote */}
        {!state?.loading &&
          !state?.error &&
          state?.quote && (
            <div className="mt-4">
              <p className="mono-num text-xl font-semibold tracking-tight text-white">
                {formatNumber(
                  state.quote.price,
                )}
              </p>

              {change !== null && (
                <div className="mt-1 flex items-center gap-1.5">
                  <span
                    className={`text-xs ${
                      positive
                        ? "text-emerald-400"
                        : "text-rose-400"
                    }`}
                  >
                    {positive ? "↗" : "↘"}
                  </span>

                  <span
                    className={`mono-num text-[11px] font-medium ${
                      positive
                        ? "text-emerald-400"
                        : "text-rose-400"
                    }`}
                  >
                    {positive ? "+" : ""}
                    {formatNumber(change)}
                  </span>
                </div>
              )}

              {state.quote.name && (
                <p className="mt-3 truncate text-[10px] text-gray-600">
                  {state.quote.name}
                </p>
              )}
            </div>
          )}
      </button>

      {/* Bottom status */}
      <div className="relative z-10 mt-4 flex items-center justify-between border-t border-white/[0.05] pt-3">
        <span className="eyebrow text-[8px]">
          {state?.quote?.provider ??
            "MARKET API"}
        </span>

        {state?.quote && (
          <span className="flex items-center gap-1.5 text-[8px] uppercase tracking-wider text-emerald-400/60">
            <span className="status-dot bg-emerald-400" />
            Live
          </span>
        )}
      </div>
    </div>
  );
}
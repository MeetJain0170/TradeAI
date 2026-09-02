"use client";

import { useEffect, useRef } from "react";
import type { IndexItem } from "@/lib/api";

function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";

  const number = Number(value);

  return Number.isNaN(number)
    ? String(value)
    : new Intl.NumberFormat("en-IN", {
        maximumFractionDigits: 2,
      }).format(number);
}

function formatPercent(value: string | null): string {
  if (!value) return "—";

  const number = Number(value);

  return Number.isNaN(number)
    ? value
    : `${number >= 0 ? "+" : ""}${number.toFixed(2)}%`;
}

function MarketCard({
  market,
  onSelect,
}: {
  market: IndexItem;
  onSelect: (symbol: string) => void;
}) {
  const change = market.change == null ? null : Number(market.change);
  const positive = change !== null && change > 0;
  const negative = change !== null && change < 0;

  const trendClass = positive
    ? "tr-index-positive"
    : negative
      ? "tr-index-negative"
      : "tr-index-neutral";

  return (
    <button
      type="button"
      onClick={() => onSelect(market.symbol)}
      className={`tr-index-card group relative w-full overflow-hidden rounded-xl p-3 text-left ${trendClass}`}
    >
      <div className="min-w-0">
        <p className="truncate text-[11px] font-semibold tracking-wide text-white/85">
          {market.name}
        </p>

        <p className="eyebrow mt-0.5 truncate">
          {market.symbol}
        </p>
      </div>

      <div className="mt-2.5 flex items-end justify-between gap-2">
        <p className="mono-num text-lg font-semibold tracking-tight text-white">
          {formatNumber(market.price)}
        </p>

        <div className="text-right">
          <p
            className={`mono-num text-[11px] font-semibold ${
              positive
                ? "text-emerald-400"
                : negative
                  ? "text-rose-400"
                  : "text-white/50"
            }`}
          >
            {market.change !== null
              ? `${positive ? "+" : ""}${formatNumber(market.change)}`
              : "—"}
          </p>

          <p
            className={`mono-num mt-0.5 text-[9px] ${
              positive
                ? "text-emerald-400/70"
                : negative
                  ? "text-rose-400/70"
                  : "text-white/35"
            }`}
          >
            {formatPercent(market.change_pct)}
          </p>
        </div>
      </div>

      <div className="mt-2.5 flex items-center justify-between">
        <span className="text-[8px] uppercase tracking-widest text-white/30">
          Market
        </span>

        <span
          className={`h-1.5 w-1.5 rounded-full ${
            positive
              ? "bg-emerald-400"
              : negative
                ? "bg-rose-400"
                : "bg-white/25"
          }`}
        />
      </div>

      <span
        className={`pointer-events-none absolute inset-y-0 left-0 w-[2px] ${
          positive
            ? "bg-emerald-400"
            : negative
              ? "bg-rose-400"
              : "bg-white/20"
        } opacity-70`}
      />
    </button>
  );
}

export default function MarketOverview({
  indices,
  loading,
  error,
  onSelect,
}: {
  indices: IndexItem[];
  loading: boolean;
  error: string | null;
  onSelect: (symbol: string) => void;
}) {
  const previousIndices = useRef<IndexItem[]>([]);

  useEffect(() => {
    if (indices.length > 0) {
      previousIndices.current = indices;
    }
  }, [indices]);

  const displayedIndices =
    indices.length > 0 ? indices : previousIndices.current;

  const hasCachedData = displayedIndices.length > 0;

  return (
    <section className="tr-slide-up">
      <div className="mb-3 flex items-center gap-2">
        <h2 className="text-base font-semibold tracking-tight text-white">
          Market indices
        </h2>

        <span className="status-dot live bg-emerald-400" />

        {loading && hasCachedData && (
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400/60" />
        )}
      </div>

      {error && !hasCachedData && (
        <div className="mb-3 rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3 text-xs text-amber-200/75">
          {error}
        </div>
      )}

      {!hasCachedData && loading ? (
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
          {Array.from({ length: 5 }, (_, index) => (
            <div
              key={index}
              className="tr-panel h-[104px] animate-pulse"
            />
          ))}
        </div>
      ) : displayedIndices.length > 0 ? (
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
          {displayedIndices.map((market) => (
            <MarketCard
              key={market.symbol}
              market={market}
              onSelect={onSelect}
            />
          ))}
        </div>
      ) : (
        <div className="tr-panel p-5">
          <p className="text-sm font-medium text-white/75">
            No market indices
          </p>

          <p className="mt-1 text-xs text-white/35">
            No index data is currently available.
          </p>
        </div>
      )}
    </section>
  );
}
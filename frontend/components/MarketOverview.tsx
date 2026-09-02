"use client";

import type { IndexItem } from "@/lib/api";

function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(number);
}

function formatPercent(value: string | null): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return value;
  return `${number >= 0 ? "+" : ""}${number.toFixed(2)}%`;
}

function isPositive(value: string | null): boolean {
  return value !== null && Number(value) >= 0;
}

function MarketCard({
  market,
  onSelect,
}: {
  market: IndexItem;
  onSelect: (symbol: string) => void;
}) {
  const positive = isPositive(market.change_pct);

  return (
    <button
      type="button"
      onClick={() => onSelect(market.symbol)}
      className="tr-panel tr-panel-hover group w-full overflow-hidden p-4 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/30"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-white/85">{market.name}</p>
          <p className="eyebrow mt-1">{market.symbol}</p>
        </div>
        <span className="shrink-0 rounded-md border border-white/[0.06] bg-white/[0.025] px-2 py-1 text-[9px] uppercase tracking-wider text-white/30">
          {market.provider}
        </span>
      </div>

      <div className="mt-5 flex items-end justify-between gap-3">
        <div>
          <p className="eyebrow mb-1">Current</p>
          <p className="mono-num text-2xl font-semibold tracking-tight text-white">
            {formatNumber(market.price)}
          </p>
        </div>

        <div className="text-right">
          <p className={`mono-num text-sm font-medium ${positive ? "text-emerald-400" : "text-rose-400"}`}>
            {market.change !== null
              ? `${isPositive(market.change) ? "+" : ""}${formatNumber(market.change)}`
              : "—"}
          </p>
          <p className={`mono-num mt-0.5 text-xs ${positive ? "text-emerald-400/75" : "text-rose-400/75"}`}>
            {formatPercent(market.change_pct)}
          </p>
        </div>
      </div>

      <div className="mt-5 flex items-center gap-2">
        <div className="h-1 flex-1 overflow-hidden rounded-full bg-white/[0.045]">
          <div
            className={`h-full rounded-full transition-[width] duration-300 ${positive ? "bg-emerald-400/75" : "bg-rose-400/70"}`}
            style={{ width: positive ? "72%" : "38%" }}
          />
        </div>
        <span className={`h-1.5 w-1.5 rounded-full ${positive ? "bg-emerald-400" : "bg-rose-400"}`} />
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-white/[0.05] pt-3">
        <span className="text-[10px] text-white/35">View chart</span>
        <span className="text-white/25 transition-transform duration-150 group-hover:translate-x-1 group-hover:text-emerald-300">→</span>
      </div>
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
  return (
    <section className="tr-slide-up">
      <div className="mb-4 flex items-end justify-between">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold tracking-tight text-white">Market indices</h2>
            <span className="status-dot live bg-emerald-400" />
          </div>
          <p className="mt-1 text-xs text-white/35">Live data from the market-data API</p>
        </div>
        <span className="hidden rounded-full border border-emerald-400/15 bg-emerald-400/[0.04] px-2.5 py-1 text-[9px] uppercase tracking-widest text-emerald-300/65 sm:block">
          Live API
        </span>
      </div>

      {error && (
        <div className="mb-4 rounded-xl border border-amber-400/15 bg-amber-400/[0.04] p-3 text-xs text-amber-200/75">
          {error}
        </div>
      )}

      <div className="grid gap-3 md:grid-cols-3">
        {loading ? (
          Array.from({ length: 3 }, (_, index) => (
            <div key={index} className="tr-panel h-40 animate-pulse" />
          ))
        ) : indices.length > 0 ? (
          indices.map((market) => (
            <MarketCard key={market.symbol} market={market} onSelect={onSelect} />
          ))
        ) : (
          <div className="tr-panel p-6 md:col-span-3">
            <p className="text-sm font-medium text-white/75">No market indices</p>
            <p className="mt-1 text-xs text-white/35">The API returned no index data.</p>
          </div>
        )}
      </div>
    </section>
  );
}

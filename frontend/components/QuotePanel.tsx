"use client";

import { useEffect, useState } from "react";
import type { QuoteResponse } from "@/lib/api";

function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(number);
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
    <div className="group flex items-center justify-between border-b border-white/[0.05] py-2.5 last:border-b-0">
      <span className="text-[10px] uppercase tracking-wider text-white/35 transition-colors group-hover:text-white/50">
        {label}
      </span>
      <span className={`mono-num max-w-[60%] truncate text-right text-xs font-medium ${accent ? "text-cyan-300/85" : "text-white/65"}`}>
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

  useEffect(() => {
    setDraft(symbol);
  }, [symbol]);

  return (
    <section className="tr-glass w-full overflow-hidden p-5 tr-fade-in">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="status-dot live bg-emerald-400" />
            <span className="eyebrow text-emerald-300/70">Live quote</span>
          </div>
          <h2 className="mt-2 text-base font-semibold tracking-tight text-white">Market data</h2>
          <p className="mt-1 text-xs text-white/30">Real-time quote from the market-data API</p>
        </div>
        <span className="rounded-full border border-white/[0.07] bg-white/[0.025] px-2 py-1 text-[9px] uppercase tracking-wider text-white/35">
          API
        </span>
      </div>

      <div className="mt-5">
        <label className="eyebrow block">Symbol</label>
        <div className="mt-2 flex gap-2">
          <input
            value={draft}
            onChange={(event) => setDraft(event.target.value.toUpperCase())}
            onKeyDown={(event) => {
              if (event.key === "Enter") onSymbolChange(draft);
            }}
            className="tr-input rounded-lg px-3.5 py-2.5 font-mono text-sm"
            placeholder="RELIANCE.NS"
            aria-label="Stock symbol"
          />
          <button
            type="button"
            onClick={() => onSymbolChange(draft)}
            className="tr-button tr-button-primary shrink-0 rounded-lg px-3 text-xs font-medium"
          >
            Load
          </button>
        </div>
      </div>

      <div className="my-5 h-px bg-white/[0.06]" />

      {loading && (
        <div className="tr-panel p-6 text-center">
          <div className="mx-auto h-6 w-6 animate-spin rounded-full border-2 border-white/10 border-t-emerald-400" />
          <p className="mt-3 text-xs text-white/40">Fetching market data…</p>
          <p className="mt-1 text-[10px] text-white/20">Requesting live quote from backend</p>
        </div>
      )}

      {!loading && error && (
        <div className="rounded-xl border border-rose-400/15 bg-rose-400/[0.035] p-4">
          <div className="flex items-start gap-3">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-rose-400/15 bg-rose-400/[0.06] text-xs text-rose-300">!</div>
            <div>
              <p className="text-xs font-medium text-rose-200/85">Unable to load quote</p>
              <p className="mt-1 text-[11px] leading-5 text-rose-200/50">{error}</p>
            </div>
          </div>
        </div>
      )}

      {!loading && !error && quote && (
        <div className="tr-fade-in">
          <div className="tr-panel p-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="eyebrow">Current price</p>
                <p className="mono-num mt-2 text-3xl font-semibold tracking-tight text-white">{formatNumber(quote.price)}</p>
              </div>
              <span className="rounded-full border border-emerald-400/15 bg-emerald-400/[0.045] px-2 py-1 text-[9px] uppercase tracking-wider text-emerald-300/75">
                Live
              </span>
            </div>
            {quote.name && <p className="mt-2 truncate text-xs text-white/35">{quote.name}</p>}
          </div>

          <div className="mt-4">
            <QuoteRow label="Open" value={formatNumber(quote.open)} />
            <QuoteRow label="High" value={formatNumber(quote.high)} accent />
            <QuoteRow label="Low" value={formatNumber(quote.low)} />
            <QuoteRow label="Previous close" value={formatNumber(quote.prev_close)} />
            <QuoteRow label="Volume" value={quote.volume == null ? "—" : formatNumber(quote.volume)} />
            <QuoteRow label="Currency" value={quote.currency ?? "—"} />
            <QuoteRow label="Exchange" value={quote.exchange ?? "—"} />
            <QuoteRow label="Provider" value={quote.provider} />
            <QuoteRow label="Provider symbol" value={quote.provider_symbol} />
            <QuoteRow label="Fetched" value={new Date(quote.fetched_at).toLocaleTimeString()} />
          </div>

          <div className="mt-4 flex gap-2">
            <button
              type="button"
              onClick={onRefresh}
              className="tr-button tr-button-ghost flex-1 rounded-lg py-2.5 text-xs"
            >
              ↻ Force refresh
            </button>
            <button
              type="button"
              onClick={onAddToWatchlist}
              disabled={isInWatchlist}
              className={`tr-button rounded-lg border px-3 text-base ${
                isInWatchlist
                  ? "border-amber-400/15 bg-amber-400/[0.05] text-amber-300"
                  : "border-white/[0.07] bg-white/[0.025] text-white/45 hover:border-amber-400/20 hover:text-amber-300"
              } disabled:cursor-not-allowed`}
              title={isInWatchlist ? "Already on your watchlist" : "Add to watchlist"}
              aria-label={isInWatchlist ? "Already on your watchlist" : "Add to watchlist"}
            >
              {isInWatchlist ? "★" : "☆"}
            </button>
          </div>
        </div>
      )}

      {!loading && !error && !quote && (
        <div className="tr-panel p-6 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.07] bg-white/[0.02] text-white/25">$</div>
          <p className="mt-3 text-sm text-white/40">No market data selected</p>
          <p className="mt-1 text-[11px] text-white/20">Enter a symbol above to retrieve live market data.</p>
        </div>
      )}
    </section>
  );
}

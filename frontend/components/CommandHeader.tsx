"use client";

import type { ForecastHorizon, QuoteResponse } from "@/lib/api";

const HORIZONS: { key: ForecastHorizon; label: string }[] = [
  { key: "short", label: "Short" },
  { key: "medium", label: "Medium" },
  { key: "long", label: "Long" },
];

export default function CommandHeader({
  symbol,
  canonicalName,
  quote,
  quoteLoading,
  isInWatchlist,
  onToggleWatchlist,
  onRefreshQuote,
  horizon,
  onHorizonChange,
  useLlm,
  onUseLlmChange,
  analyzing,
  progressPct,
  stageText,
  onRunDeepAnalysis,
  onOpenPaperTrade,
}: {
  symbol: string;
  canonicalName: string | null;
  quote: QuoteResponse | null;
  quoteLoading: boolean;
  isInWatchlist: boolean;
  onToggleWatchlist: () => void;
  onRefreshQuote: () => void;
  horizon: ForecastHorizon;
  onHorizonChange: (h: ForecastHorizon) => void;
  useLlm: boolean;
  onUseLlmChange: (v: boolean) => void;
  analyzing: boolean;
  progressPct: number;
  stageText: string;
  onRunDeepAnalysis: () => void;
  onOpenPaperTrade: () => void;
}) {
  const price = quote ? Number(quote.price) : null;
  const prevClose = quote?.prev_close ? Number(quote.prev_close) : null;
  const change = price != null && prevClose != null ? price - prevClose : null;
  const changePct =
    change != null && prevClose && prevClose > 0 ? (change / prevClose) * 100 : null;
  const positive = (change ?? 0) >= 0;
  const isIndia = symbol.toUpperCase().endsWith(".NS") || symbol.toUpperCase().endsWith(".BO");
  const cur = isIndia ? "₹" : "$";
  const displayName = canonicalName || quote?.name || symbol;

  return (
    <header className="tr-surface px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-baseline gap-x-5 gap-y-2">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="font-editorial text-2xl font-semibold tracking-tight">
              {displayName}
            </h1>
            <span
              className="rounded px-2 py-0.5 font-mono text-xs font-medium"
              style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent)" }}
            >
              {symbol}
            </span>
            <span className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
              {isIndia ? "NSE" : "US Equity"}
            </span>
            <button
              type="button"
              onClick={onToggleWatchlist}
              className="inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium transition"
              style={{
                backgroundColor: isInWatchlist ? "var(--caution-soft)" : "var(--bg-elevated)",
                borderColor: "var(--border-subtle)",
                color: isInWatchlist ? "var(--caution-ink)" : "var(--text-secondary)",
              }}
            >
              <svg
                className="h-3.5 w-3.5"
                viewBox="0 0 24 24"
                fill={isInWatchlist ? "currentColor" : "none"}
                stroke="currentColor"
                strokeWidth={1.75}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M11.48 3.499a.562.562 0 011.04 0l2.125 5.111a.563.563 0 00.475.345l5.518.442c.499.04.701.663.321.988l-4.204 3.602a.563.563 0 00-.182.557l1.285 5.385a.562.562 0 01-.84.61l-4.725-2.885a.563.563 0 00-.586 0L6.982 20.54a.562.562 0 01-.84-.61l1.285-5.386a.562.562 0 00-.182-.557l-4.204-3.602a.563.563 0 01.321-.988l5.518-.442a.563.563 0 00.475-.345L11.48 3.5z"
                />
              </svg>
              {isInWatchlist ? "Watching" : "Watch"}
            </button>
          </div>

          <div className="flex flex-wrap items-baseline gap-2.5">
            <span className="font-mono text-2xl font-semibold tracking-tight tr-tabular">
              {price != null
                ? `${cur}${price.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                : quoteLoading
                  ? "Loading"
                  : "—"}
            </span>
            {change != null && changePct != null && (
              <span
                className="rounded px-2 py-0.5 font-mono text-xs font-medium tr-tabular"
                style={{
                  backgroundColor: positive ? "var(--positive-soft)" : "var(--negative-soft)",
                  color: positive ? "var(--positive-ink)" : "var(--negative-ink)",
                }}
              >
                {positive ? "+" : ""}
                {change.toFixed(2)} ({positive ? "+" : ""}
                {changePct.toFixed(2)}%)
              </span>
            )}
            <button
              type="button"
              onClick={onRefreshQuote}
              disabled={quoteLoading}
              className="inline-flex items-center gap-1 text-xs font-medium transition disabled:opacity-40"
              style={{ color: "var(--text-secondary)" }}
            >
              <svg className="h-3.5 w-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99" />
              </svg>
              Refresh
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            className="inline-flex rounded-lg border p-0.5"
            style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
          >
            {HORIZONS.map((h) => (
              <button
                key={h.key}
                type="button"
                onClick={() => onHorizonChange(h.key)}
                className="rounded-md px-2.5 py-1.5 text-xs font-medium transition"
                style={{
                  backgroundColor: horizon === h.key ? "var(--bg-surface)" : "transparent",
                  color: horizon === h.key ? "var(--text-primary)" : "var(--text-secondary)",
                }}
              >
                {h.label}
              </button>
            ))}
          </div>

          <label
            className="inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-subtle)",
              color: "var(--text-secondary)",
            }}
          >
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => onUseLlmChange(e.target.checked)}
              className="h-3.5 w-3.5"
              style={{ accentColor: "var(--accent)" }}
            />
            <span>Qwen3 AI</span>
          </label>

          <button
            type="button"
            onClick={onOpenPaperTrade}
            className="tr-btn-secondary px-3.5 py-2 text-xs"
          >
            Paper Trade
          </button>

          <button
            type="button"
            onClick={onRunDeepAnalysis}
            disabled={analyzing}
            className="tr-btn-primary px-4 py-2 text-xs"
          >
            {analyzing ? "Analyzing…" : "Analyze with AI"}
          </button>
        </div>
      </div>

      {analyzing && (
        <div
          className="mt-3.5 space-y-1.5 border-t pt-3"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          <div
            className="flex items-center justify-between text-xs"
            style={{ color: "var(--text-secondary)" }}
          >
            <span className="capitalize">{stageText || "Running RAG & Agents…"}</span>
            <span className="font-mono tr-tabular">{progressPct}%</span>
          </div>
          <div
            className="h-1.5 w-full overflow-hidden rounded-full"
            style={{ backgroundColor: "var(--bg-elevated)" }}
          >
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${Math.max(10, progressPct)}%`,
                backgroundColor: "var(--accent)",
              }}
            />
          </div>
        </div>
      )}
    </header>
  );
}

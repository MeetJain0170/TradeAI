"use client";

import dynamic from "next/dynamic";
import type { ForecastHorizon, QuoteResponse } from "@/lib/api";
import { currencySymbolFor, exchangeLabelFor } from "@/lib/currency";
import type { UIMode } from "@/lib/uiMode";
import Glass3DCard from "@/components/Glass3DCard";
import StaggeredText from "@/components/StaggeredText";

const WebGLMarketField = dynamic(() => import("@/components/WebGLMarketField"), {
  ssr: false,
});

const HORIZONS: {
  key: ForecastHorizon;
  label: string;
  shortHint: string;
  tooltip: string;
}[] = [
  {
    key: "short",
    label: "Short",
    shortHint: "~2 weeks",
    tooltip: "Short · ~2 weeks (10 trading days) — Swing trades, momentum & near-term catalysts",
  },
  {
    key: "medium",
    label: "Medium",
    shortHint: "~1.5 months",
    tooltip: "Medium · ~1.5 months (30 trading days) — Positional trades balancing trend & news",
  },
  {
    key: "long",
    label: "Long",
    shortHint: "~4.5 months",
    tooltip: "Long · ~4.5 months (90 trading days) — Multi-month investing, fundamentals & filings",
  },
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
  analysisElapsedSec = 0,
  lastAnalysisDurationSec = null,
  progressPct,
  stageText,
  onRunDeepAnalysis,
  onOpenPaperTrade,
  canExportTearsheet = false,
  onExportMarkdown,
  onPrintTearsheet,
  uiMode = "consumer",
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
  analysisElapsedSec?: number;
  lastAnalysisDurationSec?: number | null;
  progressPct: number;
  stageText: string;
  onRunDeepAnalysis: () => void;
  onOpenPaperTrade: () => void;
  canExportTearsheet?: boolean;
  onExportMarkdown?: () => void;
  onPrintTearsheet?: () => void;
  uiMode?: UIMode;
}) {
  const price = quote ? Number(quote.price) : null;
  const prevClose = quote?.prev_close ? Number(quote.prev_close) : null;
  const change = price != null && prevClose != null ? price - prevClose : null;
  const changePct =
    change != null && prevClose && prevClose > 0 ? (change / prevClose) * 100 : null;
  const positive = (change ?? 0) >= 0;
  const cur = currencySymbolFor(symbol, quote?.currency);
  const exchangeLabel = exchangeLabelFor(symbol);
  const displayName = canonicalName || quote?.name || symbol;

  return (
    <Glass3DCard as="header" tilt={false} className="overflow-hidden px-5 py-4.5 sm:px-6 sm:py-5">
      {/* Subtle WebGL atmospheric depth horizon that recedes smoothly on scroll */}
      <div
        className="tr-scroll-atmosphere pointer-events-none absolute inset-0 overflow-hidden rounded-[inherit] opacity-55"
        aria-hidden="true"
      >
        <WebGLMarketField variant="ambient" />
        <div
          className="absolute inset-0"
          style={{
            background:
              "linear-gradient(95deg, var(--glass-bg-solid) 15%, transparent 65%, var(--glass-bg-solid) 100%)",
          }}
        />
      </div>

      <div className="relative z-10 grid grid-cols-1 items-center gap-4 xl:grid-cols-12">
        {/* Left 7 cols — Level 1 Display Stock Identity + Dominant Price Metric */}
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2.5 xl:col-span-7 xl:justify-start">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className="rounded-md border px-2 py-0.5 font-mono text-[11px] font-semibold"
                style={{
                  backgroundColor: "var(--accent-soft)",
                  borderColor: "var(--accent-ring)",
                  color: "var(--accent-primary)",
                }}
              >
                {symbol}
              </span>
              <span className="tr-micro-label">{exchangeLabel}</span>
              <button
                type="button"
                onClick={onToggleWatchlist}
                className="tr-press inline-flex items-center gap-1 rounded-lg border px-2.5 py-0.5 text-[11.5px] font-medium"
                style={{
                  backgroundColor: isInWatchlist ? "var(--caution-soft)" : "var(--glass-tile)",
                  borderColor: isInWatchlist ? "var(--cautious)" : "var(--glass-border)",
                  color: isInWatchlist ? "var(--caution-ink)" : "var(--text-secondary)",
                }}
              >
                <svg
                  className="h-3 w-3"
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

            <StaggeredText
              key={displayName}
              text={displayName}
              as="h1"
              className="tr-type-display"
              staggerMs={32}
            />
          </div>

          <div
            className="flex flex-wrap items-baseline gap-2.5 border-l pl-5 max-sm:border-l-0 max-sm:pl-0"
            style={{ borderColor: "var(--glass-border)" }}
          >
            <span className="tr-type-metric">
              {price != null
                ? `${cur}${price.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                : quoteLoading
                  ? "Loading"
                  : "—"}
            </span>
            {change != null && changePct != null && (
              <span
                className="rounded-md px-2 py-0.5 font-mono text-xs font-semibold tr-tabular"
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
              className="tr-press inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium disabled:opacity-40 hover:opacity-80"
              style={{ color: "var(--text-secondary)" }}
            >
              <svg
                className={`h-3.5 w-3.5 ${quoteLoading ? "animate-spin" : ""}`}
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.75}
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0l3.181 3.183a8.25 8.25 0 0013.803-3.7M4.031 9.865a8.25 8.25 0 0113.803-3.7l3.181 3.182m0-4.991v4.99" />
              </svg>
              Refresh
            </button>
          </div>
        </div>

        {/* Right 5 cols — Horizon Selector + Actions + Single Dominant Accent CTA */}
        <div className="flex flex-wrap items-center gap-2 xl:col-span-5 xl:justify-end">
          <div
            className="inline-flex rounded-xl border p-0.5"
            style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
          >
            {HORIZONS.map((h) => (
              <div key={h.key} className="group relative">
                <button
                  type="button"
                  title={h.tooltip}
                  aria-label={h.tooltip}
                  onClick={() => onHorizonChange(h.key)}
                  className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold"
                  style={{
                    backgroundColor: horizon === h.key ? "var(--accent-soft)" : "transparent",
                    color: horizon === h.key ? "var(--accent-primary)" : "var(--text-secondary)",
                  }}
                >
                  {h.label}
                </button>
                <div
                  role="tooltip"
                  className="pointer-events-none absolute left-1/2 top-full z-[70] mt-2 w-52 -translate-x-1/2 rounded-lg border px-2.5 py-1.5 text-center text-[11px] leading-snug opacity-0 shadow-lg transition-opacity duration-150 group-hover:opacity-100"
                  style={{
                    backgroundColor: "var(--bg-canvas)",
                    borderColor: "var(--border-strong)",
                    color: "var(--text-primary)",
                  }}
                >
                  <div className="font-semibold" style={{ color: "var(--accent-primary)" }}>
                    {h.label} ({h.shortHint})
                  </div>
                  <div className="mt-0.5 text-[10.5px]" style={{ color: "var(--text-secondary)" }}>
                    {h.tooltip.split(" — ")[1]}
                  </div>
                </div>
              </div>
            ))}
          </div>

          {uiMode === "dev" && (
            <label
              className="tr-press inline-flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-1.5 text-xs font-medium"
              style={{
                backgroundColor: "var(--glass-tile)",
                borderColor: "var(--glass-border)",
                color: "var(--text-secondary)",
              }}
            >
              <input
                type="checkbox"
                checked={useLlm}
                onChange={(e) => onUseLlmChange(e.target.checked)}
                className="h-3.5 w-3.5"
                style={{ accentColor: "var(--accent-primary)" }}
              />
              <span>Qwen3 AI</span>
            </label>
          )}

          {canExportTearsheet && onExportMarkdown && onPrintTearsheet && (
            <div className="inline-flex items-center gap-1">
              <button
                type="button"
                onClick={onExportMarkdown}
                className="tr-btn-secondary px-2.5 py-2 text-xs"
                title="Download Institutional Research Tearsheet (.md)"
              >
                Export .md
              </button>
              <button
                type="button"
                onClick={onPrintTearsheet}
                className="tr-btn-secondary px-2.5 py-2 text-xs"
                title="Print / Save Institutional Tearsheet as PDF"
              >
                PDF
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={onOpenPaperTrade}
            className="tr-btn-secondary px-3.5 py-2 text-xs"
          >
            Paper Trade
          </button>

          {!analyzing && lastAnalysisDurationSec != null && (
            <span
              className="rounded-lg border px-2.5 py-1.5 font-mono text-[11px] tr-tabular"
              style={{
                borderColor: "var(--glass-border)",
                backgroundColor: "var(--glass-tile)",
                color: "var(--text-secondary)",
              }}
              title="Time taken by the last multi-agent AI analysis"
            >
              ⏱ {lastAnalysisDurationSec.toFixed(1)}s
            </span>
          )}

          <button
            type="button"
            onClick={onRunDeepAnalysis}
            disabled={analyzing}
            className="tr-btn-primary px-4.5 py-2 text-xs font-mono tr-tabular"
          >
            {analyzing ? `Analyzing… ${analysisElapsedSec}s` : "Analyze with AI"}
          </button>
        </div>
      </div>

      {analyzing && (
        <div
          className="relative z-10 mt-4 space-y-1.5 border-t pt-3.5"
          style={{ borderColor: "var(--glass-border)" }}
        >
          <div
            className="flex items-center justify-between text-xs"
            style={{ color: "var(--text-secondary)" }}
          >
            <span className="capitalize">
              {uiMode === "consumer"
                ? "Analyzing price trends, financials, quant regimes & verified filings…"
                : stageText || "Running RAG & Agents…"}
            </span>
            <span className="font-mono tr-tabular">
              {analysisElapsedSec}s · {progressPct}%
            </span>
          </div>
          <div
            className="h-1.5 w-full overflow-hidden rounded-full"
            style={{ backgroundColor: "var(--glass-tile)" }}
          >
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${Math.max(10, progressPct)}%`,
                backgroundColor: "var(--accent-primary)",
                boxShadow: "var(--accent-glow)",
              }}
            />
          </div>
        </div>
      )}
    </Glass3DCard>
  );
}

"use client";

import { useMemo } from "react";
import type { HistoryResponse } from "@/lib/api";
import { latestEMA, latestMACD, latestRSI } from "@/lib/indicators";

function Metric({
  label,
  value,
  sublabel,
  tone = "neutral",
}: {
  label: string;
  value: string;
  sublabel?: string;
  tone?: "neutral" | "positive" | "cyan" | "warning" | "negative";
}) {
  const valueClass = {
    neutral: "text-white/85",
    positive: "text-emerald-300",
    cyan: "text-cyan-300",
    warning: "text-amber-300",
    negative: "text-rose-300",
  }[tone];

  return (
    <div className="tr-panel tr-panel-hover group overflow-hidden px-3.5 py-3">
      <div className="flex items-center justify-between gap-2">
        <p className="eyebrow">{label}</p>
        <span className={`h-1.5 w-1.5 rounded-full ${tone === "positive" ? "bg-emerald-400" : tone === "negative" ? "bg-rose-400" : tone === "cyan" ? "bg-cyan-400" : tone === "warning" ? "bg-amber-400" : "bg-white/20"}`} />
      </div>
      <p className={`mono-num mt-1.5 text-base font-semibold ${valueClass}`}>{value}</p>
      {sublabel && <p className="mono-num mt-1 truncate text-[9px] text-white/25">{sublabel}</p>}
    </div>
  );
}

export default function TechnicalAnalysis({
  history,
}: {
  history: HistoryResponse | null;
}) {
  const closes = useMemo(
    () =>
      (history?.bars ?? [])
        .map((bar) => Number(bar.close))
        .filter((value) => !Number.isNaN(value)),
    [history],
  );

  const hasData = closes.length > 0;
  const rsi = hasData ? latestRSI(closes) : null;
  const ema20 = hasData ? latestEMA(closes, 20) : null;
  const ema50 = hasData ? latestEMA(closes, 50) : null;
  const macd = hasData
    ? latestMACD(closes)
    : { macd: null, signal: null, histogram: null };

  const fmt = (value: number | null) => (value === null ? "—" : value.toFixed(2));

  const rsiTone =
    rsi === null ? "neutral" : rsi >= 70 ? "negative" : rsi <= 30 ? "positive" : "cyan";

  return (
    <div className="w-full">
      <div className="mb-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="status-dot bg-cyan-400/80" />
          <span className="eyebrow">Technical analysis</span>
        </div>
        <span className="rounded-full border border-white/[0.06] bg-white/[0.02] px-2 py-1 text-[9px] uppercase tracking-wider text-white/30">
          OHLCV derived
        </span>
      </div>

      {!history ? (
        <div className="tr-panel border-dashed px-4 py-5 text-center">
          <p className="text-xs text-white/35">Select a symbol to calculate technical indicators.</p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <Metric label="RSI · 14" value={fmt(rsi)} tone={rsiTone} />
            <Metric label="EMA · 20" value={fmt(ema20)} tone="cyan" />
            <Metric label="EMA · 50" value={fmt(ema50)} tone="neutral" />
            <Metric
              label="MACD"
              value={fmt(macd.macd)}
              tone={macd.histogram !== null && macd.histogram >= 0 ? "positive" : "negative"}
              sublabel={
                macd.signal !== null && macd.histogram !== null
                  ? `SIG ${macd.signal.toFixed(2)} · HIST ${macd.histogram.toFixed(2)}`
                  : undefined
              }
            />
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-[9px] text-white/20">
              Calculated locally from <span className="text-white/40">{history.count}</span> OHLCV bars
            </p>
            <p className="mono-num text-[9px] text-white/20">
              {history.symbol} · {history.interval} · {history.period}
            </p>
          </div>
        </>
      )}
    </div>
  );
}

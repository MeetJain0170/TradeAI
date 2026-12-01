"use client";

import { useEffect, useMemo, useState } from "react";
import { fetchPCR, type HistoryResponse, type IndicatorsResponse, type PCRSummary } from "@/lib/api";

function Metric({
  label,
  value,
  tone = "neutral",
  sublabel,
}: {
  label: string;
  value: string;
  tone?: "neutral" | "positive" | "cyan" | "warning" | "negative";
  sublabel?: string;
}) {
  const valueColor = {
    neutral: "var(--text-primary)",
    positive: "var(--positive-ink)",
    cyan: "var(--accent)",
    warning: "var(--caution-ink)",
    negative: "var(--negative-ink)",
  }[tone];

  const dotColor = {
    neutral: "var(--text-muted)",
    positive: "var(--positive)",
    cyan: "var(--accent)",
    warning: "var(--caution)",
    negative: "var(--negative)",
  }[tone];

  return (
    <div
      className="rounded-lg border px-3.5 py-2.5"
      style={{
        backgroundColor: "var(--bg-elevated)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-medium" style={{ color: "var(--text-secondary)" }}>
          {label}
        </p>
        <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: dotColor }} />
      </div>
      <p className="mt-1 font-mono text-sm font-semibold tr-tabular" style={{ color: valueColor }}>
        {value}
      </p>
      {sublabel && (
        <p className="mt-0.5 truncate font-mono text-[10px]" style={{ color: "var(--text-muted)" }}>
          {sublabel}
        </p>
      )}
    </div>
  );
}

function format(value: number | null | undefined, digits = 2) {
  return value == null || !Number.isFinite(value) ? "—" : value.toFixed(digits);
}

function toneForOscillator(value: number | null | undefined, low: number, high: number) {
  if (value == null || !Number.isFinite(value)) return "neutral" as const;
  if (value >= high) return "negative" as const;
  if (value <= low) return "positive" as const;
  return "cyan" as const;
}

function latestValue(data: IndicatorsResponse | null, key: string) {
  if (!data?.bars.length) return null;
  for (let i = data.bars.length - 1; i >= 0; i -= 1) {
    const value = data.bars[i]?.indicators[key];
    if (value != null && Number.isFinite(Number(value))) return Number(value);
  }
  return null;
}

export default function TechnicalAnalysis({
  history,
  indicatorsData,
  indicatorsLoading,
  indicatorsError,
}: {
  history: HistoryResponse | null;
  indicatorsData: IndicatorsResponse | null;
  indicatorsLoading: boolean;
  indicatorsError: string | null;
}) {
  const [pcr, setPcr] = useState<PCRSummary | null>(null);
  const [pcrLoading, setPcrLoading] = useState(false);
  const [pcrError, setPcrError] = useState<string | null>(null);
  const isNse = history?.symbol.trim().toUpperCase().endsWith(".NS") ?? false;

  useEffect(() => {
    if (!history?.symbol || !history.symbol.trim().toUpperCase().endsWith(".NS")) {
      setPcr(null);
      return;
    }

    const controller = new AbortController();
    setPcrLoading(true);
    setPcrError(null);

    fetchPCR(history.symbol, controller.signal)
      .then(setPcr)
      .catch((error) => {
        if (!controller.signal.aborted) {
          setPcr(null);
          setPcrError(error instanceof Error ? error.message : "Options data unavailable.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setPcrLoading(false);
      });

    return () => controller.abort();
  }, [history?.symbol]);

  const values = useMemo(() => ({
    close: latestValue(indicatorsData, "CLOSE"),
    rsi: latestValue(indicatorsData, "RSI14"),
    ema20: latestValue(indicatorsData, "EMA20"),
    ema50: latestValue(indicatorsData, "EMA50"),
    sma200: latestValue(indicatorsData, "SMA200"),
    macd: latestValue(indicatorsData, "MACD"),
    macdSignal: latestValue(indicatorsData, "MACD_SIGNAL"),
    macdHistogram: latestValue(indicatorsData, "MACD_HISTOGRAM"),
    atr: latestValue(indicatorsData, "ATR14"),
    atrPct: latestValue(indicatorsData, "ATR_PERCENT"),
    adx: latestValue(indicatorsData, "ADX14"),
    diPlus: latestValue(indicatorsData, "ADX_POSITIVE"),
    diMinus: latestValue(indicatorsData, "ADX_NEGATIVE"),
    mfi: latestValue(indicatorsData, "MFI14"),
    obv: latestValue(indicatorsData, "OBV"),
    vwap: latestValue(indicatorsData, "VWAP"),
    bbUpper: latestValue(indicatorsData, "BB_UPPER"),
    bbLower: latestValue(indicatorsData, "BB_LOWER"),
    bbPercent: latestValue(indicatorsData, "BB_PERCENT"),
    volatility: latestValue(indicatorsData, "ROLLING_VOLATILITY_20"),
    zScore: latestValue(indicatorsData, "Z_SCORE_20"),
    vpPoc: latestValue(indicatorsData, "VP_POC"),
    vpVah: latestValue(indicatorsData, "VP_VAH"),
    vpVal: latestValue(indicatorsData, "VP_VAL"),
    ichimokuBase: latestValue(indicatorsData, "ICHIMOKU_BASE"),
    ichimokuConversion: latestValue(indicatorsData, "ICHIMOKU_CONVERSION"),
  }), [indicatorsData]);

  if (!history) {
    return (
      <div
        className="rounded-lg border border-dashed px-4 py-5 text-center text-xs"
        style={{ borderColor: "var(--border-subtle)", color: "var(--text-muted)" }}
      >
        Select a symbol to calculate technical indicators.
      </div>
    );
  }

  if (indicatorsError) {
    return (
      <div
        className="rounded-lg border px-4 py-4 text-xs"
        style={{
          borderColor: "var(--negative)",
          backgroundColor: "var(--negative-soft)",
          color: "var(--negative-ink)",
        }}
      >
        {indicatorsError}
      </div>
    );
  }

  return (
    <div className="w-full">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold">Technical Snapshot</span>
          {indicatorsLoading && (
            <span className="text-[11px]" style={{ color: "var(--accent)" }}>
              updating…
            </span>
          )}
        </div>
        {indicatorsData && (
          <div className="flex flex-wrap items-center gap-3 font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
            <span>Schema {indicatorsData.feature_schema_version ?? "—"}</span>
            <span>Warm-up {indicatorsData.warmup_period ?? "—"}</span>
            <span>{indicatorsData.count} bars</span>
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-6">
        <Metric label="RSI · 14" value={format(values.rsi)} tone={toneForOscillator(values.rsi, 30, 70)} />
        <Metric label="EMA · 20" value={format(values.ema20)} tone="cyan" />
        <Metric label="EMA · 50" value={format(values.ema50)} />
        <Metric label="SMA · 200" value={format(values.sma200)} />
        <Metric label="MACD" value={format(values.macd)} tone={values.macdHistogram == null ? "neutral" : values.macdHistogram >= 0 ? "positive" : "negative"} sublabel={`SIG ${format(values.macdSignal)} · HIST ${format(values.macdHistogram)}`} />
        <Metric label="ADX · 14" value={format(values.adx)} tone={values.adx != null && values.adx >= 25 ? "positive" : "neutral"} sublabel={`+DI ${format(values.diPlus)} · -DI ${format(values.diMinus)}`} />
      </div>

      <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-6">
        <Metric label="ATR · 14" value={format(values.atr)} tone="warning" sublabel={`${format(values.atrPct)}% of price`} />
        <Metric label="MFI · 14" value={format(values.mfi)} tone={toneForOscillator(values.mfi, 20, 80)} />
        <Metric label="VWAP" value={format(values.vwap)} tone="cyan" />
        <Metric label="BB %" value={format(values.bbPercent)} tone={toneForOscillator(values.bbPercent, 0.2, 0.8)} />
        <Metric label="VOL · 20" value={format(values.volatility)} tone="warning" />
        <Metric label="Z · 20" value={format(values.zScore)} tone={values.zScore != null && Math.abs(values.zScore) >= 2 ? "warning" : "neutral"} />
      </div>

      <div className="mt-3 grid gap-2 md:grid-cols-3">
        <Metric label="Ichimoku" value={format(values.ichimokuConversion)} tone="cyan" sublabel={`BASE ${format(values.ichimokuBase)}`} />
        <Metric label="Volume POC" value={format(values.vpPoc)} tone="warning" sublabel={`VAH ${format(values.vpVah)} · VAL ${format(values.vpVal)}`} />
        <Metric label="Bollinger" value={format(values.bbUpper)} tone="neutral" sublabel={`UPPER · LOWER ${format(values.bbLower)}`} />
      </div>

      {isNse && (
        <div
          className="mt-3 rounded-lg border px-4 py-3"
          style={{
            backgroundColor: "var(--bg-elevated)",
            borderColor: "var(--border-subtle)",
          }}
        >
          <div className="flex items-center justify-between gap-3">
            <div>
              <p className="text-xs font-semibold">Options Sentiment (NSE PCR)</p>
              <p className="mt-0.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
                Current NSE derivatives open-interest snapshot
              </p>
            </div>
            {pcrLoading && (
              <span className="text-[11px]" style={{ color: "var(--accent)" }}>
                loading…
              </span>
            )}
          </div>
          {pcrError ? (
            <p className="mt-2 text-xs" style={{ color: "var(--text-muted)" }}>
              PCR unavailable: {pcrError}
            </p>
          ) : (
            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-5">
              <Metric label="PCR · OI" value={format(pcr?.put_call_ratio_oi)} tone={pcr?.put_call_ratio_oi != null && pcr.put_call_ratio_oi > 1 ? "positive" : "neutral"} />
              <Metric label="PCR · VOL" value={format(pcr?.put_call_ratio_volume)} tone={pcr?.put_call_ratio_volume != null && pcr.put_call_ratio_volume > 1 ? "positive" : "neutral"} />
              <Metric label="PUT OI" value={formatCompact(pcr?.put_open_interest)} />
              <Metric label="CALL OI" value={formatCompact(pcr?.call_open_interest)} />
              <Metric label="MAX PAIN" value={format(pcr?.max_pain)} tone="warning" />
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function formatCompact(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value)) return "—";
  if (Math.abs(value) >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (Math.abs(value) >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (Math.abs(value) >= 1e3) return `${(value / 1e3).toFixed(2)}K`;
  return value.toFixed(0);
}

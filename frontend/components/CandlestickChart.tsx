"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { IChartApi, ISeriesApi, Time } from "lightweight-charts";
import {
  fetchIndicators,
  type HistoryResponse,
  type IndicatorsResponse,
} from "@/lib/api";
import TechnicalAnalysis from "@/components/TechnicalAnalysis";
import {
  INDICATORS,
  INDICATOR_CATEGORIES,
  extractLinePoints,
  type IndicatorId,
} from "@/lib/indicators";
import { getChartTheme } from "@/lib/theme";

const PERIODS = [
  { value: "1d", label: "1D" },
  { value: "5d", label: "5D" },
  { value: "1mo", label: "1M" },
  { value: "3mo", label: "3M" },
  { value: "6mo", label: "6M" },
  { value: "1y", label: "1Y" },
  { value: "5y", label: "5Y" },
  { value: "max", label: "MAX" },
];

type ChartProps = {
  symbol: string;
  history: HistoryResponse | null;
  loading: boolean;
  error: string | null;
  period: string;
  onPeriodChange: (period: string) => void;
  currentPrice: number | null;
};

function toChartTime(ts: string, intraday: boolean): Time {
  const d = new Date(ts);
  if (intraday) return Math.floor(d.getTime() / 1000) as Time;
  return d.toISOString().slice(0, 10) as Time;
}

function formatPrice(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "—";
  return val.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatVolume(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "—";
  if (val >= 1e9) return `${(val / 1e9).toFixed(2)}B`;
  if (val >= 1e6) return `${(val / 1e6).toFixed(2)}M`;
  if (val >= 1e3) return `${(val / 1e3).toFixed(1)}K`;
  return String(Math.round(val));
}

export default function CandlestickChart({
  symbol,
  history,
  loading,
  error,
  period,
  onPeriodChange,
  currentPrice,
}: ChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const overlaySeriesRef = useRef<Record<string, ISeriesApi<"Line">[]>>({});

  const oscContainersRef = useRef<Record<string, HTMLDivElement | null>>({});
  const oscChartsRef = useRef<Record<string, IChartApi>>({});

  const [selectedIndicators, setSelectedIndicators] = useState<IndicatorId[]>(["ema20"]);
  const [indicatorMenuOpen, setIndicatorMenuOpen] = useState(false);
  const [indicatorsData, setIndicatorsData] = useState<IndicatorsResponse | null>(null);
  const [indicatorsLoading, setIndicatorsLoading] = useState(false);
  const [indicatorsError, setIndicatorsError] = useState<string | null>(null);
  const [themeTick, setThemeTick] = useState(0);

  const isIntraday = period === "1d" || period === "5d";

  // Watch dark/light theme attribute changes so chart colors stay in sync
  useEffect(() => {
    const observer = new MutationObserver(() => setThemeTick((t) => t + 1));
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => observer.disconnect();
  }, []);

  // Fetch backend technical indicators for current symbol + period
  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    setIndicatorsLoading(true);
    setIndicatorsError(null);

    fetchIndicators(symbol, period, "1d", controller.signal)
      .then((res) => {
        if (!cancelled && !controller.signal.aborted) setIndicatorsData(res);
      })
      .catch((err) => {
        if (controller.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) {
          return;
        }
        if (!cancelled) setIndicatorsError("Unable to load technical indicators.");
      })
      .finally(() => {
        if (!cancelled && !controller.signal.aborted) setIndicatorsLoading(false);
      });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [symbol, period]);

  // Initialize main candlestick + volume chart
  useEffect(() => {
    let disposed = false;
    let resizeObserver: ResizeObserver | null = null;

    async function init() {
      if (!containerRef.current) return;
      const { createChart, ColorType, CrosshairMode } = await import("lightweight-charts");
      if (disposed || !containerRef.current) return;

      const t = getChartTheme();
      const chart = createChart(containerRef.current, {
        layout: {
          background: { type: ColorType.Solid, color: "transparent" },
          textColor: t.text,
          fontFamily: "var(--font-geist-mono), ui-monospace, monospace",
        },
        grid: {
          vertLines: { color: t.grid },
          horzLines: { color: t.grid },
        },
        crosshair: {
          mode: CrosshairMode.Normal,
          vertLine: { color: t.crosshair, width: 1, style: 3, labelBackgroundColor: t.crosshairLabel },
          horzLine: { color: t.crosshair, width: 1, style: 3, labelBackgroundColor: t.crosshairLabel },
        },
        rightPriceScale: { borderColor: t.border, textColor: t.text },
        timeScale: {
          borderColor: t.border,
          timeVisible: true,
          secondsVisible: false,
          rightOffset: 6,
          barSpacing: 8,
          minBarSpacing: 2,
        },
        autoSize: true,
      });

      const isLight = document.documentElement.getAttribute("data-theme") === "light";
      const upHex = isLight ? "#266b43" : "#52a472";
      const downHex = isLight ? "#a83232" : "#cf5656";

      const candleSeries = chart.addCandlestickSeries({
        upColor: upHex,
        downColor: downHex,
        borderUpColor: upHex,
        borderDownColor: downHex,
        wickUpColor: upHex,
        wickDownColor: downHex,
      });

      const volumeSeries = chart.addHistogramSeries({
        priceFormat: { type: "volume" },
        priceScaleId: "",
      });
      volumeSeries.priceScale().applyOptions({
        scaleMargins: { top: 0.82, bottom: 0 },
      });

      chartRef.current = chart;
      candleSeriesRef.current = candleSeries;
      volumeSeriesRef.current = volumeSeries;

      resizeObserver = new ResizeObserver(() => {
        if (containerRef.current && chartRef.current) {
          chartRef.current.applyOptions({ width: containerRef.current.clientWidth });
        }
      });
      resizeObserver.observe(containerRef.current);
    }

    void init();

    return () => {
      disposed = true;
      resizeObserver?.disconnect();
      overlaySeriesRef.current = {};
      chartRef.current?.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
    };
  }, [themeTick]);

  // Populate OHLCV candles + overlay indicators
  useEffect(() => {
    const chart = chartRef.current;
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    if (!chart || !candleSeries || !volumeSeries || !history?.bars.length) return;

    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    const upVol = isLight ? "rgba(38, 107, 67, 0.28)" : "rgba(82, 164, 114, 0.28)";
    const downVol = isLight ? "rgba(168, 50, 50, 0.28)" : "rgba(207, 86, 86, 0.28)";

    const seen = new Set<string>();
    const candles: { time: Time; open: number; high: number; low: number; close: number }[] = [];
    const volumes: { time: Time; value: number; color: string }[] = [];

    for (const bar of history.bars) {
      const t = toChartTime(bar.timestamp, isIntraday);
      const k = String(t);
      if (seen.has(k)) continue;
      seen.add(k);
      const o = Number(bar.open);
      const h = Number(bar.high);
      const l = Number(bar.low);
      const c = Number(bar.close);
      if (![o, h, l, c].every(Number.isFinite)) continue;
      candles.push({ time: t, open: o, high: h, low: l, close: c });
      volumes.push({
        time: t,
        value: Number(bar.volume) || 0,
        color: c >= o ? upVol : downVol,
      });
    }

    candleSeries.setData(candles);
    volumeSeries.setData(volumes);

    // Clear previous overlay series
    for (const list of Object.values(overlaySeriesRef.current)) {
      for (const s of list) {
        try {
          chart.removeSeries(s);
        } catch {
          /* ignore */
        }
      }
    }
    overlaySeriesRef.current = {};

    // Add selected overlay indicators
    for (const id of selectedIndicators) {
      const def = INDICATORS.find((item) => item.id === id && item.overlay);
      if (!def) continue;
      const added: ISeriesApi<"Line">[] = [];
      for (const spec of def.series) {
        const pts = extractLinePoints(indicatorsData, spec.key, toChartTime, isIntraday);
        if (!pts.length) continue;
        const line = chart.addLineSeries({
          color: spec.color,
          lineWidth: spec.lineWidth ?? 2,
          lineStyle: spec.lineStyle ?? 0,
          priceLineVisible: false,
          lastValueVisible: false,
          title: spec.title,
        });
        line.setData(pts);
        added.push(line);
      }
      if (added.length) overlaySeriesRef.current[id] = added;
    }

    chart.timeScale().fitContent();
  }, [history, indicatorsData, selectedIndicators, isIntraday, themeTick]);

  const selectedOscillators = useMemo(
    () => INDICATORS.filter((ind) => !ind.overlay && selectedIndicators.includes(ind.id)),
    [selectedIndicators],
  );

  // Render separate oscillator sub-charts
  useEffect(() => {
    let disposed = false;

    async function renderOscillators() {
      const { createChart, ColorType, CrosshairMode } = await import("lightweight-charts");
      if (disposed) return;

      // Remove stale oscillator charts
      for (const [id, ch] of Object.entries(oscChartsRef.current)) {
        try {
          ch.remove();
        } catch {
          /* ignore */
        }
        delete oscChartsRef.current[id];
      }

      const t = getChartTheme();
      for (const osc of selectedOscillators) {
        const el = oscContainersRef.current[osc.id];
        if (!el) continue;
        const oscChart = createChart(el, {
          layout: {
            background: { type: ColorType.Solid, color: "transparent" },
            textColor: t.textMuted,
            fontFamily: "var(--font-geist-mono), ui-monospace, monospace",
          },
          grid: { vertLines: { color: t.grid }, horzLines: { color: t.grid } },
          crosshair: { mode: CrosshairMode.Normal },
          rightPriceScale: { borderColor: t.border, textColor: t.textMuted },
          timeScale: { borderColor: t.border, timeVisible: true, rightOffset: 6 },
          autoSize: true,
        });

        for (const spec of osc.series) {
          const pts = extractLinePoints(indicatorsData, spec.key, toChartTime, isIntraday);
          if (!pts.length) continue;
          const line = oscChart.addLineSeries({
            color: spec.color,
            lineWidth: spec.lineWidth ?? 2,
            lineStyle: spec.lineStyle ?? 0,
            priceLineVisible: false,
            title: spec.title,
          });
          line.setData(pts);
        }
        oscChart.timeScale().fitContent();
        oscChartsRef.current[osc.id] = oscChart;
      }
    }

    void renderOscillators();

    return () => {
      disposed = true;
      for (const [id, ch] of Object.entries(oscChartsRef.current)) {
        try {
          ch.remove();
        } catch {
          /* ignore */
        }
        delete oscChartsRef.current[id];
      }
    };
  }, [selectedOscillators, indicatorsData, isIntraday, themeTick]);

  const toggleIndicator = (id: IndicatorId) => {
    setSelectedIndicators((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const latestBar = history?.bars.length ? history.bars[history.bars.length - 1] : null;
  const latestOpen = latestBar ? Number(latestBar.open) : null;
  const latestHigh = latestBar ? Number(latestBar.high) : null;
  const latestLow = latestBar ? Number(latestBar.low) : null;
  const latestClose = latestBar ? Number(latestBar.close) : null;
  const latestVolume = latestBar ? Number(latestBar.volume) : null;
  const latestPositive =
    latestOpen != null && latestClose != null ? latestClose >= latestOpen : true;

  return (
    <section className="tr-surface p-6 space-y-5 tr-fade-in">
      {/* Header & Timeframe Selector */}
      <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="font-editorial text-xl font-semibold">
              Price Chart · {symbol}
            </h2>
            {latestBar?.provider && (
              <span
                className="rounded px-2 py-0.5 font-mono text-[11px] uppercase"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  color: "var(--text-secondary)",
                }}
              >
                {latestBar.provider}
              </span>
            )}
            {currentPrice != null && (
              <span className="font-mono text-base font-semibold tr-tabular" style={{ color: "var(--accent)" }}>
                {formatPrice(currentPrice)}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs" style={{ color: "var(--text-secondary)" }}>
            Interactive OHLCV candlesticks, volume, and 34 backend-computed technical indicators
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            className="inline-flex flex-wrap rounded-lg border p-0.5"
            style={{
              backgroundColor: "var(--bg-elevated)",
              borderColor: "var(--border-subtle)",
            }}
          >
            {PERIODS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => onPeriodChange(p.value)}
                className="rounded-md px-2.5 py-1 text-xs font-medium transition"
                style={{
                  backgroundColor: period === p.value ? "var(--bg-surface)" : "transparent",
                  color: period === p.value ? "var(--text-primary)" : "var(--text-secondary)",
                }}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className="relative">
            <button
              type="button"
              onClick={() => setIndicatorMenuOpen((o) => !o)}
              className="tr-btn-secondary flex items-center gap-2 px-3 py-1.5 text-xs"
            >
              <span>Indicators</span>
              {selectedIndicators.length > 0 && (
                <span
                  className="rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                  style={{
                    backgroundColor: "var(--accent-soft)",
                    color: "var(--accent)",
                  }}
                >
                  {selectedIndicators.length}
                </span>
              )}
            </button>

            {indicatorMenuOpen && (
              <div
                className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-xl border shadow-xl"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-strong)",
                }}
              >
                <div
                  className="flex items-center justify-between border-b px-4 py-2.5"
                  style={{ borderColor: "var(--border-subtle)" }}
                >
                  <span className="text-xs font-semibold">Technical Indicators (34)</span>
                  <button
                    type="button"
                    onClick={() => setSelectedIndicators([])}
                    className="text-xs hover:underline"
                    style={{ color: "var(--negative-ink)" }}
                  >
                    Clear all
                  </button>
                </div>
                <div className="max-h-80 overflow-y-auto p-2">
                  {INDICATOR_CATEGORIES.map((category) => (
                    <div key={category} className="mb-3 last:mb-0">
                      <div
                        className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider"
                        style={{ color: "var(--text-muted)" }}
                      >
                        {category}
                      </div>
                      {INDICATORS.filter((i) => i.category === category).map((ind) => {
                        const active = selectedIndicators.includes(ind.id);
                        return (
                          <button
                            key={ind.id}
                            type="button"
                            onClick={() => toggleIndicator(ind.id)}
                            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition"
                            style={{
                              backgroundColor: active ? "var(--accent-soft)" : "transparent",
                              color: active ? "var(--text-primary)" : "var(--text-secondary)",
                            }}
                          >
                            <div className="min-w-0">
                              <div className="font-medium">{ind.label}</div>
                              <div className="truncate text-[10px]" style={{ color: "var(--text-muted)" }}>
                                {ind.description}
                              </div>
                            </div>
                            <span
                              className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[9px]"
                              style={{
                                backgroundColor: "var(--bg-elevated)",
                                color: ind.overlay ? "var(--positive-ink)" : "var(--accent)",
                              }}
                            >
                              {ind.overlay ? "CHART" : "PANEL"}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* OHLCV Strip */}
      {latestBar && (
        <div
          className="grid grid-cols-2 gap-4 border-y py-3 sm:grid-cols-5"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          {[
            { label: "Open", val: formatPrice(latestOpen), color: "var(--text-primary)" },
            { label: "High", val: formatPrice(latestHigh), color: "var(--positive-ink)" },
            { label: "Low", val: formatPrice(latestLow), color: "var(--negative-ink)" },
            {
              label: "Close",
              val: formatPrice(latestClose),
              color: latestPositive ? "var(--positive-ink)" : "var(--negative-ink)",
            },
            { label: "Volume", val: formatVolume(latestVolume), color: "var(--text-primary)" },
          ].map((stat) => (
            <div key={stat.label}>
              <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                {stat.label}
              </div>
              <div
                className="mt-0.5 font-mono text-sm font-semibold tr-tabular"
                style={{ color: stat.color }}
              >
                {stat.val}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Active Indicator Pills */}
      {selectedIndicators.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {selectedIndicators.map((id) => {
            const ind = INDICATORS.find((item) => item.id === id);
            if (!ind) return null;
            return (
              <button
                key={id}
                type="button"
                onClick={() => toggleIndicator(id)}
                className="inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium"
                style={{
                  backgroundColor: "var(--accent-soft)",
                  color: "var(--accent)",
                }}
              >
                <span>{ind.label}</span>
                <span>×</span>
              </button>
            );
          })}
        </div>
      )}

      {/* Main Chart + Oscillator Panels */}
      <div
        className="relative overflow-hidden rounded-xl border"
        style={{
          backgroundColor: "var(--bg-canvas)",
          borderColor: "var(--border-subtle)",
        }}
      >
        {loading && (
          <div
            className="absolute inset-0 z-20 flex flex-col items-center justify-center backdrop-blur-sm"
            style={{ backgroundColor: "rgba(17, 16, 14, 0.55)" }}
          >
            <div
              className="h-7 w-7 animate-spin rounded-full border-2 border-t-transparent"
              style={{ borderColor: "var(--accent)", borderTopColor: "transparent" }}
            />
            <p className="mt-3 text-xs" style={{ color: "var(--text-secondary)" }}>
              Loading market history…
            </p>
          </div>
        )}

        {!loading && error && (
          <div className="flex h-72 flex-col items-center justify-center px-6 text-center">
            <p className="text-sm font-semibold" style={{ color: "var(--negative-ink)" }}>
              Unable to load market history
            </p>
            <p className="mt-1 max-w-md text-xs" style={{ color: "var(--text-secondary)" }}>
              {error}
            </p>
          </div>
        )}

        <div
          ref={containerRef}
          className={error && !loading ? "hidden" : "h-[clamp(320px,50vw,440px)] w-full"}
        />

        {selectedOscillators.map((osc) => (
          <div
            key={osc.id}
            className="border-t"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            <div className="flex items-center justify-between px-3 pt-2 text-xs">
              <span className="font-mono font-semibold" style={{ color: "var(--text-secondary)" }}>
                {osc.label}
              </span>
              <span className="font-mono text-[10px]" style={{ color: "var(--text-muted)" }}>
                {osc.description}
              </span>
            </div>
            <div
              ref={(el) => {
                oscContainersRef.current[osc.id] = el;
              }}
              className="h-32 w-full"
            />
          </div>
        ))}
      </div>

      {/* Footer Meta */}
      {history && (
        <div
          className="flex flex-wrap items-center justify-between gap-2 text-xs"
          style={{ color: "var(--text-muted)" }}
        >
          <span className="font-mono">
            {history.count} bars · {history.interval} · {history.period.toUpperCase()}
          </span>
          {latestBar && (
            <span className="font-mono">
              Latest candle: {new Date(latestBar.timestamp).toLocaleString()}
            </span>
          )}
        </div>
      )}

      {/* Technical Summary */}
      <div className="border-t pt-4" style={{ borderColor: "var(--border-subtle)" }}>
        <TechnicalAnalysis
          history={history}
          indicatorsData={indicatorsData}
          indicatorsLoading={indicatorsLoading}
          indicatorsError={indicatorsError}
        />
      </div>
    </section>
  );
}

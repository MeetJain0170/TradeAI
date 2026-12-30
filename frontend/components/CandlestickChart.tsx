"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { IChartApi, ISeriesApi, Time } from "lightweight-charts";
import {
  fetchIndicators,
  fetchMarkovRegime,
  type HistoryResponse,
  type IndicatorsResponse,
  type MarkovRegimeResponse,
  type MultiAgentAnalysisResponse,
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
  agentResult?: MultiAgentAnalysisResponse | null;
};

function toChartTime(ts: string, intraday: boolean): Time {
  const d = new Date(ts);
  if (intraday) return Math.floor(d.getTime() / 1000) as Time;
  return d.toISOString().slice(0, 10) as Time;
}

function formatPrice(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "-";
  return val.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatVolume(val: number | null | undefined): string {
  if (val == null || !Number.isFinite(val)) return "-";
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
  agentResult,
}: ChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const overlaySeriesRef = useRef<Record<string, ISeriesApi<"Line">[]>>({});
  const priceLinesRef = useRef<ReturnType<ISeriesApi<"Candlestick">["createPriceLine"]>[]>([]);

  const oscContainersRef = useRef<Record<string, HTMLDivElement | null>>({});
  const oscChartsRef = useRef<Record<string, IChartApi>>({});

  const [selectedIndicators, setSelectedIndicators] = useState<IndicatorId[]>(["ema20"]);
  const [aiSynced, setAiSynced] = useState(false);

  // Auto-apply only the indicators selected by ChartPatternAgent when AI analysis completes
  useEffect(() => {
    const recIds = agentResult?.chart_annotations?.recommended_indicators;
    if (!recIds?.length) {
      setAiSynced(false);
      return;
    }
    const valid = recIds.filter((id): id is IndicatorId =>
      INDICATORS.some((ind) => ind.id === id),
    );
    if (valid.length > 0) {
      setSelectedIndicators(valid);
      setAiSynced(true);
    }
  }, [agentResult?.run_id, agentResult?.chart_annotations?.recommended_indicators]);
  const [indicatorMenuOpen, setIndicatorMenuOpen] = useState(false);
  const indicatorMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!indicatorMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (indicatorMenuRef.current && !indicatorMenuRef.current.contains(e.target as Node)) {
        setIndicatorMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIndicatorMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [indicatorMenuOpen]);
  const [indicatorsData, setIndicatorsData] = useState<IndicatorsResponse | null>(null);
  const [indicatorsLoading, setIndicatorsLoading] = useState(false);
  const [indicatorsError, setIndicatorsError] = useState<string | null>(null);
  const [showMarkovHud, setShowMarkovHud] = useState(true);
  const [markovHud, setMarkovHud] = useState<MarkovRegimeResponse | null>(null);
  const [themeTick, setThemeTick] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    setMarkovHud(null);
    fetchMarkovRegime(symbol, "3y", "vol_normalized", ctrl.signal)
      .then((res) => {
        if (!ctrl.signal.aborted && res.available) setMarkovHud(res);
      })
      .catch(() => {});
    return () => ctrl.abort();
  }, [symbol]);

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
      const upHex = isLight ? "#059669" : "#10b981";
      const downHex = isLight ? "#e11d48" : "#f43f5e";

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
    const upVol = isLight ? "rgba(5, 150, 105, 0.25)" : "rgba(16, 185, 129, 0.25)";
    const downVol = isLight ? "rgba(225, 29, 72, 0.25)" : "rgba(244, 63, 94, 0.25)";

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

    // Draw AI Stop-Loss & Target price lines if available
    for (const pl of priceLinesRef.current) {
      try {
        candleSeries.removePriceLine(pl);
      } catch {
        /* ignore */
      }
    }
    priceLinesRef.current = [];
    const ann = agentResult?.chart_annotations;
    if (ann && candles.length > 0) {
      const levels: { price: number | null; title: string; color: string }[] = [
        { price: ann.stop_loss, title: "SL", color: isLight ? "#e11d48" : "#f43f5e" },
        { price: ann.target_1, title: "T1", color: isLight ? "#059669" : "#10b981" },
        { price: ann.target_2, title: "T2", color: isLight ? "#0284c7" : "#00e5ff" },
      ];
      for (const lv of levels) {
        if (lv.price != null && Number.isFinite(lv.price)) {
          priceLinesRef.current.push(
            candleSeries.createPriceLine({
              price: lv.price,
              color: lv.color,
              lineWidth: 1,
              lineStyle: 2,
              axisLabelVisible: true,
              title: lv.title,
            }),
          );
        }
      }
    }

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
  }, [history, indicatorsData, selectedIndicators, isIntraday, themeTick, agentResult]);

  const selectedOscillators = useMemo(
    () => INDICATORS.filter((ind) => !ind.overlay && selectedIndicators.includes(ind.id)),
    [selectedIndicators],
  );

  // Render separate oscillator sub-charts
  useEffect(() => {
    let disposed = false;

    const charts = oscChartsRef.current;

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
      for (const [id, ch] of Object.entries(charts)) {
        try {
          ch.remove();
        } catch {
          /* ignore */
        }
        delete charts[id];
      }
    };
  }, [selectedOscillators, indicatorsData, isIntraday, themeTick]);

  const toggleIndicator = (id: IndicatorId) => {
    setSelectedIndicators((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const latestBar = history?.bars?.length ? history.bars[history.bars.length - 1] : null;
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
            <h2 className="tr-section-title">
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
            className="inline-flex flex-wrap rounded-xl border p-0.5"
            style={{
              backgroundColor: "var(--glass-tile)",
              borderColor: "var(--glass-border)",
            }}
          >
            {PERIODS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => onPeriodChange(p.value)}
                className="tr-press rounded-lg px-2.5 py-1 text-xs font-semibold"
                style={{
                  backgroundColor: period === p.value ? "var(--accent-soft)" : "transparent",
                  color: period === p.value ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {p.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setShowMarkovHud((v) => !v)}
            className="tr-btn-secondary flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold"
            style={{
              backgroundColor: showMarkovHud ? "var(--accent-soft)" : undefined,
              color: showMarkovHud ? "var(--accent-primary)" : undefined,
              borderColor: showMarkovHud ? "var(--accent-primary)" : undefined,
            }}
          >
            <span>Markov Matrix</span>
          </button>

          <div ref={indicatorMenuRef} className="relative z-30">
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
                className="tr-fade-in fixed inset-x-3 bottom-20 z-[95] overflow-hidden rounded-xl border sm:absolute sm:inset-x-auto sm:bottom-auto sm:right-0 sm:mt-2 sm:w-80"
                style={{
                  backgroundColor: "var(--bg-surface)",
                  borderColor: "var(--border-strong)",
                  boxShadow: "0 22px 52px rgba(0, 0, 0, 0.52)",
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
                <div
                  data-lenis-prevent
                  onWheel={(e) => e.stopPropagation()}
                  className="max-h-80 overflow-y-auto overscroll-contain p-2"
                >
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
            <div key={stat.label} className={stat.label === "Volume" ? "col-span-2 sm:col-span-1" : undefined}>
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

      {/* AI Chartist Reading Banner (when analyzed) */}
      {agentResult?.chart_annotations && (
        <div
          className="tr-glass-tile flex flex-wrap items-center justify-between gap-3 px-4 py-3"
        >
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className="rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold"
                style={{
                  backgroundColor: "var(--accent-soft)",
                  color: "var(--accent-primary)",
                }}
              >
                AI Chartist · {agentResult.chart_annotations.trend_verdict}
              </span>
              {aiSynced && (
                <span className="text-xs font-medium" style={{ color: "var(--positive-ink)" }}>
                  Auto-selected {selectedIndicators.length} signal indicator(s) + SL/Target lines
                </span>
              )}
            </div>
            <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
              {agentResult.chart_annotations.summary}
            </p>
          </div>
          {agentResult.chart_annotations.detected_patterns.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {agentResult.chart_annotations.detected_patterns.map((pat) => (
                <span
                  key={pat}
                  className="rounded-md border px-2 py-0.5 text-xs font-medium"
                  style={{
                    backgroundColor: "var(--glass-bg)",
                    borderColor: "var(--glass-border)",
                    color: "var(--text-primary)",
                  }}
                >
                  {pat}
                </span>
              ))}
            </div>
          )}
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
        {/* Native Floating 3x3 Markov Transition Matrix & HMM Confirmation HUD (Better than TradingView Pine Script) */}
        {showMarkovHud && markovHud?.available && (
          <div
            className="pointer-events-auto absolute right-3 top-3 z-20 hidden w-[275px] rounded-xl border p-3 shadow-lg backdrop-blur-md md:block"
            style={{
              backgroundColor: "rgba(15, 23, 42, 0.84)",
              borderColor: "var(--border-strong)",
              color: "#f8fafc",
            }}
          >
            <div className="flex items-center justify-between gap-2 text-[10px] font-bold uppercase tracking-wider">
              <span style={{ color: "#38bdf8" }}>Markov Regime HUD</span>
              <span
                className="rounded px-1.5 py-0.5 font-mono"
                style={{
                  backgroundColor: markovHud.current_state.consensus.includes("BULL")
                    ? "rgba(16, 185, 129, 0.22)"
                    : markovHud.current_state.consensus.includes("BEAR")
                      ? "rgba(239, 68, 68, 0.22)"
                      : "rgba(148, 163, 184, 0.22)",
                  color: markovHud.current_state.consensus.includes("BULL")
                    ? "#6ee7b7"
                    : markovHud.current_state.consensus.includes("BEAR")
                      ? "#fca5a5"
                      : "#cbd5e1",
                }}
              >
                {markovHud.current_state.observable} · {markovHud.current_stickiness_pct}% Sticky
              </span>
            </div>

            <table className="mt-2 w-full text-center font-mono text-[10.5px] tr-tabular">
              <thead>
                <tr className="text-[9.5px]" style={{ color: "#94a3b8" }}>
                  <th className="py-0.5 text-left">Now</th>
                  <th className="py-0.5">→B</th>
                  <th className="py-0.5">→S</th>
                  <th className="py-0.5">→R</th>
                </tr>
              </thead>
              <tbody>
                {(["BULL", "SIDEWAYS", "BEAR"] as const).map((row) => {
                  const activeRow = markovHud.current_state.observable === row;
                  return (
                    <tr
                      key={row}
                      style={{
                        backgroundColor: activeRow ? "rgba(56, 189, 248, 0.16)" : undefined,
                        fontWeight: activeRow ? 700 : 500,
                      }}
                    >
                      <td className="py-0.5 text-left text-[10px]" style={{ color: activeRow ? "#38bdf8" : "#cbd5e1" }}>
                        {row === "SIDEWAYS" ? "SIDE" : row}
                      </td>
                      <td className="py-0.5" style={{ color: "#6ee7b7" }}>
                        {markovHud.matrices_pct.P1[row].BULL.toFixed(0)}%
                      </td>
                      <td className="py-0.5" style={{ color: "#cbd5e1" }}>
                        {markovHud.matrices_pct.P1[row].SIDEWAYS.toFixed(0)}%
                      </td>
                      <td className="py-0.5" style={{ color: "#fca5a5" }}>
                        {markovHud.matrices_pct.P1[row].BEAR.toFixed(0)}%
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>

            <div className="mt-2 flex items-center justify-between border-t pt-1.5 font-mono text-[10px]" style={{ borderColor: "rgba(148, 163, 184, 0.2)" }}>
              <span style={{ color: "#94a3b8" }}>
                HMM: <strong style={{ color: "#f8fafc" }}>{markovHud.current_state.hmm_forward}</strong> · Jump: <strong style={{ color: "#f8fafc" }}>{markovHud.current_state.jump_model}</strong>
              </span>
              <span style={{ color: markovHud.signals.markov_signal_1d >= 0 ? "#6ee7b7" : "#fca5a5", fontWeight: 700 }}>
                {markovHud.signals.markov_signal_1d >= 0 ? "+" : ""}
                {(markovHud.signals.markov_signal_1d * 100).toFixed(0)}%
              </span>
            </div>
          </div>
        )}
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

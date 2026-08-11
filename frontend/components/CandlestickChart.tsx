"use client";

import { useEffect, useRef, useState } from "react";
import type { HistoryResponse } from "@/lib/api";
import TechnicalAnalysis from "@/components/TechnicalAnalysis";

import {
  computeEMASeries,
  computeSMASeries,
  computeBollingerBands,
  computeVWAP,
  computeATR,
  computeOBV,
  computeStochastic,
  computeCCI,
  computeROC,
  computeRSISeries,
  computeMACDSeries,
} from "@/lib/indicators";

/* ============================================================
   TIME PERIODS
   ============================================================ */

const PERIODS: { value: string; label: string }[] = [
  { value: "1d", label: "1D" },
  { value: "5d", label: "5D" },
  { value: "1mo", label: "1M" },
  { value: "3mo", label: "3M" },
  { value: "6mo", label: "6M" },
  { value: "1y", label: "1Y" },
  { value: "5y", label: "5Y" },
  { value: "max", label: "MAX" },
];

/* ============================================================
   INDICATORS
   ============================================================ */

type IndicatorId =
  | "ema9"
  | "ema20"
  | "ema50"
  | "ema200"
  | "sma20"
  | "sma50"
  | "bollinger"
  | "vwap"
  | "rsi"
  | "macd"
  | "atr"
  | "obv"
  | "stochastic"
  | "cci"
  | "roc";

type IndicatorDefinition = {
  id: IndicatorId;
  label: string;
  description: string;
  category:
    | "Trend"
    | "Volatility"
    | "Volume"
    | "Momentum";
  overlay: boolean;
};

const INDICATORS: IndicatorDefinition[] = [
  {
    id: "ema9",
    label: "EMA 9",
    description: "Fast intraday exponential moving average",
    category: "Trend",
    overlay: true,
  },
  {
    id: "ema20",
    label: "EMA 20",
    description: "20-period exponential moving average",
    category: "Trend",
    overlay: true,
  },
  {
    id: "ema50",
    label: "EMA 50",
    description: "50-period exponential moving average",
    category: "Trend",
    overlay: true,
  },
  {
    id: "ema200",
    label: "EMA 200",
    description: "Long-term trend reference",
    category: "Trend",
    overlay: true,
  },
  {
    id: "sma20",
    label: "SMA 20",
    description: "20-period simple moving average",
    category: "Trend",
    overlay: true,
  },
  {
    id: "sma50",
    label: "SMA 50",
    description: "50-period simple moving average",
    category: "Trend",
    overlay: true,
  },
  {
    id: "bollinger",
    label: "Bollinger Bands",
    description: "20-period bands with 2 standard deviations",
    category: "Volatility",
    overlay: true,
  },
  {
    id: "vwap",
    label: "VWAP",
    description: "Volume weighted average price",
    category: "Volume",
    overlay: true,
  },
  {
    id: "rsi",
    label: "RSI 14",
    description: "Relative strength index",
    category: "Momentum",
    overlay: false,
  },
  {
    id: "macd",
    label: "MACD",
    description: "Trend and momentum oscillator",
    category: "Momentum",
    overlay: false,
  },
  {
    id: "atr",
    label: "ATR 14",
    description: "Average true range",
    category: "Volatility",
    overlay: false,
  },
  {
    id: "obv",
    label: "OBV",
    description: "On-balance volume",
    category: "Volume",
    overlay: false,
  },
  {
    id: "stochastic",
    label: "Stochastic",
    description: "%K and %D oscillator",
    category: "Momentum",
    overlay: false,
  },
  {
    id: "cci",
    label: "CCI 20",
    description: "Commodity channel index",
    category: "Momentum",
    overlay: false,
  },
  {
    id: "roc",
    label: "ROC 12",
    description: "Rate of change",
    category: "Momentum",
    overlay: false,
  },
];

/* ============================================================
   TYPES
   ============================================================ */

type ChartProps = {
  symbol: string;
  history: HistoryResponse | null;
  loading: boolean;
  error: string | null;
  period: string;
  onPeriodChange: (period: string) => void;
  currentPrice: number | null;
};

type IndicatorBar = {
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

/* ============================================================
   COMPONENT
   ============================================================ */

export default function CandlestickChart({
  symbol,
  history,
  loading,
  error,
  period,
  onPeriodChange,
  currentPrice,
}: ChartProps) {
  /* ==========================================================
     MAIN CHART REFS
     ========================================================== */

  const containerRef =
    useRef<HTMLDivElement | null>(null);

  const chartRef =
    useRef<import("lightweight-charts").IChartApi | null>(
      null,
    );

  const candleSeriesRef =
    useRef<
      import("lightweight-charts").ISeriesApi<"Candlestick"> | null
    >(null);

  const volumeSeriesRef =
    useRef<
      import("lightweight-charts").ISeriesApi<"Histogram"> | null
    >(null);

  const priceLineRef =
    useRef<
      ReturnType<
        import("lightweight-charts").ISeriesApi<
          "Candlestick"
        >["createPriceLine"]
      > | null
    >(null);

  /* ==========================================================
     MAIN CHART INDICATOR SERIES
     ========================================================== */

  const indicatorSeriesRef =
    useRef<
      Record<
        string,
        import("lightweight-charts").ISeriesApi<"Line">
      >
    >({});

  /* ==========================================================
     OSCILLATOR PANEL REFS

     One Lightweight Chart instance per oscillator.
     ========================================================== */

  const oscillatorContainersRef =
    useRef<
      Record<
        string,
        HTMLDivElement | null
      >
    >({});

  const oscillatorChartsRef =
    useRef<
      Record<
        string,
        import("lightweight-charts").IChartApi
      >
    >({});

  const oscillatorSeriesRef =
    useRef<
      Record<
        string,
        import("lightweight-charts").ISeriesApi<"Line">[]
      >
    >({});

  /* ==========================================================
     STATE
     ========================================================== */

  const [
    selectedIndicators,
    setSelectedIndicators,
  ] = useState<IndicatorId[]>([
    "ema20",
  ]);

  const [
    indicatorMenuOpen,
    setIndicatorMenuOpen,
  ] = useState(false);

  /* ==========================================================
     CREATE MAIN CHART
     ========================================================== */

  useEffect(() => {
    let disposed = false;
    let resizeObserver:
      | ResizeObserver
      | null = null;

    async function init() {
      if (!containerRef.current) {
        return;
      }

      const {
        createChart,
        ColorType,
        CrosshairMode,
      } = await import(
        "lightweight-charts"
      );

      if (
        disposed ||
        !containerRef.current
      ) {
        return;
      }

      const chart =
        createChart(
          containerRef.current,
          {
            layout: {
              background: {
                type:
                  ColorType.Solid,
                color:
                  "transparent",
              },

              textColor:
                "#94a3b8",

              fontFamily:
                "IBM Plex Mono, ui-monospace, SFMono-Regular, monospace",
            },

            grid: {
              vertLines: {
                color:
                  "rgba(255,255,255,0.035)",
              },

              horzLines: {
                color:
                  "rgba(255,255,255,0.035)",
              },
            },

            crosshair: {
              mode:
                CrosshairMode.Normal,

              vertLine: {
                color:
                  "rgba(59,130,246,0.35)",

                width: 1,

                style: 3,

                labelBackgroundColor:
                  "#111827",
              },

              horzLine: {
                color:
                  "rgba(59,130,246,0.35)",

                width: 1,

                style: 3,

                labelBackgroundColor:
                  "#111827",
              },
            },

            rightPriceScale: {
              borderColor:
                "rgba(255,255,255,0.07)",

              textColor:
                "#94a3b8",
            },

            timeScale: {
              borderColor:
                "rgba(255,255,255,0.07)",

              timeVisible: true,

              secondsVisible: false,

              rightOffset: 6,

              barSpacing: 8,

              minBarSpacing: 2,
            },

            handleScroll: {
              mouseWheel: true,

              pressedMouseMove: true,

              horzTouchDrag: true,

              vertTouchDrag: true,
            },

            handleScale: {
              axisPressedMouseMove: true,

              mouseWheel: true,

              pinch: true,
            },

            autoSize: true,
          },
        );

      /* ========================================================
         CANDLESTICKS
         ======================================================== */

      const candleSeries =
        chart.addCandlestickSeries({
          upColor:
            "#34d399",

          downColor:
            "#fb7185",

          borderVisible:
            false,

          wickUpColor:
            "#34d399",

          wickDownColor:
            "#fb7185",

          priceFormat: {
            type: "price",

            precision: 2,

            minMove: 0.01,
          },
        });

      /* ========================================================
         VOLUME
         ======================================================== */

      const volumeSeries =
        chart.addHistogramSeries({
          priceFormat: {
            type: "volume",
          },

          priceScaleId:
            "volume",

          color:
            "rgba(59,130,246,0.35)",
        });

      chart
        .priceScale(
          "volume",
        )
        .applyOptions({
          scaleMargins: {
            top: 0.82,

            bottom: 0,
          },
        });

      candleSeries
        .priceScale()
        .applyOptions({
          scaleMargins: {
            top: 0.08,

            bottom: 0.22,
          },
        });

      chartRef.current =
        chart;

      candleSeriesRef.current =
        candleSeries;

      volumeSeriesRef.current =
        volumeSeries;

      /* ========================================================
         RESIZE
         ======================================================== */

      resizeObserver =
        new ResizeObserver(() => {
          if (!containerRef.current) {
            return;
          }

          chart.resize(
            containerRef.current
              .clientWidth,
            containerRef.current
              .clientHeight,
          );
        });

      resizeObserver.observe(
        containerRef.current,
      );
    }

    void init();

    return () => {
      disposed = true;

      resizeObserver?.disconnect();

      chartRef.current?.remove();

      chartRef.current = null;

      candleSeriesRef.current =
        null;

      volumeSeriesRef.current =
        null;

      priceLineRef.current =
        null;

      indicatorSeriesRef.current =
        {};
    };
  }, []);

  /* ============================================================
     PUSH REAL OHLCV DATA
     ============================================================ */

  useEffect(() => {
    if (
      !candleSeriesRef.current ||
      !volumeSeriesRef.current ||
      !history
    ) {
      return;
    }

    const bars =
      [...history.bars].sort(
        (a, b) =>
          new Date(
            a.timestamp,
          ).getTime() -
          new Date(
            b.timestamp,
          ).getTime(),
      );

    if (bars.length === 0) {
      candleSeriesRef.current.setData(
        [],
      );

      volumeSeriesRef.current.setData(
        [],
      );

      return;
    }

    const candleData =
      bars.map((bar) => ({
        time: Math.floor(
          new Date(
            bar.timestamp,
          ).getTime() / 1000,
        ) as import(
          "lightweight-charts"
        ).UTCTimestamp,

        open: Number(
          bar.open,
        ),

        high: Number(
          bar.high,
        ),

        low: Number(
          bar.low,
        ),

        close: Number(
          bar.close,
        ),
      }));

    const volumeData =
      bars.map((bar) => ({
        time: Math.floor(
          new Date(
            bar.timestamp,
          ).getTime() / 1000,
        ) as import(
          "lightweight-charts"
        ).UTCTimestamp,

        value:
          bar.volume ?? 0,

        color:
          Number(
            bar.close,
          ) >=
          Number(
            bar.open,
          )
            ? "rgba(52,211,153,0.45)"
            : "rgba(251,113,133,0.45)",
      }));

    candleSeriesRef.current.setData(
      candleData,
    );

    volumeSeriesRef.current.setData(
      volumeData,
    );

    chartRef.current
      ?.timeScale()
      .fitContent();
  }, [history]);

  /* ============================================================
     RENDER INDICATORS
     ============================================================ */

     useEffect(() => {

      const currentHistory: HistoryResponse | null = history;
      if (currentHistory === null) {
        return;
      }

      const safeHistory = currentHistory;
    
      let cancelled = false;
    
      async function renderIndicators() {
        const {
          createChart,
          ColorType,
        } = await import("lightweight-charts");
    
        if (cancelled) {
          return;
        }
    
        const mainChart = chartRef.current;

        if (mainChart === null) {
          return;
        }

        const safeMainChart = mainChart;
    
        const bars = [...safeHistory.bars].sort(
          (a, b) =>
            new Date(a.timestamp).getTime() -
            new Date(b.timestamp).getTime(),
        );

      if (bars.length === 0) {
        return;
      }

      const closes =
        bars.map((bar) =>
          Number(bar.close),
        );

      const indicatorBars: IndicatorBar[] =
        bars.map((bar) => ({
          open: Number(
            bar.open,
          ),

          high: Number(
            bar.high,
          ),

          low: Number(
            bar.low,
          ),

          close: Number(
            bar.close,
          ),

          volume:
            bar.volume ?? 0,
        }));

      const timestamps =
        bars.map(
          (bar) =>
            Math.floor(
              new Date(
                bar.timestamp,
              ).getTime() / 1000,
            ) as import(
              "lightweight-charts"
            ).UTCTimestamp,
        );

      /* ========================================================
         CONVERT INDICATOR ARRAY TO CHART DATA
         ======================================================== */

      function toLineData(
        values: (
          | number
          | null
        )[],
      ): {
        time: import(
          "lightweight-charts"
        ).UTCTimestamp;
        value: number;
      }[] {
        return values
          .map(
            (
              value,
              index,
            ) => {
              if (
                value === null ||
                !Number.isFinite(
                  value,
                )
              ) {
                return null;
              }

              return {
                time:
                  timestamps[
                    index
                  ],
                value,
              };
            },
          )
          .filter(
            (
              item,
            ): item is {
              time: import(
                "lightweight-charts"
              ).UTCTimestamp;
              value: number;
            } =>
              item !== null,
          );
      }

      /* ========================================================
         REMOVE OLD MAIN-CHART SERIES
         ======================================================== */

         const chart = chartRef.current;

         if (chart) {
           Object.values(
             indicatorSeriesRef.current,
           ).forEach((series) => {
             try {
               chart.removeSeries(series);
             } catch {
               // Ignore.
             }
           });
         }

      indicatorSeriesRef.current =
        {};

      /* ========================================================
         CREATE MAIN-CHART LINE
         ======================================================== */

      function createMainLine(
        id: string,
        color: string,
        lineWidth: 1 | 2 = 2,
      ) {
        const series =
          safeMainChart.addLineSeries({
            color,

            lineWidth,

            priceLineVisible:
              false,

            lastValueVisible:
              false,

            crosshairMarkerVisible:
              true,
          });

        indicatorSeriesRef.current[
          id
        ] = series;

        return series;
      }

      /* ========================================================
         EMA 9
         ======================================================== */

      if (
        selectedIndicators.includes(
          "ema9",
        )
      ) {
        const series =
          createMainLine(
            "ema9",
            "#f472b6",
            2,
          );

        series.setData(
          toLineData(
            computeEMASeries(
              closes,
              9,
            ),
          ),
        );
      }

      /* ========================================================
         EMA 20
         ======================================================== */

      if (
        selectedIndicators.includes(
          "ema20",
        )
      ) {
        const series =
          createMainLine(
            "ema20",
            "#22d3ee",
            2,
          );

        series.setData(
          toLineData(
            computeEMASeries(
              closes,
              20,
            ),
          ),
        );
      }

      /* ========================================================
         EMA 50
         ======================================================== */

      if (
        selectedIndicators.includes(
          "ema50",
        )
      ) {
        const series =
          createMainLine(
            "ema50",
            "#a78bfa",
            2,
          );

        series.setData(
          toLineData(
            computeEMASeries(
              closes,
              50,
            ),
          ),
        );
      }

      /* ========================================================
         EMA 200
         ======================================================== */

      if (
        selectedIndicators.includes(
          "ema200",
        )
      ) {
        const series =
          createMainLine(
            "ema200",
            "#f59e0b",
            2,
          );

        series.setData(
          toLineData(
            computeEMASeries(
              closes,
              200,
            ),
          ),
        );
      }

      /* ========================================================
         SMA 20
         ======================================================== */

      if (
        selectedIndicators.includes(
          "sma20",
        )
      ) {
        const series =
          createMainLine(
            "sma20",
            "#fbbf24",
            2,
          );

        series.setData(
          toLineData(
            computeSMASeries(
              closes,
              20,
            ),
          ),
        );
      }

      /* ========================================================
         SMA 50
         ======================================================== */

      if (
        selectedIndicators.includes(
          "sma50",
        )
      ) {
        const series =
          createMainLine(
            "sma50",
            "#f97316",
            2,
          );

        series.setData(
          toLineData(
            computeSMASeries(
              closes,
              50,
            ),
          ),
        );
      }

      /* ========================================================
         BOLLINGER BANDS
         ======================================================== */

      if (
        selectedIndicators.includes(
          "bollinger",
        )
      ) {
        const bands =
          computeBollingerBands(
            closes,
            20,
            2,
          );

        const middle =
          createMainLine(
            "bollinger-middle",
            "rgba(148,163,184,0.8)",
            1,
          );

        const upper =
          createMainLine(
            "bollinger-upper",
            "rgba(59,130,246,0.8)",
            1,
          );

        const lower =
          createMainLine(
            "bollinger-lower",
            "rgba(59,130,246,0.8)",
            1,
          );

        middle.setData(
          toLineData(
            bands.map(
              (point) =>
                point.middle,
            ),
          ),
        );

        upper.setData(
          toLineData(
            bands.map(
              (point) =>
                point.upper,
            ),
          ),
        );

        lower.setData(
          toLineData(
            bands.map(
              (point) =>
                point.lower,
            ),
          ),
        );
      }

      /* ========================================================
         VWAP
         ======================================================== */

      if (
        selectedIndicators.includes(
          "vwap",
        )
      ) {
        const series =
          createMainLine(
            "vwap",
            "#34d399",
            2,
          );

        series.setData(
          toLineData(
            computeVWAP(
              indicatorBars,
            ),
          ),
        );
      }

      /* ========================================================
         OSCILLATORS
         ======================================================== */

      const oscillatorIds: IndicatorId[] =
        [
          "rsi",
          "macd",
          "atr",
          "obv",
          "stochastic",
          "cci",
          "roc",
        ];

      const selectedOscillators =
        oscillatorIds.filter(
          (id) =>
            selectedIndicators.includes(
              id,
            ),
        );

      /* ========================================================
         DESTROY OLD OSCILLATOR CHARTS
         ======================================================== */

      Object.values(
        oscillatorChartsRef.current,
      ).forEach(
        (oscillatorChart) => {
          try {
            oscillatorChart.remove();
          } catch {
            // Ignore.
          }
        },
      );

      oscillatorChartsRef.current =
        {};

      oscillatorSeriesRef.current =
        {};

      /* ========================================================
         CREATE OSCILLATOR PANELS
         ======================================================== */

      for (const id of selectedOscillators) {
        if (cancelled) {
          return;
        }

        const container =
          oscillatorContainersRef.current[
            id
          ];

        if (!container) {
          continue;
        }

        const oscillatorChart =
          createChart(
            container,
            {
              width:
                container.clientWidth ||
                600,

              height: 130,

              layout: {
                background: {
                  type:
                    ColorType.Solid,

                  color:
                    "transparent",
                },

                textColor:
                  "#64748b",

                fontFamily:
                  "IBM Plex Mono, ui-monospace, SFMono-Regular, monospace",
              },

              grid: {
                vertLines: {
                  color:
                    "rgba(255,255,255,0.025)",
                },

                horzLines: {
                  color:
                    "rgba(255,255,255,0.025)",
                },
              },

              rightPriceScale: {
                borderColor:
                  "rgba(255,255,255,0.05)",

                textColor:
                  "#64748b",
              },

              timeScale: {
                borderColor:
                  "rgba(255,255,255,0.05)",

                timeVisible:
                  true,

                secondsVisible:
                  false,

                rightOffset: 6,

                barSpacing: 8,

                minBarSpacing: 2,
              },

              handleScroll: {
                mouseWheel: true,

                pressedMouseMove:
                  true,

                horzTouchDrag:
                  true,

                vertTouchDrag:
                  true,
              },

              handleScale: {
                axisPressedMouseMove:
                  true,

                mouseWheel: true,

                pinch: true,
              },
            },
          );

        oscillatorChartsRef.current[
          id
        ] = oscillatorChart;

        oscillatorSeriesRef.current[
          id
        ] = [];

        /* ======================================================
           OSCILLATOR LINE HELPER
           ====================================================== */

        function createOscillatorLine(
          color: string,
          width: 1 | 2 = 2,
        ) {
          const series =
            oscillatorChart.addLineSeries(
              {
                color,

                lineWidth:
                  width,

                priceLineVisible:
                  false,

                lastValueVisible:
                  false,

                crosshairMarkerVisible:
                  true,
              },
            );

          oscillatorSeriesRef.current[
            id
          ].push(series);

          return series;
        }

        /* ======================================================
           RSI
           ====================================================== */

        if (id === "rsi") {
          const rsiSeries =
            createOscillatorLine(
              "#38bdf8",
              2,
            );

          rsiSeries.setData(
            toLineData(
              computeRSISeries(
                closes,
                14,
              ),
            ),
          );

          const overbought =
            createOscillatorLine(
              "rgba(251,113,133,0.45)",
              1,
            );

          const oversold =
            createOscillatorLine(
              "rgba(52,211,153,0.45)",
              1,
            );

          overbought.setData(
            timestamps.map(
              (time) => ({
                time,
                value: 70,
              }),
            ),
          );

          oversold.setData(
            timestamps.map(
              (time) => ({
                time,
                value: 30,
              }),
            ),
          );
        }

        /* ======================================================
           MACD
           ====================================================== */

        if (id === "macd") {
          const macd =
            computeMACDSeries(
              closes,
              12,
              26,
              9,
            );

          const macdSeries =
            createOscillatorLine(
              "#a78bfa",
              2,
            );

          const signalSeries =
            createOscillatorLine(
              "#fbbf24",
              1,
            );

          const zeroSeries =
            createOscillatorLine(
              "rgba(148,163,184,0.35)",
              1,
            );

          macdSeries.setData(
            toLineData(
              macd.map(
                (point) =>
                  point.macd,
              ),
            ),
          );

          signalSeries.setData(
            toLineData(
              macd.map(
                (point) =>
                  point.signal,
              ),
            ),
          );

          zeroSeries.setData(
            timestamps.map(
              (time) => ({
                time,
                value: 0,
              }),
            ),
          );
        }

        /* ======================================================
           ATR
           ====================================================== */

        if (id === "atr") {
          const series =
            createOscillatorLine(
              "#fb923c",
              2,
            );

          series.setData(
            toLineData(
              computeATR(
                indicatorBars,
                14,
              ),
            ),
          );
        }

        /* ======================================================
           OBV
           ====================================================== */

        if (id === "obv") {
          const series =
            createOscillatorLine(
              "#34d399",
              2,
            );

          series.setData(
            toLineData(
              computeOBV(
                indicatorBars,
              ),
            ),
          );
        }

        /* ======================================================
           STOCHASTIC
           ====================================================== */

        if (id === "stochastic") {
          const stochastic =
            computeStochastic(
              indicatorBars,
              14,
              3,
              3,
            );

          const kSeries =
            createOscillatorLine(
              "#22d3ee",
              2,
            );

          const dSeries =
            createOscillatorLine(
              "#f472b6",
              1,
            );

          const overbought =
            createOscillatorLine(
              "rgba(251,113,133,0.35)",
              1,
            );

          const oversold =
            createOscillatorLine(
              "rgba(52,211,153,0.35)",
              1,
            );

          kSeries.setData(
            toLineData(
              stochastic.map(
                (point) =>
                  point.k,
              ),
            ),
          );

          dSeries.setData(
            toLineData(
              stochastic.map(
                (point) =>
                  point.d,
              ),
            ),
          );

          overbought.setData(
            timestamps.map(
              (time) => ({
                time,
                value: 80,
              }),
            ),
          );

          oversold.setData(
            timestamps.map(
              (time) => ({
                time,
                value: 20,
              }),
            ),
          );
        }

        /* ======================================================
           CCI
           ====================================================== */

        if (id === "cci") {
          const series =
            createOscillatorLine(
              "#c084fc",
              2,
            );

          const zeroSeries =
            createOscillatorLine(
              "rgba(148,163,184,0.35)",
              1,
            );

          series.setData(
            toLineData(
              computeCCI(
                indicatorBars,
                20,
              ),
            ),
          );

          zeroSeries.setData(
            timestamps.map(
              (time) => ({
                time,
                value: 0,
              }),
            ),
          );
        }

        /* ======================================================
           ROC
           ====================================================== */

        if (id === "roc") {
          const series =
            createOscillatorLine(
              "#facc15",
              2,
            );

          const zeroSeries =
            createOscillatorLine(
              "rgba(148,163,184,0.35)",
              1,
            );

          series.setData(
            toLineData(
              computeROC(
                closes,
                12,
              ),
            ),
          );

          zeroSeries.setData(
            timestamps.map(
              (time) => ({
                time,
                value: 0,
              }),
            ),
          );
        }

        oscillatorChart
          .timeScale()
          .fitContent();
      }

      /* ========================================================
         SYNCHRONIZE HORIZONTAL TIME AXES
         ======================================================== */

      const mainTimeScale =
        safeMainChart.timeScale();

      const syncOscillators =
        (
          range: import(
            "lightweight-charts"
          ).LogicalRange | null,
        ) => {
          if (!range) {
            return;
          }

          Object.values(
            oscillatorChartsRef.current,
          ).forEach(
            (
              oscillatorChart,
            ) => {
              try {
                oscillatorChart
                  .timeScale()
                  .setVisibleLogicalRange(
                    range,
                  );
              } catch {
                // Ignore chart lifecycle race.
              }
            },
          );
        };

      mainTimeScale.subscribeVisibleLogicalRangeChange(
        syncOscillators,
      );

      const currentRange =
        mainTimeScale.getVisibleLogicalRange();

      if (currentRange) {
        syncOscillators(
          currentRange,
        );
      }

      /* ========================================================
         RESIZE OSCILLATOR CHARTS
         ======================================================== */

      const oscillatorResizeObservers:
        ResizeObserver[] = [];

      Object.entries(
        oscillatorChartsRef.current,
      ).forEach(
        ([id, oscillatorChart]) => {
          const container =
            oscillatorContainersRef.current[
              id
            ];

          if (!container) {
            return;
          }

          const observer =
            new ResizeObserver(
              () => {
                oscillatorChart.resize(
                  container.clientWidth,
                  130,
                );
              },
            );

          observer.observe(
            container,
          );

          oscillatorResizeObservers.push(
            observer,
          );
        },
      );

      /* ========================================================
         FIT MAIN CHART
         ======================================================== */

      safeMainChart
        .timeScale()
        .fitContent();

      /* ========================================================
         CLEANUP
         ======================================================== */

      if (cancelled) {
        return;
      }

      return () => {
        mainTimeScale.unsubscribeVisibleLogicalRangeChange(
          syncOscillators,
        );

        oscillatorResizeObservers.forEach(
          (observer) =>
            observer.disconnect(),
        );
      };
    }

    void renderIndicators();

    return () => {
      cancelled = true;

      Object.values(
        oscillatorChartsRef.current,
      ).forEach(
        (oscillatorChart) => {
          try {
            oscillatorChart.remove();
          } catch {
            // Ignore.
          }
        },
      );

      oscillatorChartsRef.current =
        {};

      oscillatorSeriesRef.current =
        {};

      Object.values(
        indicatorSeriesRef.current,
      ).forEach(
        (series) => {
          try {
            chartRef.current?.removeSeries(
              series,
            );
          } catch {
            // Ignore.
          }
        },
      );

      indicatorSeriesRef.current =
        {};
    };
  }, [
    history,
    selectedIndicators,
  ]);

  /* ============================================================
     LIVE PRICE LINE
     ============================================================ */

  useEffect(() => {
    if (!candleSeriesRef.current) {
      return;
    }

    if (priceLineRef.current) {
      candleSeriesRef.current.removePriceLine(
        priceLineRef.current,
      );

      priceLineRef.current =
        null;
    }

    if (
      currentPrice !== null &&
      Number.isFinite(
        currentPrice,
      )
    ) {
      priceLineRef.current =
        candleSeriesRef.current.createPriceLine(
          {
            price:
              currentPrice,

            color:
              "#22d3ee",

            lineWidth:
              1,

            lineStyle:
              2,

            axisLabelVisible:
              true,

            title:
              "LIVE",
          },
        );
    }
  }, [currentPrice]);

  /* ============================================================
     INDICATOR SELECTOR
     ============================================================ */

  function toggleIndicator(
    id: IndicatorId,
  ) {
    setSelectedIndicators(
      (current) =>
        current.includes(id)
          ? current.filter(
              (item) =>
                item !== id,
            )
          : [
              ...current,
              id,
            ],
    );
  }

  function clearIndicators() {
    setSelectedIndicators(
      [],
    );
  }

  /* ============================================================
     LATEST BAR
     ============================================================ */

  const latestBar =
    history?.bars?.length
      ? [
          ...history.bars,
        ].sort(
          (a, b) =>
            new Date(
              b.timestamp,
            ).getTime() -
            new Date(
              a.timestamp,
            ).getTime(),
        )[0]
      : null;

  const latestClose =
    latestBar
      ? Number(
          latestBar.close,
        )
      : null;

  const latestOpen =
    latestBar
      ? Number(
          latestBar.open,
        )
      : null;

  const latestHigh =
    latestBar
      ? Number(
          latestBar.high,
        )
      : null;

  const latestLow =
    latestBar
      ? Number(
          latestBar.low,
        )
      : null;

  const latestVolume =
    latestBar
      ? latestBar.volume
      : null;

  const latestPositive =
    latestClose !== null &&
    latestOpen !== null &&
    latestClose >=
      latestOpen;

  /* ============================================================
     FORMATTING
     ============================================================ */

  function formatPrice(
    value: number | null,
  ) {
    if (
      value === null ||
      !Number.isFinite(
        value,
      )
    ) {
      return "—";
    }

    return new Intl.NumberFormat(
      "en-IN",
      {
        maximumFractionDigits: 2,
      },
    ).format(value);
  }

  function formatVolume(
    value: number | null,
  ) {
    if (
      value === null ||
      !Number.isFinite(
        value,
      )
    ) {
      return "—";
    }

    if (
      value >=
      1_000_000_000
    ) {
      return `${(
        value /
        1_000_000_000
      ).toFixed(2)}B`;
    }

    if (
      value >=
      1_000_000
    ) {
      return `${(
        value /
        1_000_000
      ).toFixed(2)}M`;
    }

    if (
      value >=
      1_000
    ) {
      return `${(
        value /
        1_000
      ).toFixed(2)}K`;
    }

    return value.toLocaleString(
      "en-IN",
    );
  }

  /* ============================================================
     SELECTED OSCILLATORS FOR RENDERING
     ============================================================ */

  const selectedOscillators =
    INDICATORS.filter(
      (indicator) =>
        !indicator.overlay &&
        selectedIndicators.includes(
          indicator.id,
        ),
    );

  /* ============================================================
     RENDER
     ============================================================ */

  return (
    <section className="glass-panel relative w-full overflow-hidden p-5 lg:col-span-2">
      {/* Ambient glow */}
      <div className="pointer-events-none absolute -right-32 -top-32 h-80 w-80 rounded-full bg-blue-500/10 blur-3xl" />

      <div className="pointer-events-none absolute -bottom-40 left-1/3 h-80 w-80 rounded-full bg-cyan-400/[0.06] blur-3xl" />

      <div className="relative">
        {/* =====================================================
            HEADER
        ===================================================== */}

        <div className="flex flex-col gap-5 xl:flex-row xl:items-start xl:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-2">
                <span className="status-dot live bg-emerald-400" />

                <span className="eyebrow text-emerald-400/80">
                  Market chart
                </span>
              </div>

              {latestBar?.provider && (
                <span className="rounded-full border border-white/10 bg-white/[0.035] px-2.5 py-1 text-[10px] uppercase tracking-wider text-gray-500">
                  {
                    latestBar.provider
                  }
                </span>
              )}
            </div>

            <div className="mt-3 flex flex-wrap items-baseline gap-3">
              <h2 className="mono-num text-2xl font-semibold tracking-tight text-white">
                {symbol}
              </h2>

              {currentPrice !==
                null && (
                <span className="mono-num text-lg font-medium text-cyan-300">
                  {formatPrice(
                    currentPrice,
                  )}
                </span>
              )}
            </div>

            <p className="mt-1 text-xs text-gray-500">
              Real OHLCV ·
              candlestick +
              volume
            </p>
          </div>

          {/* =================================================
              TIMEFRAME SELECTOR
          ================================================= */}

          <div className="flex flex-wrap items-center gap-1 rounded-xl border border-white/10 bg-black/20 p-1 backdrop-blur-xl">
            {PERIODS.map(
              (p) => {
                const active =
                  period ===
                  p.value;

                return (
                  <button
                    key={
                      p.value
                    }
                    type="button"
                    onClick={() =>
                      onPeriodChange(
                        p.value,
                      )
                    }
                    className={`relative rounded-lg px-3 py-1.5 text-[11px] font-medium transition-all duration-200 ${
                      active
                        ? "bg-blue-500/15 text-blue-300 shadow-[0_0_20px_rgba(59,130,246,0.12)]"
                        : "text-gray-500 hover:bg-white/[0.05] hover:text-gray-200"
                    }`}
                  >
                    {active && (
                      <span className="absolute inset-0 rounded-lg border border-blue-400/20" />
                    )}

                    <span className="relative">
                      {
                        p.label
                      }
                    </span>
                  </button>
                );
              },
            )}
          </div>
        </div>

        {/* =====================================================
            OHLC SUMMARY
        ===================================================== */}

        {latestBar && (
          <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-5">
            <ChartStat
              label="OPEN"
              value={formatPrice(
                latestOpen,
              )}
            />

            <ChartStat
              label="HIGH"
              value={formatPrice(
                latestHigh,
              )}
              accent="green"
            />

            <ChartStat
              label="LOW"
              value={formatPrice(
                latestLow,
              )}
              accent="red"
            />

            <ChartStat
              label="CLOSE"
              value={formatPrice(
                latestClose,
              )}
              accent={
                latestPositive
                  ? "green"
                  : "red"
              }
            />

            <ChartStat
              label="VOLUME"
              value={formatVolume(
                latestVolume,
              )}
            />
          </div>
        )}

        {/* =====================================================
            INDICATOR SELECTOR
        ===================================================== */}

        <div className="relative mt-5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <p className="eyebrow">
                Technical
                indicators
              </p>

              <p className="mt-1 text-[10px] text-gray-600">
                Select indicators
                calculated from
                real OHLCV data
              </p>
            </div>

            <div className="relative">
              <button
                type="button"
                onClick={() =>
                  setIndicatorMenuOpen(
                    (open) =>
                      !open,
                  )
                }
                className="flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.035] px-3 py-2 text-[11px] text-gray-300 backdrop-blur-xl transition hover:border-blue-400/30 hover:bg-blue-400/[0.06]"
              >
                <span>
                  Indicators
                </span>

                {selectedIndicators.length >
                  0 && (
                  <span className="rounded-full bg-blue-400/15 px-1.5 py-0.5 text-[9px] text-blue-300">
                    {
                      selectedIndicators.length
                    }
                  </span>
                )}

                <span className="text-gray-600">
                  {indicatorMenuOpen
                    ? "▲"
                    : "▼"}
                </span>
              </button>

              {indicatorMenuOpen && (
                <div className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-2xl border border-white/10 bg-[#0a0e15]/95 shadow-2xl shadow-black/50 backdrop-blur-2xl">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
                    <div>
                      <p className="text-xs font-medium text-white">
                        Indicators
                      </p>

                      <p className="mt-0.5 text-[9px] text-gray-600">
                        Real OHLCV
                        calculations
                      </p>
                    </div>

                    <button
                      type="button"
                      onClick={
                        clearIndicators
                      }
                      className="text-[9px] uppercase tracking-wider text-gray-600 transition hover:text-red-300"
                    >
                      Clear
                    </button>
                  </div>

                  <div className="max-h-[360px] overflow-y-auto p-2">
                    {(
                      [
                        "Trend",
                        "Momentum",
                        "Volatility",
                        "Volume",
                      ] as const
                    ).map(
                      (
                        category,
                      ) => (
                        <div
                          key={
                            category
                          }
                          className="mb-3 last:mb-0"
                        >
                          <p className="px-2 py-1.5 text-[9px] uppercase tracking-widest text-gray-700">
                            {
                              category
                            }
                          </p>

                          {INDICATORS.filter(
                            (
                              indicator,
                            ) =>
                              indicator.category ===
                              category,
                          ).map(
                            (
                              indicator,
                            ) => {
                              const active =
                                selectedIndicators.includes(
                                  indicator.id,
                                );

                              return (
                                <button
                                  key={
                                    indicator.id
                                  }
                                  type="button"
                                  onClick={() =>
                                    toggleIndicator(
                                      indicator.id,
                                    )
                                  }
                                  className={`group flex w-full items-center gap-3 rounded-xl px-2.5 py-2.5 text-left transition ${
                                    active
                                      ? "bg-blue-400/[0.07]"
                                      : "hover:bg-white/[0.035]"
                                  }`}
                                >
                                  <span
                                    className={`flex h-4 w-4 items-center justify-center rounded border text-[9px] ${
                                      active
                                        ? "border-blue-400/40 bg-blue-400/15 text-blue-300"
                                        : "border-white/10 text-transparent"
                                    }`}
                                  >
                                    ✓
                                  </span>

                                  <span className="min-w-0 flex-1">
                                    <span
                                      className={`block text-[11px] ${
                                        active
                                          ? "text-white"
                                          : "text-gray-400"
                                      }`}
                                    >
                                      {
                                        indicator.label
                                      }
                                    </span>

                                    <span className="mt-0.5 block text-[9px] text-gray-700">
                                      {
                                        indicator.description
                                      }
                                    </span>
                                  </span>

                                  <span
                                    className={`rounded-full px-1.5 py-0.5 text-[8px] ${
                                      indicator.overlay
                                        ? "bg-emerald-400/10 text-emerald-400/70"
                                        : "bg-violet-400/10 text-violet-400/70"
                                    }`}
                                  >
                                    {indicator.overlay
                                      ? "CHART"
                                      : "PANEL"}
                                  </span>
                                </button>
                              );
                            },
                          )}
                        </div>
                      ),
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Selected indicator pills */}

          {selectedIndicators.length >
            0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {selectedIndicators.map(
                (id) => {
                  const indicator =
                    INDICATORS.find(
                      (
                        item,
                      ) =>
                        item.id ===
                        id,
                    );

                  if (!indicator) {
                    return null;
                  }

                  return (
                    <button
                      key={id}
                      type="button"
                      onClick={() =>
                        toggleIndicator(
                          id,
                        )
                      }
                      className="group flex items-center gap-1.5 rounded-full border border-blue-400/15 bg-blue-400/[0.06] px-2.5 py-1 text-[9px] text-blue-300 transition hover:border-red-400/20 hover:bg-red-400/[0.06] hover:text-red-300"
                    >
                      {
                        indicator.label
                      }

                      <span className="text-blue-400/40 group-hover:text-red-400">
                        ×
                      </span>
                    </button>
                  );
                },
              )}
            </div>
          )}
        </div>

        {/* =====================================================
            MAIN CHART + OSCILLATORS
        ===================================================== */}

        <div className="relative mt-5 overflow-hidden rounded-2xl border border-white/[0.07] bg-[#06090e]/80 shadow-inner shadow-black/20">
          {/* Top glow */}

          <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-px bg-gradient-to-r from-transparent via-blue-400/40 to-transparent" />

          {/* Loading */}

          {loading && (
            <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-[#06090e]/80 backdrop-blur-sm">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-white/10 border-t-blue-400" />

              <p className="mt-4 text-xs text-gray-500">
                Loading market
                history…
              </p>

              <p className="mt-1 text-[10px] text-gray-700">
                Fetching real
                OHLCV data
              </p>
            </div>
          )}

          {/* Error */}

          {!loading &&
            error && (
              <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-[#06090e]/90 px-6 text-center backdrop-blur-sm">
                <div className="flex h-10 w-10 items-center justify-center rounded-full border border-red-400/20 bg-red-400/10 text-red-400">
                  !
                </div>

                <p className="mt-4 text-sm font-medium text-red-300">
                  Unable to load
                  market history
                </p>

                <p className="mt-1 max-w-md text-xs leading-5 text-gray-600">
                  {error}
                </p>
              </div>
            )}

          {/* Empty */}

          {!loading &&
            !error &&
            history &&
            history.bars
              .length ===
              0 && (
              <div className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-[#06090e]/90 text-center backdrop-blur-sm">
                <div className="flex h-10 w-10 items-center justify-center rounded-full border border-white/10 bg-white/[0.03] text-gray-500">
                  —
                </div>

                <p className="mt-4 text-sm text-gray-400">
                  No historical
                  bars returned
                </p>

                <p className="mt-1 text-xs text-gray-700">
                  Try another
                  timeframe.
                </p>
              </div>
            )}

          {/* ===================================================
              MAIN PRICE CHART
          =================================================== */}

          <div
            ref={containerRef}
            className="h-[420px] w-full"
          />

          {/* ===================================================
              OSCILLATOR PANELS
          =================================================== */}

          {selectedOscillators.map(
            (indicator) => (
              <div
                key={
                  indicator.id
                }
                className="border-t border-white/[0.05] bg-[#05080d]/70"
              >
                <div className="flex items-center justify-between px-3 pt-2">
                  <div className="flex items-center gap-2">
                    <span className="status-dot bg-violet-400" />

                    <span className="eyebrow">
                      {
                        indicator.label
                      }
                    </span>
                  </div>

                  <span className="rounded-full border border-violet-400/10 bg-violet-400/[0.04] px-2 py-0.5 text-[8px] uppercase tracking-widest text-violet-400/50">
                    PANEL
                  </span>
                </div>

                <div
                  ref={(element) => {
                    oscillatorContainersRef.current[
                      indicator.id
                    ] =
                      element;
                  }}
                  className="h-[130px] w-full"
                />
              </div>
            ),
          )}
        </div>

        {/* =====================================================
            FOOTER METADATA
        ===================================================== */}

        {history && (
          <div className="mt-5 flex flex-col gap-3 border-t border-white/[0.06] pt-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex flex-wrap gap-x-5 gap-y-2 text-[10px] uppercase tracking-wider text-gray-600">
              <span>
                Bars{" "}
                <span className="mono-num ml-1 text-gray-400">
                  {
                    history.count
                  }
                </span>
              </span>

              <span>
                Interval{" "}
                <span className="mono-num ml-1 text-gray-400">
                  {
                    history.interval
                  }
                </span>
              </span>

              <span>
                Period{" "}
                <span className="mono-num ml-1 text-gray-400">
                  {
                    history.period
                  }
                </span>
              </span>

              {history.bars[0]
                ?.provider_symbol && (
                <span>
                  Provider
                  symbol{" "}
                  <span className="mono-num ml-1 text-gray-400">
                    {
                      history
                        .bars[0]
                        .provider_symbol
                    }
                  </span>
                </span>
              )}
            </div>

            {latestBar && (
              <div className="text-[10px] text-gray-600">
                Latest candle{" "}
                <span className="mono-num text-gray-400">
                  {new Date(
                    latestBar.timestamp,
                  ).toLocaleString()}
                </span>
              </div>
            )}
          </div>
        )}

        {/* =====================================================
            TECHNICAL ANALYSIS SUMMARY
        ===================================================== */}

        <div className="mt-4 border-t border-white/[0.06] pt-4">
          <TechnicalAnalysis
            history={history}
          />
        </div>
      </div>
    </section>
  );
}

/* ==============================================================
   CHART STAT
   ============================================================== */

function ChartStat({
  label,
  value,
  accent,
}: {
  label: string;
  value: string;
  accent?: "green" | "red";
}) {
  const accentClass =
    accent === "green"
      ? "text-emerald-300"
      : accent === "red"
        ? "text-rose-300"
        : "text-gray-200";

  return (
    <div className="rounded-xl border border-white/[0.06] bg-white/[0.025] px-3 py-2.5 backdrop-blur-md transition-colors hover:bg-white/[0.04]">
      <p className="eyebrow">
        {label}
      </p>

      <p
        className={`mono-num mt-1 text-xs font-medium ${accentClass}`}
      >
        {value}
      </p>
    </div>
  );
}
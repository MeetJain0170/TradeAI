"use client";

import { useEffect, useRef, useState } from "react";

import {
  fetchIndicators,
  type HistoryResponse,
  type IndicatorsResponse,
} from "@/lib/api";

import TechnicalAnalysis from "@/components/TechnicalAnalysis";

import { getChartTheme } from "@/lib/theme";

/* ============================================================
   TIME PERIODS
   ============================================================ */

const PERIODS: {
  value: string;
  label: string;
}[] = [
  {
    value: "1d",
    label: "1D",
  },
  {
    value: "5d",
    label: "5D",
  },
  {
    value: "1mo",
    label: "1M",
  },
  {
    value: "3mo",
    label: "3M",
  },
  {
    value: "6mo",
    label: "6M",
  },
  {
    value: "1y",
    label: "1Y",
  },
  {
    value: "5y",
    label: "5Y",
  },
  {
    value: "max",
    label: "MAX",
  },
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
  | "sma200"
  | "bollinger"
  | "bollingerWidth"
  | "bollingerPercent"
  | "atr"
  | "atrPercent"
  | "rsi"
  | "macd"
  | "stochastic"
  | "williamsR"
  | "roc"
  | "cci"
  | "adx"
  | "vwap"
  | "obv"
  | "mfi"
  | "volumeSma20"
  | "return1"
  | "return5"
  | "return20"
  | "highLowRange"
  | "highLowRangePct"
  | "rollingMean20"
  | "rollingStd20"
  | "rollingVolatility20"
  | "zScore20"
  | "ichimoku"
  | "volumeProfile";

type IndicatorDefinition = {
  id: IndicatorId;
  label: string;
  description: string;

  category:
    | "Trend"
    | "Momentum"
    | "Volatility"
    | "Trend Strength"
    | "Volume"
    | "Returns / Price"
    | "Statistics";

  overlay: boolean;
};

const INDICATORS: IndicatorDefinition[] = [
  {
    id: "ema9",
    label: "EMA 9",
    description:
      "9-period exponential moving average",
    category: "Trend",
    overlay: true,
  },

  {
    id: "ema20",
    label: "EMA 20",
    description:
      "20-period exponential moving average",
    category: "Trend",
    overlay: true,
  },

  {
    id: "ema50",
    label: "EMA 50",
    description:
      "50-period exponential moving average",
    category: "Trend",
    overlay: true,
  },

  {
    id: "ema200",
    label: "EMA 200",
    description:
      "200-period exponential moving average",
    category: "Trend",
    overlay: true,
  },

  {
    id: "sma20",
    label: "SMA 20",
    description:
      "20-period simple moving average",
    category: "Trend",
    overlay: true,
  },

  {
    id: "sma50",
    label: "SMA 50",
    description:
      "50-period simple moving average",
    category: "Trend",
    overlay: true,
  },

  {
    id: "sma200",
    label: "SMA 200",
    description:
      "200-period simple moving average",
    category: "Trend",
    overlay: true,
  },

  {
    id: "rsi",
    label: "RSI 14",
    description:
      "Relative strength index",
    category: "Momentum",
    overlay: false,
  },

  {
    id: "stochastic",
    label: "Stochastic K/D",
    description:
      "Stochastic oscillator %K and %D",
    category: "Momentum",
    overlay: false,
  },

  {
    id: "williamsR",
    label: "Williams %R",
    description:
      "Williams percentage range",
    category: "Momentum",
    overlay: false,
  },

  {
    id: "roc",
    label: "ROC",
    description:
      "Rate of change",
    category: "Momentum",
    overlay: false,
  },

  {
    id: "cci",
    label: "CCI 20",
    description:
      "Commodity channel index",
    category: "Momentum",
    overlay: false,
  },

  {
    id: "macd",
    label: "MACD",
    description:
      "MACD, signal and histogram",
    category: "Momentum",
    overlay: false,
  },

  {
    id: "atr",
    label: "ATR 14",
    description:
      "Average true range",
    category: "Volatility",
    overlay: false,
  },

  {
    id: "bollinger",
    label: "Bollinger Bands",
    description:
      "Middle, upper and lower Bollinger Bands",
    category: "Volatility",
    overlay: true,
  },

  {
    id: "bollingerWidth",
    label: "Bollinger Width",
    description:
      "Bollinger Band width",
    category: "Volatility",
    overlay: false,
  },

  {
    id: "bollingerPercent",
    label: "Bollinger %",
    description:
      "Bollinger Band percentage position",
    category: "Volatility",
    overlay: false,
  },

  {
    id: "atrPercent",
    label: "ATR %",
    description:
      "Average true range as a percentage of price",
    category: "Volatility",
    overlay: false,
  },

  {
    id: "adx",
    label: "ADX 14",
    description:
      "Average directional index with +DI and -DI",
    category: "Trend Strength",
    overlay: false,
  },

  {
    id: "vwap",
    label: "VWAP",
    description:
      "Volume weighted average price",
    category: "Volume",
    overlay: true,
  },

  {
    id: "obv",
    label: "OBV",
    description:
      "On-balance volume",
    category: "Volume",
    overlay: false,
  },

  {
    id: "mfi",
    label: "MFI 14",
    description:
      "Money flow index",
    category: "Volume",
    overlay: false,
  },

  {
    id: "volumeSma20",
    label: "Volume SMA 20",
    description:
      "20-period volume moving average",
    category: "Volume",
    overlay: false,
  },

  {
    id: "return1",
    label: "Return 1",
    description:
      "One-period return",
    category: "Returns / Price",
    overlay: false,
  },

  {
    id: "return5",
    label: "Return 5",
    description:
      "Five-period return",
    category: "Returns / Price",
    overlay: false,
  },

  {
    id: "return20",
    label: "Return 20",
    description:
      "Twenty-period return",
    category: "Returns / Price",
    overlay: false,
  },

  {
    id: "highLowRange",
    label: "High-Low Range",
    description:
      "High minus low range",
    category: "Returns / Price",
    overlay: false,
  },

  {
    id: "highLowRangePct",
    label: "High-Low Range %",
    description:
      "High-low range normalized by close",
    category: "Returns / Price",
    overlay: false,
  },

  {
    id: "rollingMean20",
    label: "Rolling Mean 20",
    description:
      "20-period rolling close mean",
    category: "Statistics",
    overlay: false,
  },

  {
    id: "rollingStd20",
    label: "Rolling Std 20",
    description:
      "20-period rolling close standard deviation",
    category: "Statistics",
    overlay: false,
  },

  {
    id: "rollingVolatility20",
    label: "Volatility 20",
    description:
      "Annualized 20-period rolling volatility",
    category: "Statistics",
    overlay: false,
  },

  {
    id: "zScore20",
    label: "Z-Score 20",
    description:
      "20-period standardized close",
    category: "Statistics",
    overlay: false,
  },

  {
    id: "ichimoku",
    label: "Ichimoku Cloud",
    description:
      "Conversion, base and leading cloud spans",
    category: "Trend",
    overlay: true,
  },

  {
    id: "volumeProfile",
    label: "Volume Profile",
    description:
      "Rolling POC and value-area levels",
    category: "Volume",
    overlay: true,
  },
];

/* ============================================================
   TYPES
   ============================================================ */

type ChartProps = {
  symbol: string;

  history:
    | HistoryResponse
    | null;

  loading: boolean;

  error:
    | string
    | null;

  period: string;

  onPeriodChange: (
    period: string,
  ) => void;

  currentPrice:
    | number
    | null;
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
    useRef<HTMLDivElement | null>(
      null,
    );

  const chartRef =
    useRef<
      import("lightweight-charts").IChartApi | null
    >(null);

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
  ] =
    useState<IndicatorId[]>([
      "ema20",
    ]);

  const [
    indicatorMenuOpen,
    setIndicatorMenuOpen,
  ] =
    useState(false);

  const [
    indicatorsData,
    setIndicatorsData,
  ] =
    useState<IndicatorsResponse | null>(
      null,
    );

  const [
    indicatorsLoading,
    setIndicatorsLoading,
  ] =
    useState(false);

  const [
    indicatorsError,
    setIndicatorsError,
  ] =
    useState<string | null>(
      null,
    );

  /* ============================================================
     FETCH BACKEND INDICATORS
     ============================================================ */

  useEffect(() => {
    let cancelled = false;

    const controller =
      new AbortController();

    async function loadIndicators() {
      try {
        setIndicatorsLoading(
          true,
        );

        setIndicatorsError(
          null,
        );

        const response =
          await fetchIndicators(
            symbol,
            period,
            "1d",
            controller.signal,
          );

        if (
          cancelled ||
          controller.signal.aborted
        ) {
          return;
        }

        setIndicatorsData(
          response,
        );
      } catch (error) {
        if (
          controller.signal.aborted ||
          (error instanceof DOMException &&
            error.name ===
            "AbortError")
        ) {
          return;
        }

        console.error(
          "[TraderAI] Indicator request failed:",
          error instanceof Error
            ? {
                name: error.name,
                message:
                  error.message,
                stack: error.stack,
              }
            : error,
        );

        if (!cancelled) {
          setIndicatorsError(
            "Unable to load technical indicators.",
          );
        }
      } finally {
        if (
          !cancelled &&
          !controller.signal.aborted
        ) {
          setIndicatorsLoading(
            false,
          );
        }
      }
    }

    loadIndicators();

    return () => {
      cancelled = true;

      controller.abort();
    };
  }, [symbol, period]);

  /* ============================================================
     CREATE MAIN CHART
     ============================================================ */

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
      } =
        await import(
          "lightweight-charts"
        );

      if (
        disposed ||
        !containerRef.current
      ) {
        return;
      }

      const chartTheme =
        getChartTheme();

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
                chartTheme.text,

              fontFamily:
                "IBM Plex Mono, ui-monospace, SFMono-Regular, monospace",
            },

            grid: {
              vertLines: {
                color:
                  chartTheme.grid,
              },

              horzLines: {
                color:
                  chartTheme.grid,
              },
            },

            crosshair: {
              mode:
                CrosshairMode.Normal,

              vertLine: {
                color:
                  chartTheme.crosshair,

                width: 1,

                style: 3,

                labelBackgroundColor:
                  chartTheme.crosshairLabel,
              },

              horzLine: {
                color:
                  chartTheme.crosshair,

                width: 1,

                style: 3,

                labelBackgroundColor:
                  chartTheme.crosshairLabel,
              },
            },

            rightPriceScale: {
              borderColor:
                chartTheme.border,

              textColor:
                chartTheme.text,
            },

            timeScale: {
              borderColor:
                chartTheme.border,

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
        .priceScale("volume")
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
          if (
            !containerRef.current
          ) {
            return;
          }

          try {
            chart.resize(
              containerRef.current
                .clientWidth,
              containerRef.current
                .clientHeight,
            );
          } catch {
            // Ignore chart lifecycle race.
          }
        });

      resizeObserver.observe(
        containerRef.current,
      );
    }

    void init();

    return () => {
      disposed = true;

      resizeObserver?.disconnect();

      try {
        chartRef.current?.remove();
      } catch {
        // Ignore disposed chart.
      }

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
      try {
        candleSeriesRef.current.setData(
          [],
        );

        volumeSeriesRef.current.setData(
          [],
        );
      } catch {
        // Ignore disposed chart.
      }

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

    try {
      candleSeriesRef.current.setData(
        candleData,
      );

      volumeSeriesRef.current.setData(
        volumeData,
      );

      chartRef.current
        ?.timeScale()
        .fitContent();
    } catch {
      // Ignore chart lifecycle race.
    }
  }, [history]);

  /* ============================================================
     RENDER BACKEND INDICATORS
     ============================================================ */

  useEffect(() => {
    let cancelled = false;

    let oscillatorResizeObservers:
      ResizeObserver[] = [];

    let unsubscribeTimeScale:
      | (() => void)
      | null = null;

    async function renderIndicators() {
      const chart =
        chartRef.current;

      if (
        chart === null ||
        indicatorsData === null
      ) {
        return;
      }

      const mainChart =
        chart;

      const {
        createChart,
        ColorType,
      } =
        await import(
          "lightweight-charts"
        );

      if (cancelled) {
        return;
      }

      const bars = [
        ...indicatorsData.bars,
      ].sort(
        (a, b) =>
          new Date(
            a.timestamp,
          ).getTime() -
          new Date(
            b.timestamp,
          ).getTime(),
      );

      if (bars.length === 0) {
        return;
      }

      /* ========================================================
         TIMESTAMPS
         ======================================================== */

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
         BACKEND INDICATOR → LINE DATA
         ======================================================== */

      function backendLineData(
        key: string,
      ): {
        time: import(
          "lightweight-charts"
        ).UTCTimestamp;

        value: number;
      }[] {
        return bars
          .map(
            (
              bar,
              index,
            ) => {
              const raw =
                bar.indicators[
                  key
                ];

              if (
                raw === null ||
                raw === undefined
              ) {
                return null;
              }

              const value =
                Number(raw);

              if (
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

      Object.values(
        indicatorSeriesRef.current,
      ).forEach(
        (series) => {
          try {
            mainChart.removeSeries(
              series,
            );
          } catch {
            // Ignore chart lifecycle race.
          }
        },
      );

      indicatorSeriesRef.current =
        {};

      /* ========================================================
         CREATE MAIN CHART LINE
         ======================================================== */

      function createMainLine(
        id: string,
        color: string,
        lineWidth: 1 | 2 = 2,
      ) {
        const series =
          mainChart.addLineSeries({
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
          backendLineData(
            "EMA9",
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
          backendLineData(
            "EMA20",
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
          backendLineData(
            "EMA50",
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
          backendLineData(
            "EMA200",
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
          backendLineData(
            "SMA20",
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
          backendLineData(
            "SMA50",
          ),
        );
      }

      /* ========================================================
         SMA 200
         ======================================================== */

      if (
        selectedIndicators.includes(
          "sma200",
        )
      ) {
        const series =
          createMainLine(
            "sma200",
            "#ef4444",
            2,
          );

        series.setData(
          backendLineData(
            "SMA200",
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
          backendLineData(
            "BB_MIDDLE",
          ),
        );

        upper.setData(
          backendLineData(
            "BB_UPPER",
          ),
        );

        lower.setData(
          backendLineData(
            "BB_LOWER",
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
            "#14b8a6",
            2,
          );

        series.setData(
          backendLineData(
            "VWAP",
          ),
        );
      }

      /* ========================================================
         ICHIMOKU
         ======================================================== */

      if (selectedIndicators.includes("ichimoku")) {
        const conversion = createMainLine("ichimoku-conversion", "#22d3ee", 1);
        const base = createMainLine("ichimoku-base", "#f59e0b", 1);
        const spanA = createMainLine("ichimoku-span-a", "#34d399", 1);
        const spanB = createMainLine("ichimoku-span-b", "#fb7185", 1);

        conversion.setData(backendLineData("ICHIMOKU_CONVERSION"));
        base.setData(backendLineData("ICHIMOKU_BASE"));
        spanA.setData(backendLineData("ICHIMOKU_SPAN_A"));
        spanB.setData(backendLineData("ICHIMOKU_SPAN_B"));
      }

      /* ========================================================
         VOLUME PROFILE
         ======================================================== */

      if (selectedIndicators.includes("volumeProfile")) {
        const poc = createMainLine("vp-poc", "#fbbf24", 2);
        const vah = createMainLine("vp-vah", "#60a5fa", 1);
        const val = createMainLine("vp-val", "#60a5fa", 1);

        poc.setData(backendLineData("VP_POC"));
        vah.setData(backendLineData("VP_VAH"));
        val.setData(backendLineData("VP_VAL"));
      }

      /* ========================================================
         OSCILLATOR IDS
         ======================================================== */

      const oscillatorIds:
        IndicatorId[] = [
          "rsi",
          "macd",
          "atr",
          "stochastic",
          "williamsR",
          "cci",
          "roc",
          "bollingerWidth",
          "bollingerPercent",
          "atrPercent",
          "adx",
          "obv",
          "mfi",
          "volumeSma20",
          "return1",
          "return5",
          "return20",
          "highLowRange",
          "highLowRangePct",
          "rollingMean20",
          "rollingStd20",
          "rollingVolatility20",
          "zScore20",
        ];

      const selectedOscillators =
        oscillatorIds.filter(
          (indicatorId) =>
            selectedIndicators.includes(
              indicatorId,
            ),
        );

      /* ========================================================
         DESTROY OLD OSCILLATOR CHARTS
         ======================================================== */

      Object.values(
        oscillatorChartsRef.current,
      ).forEach(
        (
          oscillatorChart,
        ) => {
          try {
            oscillatorChart.remove();
          } catch {
            // Ignore disposed charts.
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

      for (
        const id of selectedOscillators
      ) {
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

        const chartTheme =
          getChartTheme();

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
                  chartTheme.textMuted,

                fontFamily:
                  "IBM Plex Mono, ui-monospace, SFMono-Regular, monospace",
              },

              grid: {
                vertLines: {
                  color:
                    chartTheme.grid,
                },

                horzLines: {
                  color:
                    chartTheme.grid,
                },
              },

              /*
               * IMPORTANT:
               *
               * These previously used hardcoded white borders.
               *
               * They now use the theme token so the oscillator
               * automatically adapts to dark/light mode.
               */
              rightPriceScale: {
                borderColor:
                  chartTheme.border,

                textColor:
                  chartTheme.textMuted,
              },

              timeScale: {
                borderColor:
                  chartTheme.border,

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

                pressedMouseMove: true,

                horzTouchDrag: true,

                vertTouchDrag: true,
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
        ] =
          oscillatorChart;

        oscillatorSeriesRef.current[
          id
        ] = [];

        /* ======================================================
           CREATE OSCILLATOR LINE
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
            backendLineData(
              "RSI14",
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

          const histogramSeries =
            createOscillatorLine(
              "#38bdf8",
              1,
            );

          const zeroSeries =
            createOscillatorLine(
              "rgba(148,163,184,0.35)",
              1,
            );

          macdSeries.setData(
            backendLineData(
              "MACD",
            ),
          );

          signalSeries.setData(
            backendLineData(
              "MACD_SIGNAL",
            ),
          );

          histogramSeries.setData(
            backendLineData(
              "MACD_HISTOGRAM",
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
            backendLineData(
              "ATR14",
            ),
          );
        }

        /* ======================================================
           ATR %
           ====================================================== */

        if (
          id ===
          "atrPercent"
        ) {
          const series =
            createOscillatorLine(
              "#fb923c",
              2,
            );

          series.setData(
            backendLineData(
              "ATR_PERCENT",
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
            backendLineData(
              "OBV",
            ),
          );
        }

        /* ======================================================
           STOCHASTIC
           ====================================================== */

        if (
          id ===
          "stochastic"
        ) {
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
            backendLineData(
              "STOCH_K",
            ),
          );

          dSeries.setData(
            backendLineData(
              "STOCH_D",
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
           WILLIAMS %R
           ====================================================== */

        if (
          id ===
          "williamsR"
        ) {
          const series =
            createOscillatorLine(
              "#f472b6",
              2,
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

          series.setData(
            backendLineData(
              "WILLIAMS_R",
            ),
          );

          overbought.setData(
            timestamps.map(
              (time) => ({
                time,

                value: -20,
              }),
            ),
          );

          oversold.setData(
            timestamps.map(
              (time) => ({
                time,

                value: -80,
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
              "#a78bfa",
              2,
            );

          const zeroSeries =
            createOscillatorLine(
              "rgba(148,163,184,0.35)",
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

          series.setData(
            backendLineData(
              "CCI20",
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

          overbought.setData(
            timestamps.map(
              (time) => ({
                time,

                value: 100,
              }),
            ),
          );

          oversold.setData(
            timestamps.map(
              (time) => ({
                time,

                value: -100,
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
            backendLineData(
              "ROC",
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
           BOLLINGER WIDTH
           ====================================================== */

        if (
          id ===
          "bollingerWidth"
        ) {
          const series =
            createOscillatorLine(
              "#60a5fa",
              2,
            );

          series.setData(
            backendLineData(
              "BB_WIDTH",
            ),
          );
        }

        /* ======================================================
           BOLLINGER %
           ====================================================== */

        if (
          id ===
          "bollingerPercent"
        ) {
          const series =
            createOscillatorLine(
              "#818cf8",
              2,
            );

          const midpoint =
            createOscillatorLine(
              "rgba(148,163,184,0.35)",
              1,
            );

          series.setData(
            backendLineData(
              "BB_PERCENT",
            ),
          );

          midpoint.setData(
            timestamps.map(
              (time) => ({
                time,

                value: 0.5,
              }),
            ),
          );
        }

        /* ======================================================
           ADX
           ====================================================== */

        if (id === "adx") {
          const adxSeries =
            createOscillatorLine(
              "#c084fc",
              2,
            );

          const positiveSeries =
            createOscillatorLine(
              "#34d399",
              1,
            );

          const negativeSeries =
            createOscillatorLine(
              "#fb7185",
              1,
            );

          adxSeries.setData(
            backendLineData(
              "ADX14",
            ),
          );

          positiveSeries.setData(
            backendLineData(
              "ADX_POSITIVE",
            ),
          );

          negativeSeries.setData(
            backendLineData(
              "ADX_NEGATIVE",
            ),
          );
        }

        /* ======================================================
           VOLUME SMA 20
           ====================================================== */

        if (
          id ===
          "volumeSma20"
        ) {
          const series =
            createOscillatorLine(
              "#38bdf8",
              2,
            );

          series.setData(
            backendLineData(
              "VOLUME_SMA20",
            ),
          );
        }

        /* ======================================================
           MFI
           ====================================================== */

        if (id === "mfi") {
          const series =
            createOscillatorLine(
              "#2dd4bf",
              2,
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

          series.setData(
            backendLineData(
              "MFI14",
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
           HIGH-LOW RANGE
           ====================================================== */

        if (
          id ===
          "highLowRange"
        ) {
          const series =
            createOscillatorLine(
              "#f97316",
              2,
            );

          series.setData(
            backendLineData(
              "HIGH_LOW_RANGE",
            ),
          );
        }

        if (id === "highLowRangePct") {
          const series = createOscillatorLine("#f97316", 2);
          series.setData(backendLineData("HIGH_LOW_RANGE_PCT"));
        }

        if (id === "rollingMean20") {
          const series = createOscillatorLine("#22d3ee", 2);
          series.setData(backendLineData("ROLLING_MEAN_20"));
        }

        if (id === "rollingStd20") {
          const series = createOscillatorLine("#a78bfa", 2);
          series.setData(backendLineData("ROLLING_STD_20"));
        }

        if (id === "rollingVolatility20") {
          const series = createOscillatorLine("#f59e0b", 2);
          series.setData(backendLineData("ROLLING_VOLATILITY_20"));
        }

        if (id === "zScore20") {
          const series = createOscillatorLine("#34d399", 2);
          const zero = createOscillatorLine("rgba(148,163,184,0.35)", 1);
          series.setData(backendLineData("Z_SCORE_20"));
          zero.setData(timestamps.map((time) => ({ time, value: 0 })));
        }

        /* ======================================================
           RETURNS
           ====================================================== */

        if (
          id === "return1" ||
          id === "return5" ||
          id === "return20"
        ) {
          const keyMap: Record<
            | "return1"
            | "return5"
            | "return20",
            string
          > = {
            return1:
              "RETURN_1",

            return5:
              "RETURN_5",

            return20:
              "RETURN_20",
          };

          const colorMap: Record<
            | "return1"
            | "return5"
            | "return20",
            string
          > = {
            return1:
              "#38bdf8",

            return5:
              "#a78bfa",

            return20:
              "#f59e0b",
          };

          const series =
            createOscillatorLine(
              colorMap[id],
              2,
            );

          const zeroSeries =
            createOscillatorLine(
              "rgba(148,163,184,0.35)",
              1,
            );

          series.setData(
            backendLineData(
              keyMap[id],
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
           FIT CURRENT OSCILLATOR
           ====================================================== */

        if (!cancelled) {
          try {
            oscillatorChart
              .timeScale()
              .fitContent();
          } catch {
            // Chart may have been disposed.
          }
        }
      }

      /* ========================================================
         SYNCHRONIZE TIME AXES
         ======================================================== */

      const mainTimeScale =
        mainChart.timeScale();

      const syncOscillators = (
        range:
          | import(
              "lightweight-charts"
            ).LogicalRange
          | null,
      ) => {
        if (
          !range ||
          cancelled
        ) {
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
              // Ignore lifecycle race.
            }
          },
        );
      };

      mainTimeScale.subscribeVisibleLogicalRangeChange(
        syncOscillators,
      );

      unsubscribeTimeScale =
        () => {
          try {
            mainTimeScale.unsubscribeVisibleLogicalRangeChange(
              syncOscillators,
            );
          } catch {
            // Chart may already be disposed.
          }
        };

      const currentRange =
        mainTimeScale.getVisibleLogicalRange();

      if (currentRange) {
        syncOscillators(
          currentRange,
        );
      }

      /* ========================================================
         RESIZE OSCILLATORS
         ======================================================== */

      Object.entries(
        oscillatorChartsRef.current,
      ).forEach(
        ([
          oscillatorId,
          oscillatorChart,
        ]) => {
          const container =
            oscillatorContainersRef.current[
              oscillatorId
            ];

          if (!container) {
            return;
          }

          const observer =
            new ResizeObserver(
              () => {
                if (cancelled) {
                  return;
                }

                try {
                  oscillatorChart.resize(
                    container.clientWidth,
                    130,
                  );
                } catch {
                  // Chart was disposed during lifecycle transition.
                }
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

      try {
        mainChart
          .timeScale()
          .fitContent();
      } catch {
        // Ignore disposed chart.
      }
    }

    void renderIndicators();

    return () => {
      cancelled = true;

      /* ======================================================
         STOP TIME-SCALE LISTENER
         ====================================================== */

      if (
        unsubscribeTimeScale
      ) {
        unsubscribeTimeScale();

        unsubscribeTimeScale =
          null;
      }

      /* ======================================================
         DISCONNECT RESIZE OBSERVERS
         ====================================================== */

      oscillatorResizeObservers.forEach(
        (observer) => {
          try {
            observer.disconnect();
          } catch {
            // Ignore.
          }
        },
      );

      oscillatorResizeObservers =
        [];

      /* ======================================================
         REMOVE OSCILLATOR CHARTS
         ====================================================== */

      Object.values(
        oscillatorChartsRef.current,
      ).forEach(
        (
          oscillatorChart,
        ) => {
          try {
            oscillatorChart.remove();
          } catch {
            // Ignore disposed charts.
          }
        },
      );

      oscillatorChartsRef.current =
        {};

      oscillatorSeriesRef.current =
        {};

      /* ======================================================
         REMOVE MAIN INDICATOR SERIES
         ====================================================== */

      const currentMainChart =
        chartRef.current;

      if (currentMainChart) {
        Object.values(
          indicatorSeriesRef.current,
        ).forEach(
          (series) => {
            try {
              currentMainChart.removeSeries(
                series,
              );
            } catch {
              // Ignore disposed charts.
            }
          },
        );
      }

      indicatorSeriesRef.current =
        {};
    };
  }, [
    indicatorsData,
    selectedIndicators,
  ]);

  /* ============================================================
     UPDATE CHART THEME LIVE
     ============================================================ */

  useEffect(() => {
    function updateChartTheme() {
      const theme =
        getChartTheme();

      /*
       * Main chart
       */
      chartRef.current?.applyOptions(
        {
          layout: {
            textColor:
              theme.text,
          },

          grid: {
            vertLines: {
              color:
                theme.grid,
            },

            horzLines: {
              color:
                theme.grid,
            },
          },

          rightPriceScale: {
            borderColor:
              theme.border,

            textColor:
              theme.text,
          },

          timeScale: {
            borderColor:
              theme.border,
          },

          crosshair: {
            vertLine: {
              color:
                theme.crosshair,

              labelBackgroundColor:
                theme.crosshairLabel,
            },

            horzLine: {
              color:
                theme.crosshair,

              labelBackgroundColor:
                theme.crosshairLabel,
            },
          },
        },
      );

      /*
       * Oscillator charts
       */
      Object.values(
        oscillatorChartsRef.current,
      ).forEach(
        (chart) => {
          chart.applyOptions(
            {
              layout: {
                textColor:
                  theme.textMuted,
              },

              grid: {
                vertLines: {
                  color:
                    theme.grid,
                },

                horzLines: {
                  color:
                    theme.grid,
                },
              },

              rightPriceScale: {
                borderColor:
                  theme.border,

                textColor:
                  theme.textMuted,
              },

              timeScale: {
                borderColor:
                  theme.border,
              },
            },
          );
        },
      );
    }

    window.addEventListener(
      "traderai-theme-change",
      updateChartTheme,
    );

    return () =>
      window.removeEventListener(
        "traderai-theme-change",
        updateChartTheme,
      );
  }, []);

  /* ============================================================
     LIVE PRICE LINE
     ============================================================ */

  useEffect(() => {
    if (
      !candleSeriesRef.current
    ) {
      return;
    }

    if (
      priceLineRef.current
    ) {
      try {
        candleSeriesRef.current.removePriceLine(
          priceLineRef.current,
        );
      } catch {
        // Ignore disposed chart.
      }

      priceLineRef.current =
        null;
    }

    if (
      currentPrice !== null &&
      Number.isFinite(
        currentPrice,
      )
    ) {
      try {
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
      } catch {
        // Ignore chart lifecycle race.
      }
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
     SELECTED OSCILLATORS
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
      {/* =======================================================
          SUBTLE AMBIENT ACCENTS
      ======================================================= */}

      <div className="pointer-events-none absolute -right-32 -top-32 h-80 w-80 rounded-full bg-emerald-500/10 blur-3xl" />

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

          <div className="tr-chart-control flex flex-wrap items-center gap-1 rounded-xl border p-1 backdrop-blur-md">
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
                    className={`tr-chart-control relative rounded-lg px-3 py-1.5 text-[11px] font-medium ${
                      active
                        ? "active"
                        : ""
                    }`}
                  >
                    {active && (
                      <span className="pointer-events-none absolute inset-0 rounded-lg border border-emerald-400/20" />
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
                className="tr-chart-control flex items-center gap-2 rounded-xl border px-3 py-2 text-[11px] backdrop-blur-md"
              >
                <span>
                  Indicators
                </span>

                {selectedIndicators.length >
                  0 && (
                  <span className="rounded-full bg-emerald-400/15 px-1.5 py-0.5 text-[9px] text-emerald-300">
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
                <div className="tr-chart-menu absolute right-0 z-50 mt-2 w-[min(20rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border shadow-2xl backdrop-blur-2xl">
                  <div className="tr-chart-divider flex items-center justify-between border-b px-4 py-3">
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
                        "Trend Strength",
                        "Volume",
                        "Returns / Price",
                        "Statistics",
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
                                      ? "bg-emerald-400/[0.07]"
                                      : "hover:bg-white/[0.035]"
                                  }`}
                                >
                                  <span
                                    className={`flex h-4 w-4 items-center justify-center rounded border text-[9px] ${
                                      active
                                        ? "border-emerald-400/40 bg-emerald-400/15 text-emerald-300"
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
                                        : "bg-cyan-400/10 text-cyan-400/70"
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

          {/* ===================================================
              SELECTED INDICATOR PILLS
          =================================================== */}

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
                      className="group flex items-center gap-1.5 rounded-full border border-emerald-400/15 bg-emerald-400/[0.06] px-2.5 py-1 text-[9px] text-emerald-300 transition hover:border-red-400/20 hover:bg-red-400/[0.06] hover:text-red-300"
                    >
                      {
                        indicator.label
                      }

                      <span className="text-emerald-400/40 group-hover:text-red-400">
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

        <div className="tr-chart-surface relative mt-5 overflow-hidden rounded-2xl border shadow-inner">
          {/* Top chart accent */}

          <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-px bg-gradient-to-r from-transparent via-emerald-400/40 to-transparent" />

          {/* ===================================================
              LOADING
          =================================================== */}

          {loading && (
            <div className="tr-chart-overlay absolute inset-0 z-20 flex flex-col items-center justify-center backdrop-blur-sm">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-black/10 border-t-emerald-500 dark:border-white/10 dark:border-t-emerald-400" />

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

          {/* ===================================================
              ERROR
          =================================================== */}

          {!loading &&
            error && (
              <div className="tr-chart-overlay absolute inset-0 z-20 flex flex-col items-center justify-center px-6 text-center backdrop-blur-sm">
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

          {/* ===================================================
              EMPTY
          =================================================== */}

          {!loading &&
            !error &&
            history &&
            history.bars
              .length ===
              0 && (
              <div className="tr-chart-overlay absolute inset-0 z-20 flex flex-col items-center justify-center text-center backdrop-blur-sm">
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
            className="h-[clamp(300px,55vw,420px)] w-full min-w-0"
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
                className="tr-chart-panel tr-chart-divider border-t"
              >
                <div className="flex items-center justify-between px-3 pt-2">
                  <div className="flex items-center gap-2">
                    <span className="status-dot bg-cyan-400" />

                    <span className="eyebrow">
                      {
                        indicator.label
                      }
                    </span>
                  </div>

                  <span className="rounded-full border border-cyan-400/10 bg-cyan-400/[0.04] px-2 py-0.5 text-[8px] uppercase tracking-widest text-cyan-400/50">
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
                  className="h-[clamp(105px,18vw,130px)] w-full min-w-0"
                />
              </div>
            ),
          )}
        </div>

        {/* =====================================================
            FOOTER METADATA
        ===================================================== */}

        {history && (
          <div className="tr-chart-divider mt-5 flex flex-col gap-3 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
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

        <div className="tr-chart-divider mt-4 border-t pt-4">
          <TechnicalAnalysis
            history={history}
            indicatorsData={indicatorsData}
            indicatorsLoading={indicatorsLoading}
            indicatorsError={indicatorsError}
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

  accent?:
    | "green"
    | "red";
}) {
  const accentClass =
    accent === "green"
      ? "text-emerald-300"
      : accent === "red"
        ? "text-rose-300"
        : "text-gray-200";

  return (
    <div className="tr-chart-stat rounded-xl border px-3 py-2.5 backdrop-blur-md">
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
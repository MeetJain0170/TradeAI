import type { IndicatorsResponse } from "@/lib/api";

export type IndicatorId =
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
  | "supertrend"
  | "donchian"
  | "keltner"
  | "volumeProfile";

export type IndicatorCategory =
  | "Trend"
  | "Momentum"
  | "Volatility"
  | "Trend Strength"
  | "Volume"
  | "Returns / Price"
  | "Statistics";

export type IndicatorLineSpec = {
  key: string;
  color: string;
  lineWidth?: 1 | 2 | 3 | 4;
  lineStyle?: 0 | 1 | 2 | 3; // Solid, Dotted, Dashed, LargeDashed
  title?: string;
};

export type IndicatorDefinition = {
  id: IndicatorId;
  label: string;
  description: string;
  category: IndicatorCategory;
  overlay: boolean;
  series: IndicatorLineSpec[];
  referenceLines?: number[];
};

export const INDICATOR_CATEGORIES: IndicatorCategory[] = [
  "Trend",
  "Momentum",
  "Volatility",
  "Trend Strength",
  "Volume",
  "Returns / Price",
  "Statistics",
];

export const INDICATORS: IndicatorDefinition[] = [
  // Trend overlays
  {
    id: "ema9",
    label: "EMA 9",
    description: "9-period exponential moving average",
    category: "Trend",
    overlay: true,
    series: [{ key: "EMA9", color: "#d49b38", lineWidth: 1, title: "EMA9" }],
  },
  {
    id: "ema20",
    label: "EMA 20",
    description: "20-period exponential moving average",
    category: "Trend",
    overlay: true,
    series: [{ key: "EMA20", color: "#d4825a", lineWidth: 2, title: "EMA20" }],
  },
  {
    id: "ema50",
    label: "EMA 50",
    description: "50-period exponential moving average",
    category: "Trend",
    overlay: true,
    series: [{ key: "EMA50", color: "#52a472", lineWidth: 2, title: "EMA50" }],
  },
  {
    id: "ema200",
    label: "EMA 200",
    description: "200-period exponential moving average",
    category: "Trend",
    overlay: true,
    series: [{ key: "EMA200", color: "#cf5656", lineWidth: 2, title: "EMA200" }],
  },
  {
    id: "sma20",
    label: "SMA 20",
    description: "20-period simple moving average",
    category: "Trend",
    overlay: true,
    series: [{ key: "SMA20", color: "#c49a6c", lineWidth: 1, lineStyle: 2, title: "SMA20" }],
  },
  {
    id: "sma50",
    label: "SMA 50",
    description: "50-period simple moving average",
    category: "Trend",
    overlay: true,
    series: [{ key: "SMA50", color: "#7aa88a", lineWidth: 1, lineStyle: 2, title: "SMA50" }],
  },
  {
    id: "sma200",
    label: "SMA 200",
    description: "200-period simple moving average",
    category: "Trend",
    overlay: true,
    series: [{ key: "SMA200", color: "#b86b6b", lineWidth: 2, lineStyle: 2, title: "SMA200" }],
  },
  {
    id: "ichimoku",
    label: "Ichimoku Cloud",
    description: "Conversion, Base, Leading Span A & B",
    category: "Trend",
    overlay: true,
    series: [
      { key: "ICHIMOKU_CONVERSION", color: "#d4825a", lineWidth: 1, title: "Tenkan" },
      { key: "ICHIMOKU_BASE", color: "#cf5656", lineWidth: 1, title: "Kijun" },
      { key: "ICHIMOKU_SPAN_A", color: "#52a472", lineWidth: 1, lineStyle: 2, title: "Span A" },
      { key: "ICHIMOKU_SPAN_B", color: "#988f82", lineWidth: 1, lineStyle: 2, title: "Span B" },
    ],
  },
  {
    id: "supertrend",
    label: "SuperTrend (10,3)",
    description: "ATR-based trailing trend line & reversal filter",
    category: "Trend",
    overlay: true,
    series: [{ key: "SUPERTREND", color: "#22d3ee", lineWidth: 2, title: "SuperTrend" }],
  },
  {
    id: "donchian",
    label: "Donchian Channel (20)",
    description: "20-day high/low Turtle breakout channel",
    category: "Volatility",
    overlay: true,
    series: [
      { key: "DONCHIAN_UPPER", color: "#38bdf8", lineWidth: 1, lineStyle: 2, title: "DC Upper" },
      { key: "DONCHIAN_MID", color: "#94a3b8", lineWidth: 1, lineStyle: 1, title: "DC Mid" },
      { key: "DONCHIAN_LOWER", color: "#fb7185", lineWidth: 1, lineStyle: 2, title: "DC Lower" },
    ],
  },
  {
    id: "keltner",
    label: "Keltner Channel (20)",
    description: "EMA20 ± 2×ATR volatility channel (TTM Squeeze companion)",
    category: "Volatility",
    overlay: true,
    series: [
      { key: "KELTNER_UPPER", color: "#a78bfa", lineWidth: 1, lineStyle: 2, title: "KC Upper" },
      { key: "KELTNER_LOWER", color: "#a78bfa", lineWidth: 1, lineStyle: 2, title: "KC Lower" },
    ],
  },

  // Volatility overlays & panels
  {
    id: "bollinger",
    label: "Bollinger Bands",
    description: "20-period ±2σ volatility bands",
    category: "Volatility",
    overlay: true,
    series: [
      { key: "BB_UPPER", color: "#d4825a", lineWidth: 1, lineStyle: 2, title: "BB Upper" },
      { key: "BB_MIDDLE", color: "#988f82", lineWidth: 1, title: "BB Mid" },
      { key: "BB_LOWER", color: "#52a472", lineWidth: 1, lineStyle: 2, title: "BB Lower" },
    ],
  },
  {
    id: "bollingerWidth",
    label: "Bollinger Width",
    description: "Band spread as % of middle band",
    category: "Volatility",
    overlay: false,
    series: [{ key: "BB_WIDTH", color: "#d4825a", lineWidth: 2, title: "BB Width" }],
  },
  {
    id: "bollingerPercent",
    label: "Bollinger %B",
    description: "Price position within Bollinger Bands",
    category: "Volatility",
    overlay: false,
    series: [{ key: "BB_PERCENT", color: "#52a472", lineWidth: 2, title: "%B" }],
    referenceLines: [0, 1],
  },
  {
    id: "atr",
    label: "ATR 14",
    description: "14-period Average True Range",
    category: "Volatility",
    overlay: false,
    series: [{ key: "ATR14", color: "#d49b38", lineWidth: 2, title: "ATR14" }],
  },
  {
    id: "atrPercent",
    label: "ATR %",
    description: "ATR as percentage of closing price",
    category: "Volatility",
    overlay: false,
    series: [{ key: "ATR_PERCENT", color: "#d4825a", lineWidth: 2, title: "ATR%" }],
  },

  // Momentum panels
  {
    id: "rsi",
    label: "RSI 14",
    description: "14-period Relative Strength Index (30 / 70)",
    category: "Momentum",
    overlay: false,
    series: [{ key: "RSI14", color: "#d4825a", lineWidth: 2, title: "RSI14" }],
    referenceLines: [30, 70],
  },
  {
    id: "macd",
    label: "MACD",
    description: "MACD line, signal line, and histogram",
    category: "Momentum",
    overlay: false,
    series: [
      { key: "MACD", color: "#52a472", lineWidth: 2, title: "MACD" },
      { key: "MACD_SIGNAL", color: "#d4825a", lineWidth: 1, title: "Signal" },
      { key: "MACD_HISTOGRAM", color: "#988f82", lineWidth: 1, lineStyle: 1, title: "Hist" },
    ],
    referenceLines: [0],
  },
  {
    id: "stochastic",
    label: "Stochastic",
    description: "Stochastic Oscillator %K and %D",
    category: "Momentum",
    overlay: false,
    series: [
      { key: "STOCH_K", color: "#52a472", lineWidth: 2, title: "%K" },
      { key: "STOCH_D", color: "#cf5656", lineWidth: 1, title: "%D" },
    ],
    referenceLines: [20, 80],
  },
  {
    id: "williamsR",
    label: "Williams %R",
    description: "14-period momentum oscillator (-80 / -20)",
    category: "Momentum",
    overlay: false,
    series: [{ key: "WILLIAMS_R", color: "#d49b38", lineWidth: 2, title: "%R" }],
    referenceLines: [-80, -20],
  },
  {
    id: "roc",
    label: "ROC 12",
    description: "12-period Rate of Change (%)",
    category: "Momentum",
    overlay: false,
    series: [{ key: "ROC", color: "#52a472", lineWidth: 2, title: "ROC" }],
    referenceLines: [0],
  },
  {
    id: "cci",
    label: "CCI 20",
    description: "20-period Commodity Channel Index",
    category: "Momentum",
    overlay: false,
    series: [{ key: "CCI20", color: "#d4825a", lineWidth: 2, title: "CCI20" }],
    referenceLines: [-100, 100],
  },

  // Trend Strength
  {
    id: "adx",
    label: "ADX 14",
    description: "Average Directional Index (+DI / -DI)",
    category: "Trend Strength",
    overlay: false,
    series: [
      { key: "ADX14", color: "#d49b38", lineWidth: 2, title: "ADX" },
      { key: "ADX_POSITIVE", color: "#52a472", lineWidth: 1, title: "+DI" },
      { key: "ADX_NEGATIVE", color: "#cf5656", lineWidth: 1, title: "-DI" },
    ],
    referenceLines: [25],
  },

  // Volume
  {
    id: "vwap",
    label: "VWAP",
    description: "Volume Weighted Average Price",
    category: "Volume",
    overlay: true,
    series: [{ key: "VWAP", color: "#d49b38", lineWidth: 2, title: "VWAP" }],
  },
  {
    id: "volumeProfile",
    label: "Volume Profile",
    description: "Point of Control, Value Area High & Low",
    category: "Volume",
    overlay: true,
    series: [
      { key: "VP_POC", color: "#d4825a", lineWidth: 2, title: "POC" },
      { key: "VP_VAH", color: "#52a472", lineWidth: 1, lineStyle: 2, title: "VAH" },
      { key: "VP_VAL", color: "#cf5656", lineWidth: 1, lineStyle: 2, title: "VAL" },
    ],
  },
  {
    id: "obv",
    label: "OBV",
    description: "On-Balance Volume cumulative flow",
    category: "Volume",
    overlay: false,
    series: [{ key: "OBV", color: "#52a472", lineWidth: 2, title: "OBV" }],
  },
  {
    id: "mfi",
    label: "MFI 14",
    description: "14-period Money Flow Index (20 / 80)",
    category: "Volume",
    overlay: false,
    series: [{ key: "MFI14", color: "#d4825a", lineWidth: 2, title: "MFI14" }],
    referenceLines: [20, 80],
  },
  {
    id: "volumeSma20",
    label: "Volume SMA 20",
    description: "20-period average traded volume",
    category: "Volume",
    overlay: false,
    series: [{ key: "VOLUME_SMA20", color: "#988f82", lineWidth: 2, title: "Vol SMA20" }],
  },

  // Returns / Price
  {
    id: "return1",
    label: "1-Bar Return",
    description: "Single-bar percentage return",
    category: "Returns / Price",
    overlay: false,
    series: [{ key: "RETURN_1", color: "#52a472", lineWidth: 2, title: "Ret 1" }],
    referenceLines: [0],
  },
  {
    id: "return5",
    label: "5-Bar Return",
    description: "5-period rolling return",
    category: "Returns / Price",
    overlay: false,
    series: [{ key: "RETURN_5", color: "#d4825a", lineWidth: 2, title: "Ret 5" }],
    referenceLines: [0],
  },
  {
    id: "return20",
    label: "20-Bar Return",
    description: "20-period rolling return",
    category: "Returns / Price",
    overlay: false,
    series: [{ key: "RETURN_20", color: "#d49b38", lineWidth: 2, title: "Ret 20" }],
    referenceLines: [0],
  },
  {
    id: "highLowRange",
    label: "High-Low Range",
    description: "Intrabar price spread (High - Low)",
    category: "Returns / Price",
    overlay: false,
    series: [{ key: "HIGH_LOW_RANGE", color: "#988f82", lineWidth: 2, title: "H-L" }],
  },
  {
    id: "highLowRangePct",
    label: "High-Low Range %",
    description: "Intrabar spread as % of close",
    category: "Returns / Price",
    overlay: false,
    series: [{ key: "HIGH_LOW_RANGE_PCT", color: "#d4825a", lineWidth: 2, title: "H-L %" }],
  },

  // Statistics
  {
    id: "rollingMean20",
    label: "Rolling Mean 20",
    description: "20-period rolling close average",
    category: "Statistics",
    overlay: true,
    series: [{ key: "ROLLING_MEAN_20", color: "#988f82", lineWidth: 1, lineStyle: 2, title: "Mean20" }],
  },
  {
    id: "rollingStd20",
    label: "Rolling Std 20",
    description: "20-period rolling standard deviation",
    category: "Statistics",
    overlay: false,
    series: [{ key: "ROLLING_STD_20", color: "#d49b38", lineWidth: 2, title: "Std20" }],
  },
  {
    id: "rollingVolatility20",
    label: "Volatility 20 (Ann.)",
    description: "Annualized 20-period return volatility",
    category: "Statistics",
    overlay: false,
    series: [{ key: "ROLLING_VOLATILITY_20", color: "#cf5656", lineWidth: 2, title: "Vol20" }],
  },
  {
    id: "zScore20",
    label: "Z-Score 20",
    description: "20-period standardized price deviation",
    category: "Statistics",
    overlay: false,
    series: [{ key: "Z_SCORE_20", color: "#d4825a", lineWidth: 2, title: "Z20" }],
    referenceLines: [-2, 0, 2],
  },
];

export function extractLinePoints(
  data: IndicatorsResponse | null,
  key: string,
  toChartTime: (ts: string, intraday: boolean) => import("lightweight-charts").Time,
  intraday: boolean,
): { time: import("lightweight-charts").Time; value: number }[] {
  if (!data?.bars.length) return [];
  const points: { time: import("lightweight-charts").Time; value: number }[] = [];
  let prevTime: string | number | null = null;
  for (const bar of data.bars) {
    const raw = bar.indicators[key];
    if (raw == null) continue;
    const val = Number(raw);
    if (!Number.isFinite(val)) continue;
    const t = toChartTime(bar.timestamp, intraday);
    const keyTime = typeof t === "object" ? JSON.stringify(t) : t;
    if (keyTime === prevTime) continue;
    prevTime = keyTime;
    points.push({ time: t, value: val });
  }
  return points;
}

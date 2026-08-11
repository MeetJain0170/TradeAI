/**
 * Technical indicators calculated from real OHLCV data.
 *
 * PURE calculations only.
 * No API calls.
 * No fabricated market data.
 */

export type OHLCVInput = {
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

/* ============================================================
   EMA
   ============================================================ */

export function computeEMASeries(
  values: number[],
  period: number,
): (number | null)[] {
  const result: (number | null)[] =
    new Array(values.length).fill(null);

  if (period <= 0 || values.length < period) {
    return result;
  }

  const multiplier = 2 / (period + 1);

  let sma = 0;

  for (let i = 0; i < period; i++) {
    sma += values[i];
  }

  sma /= period;

  result[period - 1] = sma;

  let previous = sma;

  for (let i = period; i < values.length; i++) {
    const ema =
      values[i] * multiplier +
      previous * (1 - multiplier);

    result[i] = ema;
    previous = ema;
  }

  return result;
}

export function latestEMA(
  values: number[],
  period: number,
): number | null {
  const series = computeEMASeries(values, period);

  for (let i = series.length - 1; i >= 0; i--) {
    const value = series[i];

    if (value !== null) {
      return value;
    }
  }

  return null;
}

/* ============================================================
   SMA
   ============================================================ */

export function computeSMASeries(
  values: number[],
  period: number,
): (number | null)[] {
  const result: (number | null)[] =
    new Array(values.length).fill(null);

  if (period <= 0 || values.length < period) {
    return result;
  }

  let sum = 0;

  for (let i = 0; i < values.length; i++) {
    sum += values[i];

    if (i >= period) {
      sum -= values[i - period];
    }

    if (i >= period - 1) {
      result[i] = sum / period;
    }
  }

  return result;
}

export function latestSMA(
  values: number[],
  period: number,
): number | null {
  const series = computeSMASeries(values, period);

  for (let i = series.length - 1; i >= 0; i--) {
    const value = series[i];

    if (value !== null) {
      return value;
    }
  }

  return null;
}

/* ============================================================
   RSI
   ============================================================ */

export function computeRSISeries(
  closes: number[],
  period = 14,
): (number | null)[] {
  const result: (number | null)[] =
    new Array(closes.length).fill(null);

  if (period <= 0 || closes.length <= period) {
    return result;
  }

  let gainSum = 0;
  let lossSum = 0;

  for (let i = 1; i <= period; i++) {
    const change = closes[i] - closes[i - 1];

    if (change >= 0) {
      gainSum += change;
    } else {
      lossSum -= change;
    }
  }

  let averageGain = gainSum / period;
  let averageLoss = lossSum / period;

  result[period] =
    averageLoss === 0
      ? 100
      : 100 -
        100 / (1 + averageGain / averageLoss);

  for (let i = period + 1; i < closes.length; i++) {
    const change = closes[i] - closes[i - 1];

    const gain = change > 0 ? change : 0;
    const loss = change < 0 ? -change : 0;

    averageGain =
      (averageGain * (period - 1) + gain) / period;

    averageLoss =
      (averageLoss * (period - 1) + loss) / period;

    result[i] =
      averageLoss === 0
        ? 100
        : 100 -
          100 / (1 + averageGain / averageLoss);
  }

  return result;
}

export function latestRSI(
  closes: number[],
  period = 14,
): number | null {
  const series = computeRSISeries(closes, period);

  for (let i = series.length - 1; i >= 0; i--) {
    const value = series[i];

    if (value !== null) {
      return value;
    }
  }

  return null;
}

/* ============================================================
   MACD
   ============================================================ */

export type MACDPoint = {
  macd: number | null;
  signal: number | null;
  histogram: number | null;
};

export function computeMACDSeries(
  closes: number[],
  fast = 12,
  slow = 26,
  signalPeriod = 9,
): MACDPoint[] {
  const result: MACDPoint[] = closes.map(() => ({
    macd: null,
    signal: null,
    histogram: null,
  }));

  if (
    closes.length === 0 ||
    fast <= 0 ||
    slow <= 0 ||
    signalPeriod <= 0
  ) {
    return result;
  }

  const fastSeries = computeEMASeries(
    closes,
    fast,
  );

  const slowSeries = computeEMASeries(
    closes,
    slow,
  );

  const macdValues: (number | null)[] =
    new Array(closes.length).fill(null);

  for (let i = 0; i < closes.length; i++) {
    const fastValue = fastSeries[i];
    const slowValue = slowSeries[i];

    if (
      fastValue !== null &&
      slowValue !== null
    ) {
      macdValues[i] = fastValue - slowValue;
    }
  }

  const validMacd = macdValues.filter(
    (value): value is number =>
      value !== null,
  );

  const signalSeries = computeEMASeries(
    validMacd,
    signalPeriod,
  );

  let validIndex = 0;

  for (let i = 0; i < closes.length; i++) {
    const macd = macdValues[i];

    if (macd === null) {
      continue;
    }

    const signal =
      signalSeries[validIndex] ?? null;

    result[i] = {
      macd,
      signal,
      histogram:
        signal !== null
          ? macd - signal
          : null,
    };

    validIndex++;
  }

  return result;
}

export function latestMACD(
  closes: number[],
  fast = 12,
  slow = 26,
  signalPeriod = 9,
): MACDPoint {
  const series = computeMACDSeries(
    closes,
    fast,
    slow,
    signalPeriod,
  );

  return (
    series[series.length - 1] ?? {
      macd: null,
      signal: null,
      histogram: null,
    }
  );
}

/* ============================================================
   BOLLINGER BANDS
   ============================================================ */

export type BollingerPoint = {
  middle: number | null;
  upper: number | null;
  lower: number | null;
};

export function computeBollingerBands(
  closes: number[],
  period = 20,
  multiplier = 2,
): BollingerPoint[] {
  const result: BollingerPoint[] =
    closes.map(() => ({
      middle: null,
      upper: null,
      lower: null,
    }));

  if (
    period <= 0 ||
    closes.length < period
  ) {
    return result;
  }

  for (
    let i = period - 1;
    i < closes.length;
    i++
  ) {
    const start = i - period + 1;
    const window = closes.slice(start, i + 1);

    const mean =
      window.reduce(
        (sum, value) => sum + value,
        0,
      ) / period;

    const variance =
      window.reduce(
        (sum, value) =>
          sum + Math.pow(value - mean, 2),
        0,
      ) / period;

    const standardDeviation =
      Math.sqrt(variance);

    result[i] = {
      middle: mean,
      upper:
        mean +
        multiplier * standardDeviation,
      lower:
        mean -
        multiplier * standardDeviation,
    };
  }

  return result;
}

/* ============================================================
   VWAP
   ============================================================ */

export function computeVWAP(
  bars: OHLCVInput[],
): (number | null)[] {
  const result: (number | null)[] =
    new Array(bars.length).fill(null);

  let cumulativePriceVolume = 0;
  let cumulativeVolume = 0;

  for (let i = 0; i < bars.length; i++) {
    const bar = bars[i];

    const typicalPrice =
      (bar.high + bar.low + bar.close) / 3;

    cumulativePriceVolume +=
      typicalPrice * bar.volume;

    cumulativeVolume += bar.volume;

    if (cumulativeVolume > 0) {
      result[i] =
        cumulativePriceVolume /
        cumulativeVolume;
    }
  }

  return result;
}

/* ============================================================
   ATR
   ============================================================ */

export function computeATR(
  bars: OHLCVInput[],
  period = 14,
): (number | null)[] {
  const result: (number | null)[] =
    new Array(bars.length).fill(null);

  if (
    period <= 0 ||
    bars.length <= period
  ) {
    return result;
  }

  const trueRanges: number[] =
    new Array(bars.length).fill(0);

  for (let i = 1; i < bars.length; i++) {
    const current = bars[i];
    const previous = bars[i - 1];

    trueRanges[i] = Math.max(
      current.high - current.low,
      Math.abs(
        current.high - previous.close,
      ),
      Math.abs(
        current.low - previous.close,
      ),
    );
  }

  let atr = 0;

  for (let i = 1; i <= period; i++) {
    atr += trueRanges[i];
  }

  atr /= period;

  result[period] = atr;

  for (
    let i = period + 1;
    i < bars.length;
    i++
  ) {
    atr =
      (atr * (period - 1) +
        trueRanges[i]) /
      period;

    result[i] = atr;
  }

  return result;
}

/* ============================================================
   OBV
   ============================================================ */

export function computeOBV(
  bars: OHLCVInput[],
): (number | null)[] {
  const result: (number | null)[] =
    new Array(bars.length).fill(null);

  if (bars.length === 0) {
    return result;
  }

  let obv = 0;

  result[0] = obv;

  for (let i = 1; i < bars.length; i++) {
    const current = bars[i];
    const previous = bars[i - 1];

    if (current.close > previous.close) {
      obv += current.volume;
    } else if (
      current.close < previous.close
    ) {
      obv -= current.volume;
    }

    result[i] = obv;
  }

  return result;
}

/* ============================================================
   STOCHASTIC
   ============================================================ */

export type StochasticPoint = {
  k: number | null;
  d: number | null;
};

export function computeStochastic(
  bars: OHLCVInput[],
  period = 14,
  smoothK = 3,
  smoothD = 3,
): StochasticPoint[] {
  const result: StochasticPoint[] =
    bars.map(() => ({
      k: null,
      d: null,
    }));

  if (
    period <= 0 ||
    smoothK <= 0 ||
    smoothD <= 0 ||
    bars.length < period
  ) {
    return result;
  }

  const rawK: (number | null)[] =
    new Array(bars.length).fill(null);

  for (
    let i = period - 1;
    i < bars.length;
    i++
  ) {
    let highestHigh = -Infinity;
    let lowestLow = Infinity;

    for (
      let j = i - period + 1;
      j <= i;
      j++
    ) {
      highestHigh = Math.max(
        highestHigh,
        bars[j].high,
      );

      lowestLow = Math.min(
        lowestLow,
        bars[j].low,
      );
    }

    const range =
      highestHigh - lowestLow;

    rawK[i] =
      range === 0
        ? 50
        : ((bars[i].close - lowestLow) /
            range) *
          100;
  }

  const smoothKValues: (number | null)[] =
    new Array(bars.length).fill(null);

  for (
    let i = period - 1;
    i < bars.length;
    i++
  ) {
    if (
      i <
      period - 1 + smoothK - 1
    ) {
      continue;
    }

    const values = rawK
      .slice(i - smoothK + 1, i + 1)
      .filter(
        (value): value is number =>
          value !== null,
      );

    if (values.length === smoothK) {
      smoothKValues[i] =
        values.reduce(
          (sum, value) => sum + value,
          0,
        ) / smoothK;
    }
  }

  for (let i = 0; i < bars.length; i++) {
    const k = smoothKValues[i];

    if (k === null) {
      continue;
    }

    result[i].k = k;

    if (i < smoothD - 1) {
      continue;
    }

    const dValues =
      smoothKValues
        .slice(i - smoothD + 1, i + 1)
        .filter(
          (value): value is number =>
            value !== null,
        );

    if (dValues.length === smoothD) {
      result[i].d =
        dValues.reduce(
          (sum, value) => sum + value,
          0,
        ) / smoothD;
    }
  }

  return result;
}

/* ============================================================
   CCI
   ============================================================ */

export function computeCCI(
  bars: OHLCVInput[],
  period = 20,
): (number | null)[] {
  const result: (number | null)[] =
    new Array(bars.length).fill(null);

  if (
    period <= 0 ||
    bars.length < period
  ) {
    return result;
  }

  const typicalPrices = bars.map(
    (bar) =>
      (bar.high + bar.low + bar.close) / 3,
  );

  for (
    let i = period - 1;
    i < bars.length;
    i++
  ) {
    const values = typicalPrices.slice(
      i - period + 1,
      i + 1,
    );

    const mean =
      values.reduce(
        (sum, value) => sum + value,
        0,
      ) / period;

    const meanDeviation =
      values.reduce(
        (sum, value) =>
          sum + Math.abs(value - mean),
        0,
      ) / period;

    result[i] =
      meanDeviation === 0
        ? 0
        : (typicalPrices[i] - mean) /
          (0.015 * meanDeviation);
  }

  return result;
}

/* ============================================================
   ROC
   ============================================================ */

export function computeROC(
  closes: number[],
  period = 12,
): (number | null)[] {
  const result: (number | null)[] =
    new Array(closes.length).fill(null);

  if (
    period <= 0 ||
    closes.length <= period
  ) {
    return result;
  }

  for (
    let i = period;
    i < closes.length;
    i++
  ) {
    const previousClose =
      closes[i - period];

    if (previousClose === 0) {
      continue;
    }

    result[i] =
      ((closes[i] - previousClose) /
        previousClose) *
      100;
  }

  return result;
}
"use client";

import { useEffect, useMemo, useState } from "react";

const MARKET_FACTS: { tag: string; text: string }[] = [
  {
    tag: "Market History",
    text: "Over the last 30 years, missing just the 10 best trading days in the S&P 500 or NIFTY 50 cut long-term total returns by more than half.",
  },
  {
    tag: "Compounding",
    text: "Warren Buffett earned over 99% of his net worth after his 50th birthday — time in the market beats timing the market.",
  },
  {
    tag: "Risk Math",
    text: "A 50% loss requires a 100% gain just to break even, while a 20% loss only needs a 25% gain to recover.",
  },
  {
    tag: "Charting Edge",
    text: "John Bollinger observed that periods of unusually tight price compression (a Volatility Squeeze) often precede explosive directional moves.",
  },
  {
    tag: "Institutional Flow",
    text: "Breakouts backed by at least 1.5x average daily volume succeed far more often than quiet low-volume price drifts.",
  },
  {
    tag: "Trend Following",
    text: "In the famous 1983 Turtle Trading experiment, ordinary trainees made triple-digit returns using simple 20-day channel breakouts and strict stop-losses.",
  },
  {
    tag: "Earnings Season",
    text: "Stocks within 5 days of quarterly results frequently experience 2x to 3x their normal overnight gap volatility — even for mega-cap leaders.",
  },
  {
    tag: "Quality Investing",
    text: "Companies with high Return on Equity (ROE > 18%) and low debt consistently outperform over full 5-year economic cycles.",
  },
  {
    tag: "Investor Psychology",
    text: "Chasing a stock right after a +15% single-day spike often results in buying into short-term profit taking rather than institutional accumulation.",
  },
  {
    tag: "Fear & Volatility",
    text: "Historically, some of the strongest 12-month equity rallies began when the VIX Fear Index peaked above 30 during panic sell-offs.",
  },
  {
    tag: "Dividends",
    text: "Over the past century, reinvested dividends accounted for roughly 40% of the total return of major stock market indexes.",
  },
  {
    tag: "Price vs Value",
    text: "Benjamin Graham's timeless rule: in the short run, the market is a voting machine; in the long run, it is a weighing machine.",
  },
  {
    tag: "Peter Lynch",
    text: "Peter Lynch popularized the PEG ratio because a stock trading at 30x earnings growing 35% a year can actually be cheaper than one at 12x growing 3%.",
  },
  {
    tag: "Bear Markets",
    text: "Since 1950, the average bear market lasted around 11 months, whereas the average bull market lasted over 4.5 years.",
  },
  {
    tag: "Cash Flow",
    text: "Accounting profits can be dressed up for a quarter or two, but Free Cash Flow is much harder to fake over multiple years.",
  },
  {
    tag: "Support & Resistance",
    text: "Former major resistance ceilings often flip into support floors once a stock breaks above them on strong institutional demand.",
  },
  {
    tag: "Sector Rotation",
    text: "Different sectors lead different parts of the economic cycle: tech and cyclicals lead early recoveries, while healthcare and staples hold up best in slowdowns.",
  },
  {
    tag: "Position Sizing",
    text: "Professional fund managers rarely risk more than 1% to 2% of total portfolio capital on a single stop-loss — survival comes before home runs.",
  },
  {
    tag: "Insider Activity",
    text: "Executives sell shares for many personal reasons (taxes, homes, diversification), but open-market insider buying usually happens for one reason: they think it's undervalued.",
  },
  {
    tag: "Moving Averages",
    text: "The 200-day moving average is one of the most widely watched institutional trendlines in global finance — acting as a dividing line between bull and bear regimes.",
  },
  {
    tag: "Mean Reversion",
    text: "When a healthy uptrending stock drops 3 standard deviations below its 20-day average without bad fundamental news, sharp snap-back bounces are common.",
  },
  {
    tag: "Concentration",
    text: "Roughly 4% of listed stocks account for nearly all net wealth creation above Treasury bills over multi-decade periods — cutting losers early matters.",
  },
  {
    tag: "Global Markets",
    text: "Currency swings (like USD/INR or USD/JPY) directly impact earnings: a weaker local currency boosts export-heavy IT and pharma margins.",
  },
  {
    tag: "Patience",
    text: "Jesse Livermore noted that big money is not made by constant buying and selling — it is made by sitting tight on the right trend.",
  },
];

type Candle = { o: number; h: number; l: number; c: number };

type QuizScenario = {
  title: string;
  clue: string;
  answer: "BULL" | "BEAR";
  explanation: string;
  setup: Candle[];
  outcome: Candle[];
};

const QUIZ_SCENARIOS: QuizScenario[] = [
  {
    title: "Hammer at 200-DMA Support",
    clue: "Price dipped sharply into long-term support, then buyers pushed it back up to close near the highs (RSI 29).",
    answer: "BULL",
    explanation: "Long lower wick at support + oversold RSI signals seller exhaustion and a sharp rebound.",
    setup: [
      { o: 68, h: 70, l: 60, c: 61 },
      { o: 61, h: 63, l: 51, c: 53 },
      { o: 53, h: 55, l: 42, c: 44 },
      { o: 44, h: 46, l: 26, c: 43 },
    ],
    outcome: [
      { o: 44, h: 56, l: 42, c: 54 },
      { o: 54, h: 66, l: 52, c: 64 },
      { o: 64, h: 74, l: 61, c: 72 },
    ],
  },
  {
    title: "Shooting Star After +18% Surge",
    clue: "After 4 vertical green days, price spiked intraday and got rejected hard with a long upper wick (RSI 79).",
    answer: "BEAR",
    explanation: "Exhaustion spike + heavy upper-wick rejection warns profit-taking pullback is starting.",
    setup: [
      { o: 32, h: 42, l: 30, c: 40 },
      { o: 40, h: 52, l: 39, c: 50 },
      { o: 50, h: 65, l: 48, c: 63 },
      { o: 64, h: 86, l: 60, c: 63 },
    ],
    outcome: [
      { o: 62, h: 64, l: 50, c: 52 },
      { o: 52, h: 54, l: 41, c: 43 },
      { o: 43, h: 46, l: 35, c: 38 },
    ],
  },
  {
    title: "Tight Volatility Squeeze Breakout",
    clue: "Three tiny inside-range consolidation bars followed by a strong close above resistance on 2.1x volume.",
    answer: "BULL",
    explanation: "Volatility contraction followed by a volume breakout kicks off a fresh trend leg.",
    setup: [
      { o: 45, h: 50, l: 43, c: 48 },
      { o: 48, h: 50, l: 46, c: 47 },
      { o: 47, h: 49, l: 46, c: 48 },
      { o: 48, h: 62, l: 47, c: 60 },
    ],
    outcome: [
      { o: 60, h: 70, l: 58, c: 68 },
      { o: 68, h: 78, l: 66, c: 76 },
      { o: 76, h: 85, l: 74, c: 83 },
    ],
  },
  {
    title: "Bearish Engulfing Below 50-DMA",
    clue: "A weak bounce ran straight into the falling 50-day average, followed by a large red engulfing candle.",
    answer: "BEAR",
    explanation: "Rejection at overhead moving average resistance confirms sellers remain in control.",
    setup: [
      { o: 72, h: 74, l: 62, c: 64 },
      { o: 63, h: 68, l: 61, c: 66 },
      { o: 66, h: 71, l: 65, c: 70 },
      { o: 71, h: 72, l: 55, c: 57 },
    ],
    outcome: [
      { o: 56, h: 58, l: 45, c: 47 },
      { o: 47, h: 49, l: 38, c: 40 },
      { o: 40, h: 42, l: 31, c: 34 },
    ],
  },
  {
    title: "Morning Star Reversal Base",
    clue: "Heavy sell-off pauses with a tiny Doji bar, then a strong green candle closes above the prior midpoint.",
    answer: "BULL",
    explanation: "Classic 3-bar Morning Star signals momentum shifting decisively from bears to bulls.",
    setup: [
      { o: 75, h: 77, l: 56, c: 58 },
      { o: 56, h: 58, l: 52, c: 55 },
      { o: 55, h: 57, l: 53, c: 56 },
      { o: 57, h: 70, l: 56, c: 69 },
    ],
    outcome: [
      { o: 69, h: 77, l: 67, c: 75 },
      { o: 75, h: 84, l: 73, c: 82 },
      { o: 82, h: 89, l: 80, c: 87 },
    ],
  },
  {
    title: "Breakdown From Flat Support",
    clue: "Buyers defended the 45 floor three times, then price sliced cleanly below 45 on heavy selling volume.",
    answer: "BEAR",
    explanation: "Repeated support tests weaken demand; a high-volume breakdown triggers stop-loss cascades.",
    setup: [
      { o: 55, h: 58, l: 45, c: 47 },
      { o: 47, h: 52, l: 45, c: 50 },
      { o: 50, h: 51, l: 44, c: 46 },
      { o: 46, h: 47, l: 34, c: 35 },
    ],
    outcome: [
      { o: 35, h: 38, l: 27, c: 29 },
      { o: 29, h: 32, l: 22, c: 24 },
      { o: 24, h: 26, l: 18, c: 20 },
    ],
  },
  {
    title: "Bullish Engulfing After Earnings Dip",
    clue: "Stock gapped down briefly on mixed headlines, then buyers swallowed the entire prior red candle by close.",
    answer: "BULL",
    explanation: "A full Bullish Engulfing bar on dip-buying shows institutions absorbing supply.",
    setup: [
      { o: 66, h: 68, l: 55, c: 57 },
      { o: 57, h: 59, l: 49, c: 51 },
      { o: 52, h: 53, l: 45, c: 46 },
      { o: 44, h: 58, l: 43, c: 57 },
    ],
    outcome: [
      { o: 57, h: 65, l: 55, c: 63 },
      { o: 63, h: 71, l: 61, c: 69 },
      { o: 69, h: 76, l: 67, c: 74 },
    ],
  },
  {
    title: "Evening Star at 52-Week High",
    clue: "Strong uptrend stalls with a small spinning top at resistance, followed by a heavy red candle down.",
    answer: "BEAR",
    explanation: "Classic 3-bar Evening Star at resistance marks distribution and short-term trend reversal.",
    setup: [
      { o: 46, h: 64, l: 45, c: 62 },
      { o: 63, h: 68, l: 61, c: 65 },
      { o: 65, h: 67, l: 62, c: 64 },
      { o: 63, h: 64, l: 49, c: 50 },
    ],
    outcome: [
      { o: 50, h: 52, l: 41, c: 43 },
      { o: 43, h: 45, l: 34, c: 36 },
      { o: 36, h: 38, l: 28, c: 30 },
    ],
  },
  {
    title: "Higher-Low Pullback to Rising 20-EMA",
    clue: "Uptrend pauses gently on shrinking volume, touches the rising 20-EMA, and prints a clean green bounce bar.",
    answer: "BULL",
    explanation: "Low-volume pullbacks to a rising 20-EMA offer high Reward-to-Risk trend continuation entries.",
    setup: [
      { o: 40, h: 56, l: 39, c: 54 },
      { o: 54, h: 56, l: 48, c: 50 },
      { o: 50, h: 52, l: 45, c: 47 },
      { o: 47, h: 58, l: 46, c: 56 },
    ],
    outcome: [
      { o: 56, h: 66, l: 54, c: 64 },
      { o: 64, h: 73, l: 62, c: 71 },
      { o: 71, h: 81, l: 69, c: 79 },
    ],
  },
  {
    title: "Failed Breakout (Bull Trap)",
    clue: "Price poked briefly above the 65 ceiling intraday, then collapsed back below 60 by the closing bell.",
    answer: "BEAR",
    explanation: "A failed breakout traps late buyers and often triggers sharp downside momentum.",
    setup: [
      { o: 52, h: 60, l: 50, c: 58 },
      { o: 58, h: 63, l: 56, c: 61 },
      { o: 61, h: 64, l: 59, c: 62 },
      { o: 62, h: 74, l: 55, c: 56 },
    ],
    outcome: [
      { o: 56, h: 58, l: 46, c: 48 },
      { o: 48, h: 50, l: 39, c: 41 },
      { o: 41, h: 43, l: 33, c: 35 },
    ],
  },
  {
    title: "Three White Soldiers Base Launch",
    clue: "After weeks of sideways base-building, three consecutive strong green candles close near their highs.",
    answer: "BULL",
    explanation: "Three White Soldiers signals sustained institutional accumulation stepping up bids daily.",
    setup: [
      { o: 35, h: 39, l: 33, c: 36 },
      { o: 36, h: 45, l: 35, c: 44 },
      { o: 44, h: 54, l: 43, c: 53 },
      { o: 53, h: 64, l: 52, c: 62 },
    ],
    outcome: [
      { o: 62, h: 71, l: 60, c: 69 },
      { o: 69, h: 78, l: 67, c: 76 },
      { o: 76, h: 85, l: 74, c: 82 },
    ],
  },
  {
    title: "Bearish Divergence + Lower High",
    clue: "Price bounced weakly to 68 (below prior 76 peak) while momentum faded, ending in a Marubozu red drop.",
    answer: "BEAR",
    explanation: "Lower high + strong red Marubozu confirms a downtrend sequence of lower highs and lower lows.",
    setup: [
      { o: 75, h: 77, l: 60, c: 62 },
      { o: 62, h: 67, l: 60, c: 66 },
      { o: 66, h: 69, l: 63, c: 64 },
      { o: 64, h: 65, l: 49, c: 50 },
    ],
    outcome: [
      { o: 50, h: 52, l: 40, c: 42 },
      { o: 42, h: 44, l: 32, c: 34 },
      { o: 34, h: 36, l: 25, c: 27 },
    ],
  },
  {
    title: "Double Bottom W-Reversal",
    clue: "Stock tested the 35 low a second time on lighter selling, then surged above the middle 52 neckline.",
    answer: "BULL",
    explanation: "A confirmed W-bottom neckline breakout projects a strong upward measured move.",
    setup: [
      { o: 50, h: 52, l: 35, c: 38 },
      { o: 38, h: 52, l: 37, c: 50 },
      { o: 50, h: 51, l: 36, c: 39 },
      { o: 40, h: 56, l: 39, c: 55 },
    ],
    outcome: [
      { o: 55, h: 66, l: 53, c: 64 },
      { o: 64, h: 74, l: 62, c: 72 },
      { o: 72, h: 82, l: 70, c: 80 },
    ],
  },
  {
    title: "Dead-Cat Bounce Into Falling Resistance",
    clue: "After a steep crash, a 2-day relief bounce stalled immediately with a wide red reversal candle.",
    answer: "BEAR",
    explanation: "Relief bounces inside steep downtrends often fail quickly as trapped holders exit.",
    setup: [
      { o: 80, h: 81, l: 52, c: 54 },
      { o: 54, h: 61, l: 52, c: 59 },
      { o: 59, h: 63, l: 57, c: 61 },
      { o: 61, h: 62, l: 45, c: 46 },
    ],
    outcome: [
      { o: 46, h: 48, l: 36, c: 38 },
      { o: 38, h: 40, l: 29, c: 31 },
      { o: 31, h: 33, l: 22, c: 24 },
    ],
  },
];

function shuffledIndices(length: number): number[] {
  const arr = Array.from({ length }, (_, i) => i);
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

function MiniCandlesSvg({
  candles,
  revealCount,
}: {
  candles: Candle[];
  revealCount: number;
}) {
  const shown = candles.slice(0, revealCount);
  const w = 260;
  const h = 92;
  const slot = w / Math.max(7, candles.length);

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-24 w-full">
      <line x1="0" y1={h * 0.5} x2={w} y2={h * 0.5} stroke="var(--glass-border)" strokeDasharray="3 3" />
      {shown.map((c, idx) => {
        const x = idx * slot + slot * 0.5;
        const yMap = (v: number) => h - 8 - (v / 100) * (h - 16);
        const bull = c.c >= c.o;
        const col = bull ? "var(--positive)" : "var(--negative)";
        const top = yMap(Math.max(c.o, c.c));
        const bot = yMap(Math.min(c.o, c.c));
        const bodyH = Math.max(3, bot - top);
        const isOutcome = idx >= 4;
        return (
          <g key={idx} opacity={isOutcome ? 0.95 : 1}>
            <line x1={x} y1={yMap(c.h)} x2={x} y2={yMap(c.l)} stroke={col} strokeWidth="1.6" />
            <rect
              x={x - 7}
              y={top}
              width="14"
              height={bodyH}
              rx="2"
              fill={col}
            />
          </g>
        );
      })}
      {revealCount === 4 && (
        <text
          x={4 * slot + 42}
          y={h * 0.54}
          textAnchor="middle"
          fill="var(--text-muted)"
          fontSize="11"
          fontWeight="600"
        >
          ? Next ?
        </text>
      )}
    </svg>
  );
}

const PIPELINE_STEPS = [
  { label: "Market & Chart", minPct: 10 },
  { label: "Filings & 25 News", minPct: 30 },
  { label: "8 AI Agents", minPct: 50 },
  { label: "9-Strategy Backtest", minPct: 72 },
  { label: "Risk Gate", minPct: 88 },
];

export default function AnalysisWaitTheater({
  symbol,
  progressPct,
  stageText,
}: {
  symbol: string;
  progressPct: number;
  stageText: string;
}) {
  const factOrder = useMemo(() => shuffledIndices(MARKET_FACTS.length), []);
  const quizOrder = useMemo(() => shuffledIndices(QUIZ_SCENARIOS.length), []);

  const [factPos, setFactPos] = useState(0);
  const [factVisible, setFactVisible] = useState(true);

  const [quizPos, setQuizPos] = useState(0);
  const [guess, setGuess] = useState<"BULL" | "BEAR" | null>(null);
  const [score, setScore] = useState(0);
  const [played, setPlayed] = useState(0);
  const [streak, setStreak] = useState(0);

  // Smooth fade-out -> swap -> fade-in rotation every 5.5s
  useEffect(() => {
    let swapTimer: ReturnType<typeof setTimeout> | null = null;
    const interval = setInterval(() => {
      setFactVisible(false);
      swapTimer = setTimeout(() => {
        setFactPos((prev) => (prev + 1) % factOrder.length);
        setFactVisible(true);
      }, 320);
    }, 5500);
    return () => {
      clearInterval(interval);
      if (swapTimer) clearTimeout(swapTimer);
    };
  }, [factOrder.length]);

  const cycleFact = () => {
    setFactVisible(false);
    setTimeout(() => {
      setFactPos((prev) => (prev + 1) % factOrder.length);
      setFactVisible(true);
    }, 200);
  };

  const scenario = QUIZ_SCENARIOS[quizOrder[quizPos]];
  const combinedCandles = [...scenario.setup, ...scenario.outcome];

  const handleGuess = (pick: "BULL" | "BEAR") => {
    if (guess !== null) return;
    setGuess(pick);
    setPlayed((p) => p + 1);
    if (pick === scenario.answer) {
      setScore((s) => s + 1);
      setStreak((st) => st + 1);
    } else {
      setStreak(0);
    }
  };

  const nextScenario = () => {
    setGuess(null);
    setQuizPos((i) => (i + 1) % quizOrder.length);
  };

  const fact = MARKET_FACTS[factOrder[factPos]];

  return (
    <div
      className="tr-glass-tile mb-5 p-5 text-left tr-fade-in"
      style={{ borderColor: "var(--border-strong)" }}
    >
      {/* Live Pipeline Progress */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <span
            className="h-2.5 w-2.5 animate-pulse rounded-full"
            style={{ backgroundColor: "var(--positive)" }}
          />
          <span className="text-sm font-semibold">
            Researching {symbol} across all layers…
          </span>
        </div>
        <span className="font-mono text-xs font-semibold tr-tabular" style={{ color: "var(--text-secondary)" }}>
          {stageText || "Running Committee"} · {Math.max(5, Math.min(99, Math.round(progressPct)))}%
        </span>
      </div>

      <div
        className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full"
        style={{ backgroundColor: "var(--bg-canvas)" }}
      >
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{
            width: `${Math.max(8, Math.min(99, progressPct))}%`,
            backgroundColor: "var(--accent-primary)",
          }}
        />
      </div>

      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {PIPELINE_STEPS.map((st) => {
          const active = progressPct >= st.minPct;
          return (
            <span
              key={st.label}
              className="rounded-md px-2 py-0.5 text-[11px] font-medium transition-opacity duration-300"
              style={{
                backgroundColor: active ? "var(--positive-soft)" : "var(--bg-canvas)",
                color: active ? "var(--positive-ink)" : "var(--text-muted)",
                opacity: active ? 1 : 0.7,
              }}
            >
              {active ? "✓ " : "· "}
              {st.label}
            </span>
          );
        })}
      </div>

      {/* Two-Column Engagement Deck: Fading Facts + Candle Mini-Game */}
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        {/* Left: Smooth Fading Real-World Stock Market Facts */}
        <div
          className="flex flex-col justify-between rounded-xl border p-4"
          style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--glass-border)" }}
        >
          <div>
            <div className="flex items-center justify-between gap-2">
              <span className="tr-micro-label">While You Wait · Market Fact</span>
              <span
                className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
                style={{ backgroundColor: "var(--accent-soft)", color: "var(--text-secondary)" }}
              >
                {fact.tag}
              </span>
            </div>
            <p
              className="mt-3 min-h-[4.5rem] text-[13.5px] leading-relaxed transition-opacity duration-300"
              style={{
                color: "var(--text-primary)",
                opacity: factVisible ? 1 : 0,
              }}
            >
              {fact.text}
            </p>
          </div>
          <div className="mt-3 flex items-center justify-between text-[11px]" style={{ color: "var(--text-muted)" }}>
            <button
              type="button"
              onClick={cycleFact}
              className="font-semibold hover:underline"
              style={{ color: "var(--text-secondary)" }}
            >
              Next Fact →
            </button>
          </div>
        </div>

        {/* Right: Quick Interactive Mini-Game — Bull or Bear? */}
        <div
          className="flex flex-col justify-between rounded-xl border p-4"
          style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--glass-border)" }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="tr-micro-label">Mini-Game · Bull or Bear?</span>
            <span className="font-mono text-[11px] font-semibold tr-tabular" style={{ color: "var(--text-secondary)" }}>
              Score {score}/{played} {streak >= 2 ? `· 🔥 ${streak}` : ""}
            </span>
          </div>

          <div className="mt-2">
            <div className="text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
              {scenario.title}
            </div>
            <p className="mt-0.5 text-[11.5px] leading-snug" style={{ color: "var(--text-secondary)" }}>
              {scenario.clue}
            </p>
            <div className="mt-1.5">
              <MiniCandlesSvg
                candles={combinedCandles}
                revealCount={guess === null ? 4 : combinedCandles.length}
              />
            </div>
          </div>

          {guess === null ? (
            <div className="mt-2 grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => handleGuess("BULL")}
                className="tr-press rounded-lg border py-1.5 text-xs font-bold"
                style={{
                  borderColor: "var(--positive)",
                  backgroundColor: "var(--positive-soft)",
                  color: "var(--positive-ink)",
                }}
              >
                ↑ Bullish (Up)
              </button>
              <button
                type="button"
                onClick={() => handleGuess("BEAR")}
                className="tr-press rounded-lg border py-1.5 text-xs font-bold"
                style={{
                  borderColor: "var(--negative)",
                  backgroundColor: "var(--negative-soft)",
                  color: "var(--negative-ink)",
                }}
              >
                ↓ Bearish (Down)
              </button>
            </div>
          ) : (
            <div
              className="mt-2 flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-[11.5px]"
              style={{
                backgroundColor: guess === scenario.answer ? "var(--positive-soft)" : "var(--negative-soft)",
                color: guess === scenario.answer ? "var(--positive-ink)" : "var(--negative-ink)",
              }}
            >
              <span className="leading-snug">
                <strong>{guess === scenario.answer ? "Nice call! " : "Not quite — "}</strong>
                {scenario.explanation}
              </span>
              <button
                type="button"
                onClick={nextScenario}
                className="tr-btn-secondary shrink-0 px-2.5 py-1 text-[11px]"
              >
                Next →
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import { runStrategyBacktest, type BacktestResponse } from "@/lib/api";

const STRATEGIES = [
  {
    id: "trend_momentum" as const,
    label: "Trend Momentum (SMA20/50 + RSI)",
    summary:
      "Follows stocks that are already moving higher — buys when short-term momentum beats the medium-term trend, and rides the wave until it weakens.",
    entryRule: "Buys when the 20-day average price climbs above the 50-day average and buying strength (RSI 50–70) is healthy, not overheated.",
    exitRule: "Sells automatically if the price hits your profit target, drops to your stop-loss, or closes back below the 50-day average.",
    bestFor: "Bullish trending markets & market leaders.",
  },
  {
    id: "breakout" as const,
    label: "20-Day Volume Breakout",
    summary:
      "Catches fresh breakouts — buys the moment a stock pushes above its highest price of the last 20 days with heavy trading volume behind it.",
    entryRule: "Buys when price closes above its 20-day high AND trading volume is at least 1.3x higher than normal.",
    exitRule: "Sells when the profit target is hit, stop-loss triggers, or momentum fades.",
    bestFor: "Stocks breaking out of sideways consolidation or after strong earnings.",
  },
  {
    id: "rsi_swing" as const,
    label: "RSI Pullback Swing (>200-DMA)",
    summary:
      "Buys temporary dips inside a healthy long-term uptrend — ideal for catching rebounds on strong companies after a short sell-off.",
    entryRule: "Buys when the stock is still above its 200-day long-term average, but short-term RSI dips below 38 (temporarily oversold).",
    exitRule: "Sells once the stock rebounds to your profit target or if it drops past your stop-loss.",
    bestFor: "Buying quality stocks on temporary pullbacks.",
  },
  {
    id: "mean_reversion" as const,
    label: "Bollinger + RSI Mean Reversion",
    summary:
      "Buys sharp, unusual price drops expecting the stock to snap back toward its normal 20-day average price.",
    entryRule: "Buys when price drops below its lower Bollinger Band (an unusually steep dip) and RSI is oversold (<35).",
    exitRule: "Sells once price bounces back to its 20-day average, hits target, or triggers stop-loss.",
    bestFor: "Sideways or range-bound stocks that swing up and down.",
  },
  {
    id: "supertrend_adx" as const,
    label: "SuperTrend (10,3) + ADX Trend Filter",
    summary:
      "Popular Upstox/NSE institutional momentum system — uses ATR-trailing SuperTrend filtered by Wilder's ADX (>22) to ride real trends and ignore choppy sideways noise.",
    entryRule: "Buys when SuperTrend is bullish, price is above 50-DMA, and ADX-14 >= 22 confirms genuine trend strength.",
    exitRule: "Exits automatically if SuperTrend flips bearish, stop-loss triggers, or target is hit.",
    bestFor: "Strong trending NSE & US stocks with clean directional momentum.",
  },
  {
    id: "bollinger_squeeze" as const,
    label: "Bollinger / TTM Volatility Squeeze",
    summary:
      "Based on John Bollinger's Squeeze principle — detects tight volatility compression followed by an explosive upper-band breakout on volume.",
    entryRule: "Buys when 20-day Bollinger Bandwidth compresses into its bottom 35% range and price breaks out above the upper band on >=1.1x volume.",
    exitRule: "Exits on ATR profit target or protective stop-loss.",
    bestFor: "Coiled bases & consolidation breakouts before major trend legs.",
  },
  {
    id: "donchian_turtle" as const,
    label: "Turtle Trading (20/10 Donchian Channel)",
    summary:
      "Classic Richard Dennis & William Eckhardt Turtle trend-following system — buys 20-day channel breakouts and trails stops using 10-day lows.",
    entryRule: "Buys when price breaks above its 20-day Donchian high while trending above 50-DMA.",
    exitRule: "Trails out when price breaks below its 10-day Donchian low, hits ATR stop-loss, or reaches profit target.",
    bestFor: "Multi-week trend runs and breakout leaders.",
  },
  {
    id: "macd_zero_cross" as const,
    label: "MACD Crossover + 200-DMA Trend Filter",
    summary:
      "Gerald Appel's momentum crossover filtered by the 200-day moving average so you only take bullish MACD shifts inside primary uptrends.",
    entryRule: "Buys when the MACD line crosses above the Signal line while price holds above its 200-DMA.",
    exitRule: "Exits on bearish MACD cross, stop-loss, or profit target.",
    bestFor: "Positional swing trades aligned with the primary market tide.",
  },
  {
    id: "vwap_pullback" as const,
    label: "Institutional Rolling-VWAP Pullback",
    summary:
      "Based on Brian Shannon's Anchored VWAP methodology — enters when an uptrending stock pulls back to institutional average cost (rising 20-day VWAP) and holds.",
    entryRule: "Buys when price pulls back to a rising 20-day VWAP inside an uptrend (>50-DMA) with calm RSI (40–62).",
    exitRule: "Exits at ATR profit target or protective stop-loss.",
    bestFor: "High-reward pullbacks in institutional growth leaders.",
  },
];

function EquityCurveSvg({
  curve,
}: {
  curve: { date: string; strategy: number; benchmark: number }[];
}) {
  if (curve.length < 2) return null;
  const w = 960;
  const h = 210;
  const pad = 14;
  const allVals = curve.flatMap((c) => [c.strategy, c.benchmark]);
  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const span = Math.max(1, maxV - minV);

  const toPoints = (key: "strategy" | "benchmark") =>
    curve
      .map((pt, idx) => {
        const x = pad + (idx / (curve.length - 1)) * (w - pad * 2);
        const y = h - pad - ((pt[key] - minV) / span) * (h - pad * 2);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  return (
    <div className="border-y py-4" style={{ borderColor: "var(--border-subtle)" }}>
      <div
        className="mb-2 flex items-center justify-between text-xs"
        style={{ color: "var(--text-secondary)" }}
      >
        <span className="font-mono">
          {curve[0].date} → {curve[curve.length - 1].date}
        </span>
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5" style={{ color: "var(--positive-ink)" }}>
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--positive)" }} />
            Strategy Equity
          </span>
          <span className="flex items-center gap-1.5" style={{ color: "var(--text-secondary)" }}>
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--text-muted)" }} />
            Buy &amp; Hold Benchmark
          </span>
        </div>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-52 w-full">
        <polyline
          fill="none"
          stroke="var(--text-muted)"
          strokeOpacity="0.5"
          strokeWidth="1.6"
          strokeDasharray="4 3"
          points={toPoints("benchmark")}
        />
        <polyline
          fill="none"
          stroke="var(--positive)"
          strokeWidth="2.4"
          points={toPoints("strategy")}
        />
      </svg>
    </div>
  );
}

type BacktestStrategyId = (typeof STRATEGIES)[number]["id"];

export default function BacktestTab({ symbol }: { symbol: string }) {
  const [strategy, setStrategy] = useState<BacktestStrategyId>("trend_momentum");
  const [strategyOpen, setStrategyOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);
  const [period, setPeriod] = useState<"1y" | "2y" | "3y">("3y");
  const [result, setResult] = useState<BacktestResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setStrategyOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setStrategyOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const activeStrategy = STRATEGIES.find((s) => s.id === strategy) ?? STRATEGIES[0];

  const handleRun = async () => {
    setRunning(true);
    setError(null);
    try {
      const data = await runStrategyBacktest({
        symbol,
        strategy,
        period,
        initial_capital: 100_000,
        brokerage_bps: 15,
        slippage_bps: 10,
      });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backtest failed.");
    } finally {
      setRunning(false);
    }
  };

  return (
    <section className="tr-surface p-6 space-y-6 tr-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="tr-section-title">
            Strategy Backtester · {symbol}
          </h2>
          <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Tests how this trading rule would have performed on past daily prices (including ~0.5% total fees &amp; slippage per trade) compared to simply buying and holding.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div ref={dropdownRef} className="relative">
            <button
              type="button"
              onClick={() => setStrategyOpen((o) => !o)}
              aria-haspopup="listbox"
              aria-expanded={strategyOpen}
              className="tr-input tr-press flex min-w-[260px] items-center justify-between gap-3 px-3.5 py-2 text-xs font-semibold"
              style={{
                borderColor: strategyOpen ? "var(--accent-primary)" : "var(--glass-border)",
                boxShadow: strategyOpen ? "0 0 0 3px var(--accent-soft)" : "none",
              }}
            >
              <span>{activeStrategy.label}</span>
              <svg
                className={`h-3.5 w-3.5 shrink-0 transition-transform duration-200 ${strategyOpen ? "rotate-180" : ""}`}
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={2}
                style={{ color: "var(--text-secondary)" }}
              >
                <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
              </svg>
            </button>

            {strategyOpen && (
              <div
                role="listbox"
                className="tr-fade-in absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-2xl border p-1.5"
                style={{
                  backgroundColor: "var(--bg-canvas)",
                  borderColor: "var(--border-strong)",
                  boxShadow: "var(--glass-shadow)",
                }}
              >
                {STRATEGIES.map((s) => {
                  const active = s.id === strategy;
                  return (
                    <button
                      key={s.id}
                      type="button"
                      role="option"
                      aria-selected={active}
                      onClick={() => {
                        setStrategy(s.id);
                        setStrategyOpen(false);
                      }}
                      className="tr-press flex w-full flex-col rounded-xl px-3 py-2.5 text-left transition-colors"
                      style={{
                        backgroundColor: active ? "var(--accent-soft)" : "transparent",
                        color: active ? "var(--text-primary)" : "var(--text-secondary)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className="text-xs font-semibold"
                          style={{ color: active ? "var(--accent-primary)" : "var(--text-primary)" }}
                        >
                          {s.label}
                        </span>
                        {active && (
                          <span
                            className="h-1.5 w-1.5 rounded-full"
                            style={{ backgroundColor: "var(--accent-primary)" }}
                          />
                        )}
                      </div>
                      <span className="mt-0.5 text-[11px] leading-snug" style={{ color: "var(--text-muted)" }}>
                        {s.bestFor}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div
            className="inline-flex rounded-xl border p-0.5"
            style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
          >
            {(["1y", "2y", "3y"] as const).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPeriod(p)}
                className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold uppercase"
                style={{
                  backgroundColor: period === p ? "var(--accent-soft)" : "transparent",
                  color: period === p ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {p}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => void handleRun()}
            disabled={running}
            className="tr-btn-primary px-4 py-2 text-xs"
          >
            {running ? "Running…" : "Run Backtest"}
          </button>
        </div>
      </div>

      {/* Explicit Strategy Playbook Explanation */}
      <div className="tr-glass-tile p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold" style={{ color: "var(--accent-primary)" }}>
            Selected Rulebook: {activeStrategy.label}
          </span>
          <span className="text-xs" style={{ color: "var(--text-muted)" }}>
            Best for: {activeStrategy.bestFor}
          </span>
        </div>
        <p className="mt-1.5 text-[13.5px] leading-[1.6]" style={{ color: "var(--text-primary)" }}>
          {activeStrategy.summary}
        </p>
        <div className="mt-3 grid gap-3 text-[13px] md:grid-cols-2">
          <div>
            <span className="font-semibold" style={{ color: "var(--positive-ink)" }}>
              Entry Trigger:{" "}
            </span>
            <span style={{ color: "var(--text-secondary)" }}>{activeStrategy.entryRule}</span>
          </div>
          <div>
            <span className="font-semibold" style={{ color: "var(--negative-ink)" }}>
              Exit &amp; Risk Rule:{" "}
            </span>
            <span style={{ color: "var(--text-secondary)" }}>{activeStrategy.exitRule}</span>
          </div>
        </div>
      </div>

      {error && (
        <div
          className="rounded-lg border p-3 text-xs"
          style={{
            borderColor: "var(--negative)",
            backgroundColor: "var(--negative-soft)",
            color: "var(--negative-ink)",
          }}
        >
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-5">
          {/* Plain-English Money Verdict */}
          {(() => {
            const startCap = 100_000;
            const stratEnd = Math.round(startCap * (1 + result.total_return_pct / 100));
            const bhEnd = Math.round(startCap * (1 + result.benchmark_return_pct / 100));
            const beatBenchmark = result.total_return_pct >= result.benchmark_return_pct;
            const diff = Math.abs(result.total_return_pct - result.benchmark_return_pct).toFixed(1);
            return (
              <div
                className="tr-glass-tile border-l-2 p-4"
                style={{
                  borderLeftColor: beatBenchmark ? "var(--bullish)" : "var(--cautious)",
                }}
              >
                <div className="tr-micro-label" style={{ color: beatBenchmark ? "var(--positive-ink)" : "var(--caution-ink)" }}>
                  Plain-English Verdict
                </div>
                <p className="mt-1 text-[13.5px] leading-[1.6]">
                  If you started with{" "}
                  <strong className="font-mono">
                    {result.currency}
                    {startCap.toLocaleString("en-IN")}
                  </strong>{" "}
                  over the last <strong className="uppercase">{period}</strong>, following{" "}
                  <strong>{activeStrategy.label}</strong> would leave you with{" "}
                  <strong className="font-mono" style={{ color: result.total_return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}>
                    {result.currency}
                    {stratEnd.toLocaleString("en-IN")} ({result.total_return_pct >= 0 ? "+" : ""}
                    {result.total_return_pct}%)
                  </strong>{" "}
                  after fees — compared to{" "}
                  <strong className="font-mono">
                    {result.currency}
                    {bhEnd.toLocaleString("en-IN")} ({result.benchmark_return_pct >= 0 ? "+" : ""}
                    {result.benchmark_return_pct}%)
                  </strong>{" "}
                  if you had simply bought and held.{" "}
                  <span style={{ color: "var(--text-secondary)" }}>
                    {beatBenchmark
                      ? `This strategy beat Buy & Hold by +${diff}%.`
                      : `Simply buying and holding beat this strategy by ${diff}% (though the strategy avoided staying invested during drops).`}
                  </span>
                </p>
              </div>
            );
          })()}

          <div
            className="grid grid-cols-1 gap-4 border-t pt-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            {[
              {
                label: "Strategy Return",
                val: `${result.total_return_pct >= 0 ? "+" : ""}${result.total_return_pct}%`,
                color: result.total_return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
                hint: "Net return after brokerage & slippage.",
              },
              {
                label: "Buy & Hold",
                val: `${result.benchmark_return_pct >= 0 ? "+" : ""}${result.benchmark_return_pct}%`,
                color: "var(--text-primary)",
                hint: "Passive return if held the entire period.",
              },
              {
                label: "Sharpe / Sortino",
                val: `${result.sharpe_ratio} / ${result.sortino_ratio}`,
                color: result.sharpe_ratio >= 1 ? "var(--positive-ink)" : "var(--accent)",
                hint: "Risk-adjusted return (>1.0 is strong).",
              },
              {
                label: "Max Drawdown",
                val: `${result.max_drawdown_pct}%`,
                color: "var(--negative-ink)",
                hint: "Worst peak-to-trough equity drop.",
              },
              {
                label: "Win Rate",
                val: `${result.win_rate_pct}% (${result.total_trades})`,
                color: "var(--text-primary)",
                hint: "Percent of closed trades profitable.",
              },
              {
                label: "Profit Factor",
                val: `${result.profit_factor}x`,
                color: result.profit_factor >= 1.5 ? "var(--positive-ink)" : "var(--caution-ink)",
                hint: "Gross profit ÷ gross loss (>1.5x ideal).",
              },
            ].map((m) => (
              <div key={m.label} className="pr-2">
                <div className="tr-micro-label">{m.label}</div>
                <div
                  className="mt-1 font-mono text-lg font-semibold tr-tabular"
                  style={{ color: m.color }}
                >
                  {m.val}
                </div>
                <div className="mt-0.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {m.hint}
                </div>
              </div>
            ))}
          </div>

          <EquityCurveSvg curve={result.equity_curve} />

          {result.trades.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead
                  className="border-b text-[11px] font-medium"
                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                >
                  <tr>
                    <th className="py-2 pr-4">Entry</th>
                    <th className="py-2 pr-4">Exit</th>
                    <th className="py-2 pr-4">Entry Px</th>
                    <th className="py-2 pr-4">Exit Px</th>
                    <th className="py-2 pr-4">Return</th>
                    <th className="py-2 text-right">Exit Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                  {result.trades.slice(0, 14).map((t, i) => (
                    <tr key={i} style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="py-2 pr-4 font-mono" style={{ color: "var(--text-secondary)" }}>
                        {t.entry_date}
                      </td>
                      <td className="py-2 pr-4 font-mono" style={{ color: "var(--text-secondary)" }}>
                        {t.exit_date}
                      </td>
                      <td className="py-2 pr-4 font-mono tr-tabular">
                        {result.currency}
                        {t.entry_price}
                      </td>
                      <td className="py-2 pr-4 font-mono tr-tabular">
                        {result.currency}
                        {t.exit_price}
                      </td>
                      <td
                        className="py-2 pr-4 font-mono font-semibold tr-tabular"
                        style={{
                          color: t.return_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
                        }}
                      >
                        {t.return_pct >= 0 ? "+" : ""}
                        {t.return_pct}%
                      </td>
                      <td className="py-2 text-right" style={{ color: "var(--text-secondary)" }}>
                        {t.reason}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

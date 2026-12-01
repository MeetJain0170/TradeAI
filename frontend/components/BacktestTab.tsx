"use client";

import { useState } from "react";
import { runStrategyBacktest, type BacktestResponse } from "@/lib/api";

const STRATEGIES = [
  {
    id: "trend_momentum" as const,
    label: "Trend Momentum (SMA20/50 + RSI)",
    summary:
      "Trend-following strategy that buys established uptrends and rides sustained institutional momentum.",
    entryRule: "20-day SMA crosses or holds above 50-day SMA, with RSI(14) in the healthy 50–70 zone.",
    exitRule: "Exits on ATR-based Stop-Loss, Profit Target, or when price closes below the 50-day SMA.",
    bestFor: "Trending bull markets & high-relative-strength leaders.",
  },
  {
    id: "breakout" as const,
    label: "20-Day Volume Breakout",
    summary:
      "Breakout strategy that enters when price clears its 20-day high backed by unusually strong institutional volume.",
    entryRule: "Close breaks above the prior 20-day high with Volume >= 1.3x its 20-day average.",
    exitRule: "Exits on ATR Stop-Loss, Target Hit, or trailing momentum breakdown.",
    bestFor: "Consolidation breakouts, earnings reactions & sector rotations.",
  },
  {
    id: "rsi_swing" as const,
    label: "RSI Pullback Swing (>200-DMA)",
    summary:
      "Dip-buying swing strategy that buys temporary pullbacks inside a healthy long-term uptrend.",
    entryRule: "Price remains above its 200-day SMA (long-term uptrend) while RSI(14) dips below 38.",
    exitRule: "Exits when RSI recovers, Profit Target is hit, or ATR Stop-Loss triggers.",
    bestFor: "Orderly pullbacks in quality compounders.",
  },
  {
    id: "mean_reversion" as const,
    label: "Bollinger + RSI Mean Reversion",
    summary:
      "Counter-trend bounce strategy that buys statistical oversold extremes and exits on reversion to the mean.",
    entryRule: "Price touches or pierces the lower 20-day Bollinger Band (-2σ) with oversold RSI (<35).",
    exitRule: "Exits at the 20-day middle Bollinger Band, Target Hit, or hard ATR Stop-Loss.",
    bestFor: "Range-bound or sideways consolidating stocks.",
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

export default function BacktestTab({ symbol }: { symbol: string }) {
  const [strategy, setStrategy] = useState<
    "trend_momentum" | "mean_reversion" | "breakout" | "rsi_swing"
  >("trend_momentum");
  const [period, setPeriod] = useState<"1y" | "2y" | "3y">("3y");
  const [result, setResult] = useState<BacktestResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
          <h2 className="font-editorial text-xl font-semibold">
            Strategy Backtester · {symbol}
          </h2>
          <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
            Replays historical daily candles with 50 bps round-trip costs (15 bps brokerage + 10 bps slippage each side) to test if a rule beats Buy &amp; Hold before risking capital.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={strategy}
            onChange={(e) => setStrategy(e.target.value as typeof strategy)}
            className="tr-input px-3 py-2 text-xs"
          >
            {STRATEGIES.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>

          <div
            className="inline-flex rounded-lg border p-0.5"
            style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
          >
            {(["1y", "2y", "3y"] as const).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => setPeriod(p)}
                className="rounded-md px-2.5 py-1.5 text-xs font-medium uppercase"
                style={{
                  backgroundColor: period === p ? "var(--bg-surface)" : "transparent",
                  color: period === p ? "var(--text-primary)" : "var(--text-secondary)",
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
      <div
        className="rounded-xl border p-4"
        style={{
          backgroundColor: "var(--bg-elevated)",
          borderColor: "var(--border-subtle)",
        }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold" style={{ color: "var(--accent)" }}>
            Selected Rulebook: {activeStrategy.label}
          </span>
          <span className="text-[11px]" style={{ color: "var(--text-muted)" }}>
            Best for: {activeStrategy.bestFor}
          </span>
        </div>
        <p className="mt-1.5 text-xs leading-relaxed" style={{ color: "var(--text-primary)" }}>
          {activeStrategy.summary}
        </p>
        <div className="mt-3 grid gap-3 text-xs md:grid-cols-2">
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
                <div className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
                  {m.label}
                </div>
                <div
                  className="mt-1 font-mono text-base font-semibold tr-tabular"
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

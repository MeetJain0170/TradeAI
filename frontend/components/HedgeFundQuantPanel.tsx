"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchInstitutionalPods,
  fetchMarkovRegime,
  type InstitutionalPodsResponse,
  type MarkovRegimeResponse,
} from "@/lib/api";
import Glass3DCard from "@/components/Glass3DCard";

type MatrixHorizon = "P1" | "P5" | "P10" | "P20";
const STATES: ("BULL" | "SIDEWAYS" | "BEAR")[] = ["BULL", "SIDEWAYS", "BEAR"];

function stateBadgeStyle(st: string) {
  const up = st.toUpperCase();
  if (up.includes("BULL")) {
    return { bg: "var(--positive-soft)", fg: "var(--positive-ink)" };
  }
  if (up.includes("BEAR")) {
    return { bg: "var(--negative-soft)", fg: "var(--negative-ink)" };
  }
  return { bg: "var(--accent-soft)", fg: "var(--accent-primary)" };
}

function killSwitchStyle(status: string) {
  if (status === "ACTIVE") return { bg: "var(--positive-soft)", fg: "var(--positive-ink)", label: "ACTIVE" };
  if (status === "WARN") return { bg: "var(--caution-soft)", fg: "var(--caution-ink)", label: "WARN (-3%)" };
  if (status === "DELEVERAGED_50") return { bg: "var(--caution-soft)", fg: "var(--caution-ink)", label: "HALF RISK (-5%)" };
  return { bg: "var(--negative-soft)", fg: "var(--negative-ink)", label: "KILL-SWITCH (-7%)" };
}

export default function HedgeFundQuantPanel({
  symbol,
  period = "5y",
  notional = 250000,
}: {
  symbol: string;
  period?: string;
  notional?: number;
}) {
  const [mode, setMode] = useState<"vol_normalized" | "classic_5pct">("vol_normalized");
  const [matHorizon, setMatHorizon] = useState<MatrixHorizon>("P1");
  const [markov, setMarkov] = useState<MarkovRegimeResponse | null>(null);
  const [pods, setPods] = useState<InstitutionalPodsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [copiedPine, setCopiedPine] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setErr(null);
    try {
      const [mkRes, podRes] = await Promise.all([
        fetchMarkovRegime(symbol, period === "1y" ? "3y" : period, mode),
        fetchInstitutionalPods(symbol, period === "1y" ? "3y" : period, notional),
      ]);
      setMarkov(mkRes);
      setPods(podRes);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load Hedge Fund Quant Engine.");
    } finally {
      setLoading(false);
    }
  }, [symbol, period, mode, notional]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleCopyPine = async () => {
    if (!markov?.pinescript_v5) return;
    try {
      await navigator.clipboard.writeText(markov.pinescript_v5);
      setCopiedPine(true);
      setTimeout(() => setCopiedPine(false), 2400);
    } catch {
      /* clipboard blocked */
    }
  };

  if (loading && !markov && !pods) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-44 rounded-2xl" style={{ backgroundColor: "var(--glass-tile)" }} />
        <div className="h-64 rounded-2xl" style={{ backgroundColor: "var(--glass-tile)" }} />
      </div>
    );
  }

  if (err && !markov) {
    return (
      <div
        className="rounded-xl border p-4 text-sm"
        style={{ borderColor: "var(--bearish)", backgroundColor: "var(--negative-soft)", color: "var(--negative-ink)" }}
      >
        {err}
      </div>
    );
  }

  const activeMat = markov?.available ? markov.matrices_pct[matHorizon] : null;

  return (
    <div className="space-y-5">
      {/* 1. Multi-Regime Quantitative Brain: Markov 3x3 Matrix + Causal Forward-HMM + Statistical Jump Model */}
      {markov?.available && (
        <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-[16px] font-semibold tracking-[-0.015em]">
                  Markov Chain, Forward-HMM &amp; Statistical Jump Brain · {markov.symbol}
                </h3>
                <span
                  className="rounded px-2 py-0.5 font-mono text-[11px] font-bold"
                  style={{
                    backgroundColor: stateBadgeStyle(markov.current_state.consensus).bg,
                    color: stateBadgeStyle(markov.current_state.consensus).fg,
                  }}
                >
                  {markov.current_state.consensus.replace(/_/g, " ")}
                </span>
              </div>
              <p className="mt-1 text-[13.5px]" style={{ color: "var(--text-secondary)" }}>
                {markov.plain_english_summary}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div
                className="inline-flex rounded-lg border p-0.5 text-xs"
                style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--glass-tile)" }}
              >
                <button
                  type="button"
                  onClick={() => setMode("vol_normalized")}
                  className="rounded-md px-2.5 py-1 font-medium"
                  style={{
                    backgroundColor: mode === "vol_normalized" ? "var(--accent-soft)" : "transparent",
                    color: mode === "vol_normalized" ? "var(--accent-primary)" : "var(--text-secondary)",
                  }}
                >
                  Vol-Normalized Z
                </button>
                <button
                  type="button"
                  onClick={() => setMode("classic_5pct")}
                  className="rounded-md px-2.5 py-1 font-medium"
                  style={{
                    backgroundColor: mode === "classic_5pct" ? "var(--accent-soft)" : "transparent",
                    color: mode === "classic_5pct" ? "var(--accent-primary)" : "var(--text-secondary)",
                  }}
                >
                  Classic ±5%
                </button>
              </div>
              <button
                type="button"
                onClick={() => void handleCopyPine()}
                className="tr-btn-secondary px-3 py-1.5 text-xs font-semibold"
              >
                {copiedPine ? "✓ Copied Pine Script v5" : "Copy TradingView Pine Script v5"}
              </button>
            </div>
          </div>

          {/* 3-Model Confirmation Strip */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="tr-glass-tile p-3.5">
              <div className="tr-micro-label">Observable Markov State</div>
              <div className="mt-1.5 flex items-center justify-between">
                <span
                  className="rounded px-2 py-0.5 font-mono text-xs font-bold"
                  style={{
                    backgroundColor: stateBadgeStyle(markov.current_state.observable).bg,
                    color: stateBadgeStyle(markov.current_state.observable).fg,
                  }}
                >
                  {markov.current_state.observable}
                </span>
                <span className="font-mono text-xs tr-tabular" style={{ color: "var(--text-secondary)" }}>
                  Stickiness {markov.current_stickiness_pct}%
                </span>
              </div>
            </div>

            <div className="tr-glass-tile p-3.5">
              <div className="tr-micro-label">Causal Forward-HMM</div>
              <div className="mt-1.5 space-y-1">
                <span
                  className="inline-block rounded px-2 py-0.5 font-mono text-xs font-bold"
                  style={{
                    backgroundColor: stateBadgeStyle(markov.current_state.hmm_forward).bg,
                    color: stateBadgeStyle(markov.current_state.hmm_forward).fg,
                  }}
                >
                  {markov.current_state.hmm_forward}
                </span>
                <div className="flex flex-wrap gap-x-2 gap-y-0.5 font-mono text-[11px] tr-tabular" style={{ color: "var(--text-secondary)" }}>
                  <span>Bull {markov.current_state.hmm_posteriors_pct.BULL}%</span>
                  <span>Side {markov.current_state.hmm_posteriors_pct.SIDEWAYS}%</span>
                  <span>Bear {markov.current_state.hmm_posteriors_pct.BEAR}%</span>
                </div>
              </div>
            </div>

            <div className="tr-glass-tile p-3.5">
              <div className="tr-micro-label">Statistical Jump Model</div>
              <div className="mt-1.5 flex items-center justify-between">
                <span
                  className="rounded px-2 py-0.5 font-mono text-xs font-bold"
                  style={{
                    backgroundColor: stateBadgeStyle(markov.current_state.jump_model).bg,
                    color: stateBadgeStyle(markov.current_state.jump_model).fg,
                  }}
                >
                  {markov.current_state.jump_model}
                </span>
                <span className="font-mono text-xs tr-tabular" style={{ color: "var(--text-secondary)" }}>
                  Half-Life {markov.regime_half_life_days}d
                </span>
              </div>
            </div>

            <div className="tr-glass-tile p-3.5">
              <div className="tr-micro-label">Markov Net Sizing Signal</div>
              <div className="mt-1.5 flex items-center justify-between">
                <span
                  className="font-mono text-base font-bold tr-tabular"
                  style={{
                    color:
                      markov.signals.markov_signal_1d >= 0
                        ? "var(--positive-ink)"
                        : "var(--negative-ink)",
                  }}
                >
                  {markov.signals.markov_signal_1d >= 0 ? "+" : ""}
                  {(markov.signals.markov_signal_1d * 100).toFixed(1)}%
                </span>
                <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
                  Carver {markov.signals.carver_scaled_forecast >= 0 ? "+" : ""}
                  {markov.signals.carver_scaled_forecast} / 20
                </span>
              </div>
            </div>
          </div>

          {/* 3x3 Transition Matrix Heatmap + Horizon Decay */}
          <div className="grid gap-5 lg:grid-cols-12">
            <div className="lg:col-span-7 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  3×3 Transition Probability Matrix ({matHorizon})
                </span>
                <div className="flex gap-1">
                  {(["P1", "P5", "P10", "P20"] as MatrixHorizon[]).map((h) => (
                    <button
                      key={h}
                      type="button"
                      onClick={() => setMatHorizon(h)}
                      className="rounded-md px-2 py-1 font-mono text-[11px] font-bold"
                      style={{
                        backgroundColor: matHorizon === h ? "var(--accent-soft)" : "var(--glass-tile)",
                        color: matHorizon === h ? "var(--accent-primary)" : "var(--text-secondary)",
                      }}
                    >
                      {h === "P1" ? "1D (P¹)" : h === "P5" ? "5D (P⁵)" : h === "P10" ? "10D (P¹⁰)" : "20D (P²⁰)"}
                    </button>
                  ))}
                </div>
              </div>

              {activeMat && (
                <div className="overflow-x-auto rounded-xl border" style={{ borderColor: "var(--glass-border)" }}>
                  <table className="w-full text-center font-mono text-xs tr-tabular">
                    <thead>
                      <tr style={{ backgroundColor: "var(--glass-tile)", borderBottom: "1px solid var(--glass-border)" }}>
                        <th className="px-3 py-2.5 text-left font-sans text-[11px] uppercase" style={{ color: "var(--text-muted)" }}>
                          From \ To
                        </th>
                        {STATES.map((col) => (
                          <th key={col} className="px-3 py-2.5 font-bold">
                            → {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {STATES.map((row) => {
                        const isCurRow = markov.current_state.observable === row;
                        return (
                          <tr
                            key={row}
                            style={{
                              borderBottom: "1px solid var(--glass-border)",
                              backgroundColor: isCurRow ? "var(--accent-soft)" : undefined,
                            }}
                          >
                            <td className="px-3 py-3 text-left font-bold">
                              <span>{row}</span>
                              {isCurRow && (
                                <span
                                  className="ml-1.5 rounded px-1 py-0.5 font-sans text-[9px] font-bold"
                                  style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
                                >
                                  NOW
                                </span>
                              )}
                            </td>
                            {STATES.map((col) => {
                              const pct = activeMat[row][col];
                              const isDiag = row === col;
                              const cnt = markov.transition_counts[row][col];
                              const alpha = Math.min(0.32, Math.max(0.04, pct / 260));
                              const cellBg =
                                col === "BULL"
                                  ? `rgba(16, 185, 129, ${alpha})`
                                  : col === "BEAR"
                                    ? `rgba(239, 68, 68, ${alpha})`
                                    : `rgba(148, 163, 184, ${alpha * 0.7})`;
                              return (
                                <td
                                  key={col}
                                  className="px-3 py-3"
                                  style={{
                                    backgroundColor: cellBg,
                                    outline: isDiag ? "1px solid var(--border-strong)" : undefined,
                                  }}
                                >
                                  <div className="text-[13.5px] font-bold">{pct.toFixed(1)}%</div>
                                  {matHorizon === "P1" && (
                                    <div className="text-[10px]" style={{ color: "var(--text-muted)" }}>
                                      {cnt} transitions
                                    </div>
                                  )}
                                </td>
                              );
                            })}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Horizon Convergence to Stationary Distribution pi */}
            <div className="lg:col-span-5 space-y-3">
              <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                Chapman–Kolmogorov Horizon Convergence (→ Stationary π)
              </span>
              <div className="tr-glass-tile p-4 space-y-3">
                {(
                  [
                    { label: "Tomorrow (P¹)", data: markov.horizon_odds_pct["1d"] },
                    { label: "1 Week (P⁵)", data: markov.horizon_odds_pct["5d"] },
                    { label: "1 Month (P²⁰)", data: markov.horizon_odds_pct["20d"] },
                    { label: "Long-Run Equilibrium (π)", data: markov.horizon_odds_pct.stationary },
                  ] as const
                ).map((row) => (
                  <div key={row.label} className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium" style={{ color: "var(--text-primary)" }}>
                        {row.label}
                      </span>
                      <span className="font-mono text-[11px] tr-tabular" style={{ color: "var(--text-secondary)" }}>
                        Bull {row.data.BULL}% · Side {row.data.SIDEWAYS}% · Bear {row.data.BEAR}%
                      </span>
                    </div>
                    <div className="flex h-2.5 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--bg-canvas)" }}>
                      <div style={{ width: `${row.data.BULL}%`, backgroundColor: "var(--bullish)" }} />
                      <div style={{ width: `${row.data.SIDEWAYS}%`, backgroundColor: "var(--text-muted)" }} />
                      <div style={{ width: `${row.data.BEAR}%`, backgroundColor: "var(--bearish)" }} />
                    </div>
                  </div>
                ))}
              </div>

              {/* Strictly Causal Walk-Forward Regime Backtest */}
              <div className="tr-glass-tile p-3.5 space-y-2">
                <div className="tr-micro-label">Walk-Forward OOS Regime Test ({markov.walk_forward_backtest.cost_bps} bps cost)</div>
                <div className="grid grid-cols-3 gap-2 text-center font-mono text-xs tr-tabular">
                  {(
                    [
                      { name: "Buy & Hold", m: markov.walk_forward_backtest.buy_and_hold },
                      { name: "Markov WF", m: markov.walk_forward_backtest.markov_walk_forward },
                      { name: "Jump+HMM", m: markov.walk_forward_backtest.consensus_jump_hmm },
                    ] as const
                  ).map((col) => (
                    <div key={col.name} className="rounded-lg border p-2" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                      <div className="font-sans text-[10.5px] font-semibold" style={{ color: "var(--text-muted)" }}>
                        {col.name}
                      </div>
                      <div className="mt-1 text-sm font-bold" style={{ color: col.m.sharpe >= 1 ? "var(--positive-ink)" : "var(--text-primary)" }}>
                        SR {col.m.sharpe.toFixed(2)}
                      </div>
                      <div className="text-[10.5px]" style={{ color: "var(--text-secondary)" }}>
                        CAGR {col.m.cagr_pct >= 0 ? "+" : ""}{col.m.cagr_pct}%
                      </div>
                      <div className="text-[10.5px]" style={{ color: "var(--negative-ink)" }}>
                        DD {col.m.max_drawdown_pct}%
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </Glass3DCard>
      )}

      {/* 2. 5-Pod Institutional Strategy Factory + Citadel/Millennium Central Risk & Almgren-Chriss */}
      {pods?.available && (
        <Glass3DCard as="section" tilt={false} className="p-5 sm:p-6 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-[16px] font-semibold tracking-[-0.015em]">
                  5-Pod Institutional Strategy Factory &amp; Millennium Risk Engine
                </h3>
                <span
                  className="rounded px-2 py-0.5 font-mono text-[11px] font-bold"
                  style={{
                    backgroundColor: stateBadgeStyle(pods.pod_consensus.verdict).bg,
                    color: stateBadgeStyle(pods.pod_consensus.verdict).fg,
                  }}
                >
                  {pods.pod_consensus.bullish_pods}/{pods.pod_consensus.total_pods} PODS BULLISH · CARVER{" "}
                  {pods.combined_carver_forecast >= 0 ? "+" : ""}
                  {pods.combined_carver_forecast}
                </span>
              </div>
              <p className="mt-1 text-[13px]" style={{ color: "var(--text-secondary)" }}>
                Robert Carver Forecast Scaling (−20..+20) · Target Vol {pods.target_annual_vol_pct}% · IDM {pods.diversification_multiplier_idm}x · Millennium Kill-Switch (−3% / −5% / −7%)
              </p>
            </div>
          </div>

          {/* Combined Multi-Pod Portfolio vs Buy & Hold */}
          <div className="grid gap-3 md:grid-cols-2">
            <div className="tr-glass-tile border-l-2 p-4" style={{ borderLeftColor: "var(--bullish)" }}>
              <div className="tr-micro-label" style={{ color: "var(--positive-ink)" }}>
                Combined 5-Pod Hedge Fund Stack (Net of {pods.cost_bps} bps)
              </div>
              <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-xs tr-tabular sm:grid-cols-4">
                <div>
                  <div style={{ color: "var(--text-muted)" }}>Sharpe</div>
                  <div className="text-base font-bold">{pods.combined_portfolio_metrics.sharpe.toFixed(2)}</div>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)" }}>Sortino</div>
                  <div className="text-base font-bold">{pods.combined_portfolio_metrics.sortino.toFixed(2)}</div>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)" }}>CAGR</div>
                  <div className="text-base font-bold">{pods.combined_portfolio_metrics.cagr_pct >= 0 ? "+" : ""}{pods.combined_portfolio_metrics.cagr_pct}%</div>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)" }}>Max DD</div>
                  <div className="text-base font-bold" style={{ color: "var(--negative-ink)" }}>{pods.combined_portfolio_metrics.max_drawdown_pct}%</div>
                </div>
              </div>
            </div>

            <div className="tr-glass-tile border-l-2 p-4" style={{ borderLeftColor: "var(--text-muted)" }}>
              <div className="tr-micro-label">Buy &amp; Hold Benchmark ({pods.symbol})</div>
              <div className="mt-2 grid grid-cols-2 gap-2 font-mono text-xs tr-tabular sm:grid-cols-4">
                <div>
                  <div style={{ color: "var(--text-muted)" }}>Sharpe</div>
                  <div className="text-base font-bold">{pods.buy_and_hold_metrics.sharpe.toFixed(2)}</div>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)" }}>Sortino</div>
                  <div className="text-base font-bold">{pods.buy_and_hold_metrics.sortino.toFixed(2)}</div>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)" }}>CAGR</div>
                  <div className="text-base font-bold">{pods.buy_and_hold_metrics.cagr_pct >= 0 ? "+" : ""}{pods.buy_and_hold_metrics.cagr_pct}%</div>
                </div>
                <div>
                  <div style={{ color: "var(--text-muted)" }}>Max DD</div>
                  <div className="text-base font-bold" style={{ color: "var(--negative-ink)" }}>{pods.buy_and_hold_metrics.max_drawdown_pct}%</div>
                </div>
              </div>
            </div>
          </div>

          {/* 5-Pod Table */}
          <div className="overflow-x-auto rounded-xl border" style={{ borderColor: "var(--glass-border)" }}>
            <table className="w-full text-left text-xs">
              <thead>
                <tr style={{ backgroundColor: "var(--glass-tile)", borderBottom: "1px solid var(--glass-border)" }}>
                  <th className="px-4 py-3">Alpha Pod</th>
                  <th className="px-3 py-3 text-right">Carver Forecast</th>
                  <th className="px-3 py-3 text-right">Risk-Parity Wt</th>
                  <th className="px-3 py-3 text-right">Sharpe</th>
                  <th className="px-3 py-3 text-right">CAGR</th>
                  <th className="px-3 py-3 text-right">Max DD</th>
                  <th className="px-3 py-3 text-center">Millennium Risk Leash</th>
                </tr>
              </thead>
              <tbody>
                {pods.pods.map((p) => {
                  const ks = killSwitchStyle(p.kill_switch_status);
                  return (
                    <tr key={p.id} style={{ borderBottom: "1px solid var(--glass-border)" }}>
                      <td className="px-4 py-3">
                        <div className="font-semibold" style={{ color: "var(--text-primary)" }}>{p.name}</div>
                        <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{p.description}</div>
                      </td>
                      <td
                        className="px-3 py-3 text-right font-mono font-bold tr-tabular"
                        style={{
                          color:
                            p.carver_forecast >= 4
                              ? "var(--positive-ink)"
                              : p.carver_forecast <= -4
                                ? "var(--negative-ink)"
                                : "var(--text-secondary)",
                        }}
                      >
                        {p.carver_forecast >= 0 ? "+" : ""}
                        {p.carver_forecast.toFixed(1)}
                      </td>
                      <td className="px-3 py-3 text-right font-mono tr-tabular">{p.risk_parity_weight_pct}%</td>
                      <td className="px-3 py-3 text-right font-mono font-bold tr-tabular">{p.metrics.sharpe.toFixed(2)}</td>
                      <td className="px-3 py-3 text-right font-mono tr-tabular">
                        {p.metrics.cagr_pct >= 0 ? "+" : ""}
                        {p.metrics.cagr_pct}%
                      </td>
                      <td className="px-3 py-3 text-right font-mono tr-tabular" style={{ color: "var(--negative-ink)" }}>
                        {p.metrics.max_drawdown_pct}%
                      </td>
                      <td className="px-3 py-3 text-center">
                        <span
                          className="rounded px-2 py-0.5 font-mono text-[10px] font-bold"
                          style={{ backgroundColor: ks.bg, color: ks.fg }}
                        >
                          {ks.label}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Almgren-Chriss Execution Cost & Optimal Slicing */}
          <div className="tr-glass-tile flex flex-wrap items-center justify-between gap-4 p-4 text-xs">
            <div className="space-y-0.5">
              <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                Almgren–Chriss Execution &amp; Market Impact ({pods.almgren_chriss_execution.market})
              </div>
              <div style={{ color: "var(--text-secondary)" }}>
                Algo: <strong style={{ color: "var(--text-primary)" }}>{pods.almgren_chriss_execution.recommended_algo}</strong> ({pods.almgren_chriss_execution.recommended_slices} {pods.almgren_chriss_execution.recommended_slices === 1 ? "slice" : "slices"}) · ADV Participation {pods.almgren_chriss_execution.adv_participation_pct}%
              </div>
            </div>
            <div className="flex flex-wrap gap-4 font-mono tr-tabular">
              <div>
                <span style={{ color: "var(--text-muted)" }}>Statutory </span>
                <strong>{pods.almgren_chriss_execution.statutory_fees_bps} bps</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Spread </span>
                <strong>{pods.almgren_chriss_execution.half_spread_bps} bps</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Impact </span>
                <strong>{(pods.almgren_chriss_execution.temporary_impact_bps + pods.almgren_chriss_execution.permanent_impact_bps).toFixed(1)} bps</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Total 1-Way </span>
                <strong style={{ color: "var(--caution-ink)" }}>{pods.almgren_chriss_execution.total_one_way_cost_bps} bps</strong>
              </div>
            </div>
          </div>
        </Glass3DCard>
      )}
    </div>
  );
}

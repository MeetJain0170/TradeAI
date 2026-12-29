"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchMLOpsOverview,
  triggerMLGradeOutcomes,
  triggerMLPromote,
  triggerMLRetrain,
  type MLOpsOverviewResponse,
} from "@/lib/api";

function CalibrationSvg({
  bins,
}: {
  bins: { mean_predicted: number; actual_win_rate: number; count: number }[];
}) {
  const w = 360;
  const h = 180;
  const pad = 28;
  const sx = (p: number) => pad + p * (w - pad * 2);
  const sy = (p: number) => h - pad - p * (h - pad * 2);
  const pts = bins.map((b) => `${sx(b.mean_predicted).toFixed(1)},${sy(b.actual_win_rate).toFixed(1)}`).join(" ");

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-44 w-full">
      {/* Grid & Ideal Diagonal */}
      {[0.25, 0.5, 0.75].map((g) => (
        <line
          key={g}
          x1={pad}
          y1={sy(g)}
          x2={w - pad}
          y2={sy(g)}
          stroke="var(--glass-border)"
          strokeDasharray="3 3"
        />
      ))}
      <line
        x1={sx(0)}
        y1={sy(0)}
        x2={sx(1)}
        y2={sy(1)}
        stroke="var(--text-muted)"
        strokeDasharray="4 4"
        strokeWidth="1.2"
      />
      {bins.length >= 2 && (
        <polyline
          fill="none"
          stroke="var(--accent-primary)"
          strokeWidth="2.4"
          points={pts}
        />
      )}
      {bins.map((b, idx) => (
        <circle
          key={idx}
          cx={sx(b.mean_predicted)}
          cy={sy(b.actual_win_rate)}
          r={4.2}
          fill="var(--accent-primary)"
        >
          <title>{`Predicted ${(b.mean_predicted * 100).toFixed(1)}% vs Actual ${(b.actual_win_rate * 100).toFixed(1)}% (n=${b.count})`}</title>
        </circle>
      ))}
      <text x={w / 2} y={h - 6} textAnchor="middle" fill="var(--text-muted)" fontSize="10">
        Predicted Win Probability
      </text>
      <text x={12} y={pad - 8} fill="var(--text-muted)" fontSize="10">
        Actual
      </text>
    </svg>
  );
}

export default function ModelLabTab() {
  const [data, setData] = useState<MLOpsOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmPromote, setConfirmPromote] = useState(false);
  const [ledgerFilter, setLedgerFilter] = useState<"ALL" | "PENDING" | "GRADED">("ALL");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchMLOpsOverview();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Model Lab.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleGrade = async () => {
    setBusyAction("grade");
    setStatusMsg(null);
    setError(null);
    try {
      await triggerMLGradeOutcomes();
      setStatusMsg("Graded matured predictions against realized OHLCV Triple-Barrier outcomes & refreshed PSI drift.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Outcome grading failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handleRetrain = async (role: "challenger" | "champion") => {
    setBusyAction(`retrain_${role}`);
    setStatusMsg(null);
    setError(null);
    try {
      const m = await triggerMLRetrain(role);
      setStatusMsg(`Trained new ${role} bundle ${m.version} (OOS Rank IC ${m.alpha_ranker.oos_rank_ic}, Brier ${m.meta_labeler.oos_brier_calibrated}).`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retraining failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const handlePromote = async (ver?: string) => {
    setBusyAction("promote");
    setStatusMsg(null);
    setError(null);
    try {
      await triggerMLPromote(ver);
      setStatusMsg(`Promoted ${ver || "Challenger"} to live Champion serving.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Promotion failed.");
    } finally {
      setBusyAction(null);
    }
  };

  const champ = data?.registry.champion;
  const chall = data?.registry.challenger;
  const ledger = data?.ledger;
  const drift = ledger?.drift;
  const challBeatsChamp = Boolean(
    champ &&
      chall &&
      chall.alpha_ranker.oos_rank_ic >= champ.alpha_ranker.oos_rank_ic &&
      (chall.meta_labeler.oos_brier_calibrated ?? 1) <= (champ.meta_labeler.oos_brier_calibrated ?? 1),
  );
  const filteredPredictions = (ledger?.recent_predictions ?? []).filter((row) =>
    ledgerFilter === "ALL"
      ? true
      : ledgerFilter === "PENDING"
        ? row.actual_outcome === "PENDING"
        : row.actual_outcome !== "PENDING",
  );
  const maxFeatImp = Math.max(
    1,
    ...(champ?.alpha_ranker.feature_importance.slice(0, 8).map((f) => f.importance_pct) ?? [1]),
  );

  return (
    <div className="space-y-5">
      {/* Header & Controls */}
      <section className="tr-surface p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-[17px] font-semibold tracking-[-0.02em]">
              Model Lab · Proprietary Quant-ML, QLoRA &amp; MLOps Observability
            </h2>
            <p className="mt-1 text-[13.5px]" style={{ color: "var(--text-secondary)" }}>
              Purged walk-forward LightGBM Alpha Ranker &amp; Isotonic-Calibrated Triple-Barrier Meta-Labeler, PSI feature drift, live ground-truth outcome grading, and local QLoRA LLM evaluation.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleGrade()}
              disabled={busyAction !== null}
              title="Checks matured AI predictions against actual OHLCV Triple-Barrier outcomes"
              className="tr-btn-secondary px-3 py-1.5 text-xs"
            >
              {busyAction === "grade" ? "Grading…" : "Grade Matured Outcomes"}
            </button>
            <button
              type="button"
              onClick={() => void handleRetrain("challenger")}
              disabled={busyAction !== null}
              title="Trains a shadow Challenger model without replacing the live Champion"
              className="tr-btn-primary px-3.5 py-1.5 text-xs"
            >
              {busyAction === "retrain_challenger" ? "Training Challenger…" : "Train Challenger"}
            </button>
            {chall && !confirmPromote && (
              <button
                type="button"
                onClick={() => setConfirmPromote(true)}
                disabled={busyAction !== null}
                title={
                  challBeatsChamp
                    ? "Challenger outperforms Champion on OOS Rank IC and Brier"
                    : "Warning: Challenger trails Champion on OOS metrics. Click to review before promoting."
                }
                className="tr-btn-secondary px-3 py-1.5 text-xs font-semibold"
                style={{
                  borderColor: challBeatsChamp ? "var(--positive)" : "var(--caution)",
                  color: challBeatsChamp ? "var(--positive-ink)" : "var(--caution-ink)",
                }}
              >
                {challBeatsChamp ? `Promote ${chall.version}` : `Review Promote (${chall.version})`}
              </button>
            )}
            {chall && confirmPromote && (
              <div className="flex flex-wrap items-center gap-1.5 rounded-lg border px-2 py-1" style={{ borderColor: challBeatsChamp ? "var(--positive)" : "var(--caution)", backgroundColor: challBeatsChamp ? "var(--positive-soft)" : "var(--caution-soft)" }}>
                <span className="text-[11px] font-semibold" style={{ color: challBeatsChamp ? "var(--positive-ink)" : "var(--caution-ink)" }}>
                  {challBeatsChamp ? "Beats Champion" : "Trails Champion on Rank IC!"}
                </span>
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => {
                    setConfirmPromote(false);
                    void handlePromote(chall.version);
                  }}
                  className="rounded px-2 py-0.5 text-[11px] font-bold text-white"
                  style={{ backgroundColor: challBeatsChamp ? "var(--positive)" : "var(--caution)" }}
                >
                  Confirm
                </button>
                <button type="button" onClick={() => setConfirmPromote(false)} className="tr-btn-secondary px-2 py-0.5 text-[11px]">
                  Cancel
                </button>
              </div>
            )}
          </div>
        </div>

        {statusMsg && (
          <div
            className="mt-3 rounded-lg border px-3.5 py-2 text-xs"
            style={{ borderColor: "var(--positive)", backgroundColor: "var(--positive-soft)", color: "var(--positive-ink)" }}
          >
            {statusMsg}
          </div>
        )}
        {error && (
          <div
            className="mt-3 rounded-lg border px-3.5 py-2 text-xs"
            style={{ borderColor: "var(--negative)", backgroundColor: "var(--negative-soft)", color: "var(--negative-ink)" }}
          >
            {error}
          </div>
        )}

        {/* Top KPI Strip */}
        {loading && !data ? (
          <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-24 animate-pulse rounded-xl" style={{ backgroundColor: "var(--glass-tile)" }} />
            ))}
          </div>
        ) : data ? (
          <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="tr-glass-tile p-4">
              <span className="tr-micro-label">Parquet / DuckDB Lakehouse</span>
              <div className="mt-1 font-mono text-lg font-semibold tr-tabular">
                {data.lakehouse.available ? `${data.lakehouse.symbols} stocks` : "Not Ingested"}
              </div>
              <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                {data.lakehouse.available
                  ? `${data.lakehouse.rows.toLocaleString()} rows · ${data.lakehouse.date_min} → ${data.lakehouse.date_max}`
                  : "Click Train Challenger to ingest"}
              </div>
            </div>

            <div className="tr-glass-tile p-4">
              <span className="tr-micro-label">Champion Alpha Rank IC (OOS)</span>
              <div
                className="mt-1 font-mono text-lg font-semibold tr-tabular"
                style={{ color: (champ?.alpha_ranker.oos_rank_ic ?? 0) > 0 ? "var(--positive-ink)" : "var(--text-primary)" }}
              >
                {champ ? `${champ.alpha_ranker.oos_rank_ic >= 0 ? "+" : ""}${champ.alpha_ranker.oos_rank_ic.toFixed(4)}` : "-"}
              </div>
              <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                {champ ? `Top-Bot Decile Spread ${champ.alpha_ranker.oos_top_bottom_decile_spread_pct >= 0 ? "+" : ""}${champ.alpha_ranker.oos_top_bottom_decile_spread_pct}% / 20d` : "No active model"}
              </div>
            </div>

            <div className="tr-glass-tile p-4">
              <span className="tr-micro-label">Meta-Labeler Brier / ECE</span>
              <div className="mt-1 font-mono text-lg font-semibold tr-tabular">
                {champ?.meta_labeler.oos_brier_calibrated != null
                  ? `${champ.meta_labeler.oos_brier_calibrated.toFixed(4)} · ECE ${(champ.meta_labeler.oos_ece ?? 0).toFixed(3)}`
                  : "-"}
              </div>
              <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                {champ ? `AUC ${champ.meta_labeler.oos_roc_auc.toFixed(3)} · ${champ.rows_test.toLocaleString()} OOS rows` : "Unmeasured"}
              </div>
            </div>

            <div className="tr-glass-tile p-4">
              <span className="tr-micro-label">Live Feature Drift (Max PSI)</span>
              <div
                className="mt-1 font-mono text-lg font-semibold tr-tabular"
                style={{
                  color:
                    drift?.status === "DRIFTED"
                      ? "var(--negative-ink)"
                      : drift?.status === "WATCH"
                        ? "var(--caution-ink)"
                        : "var(--positive-ink)",
                }}
              >
                {drift ? `${drift.max_psi.toFixed(3)} (${drift.status})` : "-"}
              </div>
              <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                {ledger ? `${ledger.total_logged} logged · ${ledger.graded_count} graded` : "0 logged"}
              </div>
            </div>
          </div>
        ) : null}
      </section>

      {/* Champion vs Challenger & Calibration Reliability Curve */}
      {champ && (
        <section className="grid gap-4 lg:grid-cols-12">
          <div className="tr-surface p-5 lg:col-span-7 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-[15px] font-semibold">Champion vs. Challenger Shadow Comparison</h3>
              <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                MLflow :5000 · Prometheus /metrics
              </span>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {[
                { label: "LIVE CHAMPION", model: champ, accent: "var(--accent-primary)" },
                { label: "SHADOW CHALLENGER", model: chall, accent: "var(--caution-ink)" },
              ].map((slot) => (
                <div key={slot.label} className="tr-glass-tile p-4 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="tr-micro-label" style={{ color: slot.accent }}>{slot.label}</span>
                    <span className="font-mono text-xs">{slot.model?.version ?? "None"}</span>
                  </div>
                  {slot.model ? (
                    <div className="space-y-1.5 text-xs">
                      <div className="flex justify-between">
                        <span style={{ color: "var(--text-secondary)" }}>OOS Rank IC</span>
                        <span className="font-mono font-semibold">{slot.model.alpha_ranker.oos_rank_ic.toFixed(4)}</span>
                      </div>
                      <div className="flex justify-between">
                        <span style={{ color: "var(--text-secondary)" }}>IC-IR</span>
                        <span className="font-mono font-semibold">{slot.model.alpha_ranker.oos_ic_ir.toFixed(3)}</span>
                      </div>
                      <div className="flex justify-between">
                        <span style={{ color: "var(--text-secondary)" }}>Decile Spread (20d)</span>
                        <span className="font-mono font-semibold" style={{ color: "var(--positive-ink)" }}>
                          {slot.model.alpha_ranker.oos_top_bottom_decile_spread_pct >= 0 ? "+" : ""}
                          {slot.model.alpha_ranker.oos_top_bottom_decile_spread_pct}%
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span style={{ color: "var(--text-secondary)" }}>Calibrated Brier</span>
                        <span className="font-mono font-semibold">{slot.model.meta_labeler.oos_brier_calibrated?.toFixed(4) ?? "-"}</span>
                      </div>
                      <div className="flex justify-between">
                        <span style={{ color: "var(--text-secondary)" }}>OOS Holdout Window</span>
                        <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                          {slot.model.split?.test_start} → {slot.model.split?.test_end}
                        </span>
                      </div>
                    </div>
                  ) : (
                    <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                      Click &ldquo;Train Challenger&rdquo; to evaluate a candidate configuration in shadow mode.
                    </p>
                  )}
                </div>
              ))}
            </div>

            {/* Top Feature Importances */}
            <div className="tr-glass-tile p-4 space-y-2.5">
              <span className="tr-micro-label">Top Alpha Ranker Feature Importances (Champion)</span>
              <div className="grid gap-2 sm:grid-cols-2">
                {champ.alpha_ranker.feature_importance.slice(0, 8).map((f) => (
                  <div key={f.feature} className="space-y-1">
                    <div className="flex justify-between text-xs">
                      <span className="font-mono">{f.feature}</span>
                      <span className="font-mono" style={{ color: "var(--text-secondary)" }}>{f.importance_pct.toFixed(1)}%</span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--glass-bg)" }}>
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${Math.min(100, (f.importance_pct / maxFeatImp) * 100)}%`, backgroundColor: "var(--accent-primary)" }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {champ.model_benchmark?.alpha_models && champ.model_benchmark.alpha_models.length > 0 && (
              <div className="tr-glass-tile p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                    Multi-Model Cross-Examination (OOS Benchmark)
                  </span>
                  <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Winner: {champ.alpha_ranker.family ?? "LightGBM"} · Meta: {champ.meta_labeler.family ?? "LightGBM"}
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[11.5px]">
                    <thead>
                      <tr style={{ color: "var(--text-muted)" }}>
                        <th className="py-1.5 pr-3 font-medium">Alpha Family</th>
                        <th className="py-1.5 px-2 text-right font-medium whitespace-nowrap">Val IC</th>
                        <th className="py-1.5 px-2 text-right font-medium whitespace-nowrap">OOS IC</th>
                        <th className="py-1.5 px-2 text-right font-medium whitespace-nowrap">IC-IR</th>
                        <th className="py-1.5 pl-2 text-right font-medium whitespace-nowrap">20d Spread</th>
                      </tr>
                    </thead>
                    <tbody>
                      {champ.model_benchmark.alpha_models.map((row) => (
                        <tr
                          key={row.family}
                          className="border-t font-mono tr-tabular"
                          style={{
                            borderColor: "var(--border-subtle)",
                            color: row.family === champ.alpha_ranker.family ? "var(--positive-ink)" : "var(--text-primary)",
                          }}
                        >
                          <td className="max-w-[165px] truncate py-1.5 pr-3 font-sans font-medium" title={row.family}>
                            {row.family.replace("HistGradientBoosting", "HGB").replace("Ensemble(", "Ens(")}
                          </td>
                          <td className="py-1.5 px-2 text-right">{row.val_rank_ic.toFixed(4)}</td>
                          <td className="py-1.5 px-2 text-right font-semibold">{row.oos_rank_ic.toFixed(4)}</td>
                          <td className="py-1.5 px-2 text-right">{row.oos_ic_ir.toFixed(3)}</td>
                          <td className="py-1.5 pl-2 text-right">{row.oos_decile_spread_pct >= 0 ? "+" : ""}{row.oos_decile_spread_pct}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* Calibration Reliability Curve + QLoRA Eval Scorecard */}
          <div className="tr-surface p-5 lg:col-span-5 space-y-4">
            <div>
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-[15px] font-semibold">Platt Calibration Reliability Curve (OOS)</h3>
                <span className="font-mono text-[11px]" style={{ color: "var(--accent-primary)" }}>
                  Top-20% Hit {champ.meta_labeler.oos_top20_hit_rate_pct}% vs Base {champ.meta_labeler.oos_base_hit_rate_pct}%
                </span>
              </div>
              <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                Closer to the dashed diagonal means predicted win probabilities match real Triple-Barrier hit rates.
              </p>
              <div className="mt-2 tr-glass-tile p-3">
                <CalibrationSvg bins={champ.meta_labeler.calibration_bins || []} />
              </div>
            </div>

            {data?.lora_eval && (
              <div className="tr-glass-tile p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                    QLoRA Fine-Tuned LLM Benchmark
                  </span>
                  <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                    n={data.lora_eval.eval_samples}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs pt-1">
                  <div className="font-semibold" style={{ color: "var(--text-muted)" }}>Metric</div>
                  <div className="font-mono font-semibold">Base</div>
                  <div className="font-mono font-semibold" style={{ color: "var(--positive-ink)" }}>TradeAI QLoRA</div>

                  <div style={{ color: "var(--text-secondary)" }}>Valid JSON</div>
                  <div className="font-mono">{data.lora_eval.base_json_valid_pct}%</div>
                  <div className="font-mono font-bold" style={{ color: "var(--positive-ink)" }}>{data.lora_eval.finetuned_json_valid_pct}%</div>

                  <div style={{ color: "var(--text-secondary)" }}>Citation Faithfulness</div>
                  <div className="font-mono">{data.lora_eval.base_citation_faithfulness_pct}%</div>
                  <div className="font-mono font-bold" style={{ color: "var(--positive-ink)" }}>{data.lora_eval.finetuned_citation_faithfulness_pct}%</div>

                  <div style={{ color: "var(--text-secondary)" }}>Avg Latency</div>
                  <div className="font-mono">{data.lora_eval.base_avg_latency_sec}s</div>
                  <div className="font-mono">{data.lora_eval.finetuned_avg_latency_sec}s</div>
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Pillar 2: Three-Book Live A/B Shadow Arena */}
      {ledger?.shadow_arena && (
        <section className="tr-surface p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-[15px] font-semibold">Three-Book Live A/B Shadow Arena</h3>
              <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                Empirical ablation comparing pure Quant-ML vs. Deterministic R:R Rules vs. Full 8-Agent Committee + RiskEngine Veto.
              </p>
            </div>
            <span className="tr-pill font-mono text-xs" style={{ color: "var(--accent-primary)" }}>
              Risk/LLM Vetoes: {ledger.shadow_arena.vetoes_count} · Losses Avoided: {ledger.shadow_arena.losses_avoided_by_veto}
            </span>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            {[
              { title: "Book A · Quant-ML Only", desc: "Alpha Rank >= 55", stats: ledger.shadow_arena.book_a_ml_only },
              { title: "Book B · Quant + R:R Gate", desc: "Alpha >= 50 & R:R >= 1.5", stats: ledger.shadow_arena.book_b_rules_rr },
              { title: "Book C · Full 9-Agent Committee", desc: "Approved BUY after RiskEngine Veto", stats: ledger.shadow_arena.book_c_full_committee },
            ].map((b) => (
              <div key={b.title} className="tr-glass-tile p-4 space-y-1.5">
                <div className="text-xs font-semibold">{b.title}</div>
                <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>{b.desc}</div>
                <div className="mt-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 font-mono text-xs tr-tabular">
                  <span className="whitespace-nowrap">Signals: <strong>{b.stats.signals_count}</strong> ({b.stats.graded_count} graded)</span>
                  <span className="whitespace-nowrap" style={{ color: "var(--positive-ink)" }}>
                    Win: {b.stats.win_rate_pct != null ? `${b.stats.win_rate_pct}%` : "N/A"} · Avg: {b.stats.avg_return_pct != null ? `${b.stats.avg_return_pct >= 0 ? "+" : ""}${b.stats.avg_return_pct}%` : "N/A"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Ground-Truth Prediction-vs-Outcome Audit Ledger */}
      <section className="tr-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-[15px] font-semibold">Ground-Truth Prediction-vs-Outcome Ledger</h3>
            <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
              Every AI analysis logs its Champion &amp; Challenger probability, entry/SL/target levels, and gets graded automatically against realized Triple-Barrier OHLCV outcomes.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {ledger && ledger.recent_predictions.length > 0 && (
              <div className="inline-flex rounded-lg border p-0.5 text-[11px]" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--glass-tile)" }}>
                {(["ALL", "PENDING", "GRADED"] as const).map((fl) => (
                  <button
                    key={fl}
                    type="button"
                    onClick={() => setLedgerFilter(fl)}
                    className="rounded px-2 py-0.5 font-semibold"
                    style={{
                      backgroundColor: ledgerFilter === fl ? "var(--accent-soft)" : "transparent",
                      color: ledgerFilter === fl ? "var(--accent-primary)" : "var(--text-secondary)",
                    }}
                  >
                    {fl}
                  </button>
                ))}
              </div>
            )}
            {ledger?.live_hit_rate_pct != null && (
              <span
                className="rounded-lg px-3 py-1 font-mono text-xs font-bold"
                style={{ backgroundColor: "var(--positive-soft)", color: "var(--positive-ink)" }}
              >
                Live Hit Rate: {ledger.live_hit_rate_pct}% · Brier: {ledger.live_brier_score ?? "-"}
              </span>
            )}
          </div>
        </div>

        {!ledger || ledger.recent_predictions.length === 0 ? (
          <p className="mt-4 text-xs" style={{ color: "var(--text-muted)" }}>
            {ledger && ledger.total_logged > 0
              ? `${ledger.total_logged} predictions are logged in PostgreSQL (${ledger.graded_count} graded), but row details are unavailable in this snapshot. Click "Grade Outcomes" to refresh the table.`
              : `No live predictions recorded yet. Run "Analyze with AI" on any ticker and it will automatically appear here for ongoing outcome tracking and PSI drift monitoring.`}
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto rounded-xl border" style={{ borderColor: "var(--glass-border)" }}>
            <table className="w-full text-left text-xs">
              <thead>
                <tr style={{ borderBottom: "1px solid var(--glass-border)", backgroundColor: "var(--glass-tile)" }}>
                  <th className="tr-micro-label px-3 py-2.5">Symbol</th>
                  <th className="tr-micro-label px-3 py-2.5">Action</th>
                  <th className="tr-micro-label px-3 py-2.5">Champion P(Win)</th>
                  <th className="tr-micro-label px-3 py-2.5">Challenger P(Win)</th>
                  <th className="tr-micro-label px-3 py-2.5">ML Alpha</th>
                  <th className="tr-micro-label px-3 py-2.5">Entry / SL / T1</th>
                  <th className="tr-micro-label px-3 py-2.5">Outcome</th>
                  <th className="tr-micro-label px-3 py-2.5">Realized</th>
                </tr>
              </thead>
              <tbody>
                {filteredPredictions.map((row) => (
                  <tr key={row.id} style={{ borderBottom: "1px solid var(--glass-border)" }} className="transition-colors hover:opacity-90">
                    <td className="px-3 py-2 font-mono font-bold">{row.symbol}</td>
                    <td className="px-3 py-2 font-mono">{row.predicted_action}</td>
                    <td className="px-3 py-2 font-mono">
                      {row.predicted_win_prob != null ? `${(row.predicted_win_prob * 100).toFixed(1)}%` : "-"}
                    </td>
                    <td className="px-3 py-2 font-mono" style={{ color: "var(--text-secondary)" }}>
                      {row.challenger_win_prob != null ? `${(row.challenger_win_prob * 100).toFixed(1)}%` : "-"}
                    </td>
                    <td className="px-3 py-2 font-mono">{row.alpha_score != null ? row.alpha_score.toFixed(1) : "-"}</td>
                    <td className="px-3 py-2 font-mono text-[11px]" style={{ color: "var(--text-secondary)" }}>
                      {typeof row.entry_price === "number" ? row.entry_price.toFixed(2) : "-"} / {row.stop_loss != null ? row.stop_loss.toFixed(2) : "-"} / {row.target_1 != null ? row.target_1.toFixed(2) : "-"}
                    </td>
                    <td className="px-3 py-2 font-mono">
                      <span
                        className="rounded px-1.5 py-0.5 text-[10px] font-bold"
                        style={{
                          backgroundColor:
                            row.actual_outcome === "TARGET_HIT"
                              ? "var(--positive-soft)"
                              : row.actual_outcome === "STOP_HIT"
                                ? "var(--negative-soft)"
                                : "var(--glass-tile)",
                          color:
                            row.actual_outcome === "TARGET_HIT"
                              ? "var(--positive-ink)"
                              : row.actual_outcome === "STOP_HIT"
                                ? "var(--negative-ink)"
                                : "var(--text-muted)",
                        }}
                      >
                        {row.actual_outcome}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-mono">
                      {row.realized_return_pct != null ? `${row.realized_return_pct >= 0 ? "+" : ""}${row.realized_return_pct}%` : "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

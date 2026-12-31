"use client";

import { useState } from "react";
import type {
  AgentReport,
  AgentRunSummary,
  MultiAgentAnalysisResponse,
} from "@/lib/api";
import type { UIMode } from "@/lib/uiMode";
import AnalysisWaitTheater from "@/components/AnalysisWaitTheater";

const CONSUMER_AGENT_TITLES: Record<string, string> = {
  technical: "Technical Trend & Momentum",
  chartpattern: "Chart Patterns & Key Levels",
  fundamental: "Company Financials & Valuation",
  news: "News & Official Filings",
  forecast: "Price Outlook & Range",
  macro: "Market & Sector Backdrop",
  competitor: "Competitor Standing",
  competitorbenchmark: "Competitor Standing",
  backtest: "Historical Strategy Check",
  quanthedgefund: "Hedge Fund Quant (Markov & 5-Pod)",
  risk: "Risk & Downside Check",
};

function formatAgentTitle(rawAgent: string, uiMode: UIMode): string {
  const base = rawAgent
    .replace(/Agent$/i, "")
    .replace(/(Analysis|Validation|Benchmark)$/i, "");
  if (uiMode === "dev") return rawAgent.replace(/Agent$/i, "");
  return CONSUMER_AGENT_TITLES[base.toLowerCase()] ?? base;
}

const TOGGLEABLE_AGENTS = [
  { id: "technical", label: "Technical", desc: "Price action, MAs, RSI, MACD" },
  { id: "chartpattern", label: "Chartist", desc: "Candlestick patterns & chart indicators" },
  { id: "fundamental", label: "Fundamentals", desc: "Growth, ROE, margins, debt" },
  { id: "news", label: "News & Filings", desc: "SEC/NSE + multi-source news" },
  { id: "forecast", label: "Forecast 4/4", desc: "ETS, Ridge, Vol, GBDT" },
  { id: "macro", label: "Macro", desc: "Sector & market regime" },
  { id: "competitor", label: "Competitors", desc: "Industry peer standing & rank" },
  { id: "backtest", label: "Backtester", desc: "2Y 9-strategy edge validation" },
  { id: "quanthedgefund", label: "Hedge Fund Quant", desc: "Markov 3×3, Forward-HMM, Jump & 5-Pod" },
];

function dirStyle(direction: string): { bg: string; fg: string; bar: string } {
  const upper = direction.toUpperCase();
  if (upper === "BULLISH" || upper === "BUY") {
    return { bg: "var(--positive-soft)", fg: "var(--positive-ink)", bar: "var(--bullish)" };
  }
  if (upper === "BEARISH" || upper === "SELL") {
    return { bg: "var(--negative-soft)", fg: "var(--negative-ink)", bar: "var(--bearish)" };
  }
  if (upper === "NO-TRADE" || upper === "NO_TRADE" || upper === "UNAVAILABLE") {
    return { bg: "var(--caution-soft)", fg: "var(--caution-ink)", bar: "var(--cautious)" };
  }
  return { bg: "var(--glass-tile)", fg: "var(--text-secondary)", bar: "var(--text-muted)" };
}

function formatSignalTag(raw: string): string {
  return raw
    .replace(/^consensus_status:MULTI_MODEL$/i, "Multi-Model Consensus")
    .replace(/^consensus_status:SINGLE_MODEL_ONLY$/i, "Single Model Only")
    .replace(/^available_models:(.+)$/i, "Models: $1")
    .replace(/^sector:(.+)$/i, "Sector: $1")
    .replace(/^region:(.+)$/i, "Region: $1");
}

function formatLatency(ms: number): string {
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  return `${Math.round(ms)}ms`;
}

function AgentCard({
  report,
  uiMode = "consumer",
  expanded = false,
  onSelect,
  onOpenBacktester,
}: {
  report: AgentReport;
  uiMode?: UIMode;
  expanded?: boolean;
  onSelect?: () => void;
  onOpenBacktester?: () => void;
}) {
  const st = dirStyle(report.direction);
  const confPct = Math.round(report.confidence * 100);
  return (
    <article
      onClick={onSelect}
      className={`tr-glass-tile relative flex flex-col justify-between overflow-hidden p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-white/20 ${
        onSelect ? "cursor-pointer" : ""
      }`}
      style={{
        borderColor: expanded ? "var(--accent-primary)" : undefined,
        boxShadow: expanded ? "0 0 0 1px var(--accent-primary)" : undefined,
      }}
    >
      {/* Top glowing confidence bar */}
      <div
        className="absolute inset-x-0 top-0 h-[3px]"
        style={{ backgroundColor: "var(--glass-border)" }}
      >
        <div
          className="h-full transition-all duration-500"
          style={{
            width: `${Math.max(5, confPct)}%`,
            backgroundColor: st.bar,
            boxShadow: `0 0 10px ${st.bar}`,
          }}
        />
      </div>

      <div className="pt-1">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-[15px] font-semibold">
              {formatAgentTitle(report.agent, uiMode)}
            </h3>
            {uiMode === "dev" && (
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                {report.role}
              </p>
            )}
          </div>
          <span
            className="shrink-0 rounded-md px-2.5 py-0.5 font-mono text-xs font-semibold tr-tabular"
            style={{ backgroundColor: st.bg, color: st.fg }}
          >
            {report.direction} {confPct}%
          </span>
        </div>

        <p className="mt-3 text-[13.5px] leading-[1.6]" style={{ color: "var(--text-primary)" }}>
          {report.summary}
        </p>
      </div>

      <div className="mt-3.5 space-y-2">
        {report.signals.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {report.signals.slice(0, 3).map((sig, i) => (
              <span
                key={i}
                className="rounded-md border px-2 py-0.5 text-[11px]"
                style={{
                  backgroundColor: "var(--glass-tile)",
                  borderColor: "var(--glass-border)",
                  color: "var(--text-secondary)",
                }}
              >
                {formatSignalTag(sig)}
              </span>
            ))}
          </div>
        )}
        {report.risks.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {report.risks.slice(0, 2).map((rk, i) => (
              <span
                key={i}
                className="rounded-md px-2 py-0.5 text-[11px]"
                style={{
                  backgroundColor: "var(--negative-soft)",
                  color: "var(--negative-ink)",
                }}
              >
                {rk}
              </span>
            ))}
          </div>
        )}
        {report.agent === "BacktestValidationAgent" && onOpenBacktester && (
          <button
            type="button"
            onClick={onOpenBacktester}
            className="tr-btn-secondary mt-1 w-full py-1.5 text-[11px] font-semibold"
          >
            Open Interactive Backtester →
          </button>
        )}
      </div>
    </article>
  );
}

export default function AgentsTab({
  uiMode = "consumer",
  symbol,
  result,
  recentRuns,
  error,
  analyzing,
  progressPct = 0,
  stageText = "",
  enabledAgents,
  onToggleAgent,
  onRunDeepAnalysis,
  onOpenBacktester,
}: {
  uiMode?: UIMode;
  symbol: string;
  result: MultiAgentAnalysisResponse | null;
  recentRuns: AgentRunSummary[];
  error: string | null;
  analyzing: boolean;
  progressPct?: number;
  stageText?: string;
  enabledAgents: string[];
  onToggleAgent: (id: string) => void;
  onRunDeepAnalysis: () => void;
  onOpenBacktester?: () => void;
}) {
  const [expandedAgent, setExpandedAgent] = useState<string | null>(null);

  if (error) {
    return (
      <section className="tr-surface p-6">
        <div
          className="rounded-xl border p-4 text-sm"
          style={{
            borderColor: "var(--bearish)",
            backgroundColor: "var(--negative-soft)",
            color: "var(--negative-ink)",
          }}
        >
          {error}
        </div>
      </section>
    );
  }

  if (!result) {
    return (
      <section className="tr-surface p-8 text-center tr-fade-in">
        <h2 className="tr-section-title text-xl">
          {uiMode === "dev"
            ? `Multi-Agent Committee for ${symbol}`
            : `AI Research Team for ${symbol}`}
        </h2>
        <p
          className="mx-auto mt-2 max-w-lg text-[13.5px] leading-relaxed"
          style={{ color: "var(--text-secondary)" }}
        >
          {uiMode === "dev" ? (
            <>
              Select which specialist agents participate in the committee below, then run{" "}
              <strong style={{ color: "var(--text-primary)" }}>Analyze with AI</strong> to inspect
              the live RAG retrieval pipeline and individual agent votes.
            </>
          ) : (
            <>
              Run <strong style={{ color: "var(--text-primary)" }}>Analyze with AI</strong> to
              review price trends, chart patterns, company financials, latest news, and downside
              risks in plain language.
            </>
          )}
        </p>

        {uiMode === "dev" && (
          <div className="mx-auto mt-6 grid max-w-4xl grid-cols-1 gap-2.5 sm:grid-cols-3">
            {TOGGLEABLE_AGENTS.map((ag) => {
              const on = enabledAgents.includes(ag.id);
              return (
                <button
                  key={ag.id}
                  type="button"
                  onClick={() => onToggleAgent(ag.id)}
                  className="tr-glass-tile tr-press p-3 text-left"
                  style={{
                    backgroundColor: on ? "var(--accent-soft)" : "var(--glass-tile)",
                    borderColor: on ? "var(--accent-primary)" : "var(--glass-border)",
                    opacity: on ? 1 : 0.55,
                  }}
                >
                  <div className="flex items-center justify-between text-xs font-semibold">
                    <span className={on ? "" : "line-through"}>{ag.label}</span>
                    <span style={{ color: on ? "var(--accent-primary)" : "var(--text-muted)" }}>
                      {on ? "ON" : "OFF"}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                    {ag.desc}
                  </p>
                </button>
              );
            })}
          </div>
        )}

        <button
          type="button"
          onClick={onRunDeepAnalysis}
          disabled={analyzing}
          className="tr-btn-primary mt-6 px-5 py-2.5 text-xs"
        >
          {analyzing ? "Running Committee…" : "Analyze with AI"}
        </button>

        {analyzing && (
          <div className="mx-auto mt-6 max-w-5xl">
            <AnalysisWaitTheater
              symbol={symbol}
              progressPct={progressPct}
              stageText={stageText}
            />
          </div>
        )}

        {recentRuns.length > 0 && (
          <div
            className="mt-6 flex flex-wrap justify-center gap-4 border-t pt-4 text-xs"
            style={{ borderColor: "var(--glass-border)", color: "var(--text-secondary)" }}
          >
            {recentRuns.map((run, idx) => (
              <span
                key={run.run_id}
                className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-mono text-[11px]"
                style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--glass-tile)" }}
              >
                <span style={{ color: "var(--text-muted)" }}>#{idx + 1} · {run.horizon}</span>
                <strong style={{ color: "var(--text-primary)" }}>
                  {run.decision_after_risk}
                </strong>
                <span>{Math.round(run.decision_confidence * 100)}%</span>
              </span>
            ))}
          </div>
        )}
      </section>
    );
  }

  const specialistCards = result.agent_reports.filter(
    (rep) =>
      rep.agent !== "MarketDataAgent" &&
      rep.agent !== "PortfolioManagerAgent",
  );

  // Vote tally strictly reflects the 9 active specialist agents (excludes Advisory Risk review)
  const bullCount = specialistCards.filter((r) => r.direction.toUpperCase() === "BULLISH").length;
  const bearCount = specialistCards.filter((r) => r.direction.toUpperCase() === "BEARISH").length;
  const neutCount = specialistCards.length - bullCount - bearCount;
  const decSt = dirStyle(result.decision.action);
  const sysHealth = result.system_health;
  const debate = result.debate_result;
  const healthByAgent = new Map(
    (sysHealth?.agents ?? []).map((a) => [a.agent, a]),
  );

  return (
    <section className="tr-surface p-6 space-y-6 tr-fade-in">
      {analyzing && (
        <AnalysisWaitTheater
          symbol={symbol}
          progressPct={progressPct}
          stageText={stageText}
        />
      )}
      {/* Header + Agent Toggles */}
      {result.research_memory?.delta_summary && (
        <div
          className="rounded-xl border px-3.5 py-2 text-xs flex flex-wrap items-center justify-between gap-2"
          style={{
            borderColor: "var(--glass-border)",
            backgroundColor: "var(--glass-tile)",
            color: "var(--text-secondary)",
          }}
        >
          <span>
            <strong style={{ color: "var(--accent-primary)" }}>Research Memory:</strong>{" "}
            {result.research_memory.delta_summary}
          </span>
        </div>
      )}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="tr-section-title">AI Agents &amp; Pipeline</h2>
          <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Committee vote:{" "}
            <span className="font-semibold" style={{ color: "var(--positive-ink)" }}>
              {bullCount} Bullish
            </span>{" "}
            · <span>{neutCount} Neutral</span> ·{" "}
            <span className="font-semibold" style={{ color: "var(--negative-ink)" }}>
              {bearCount} Bearish
            </span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {uiMode === "dev" &&
            TOGGLEABLE_AGENTS.map((ag) => {
              const on = enabledAgents.includes(ag.id);
              return (
                <button
                  key={ag.id}
                  type="button"
                  title={ag.desc}
                  onClick={() => onToggleAgent(ag.id)}
                  className={`tr-press rounded-lg border px-2.5 py-1 text-xs font-medium ${
                    on ? "" : "line-through opacity-55"
                  }`}
                  style={{
                    backgroundColor: on ? "var(--accent-soft)" : "var(--glass-tile)",
                    borderColor: on ? "var(--accent-primary)" : "var(--glass-border)",
                    color: on ? "var(--accent-primary)" : "var(--text-muted)",
                  }}
                >
                  {ag.label}
                </button>
              );
            })}
          <button
            type="button"
            onClick={onRunDeepAnalysis}
            disabled={analyzing}
            className="tr-btn-secondary ml-1 px-3 py-1 text-xs"
          >
            {analyzing ? "Running…" : uiMode === "dev" ? "Re-run" : "Refresh Analysis"}
          </button>
        </div>
      </div>

      {/* Proprietary Quant-ML Model Telemetry & Supervisor Health Banner (Developer Mode) */}
      {uiMode === "dev" && (
        <div className="tr-glass-tile p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                Meta-Evaluator Supervisor · Live Pipeline Telemetry
              </span>
              {sysHealth && (
                <span
                  className="rounded-md px-2 py-0.5 font-mono text-[11px] font-bold tr-tabular"
                  style={{
                    backgroundColor:
                      sysHealth.system_health_score >= 85
                        ? "var(--positive-soft)"
                        : sysHealth.system_health_score >= 65
                          ? "var(--caution-soft)"
                          : "var(--negative-soft)",
                    color:
                      sysHealth.system_health_score >= 85
                        ? "var(--positive-ink)"
                        : sysHealth.system_health_score >= 65
                          ? "var(--caution-ink)"
                          : "var(--negative-ink)",
                  }}
                >
                  System Health: {sysHealth.system_health_score}/100 ({sysHealth.status_grade.replace(/_/g, " ")})
                </span>
              )}
            </div>
            <div className="flex flex-wrap gap-1.5 font-mono text-[10.5px]">
              <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--glass-bg)", color: "var(--text-secondary)" }}>
                LLM Router: Active
              </span>
              <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--glass-bg)", color: "var(--text-secondary)" }}>
                Memory: FinMem 3-Tier
              </span>
              <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--glass-bg)", color: "var(--text-secondary)" }}>
                Debate: {debate?.triggered ? `${debate.rounds_completed}R ${debate.verdict.replace(/_/g, " ")}` : "Skipped (Consensus)"}
              </span>
            </div>
          </div>

          {/* Active Circuit Breakers (if any) */}
          {sysHealth && sysHealth.circuit_breakers.length > 0 && (
            <div className="space-y-1.5">
              {sysHealth.circuit_breakers.map((cb, idx) => (
                <div
                  key={`${cb.code}-${idx}`}
                  className="rounded-lg border px-3 py-2 text-xs"
                  style={{
                    borderColor: cb.severity === "CRITICAL" || cb.severity === "HIGH" ? "var(--bearish)" : "var(--caution)",
                    backgroundColor: cb.severity === "CRITICAL" || cb.severity === "HIGH" ? "var(--negative-soft)" : "var(--caution-soft)",
                    color: cb.severity === "CRITICAL" || cb.severity === "HIGH" ? "var(--negative-ink)" : "var(--caution-ink)",
                  }}
                >
                  <strong className="font-mono">[{cb.code}]</strong> {cb.agent}: {cb.detail} ({cb.action})
                </div>
              ))}
            </div>
          )}

          {/* Per-Agent Latency & Health Waterfall */}
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {specialistCards.map((rep) => {
              const maxMs = Math.max(100, ...specialistCards.map((r) => r.latency_ms || 0));
              const pct = Math.min(100, Math.round(((rep.latency_ms || 0) / maxMs) * 100));
              const agH = healthByAgent.get(rep.agent);
              return (
                <div
                  key={`lat-${rep.agent}`}
                  className="rounded-lg border px-2.5 py-1.5 text-[11px]"
                  style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--glass-bg)" }}
                >
                  <div className="flex items-center justify-between font-mono">
                    <span className="truncate font-semibold">{rep.agent.replace(/(Agent|Analysis|Validation)$/i, "")}</span>
                    <span style={{ color: "var(--text-muted)" }}>
                      {agH ? `H:${Math.round(agH.health_score)} · ` : ""}
                      {rep.mode} · {formatLatency(rep.latency_ms || 0)}
                    </span>
                  </div>
                  <div className="mt-1 h-1 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--glass-tile)" }}>
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${Math.max(8, pct)}%`,
                        backgroundColor:
                          agH && agH.health_score < 60
                            ? "var(--bearish)"
                            : rep.mode === "FALLBACK"
                              ? "var(--cautious)"
                              : "var(--accent-primary)",
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          {/* Adversarial Bull vs. Bear Multi-Round Debate Panel */}
          {debate?.triggered && (
            <div
              className="rounded-xl border p-3.5 space-y-3"
              style={{ borderColor: "var(--accent-ring)", backgroundColor: "var(--glass-bg)" }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                    Adversarial Bull vs. Bear Debate ({debate.rounds_completed} Round{debate.rounds_completed > 1 ? "s" : ""})
                  </span>
                  <span
                    className="rounded px-2 py-0.5 font-mono text-[10.5px] font-bold"
                    style={{
                      backgroundColor:
                        debate.verdict === "BULL_PREVAILS"
                          ? "var(--positive-soft)"
                          : debate.verdict === "BEAR_PREVAILS"
                            ? "var(--negative-soft)"
                            : "var(--caution-soft)",
                      color:
                        debate.verdict === "BULL_PREVAILS"
                          ? "var(--positive-ink)"
                          : debate.verdict === "BEAR_PREVAILS"
                            ? "var(--negative-ink)"
                            : "var(--caution-ink)",
                    }}
                  >
                    {debate.verdict.replace(/_/g, " ")} · Size {debate.size_multiplier}x
                  </span>
                </div>
                <span className="font-mono text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                  Bull {debate.bull_strength_score.toFixed(2)} vs Bear {debate.bear_strength_score.toFixed(2)} · {debate.latency_ms}ms
                </span>
              </div>
              <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {debate.judge_rationale}
              </p>
              <div className="grid gap-3 md:grid-cols-2">
                <div className="rounded-lg border p-2.5 space-y-1.5" style={{ borderColor: "var(--glass-border)" }}>
                  <div className="font-mono text-[10.5px] font-bold" style={{ color: "var(--positive-ink)" }}>
                    BULL ADVOCATE ({debate.bull_claims.length} Grounded Claims)
                  </div>
                  {debate.bull_claims.map((c) => (
                    <div key={c.claim_id} className="text-[11.5px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                      <strong className="font-mono" style={{ color: "var(--text-primary)" }}>[{c.claim_id}·R{c.round_num}]</strong> {c.thesis}
                    </div>
                  ))}
                </div>
                <div className="rounded-lg border p-2.5 space-y-1.5" style={{ borderColor: "var(--glass-border)" }}>
                  <div className="font-mono text-[10.5px] font-bold" style={{ color: "var(--negative-ink)" }}>
                    BEAR RED-TEAM ({debate.bear_claims.length} Grounded Attacks)
                  </div>
                  {debate.bear_claims.map((c) => (
                    <div key={c.claim_id} className="text-[11.5px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                      <strong className="font-mono" style={{ color: "var(--text-primary)" }}>[{c.claim_id}·R{c.round_num}]</strong> {c.thesis}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* Legacy Disagreement Telemetry fallback (only for cached runs without structured debate_result) */}
          {!debate && (() => {
            const bulls = specialistCards.filter((r) => r.direction === "BULLISH");
            const bears = specialistCards.filter((r) => r.direction === "BEARISH");
            const split = Math.min(bulls.length, bears.length) / Math.max(specialistCards.length, 1);
            if (split < 0.25 && Math.abs(result.decision.score) > 0.2) return null;
            return (
              <div
                className="rounded-lg border px-3 py-2 text-xs"
                style={{ borderColor: "var(--caution)", backgroundColor: "var(--caution-soft)" }}
              >
                <span className="font-semibold" style={{ color: "var(--caution-ink)" }}>
                  Bull vs. Bear Debate Active ({bulls.length} Bullish vs {bears.length} Bearish · Split {Math.round(split * 100)}%):
                </span>{" "}
                <span style={{ color: "var(--text-secondary)" }}>
                  Borderline conviction detected - inspect individual agent cards below for full evidence citations &amp; fallback reasons.
                </span>
              </div>
            );
          })()}
        </div>
      )}

      {uiMode === "dev" && result.ml_prediction && (
        <div className="tr-glass-tile flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center gap-3">
            <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              Proprietary LightGBM Models
            </span>
            {result.ml_prediction.alpha_score_0_100 != null && (
              <span className="rounded-md px-2 py-0.5 font-mono text-xs font-semibold" style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}>
                Alpha Rank {result.ml_prediction.alpha_score_0_100.toFixed(1)}/100
              </span>
            )}
            {result.ml_prediction.calibrated_win_prob != null && (
              <span className="rounded-md px-2 py-0.5 font-mono text-xs font-semibold" style={{ backgroundColor: "var(--positive-soft)", color: "var(--positive-ink)" }}>
                Calibrated P(Win) {(result.ml_prediction.calibrated_win_prob * 100).toFixed(1)}%
              </span>
            )}
            {result.ml_prediction.challenger_win_prob != null && (
              <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                Shadow Challenger {(result.ml_prediction.challenger_win_prob * 100).toFixed(1)}%
              </span>
            )}
          </div>
          <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
            Champion {result.ml_prediction.model_version ?? "v1"} · Brier {result.ml_prediction.oos_brier_score ?? "-"}
          </span>
        </div>
      )}

      {/* Single-Paragraph Company Overview */}
      {result.company_overview && (
        <div className="tr-glass-tile px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="tr-micro-label">About {result.canonical_name}</span>
            <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
              {result.symbol}
            </span>
          </div>
          <p
            className="mt-1.5 text-[13.5px] leading-relaxed"
            style={{ color: "var(--text-secondary)" }}
          >
            {result.company_overview}
          </p>
        </div>
      )}

      {/* Connected Horizontal RAG Pipeline Stepper (Developer Mode) */}
      {uiMode === "dev" && result.rag_trace && result.rag_trace.stages.length > 0 && (
        <div className="border-y py-4" style={{ borderColor: "var(--glass-border)" }}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="tr-micro-label">RAG Pipeline Execution</span>
            <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
              {result.rag_trace.providers_used.join(" · ")}
            </span>
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {result.rag_trace.stages.map((st, idx) => (
              <div key={`${st.stage}-${idx}`} className="relative flex items-stretch">
                <div className="tr-glass-tile flex-1 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-2 text-xs font-semibold">
                      <span
                        className="flex h-5 w-5 items-center justify-center rounded-full font-mono text-[10px]"
                        style={{
                          backgroundColor: "var(--accent-soft)",
                          color: "var(--accent-primary)",
                        }}
                      >
                        {idx + 1}
                      </span>
                      <span className="truncate">{st.stage}</span>
                    </span>
                    <span
                      className="font-mono text-xs font-bold tr-tabular"
                      style={{
                        color: st.status === "DONE" ? "var(--positive-ink)" : "var(--caution-ink)",
                      }}
                    >
                      {st.count}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs leading-snug" style={{ color: "var(--text-secondary)" }}>
                    {st.detail}
                  </p>
                  {st.latency_ms > 0 && (
                    <p
                      className="mt-1.5 inline-block rounded px-1.5 py-0.5 font-mono text-[10px] tr-tabular"
                      style={{
                        backgroundColor: "var(--glass-bg)",
                        color: "var(--text-muted)",
                      }}
                    >
                      {formatLatency(st.latency_ms)}
                    </p>
                  )}
                </div>
                {idx < result.rag_trace!.stages.length - 1 && (
                  <div
                    className="hidden lg:flex items-center px-1"
                    aria-hidden="true"
                  >
                    <div
                      className="h-0.5 w-3 rounded-full"
                      style={{ backgroundColor: "var(--accent-primary)", opacity: 0.45 }}
                    />
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Decision, Risk Guard, Coordinator */}
      <div
        className="grid gap-6 border-b pb-5 md:grid-cols-3"
        style={{ borderColor: "var(--glass-border)" }}
      >
        <div>
          <div className="tr-micro-label">Decision Engine</div>
          <div className="mt-2 flex items-center gap-2.5">
            <span
              className="rounded-md px-2.5 py-1 text-xs font-bold"
              style={{ backgroundColor: decSt.bg, color: decSt.fg }}
            >
              {result.decision.action}
            </span>
            <span className="font-mono text-lg font-semibold tr-tabular">
              {result.decision.score >= 0 ? "+" : ""}
              {result.decision.score.toFixed(2)}
            </span>
          </div>
        </div>

        <div>
          <div className="tr-micro-label">Risk Engine Guard</div>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <span
              className="rounded-md px-2.5 py-1 text-xs font-bold"
              style={{
                backgroundColor: result.risk_validation.approved
                  ? "var(--positive-soft)"
                  : "var(--negative-soft)",
                color: result.risk_validation.approved
                  ? "var(--positive-ink)"
                  : "var(--negative-ink)",
              }}
            >
              {result.risk_validation.approved ? "APPROVED" : "RESTRICTED"} →{" "}
              {result.risk_validation.decision_after_risk}
            </span>
            <span
              className="font-mono text-sm font-semibold tr-tabular"
              style={{ color: "var(--text-secondary)" }}
            >
              Max {(result.risk_validation.recommended_position_pct * 100).toFixed(1)}%
            </span>
          </div>
        </div>

        <div>
          <div className="tr-micro-label">Coordinator Synthesis</div>
          <p className="mt-2 text-[13.5px] leading-[1.6]">
            {result.coordinator_report.summary}
          </p>
        </div>
      </div>

      {/* 3-Direction Decision Maker Reasoning */}
      {result.decision.three_way_reasoning && (
        <div className="grid gap-3 md:grid-cols-3">
          {[
            {
              title: "Buy Stance",
              text: result.decision.three_way_reasoning.buy,
              accent: "var(--bullish)",
              fg: "var(--positive-ink)",
            },
            {
              title: "Sell Stance",
              text: result.decision.three_way_reasoning.sell,
              accent: "var(--bearish)",
              fg: "var(--negative-ink)",
            },
            {
              title: "Hold Stance",
              text: result.decision.three_way_reasoning.hold,
              accent: "var(--cautious)",
              fg: "var(--caution-ink)",
            },
          ].map(
            (item) =>
              item.text && (
                <div
                  key={item.title}
                  className="tr-glass-tile border-l-2 p-3.5"
                  style={{ borderLeftColor: item.accent }}
                >
                  <div className="tr-micro-label" style={{ color: item.fg }}>
                    {item.title}
                  </div>
                  <p className="mt-1 text-[13px] leading-relaxed" style={{ color: "var(--text-primary)" }}>
                    {item.text}
                  </p>
                </div>
              ),
          )}
        </div>
      )}

      {/* Specialist Cards Grid (click any agent to inspect full Dify-style node trace) */}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {specialistCards.map((rep) => (
          <AgentCard
            key={rep.agent}
            report={rep}
            uiMode={uiMode}
            expanded={expandedAgent === rep.agent}
            onSelect={() =>
              setExpandedAgent((prev) => (prev === rep.agent ? null : rep.agent))
            }
            onOpenBacktester={onOpenBacktester}
          />
        ))}
      </div>

      {/* Expanded Agent Node Working Inspector */}
      {(() => {
        const activeRep = specialistCards.find((r) => r.agent === expandedAgent);
        if (!activeRep) return null;
        const st = dirStyle(activeRep.direction);
        return (
          <div
            className="tr-surface border p-5 space-y-4 tr-fade-in"
            style={{ borderColor: "var(--accent-primary)" }}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                    Node Execution Inspector
                  </span>
                  <span
                    className="rounded px-2 py-0.5 font-mono text-[10px] font-semibold"
                    style={{ backgroundColor: st.bg, color: st.fg }}
                  >
                    {activeRep.direction} {Math.round(activeRep.confidence * 100)}%
                  </span>
                  <span
                    className="rounded px-2 py-0.5 font-mono text-[10px]"
                    style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-secondary)" }}
                  >
                    Mode: {activeRep.mode}
                  </span>
                  {activeRep.latency_ms != null && (
                    <span
                      className="rounded px-2 py-0.5 font-mono text-[10px]"
                      style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-muted)" }}
                    >
                      {formatLatency(activeRep.latency_ms)}
                    </span>
                  )}
                  {activeRep.prompt_version && (
                    <span
                      className="rounded px-2 py-0.5 font-mono text-[10px]"
                      style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-muted)" }}
                    >
                      Prompt {activeRep.prompt_version}
                    </span>
                  )}
                </div>
                <h3 className="mt-1 text-base font-semibold">
                  {activeRep.agent} - {activeRep.role}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setExpandedAgent(null)}
                className="tr-btn-secondary px-2.5 py-1 text-xs"
              >
                Close
              </button>
            </div>

            <p className="text-[13.5px] leading-relaxed" style={{ color: "var(--text-primary)" }}>
              {activeRep.summary}
            </p>

            <div className="grid gap-4 md:grid-cols-3">
              <div className="tr-glass-tile p-3.5 space-y-1.5">
                <div className="tr-micro-label">All Signals ({activeRep.signals.length})</div>
                {activeRep.signals.length === 0 ? (
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>None recorded.</p>
                ) : (
                  <ul className="space-y-1 text-xs" style={{ color: "var(--text-secondary)" }}>
                    {activeRep.signals.map((s, idx) => (
                      <li key={idx}>• {formatSignalTag(s)}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="tr-glass-tile p-3.5 space-y-1.5">
                <div className="tr-micro-label">All Risks ({activeRep.risks.length})</div>
                {activeRep.risks.length === 0 ? (
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>No risks flagged.</p>
                ) : (
                  <ul className="space-y-1 text-xs" style={{ color: "var(--negative-ink)" }}>
                    {activeRep.risks.map((rk, idx) => (
                      <li key={idx}>• {rk}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="tr-glass-tile p-3.5 space-y-1.5">
                <div className="tr-micro-label">Limitations &amp; Citations</div>
                {activeRep.limitations.length > 0 && (
                  <ul className="space-y-1 text-xs" style={{ color: "var(--text-secondary)" }}>
                    {activeRep.limitations.map((lim, idx) => (
                      <li key={idx}>• {lim}</li>
                    ))}
                  </ul>
                )}
                {activeRep.evidence_ids.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {activeRep.evidence_ids.map((cid) => (
                      <span
                        key={cid}
                        className="rounded px-1.5 py-0.5 font-mono text-[10px]"
                        style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
                      >
                        [{cid}]
                      </span>
                    ))}
                  </div>
                )}
                {activeRep.error && (
                  <p className="pt-1 font-mono text-[11px]" style={{ color: "var(--caution-ink)" }}>
                    Fallback reason: {activeRep.error}
                  </p>
                )}
              </div>
            </div>
          </div>
        );
      })()}

      {/* Dedicated Full-Width Advisory Risk Strip */}
      {(() => {
        const riskRep = result.advisory_risk_report;
        const st = dirStyle(riskRep.direction);
        const confPct = Math.round(riskRep.confidence * 100);
        const uniqueFlags = Array.from(new Set([...riskRep.risks, ...riskRep.signals]));
        return (
          <div className="tr-glass-tile flex flex-wrap items-center justify-between gap-4 p-4">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2.5">
                <span className="text-[14px] font-semibold">Advisory Risk Review</span>
                <span
                  className="rounded-md px-2 py-0.5 font-mono text-xs font-semibold tr-tabular"
                  style={{ backgroundColor: st.bg, color: st.fg }}
                >
                  {riskRep.direction} {confPct}%
                </span>
              </div>
              <p className="text-[13px]" style={{ color: "var(--text-secondary)" }}>
                {riskRep.summary}
              </p>
            </div>
            {uniqueFlags.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {uniqueFlags.slice(0, 3).map((rk, i) => (
                  <span
                    key={i}
                    className="rounded-md px-2.5 py-1 text-xs"
                    style={{
                      backgroundColor: "var(--negative-soft)",
                      color: "var(--negative-ink)",
                    }}
                  >
                    {rk}
                  </span>
                ))}
              </div>
            )}
          </div>
        );
      })()}
    </section>
  );
}

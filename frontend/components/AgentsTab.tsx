"use client";

import type {
  AgentReport,
  AgentRunSummary,
  MultiAgentAnalysisResponse,
} from "@/lib/api";

const TOGGLEABLE_AGENTS = [
  { id: "technical", label: "Technical", desc: "Price action, MAs, RSI, MACD" },
  { id: "fundamental", label: "Fundamentals", desc: "Growth, ROE, margins, debt" },
  { id: "news", label: "News & Filings", desc: "SEC/NSE + multi-source news" },
  { id: "forecast", label: "Forecast 4/4", desc: "ETS, Ridge, Vol, GBDT" },
  { id: "macro", label: "Macro", desc: "Sector & market regime" },
];

function dirStyle(direction: string): { bg: string; fg: string; bar: string } {
  const upper = direction.toUpperCase();
  if (upper === "BULLISH" || upper === "BUY") {
    return { bg: "var(--positive-soft)", fg: "var(--positive-ink)", bar: "var(--positive)" };
  }
  if (upper === "BEARISH" || upper === "SELL") {
    return { bg: "var(--negative-soft)", fg: "var(--negative-ink)", bar: "var(--negative)" };
  }
  if (upper === "NO_TRADE" || upper === "UNAVAILABLE") {
    return { bg: "var(--caution-soft)", fg: "var(--caution-ink)", bar: "var(--caution)" };
  }
  return { bg: "var(--bg-elevated)", fg: "var(--text-secondary)", bar: "var(--text-muted)" };
}

function formatSignalTag(raw: string): string {
  return raw
    .replace(/^consensus_status:MULTI_MODEL$/i, "Multi-Model Consensus")
    .replace(/^consensus_status:SINGLE_MODEL_ONLY$/i, "Single Model Only")
    .replace(/^available_models:(.+)$/i, "Models: $1")
    .replace(/^sector:(.+)$/i, "Sector: $1")
    .replace(/^region:(.+)$/i, "Region: $1");
}

function AgentCard({ report }: { report: AgentReport }) {
  const st = dirStyle(report.direction);
  const confPct = Math.round(report.confidence * 100);
  return (
    <article
      className="flex flex-col justify-between rounded-xl border p-4"
      style={{
        backgroundColor: "var(--bg-elevated)",
        borderColor: "var(--border-subtle)",
      }}
    >
      <div>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold">{report.agent.replace(/Agent$/, "")}</h3>
            <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
              {report.role}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span
              className="rounded px-2 py-0.5 text-xs font-semibold"
              style={{ backgroundColor: st.bg, color: st.fg }}
            >
              {report.direction}
            </span>
            <span className="font-mono text-xs font-semibold tr-tabular" style={{ color: st.fg }}>
              {confPct}%
            </span>
          </div>
        </div>

        {/* Confidence bar */}
        <div
          className="mt-2.5 h-1 w-full overflow-hidden rounded-full"
          style={{ backgroundColor: "var(--border-subtle)" }}
        >
          <div
            className="h-full rounded-full transition-all"
            style={{ width: `${Math.max(4, confPct)}%`, backgroundColor: st.bar }}
          />
        </div>

        <p className="mt-3 text-xs leading-relaxed" style={{ color: "var(--text-primary)" }}>
          {report.summary}
        </p>
      </div>

      <div className="mt-3 space-y-2">
        {report.signals.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {report.signals.slice(0, 3).map((sig, i) => (
              <span
                key={i}
                className="rounded px-2 py-0.5 text-[11px]"
                style={{
                  backgroundColor: "var(--bg-surface)",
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
                className="rounded px-2 py-0.5 text-[11px]"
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
    </article>
  );
}

export default function AgentsTab({
  symbol,
  result,
  recentRuns,
  error,
  analyzing,
  enabledAgents,
  onToggleAgent,
  onRunDeepAnalysis,
}: {
  symbol: string;
  result: MultiAgentAnalysisResponse | null;
  recentRuns: AgentRunSummary[];
  error: string | null;
  analyzing: boolean;
  enabledAgents: string[];
  onToggleAgent: (id: string) => void;
  onRunDeepAnalysis: () => void;
}) {
  if (error) {
    return (
      <section className="tr-surface p-6">
        <div
          className="rounded-lg border p-4 text-sm"
          style={{
            borderColor: "var(--negative)",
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
        <h2 className="font-editorial text-xl font-semibold">
          Multi-Agent Committee for {symbol}
        </h2>
        <p className="mx-auto mt-2 max-w-lg text-sm" style={{ color: "var(--text-secondary)" }}>
          Select which specialist agents participate in the committee below, then run{" "}
          <strong>Analyze with AI</strong> to inspect the live RAG retrieval pipeline and individual agent votes.
        </p>

        <div className="mx-auto mt-5 grid max-w-3xl gap-2 sm:grid-cols-5">
          {TOGGLEABLE_AGENTS.map((ag) => {
            const on = enabledAgents.includes(ag.id);
            return (
              <button
                key={ag.id}
                type="button"
                onClick={() => onToggleAgent(ag.id)}
                className="rounded-lg border p-3 text-left transition"
                style={{
                  backgroundColor: on ? "var(--accent-soft)" : "var(--bg-elevated)",
                  borderColor: on ? "var(--accent)" : "var(--border-subtle)",
                  opacity: on ? 1 : 0.6,
                }}
              >
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className={on ? "" : "line-through"}>{ag.label}</span>
                  <span style={{ color: on ? "var(--accent)" : "var(--text-muted)" }}>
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

        <button
          type="button"
          onClick={onRunDeepAnalysis}
          disabled={analyzing}
          className="tr-btn-primary mt-6 px-5 py-2 text-xs"
        >
          {analyzing ? "Running Committee…" : "Analyze with AI"}
        </button>

        {recentRuns.length > 0 && (
          <div
            className="mt-6 flex flex-wrap justify-center gap-4 border-t pt-4 text-xs"
            style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
          >
            {recentRuns.map((run) => (
              <span key={run.run_id}>
                Previous ({run.horizon}):{" "}
                <strong style={{ color: "var(--text-primary)" }}>
                  {run.decision_after_risk}
                </strong>{" "}
                · {Math.round(run.decision_confidence * 100)}%
              </span>
            ))}
          </div>
        )}
      </section>
    );
  }

  const visibleReports = [
    ...result.agent_reports.filter(
      (rep) =>
        rep.agent !== "MarketDataAgent" &&
        rep.agent !== "PortfolioManagerAgent",
    ),
    result.advisory_risk_report,
  ];

  const bullCount = visibleReports.filter((r) => r.direction.toUpperCase() === "BULLISH").length;
  const bearCount = visibleReports.filter((r) => r.direction.toUpperCase() === "BEARISH").length;
  const neutCount = visibleReports.length - bullCount - bearCount;
  const decSt = dirStyle(result.decision.action);

  return (
    <section className="tr-surface p-6 space-y-6 tr-fade-in">
      {/* Header + Agent Toggles */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="font-editorial text-xl font-semibold">AI Agents &amp; Pipeline</h2>
          <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
            Toggle agents on/off to customize your next committee run ·{" "}
            <span style={{ color: "var(--positive-ink)" }}>{bullCount} Bullish</span> ·{" "}
            <span>{neutCount} Neutral</span> ·{" "}
            <span style={{ color: "var(--negative-ink)" }}>{bearCount} Bearish</span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {TOGGLEABLE_AGENTS.map((ag) => {
            const on = enabledAgents.includes(ag.id);
            return (
              <button
                key={ag.id}
                type="button"
                title={ag.desc}
                onClick={() => onToggleAgent(ag.id)}
                className={`rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                  on ? "" : "line-through opacity-60"
                }`}
                style={{
                  backgroundColor: on ? "var(--accent-soft)" : "var(--bg-elevated)",
                  borderColor: on ? "var(--accent)" : "var(--border-subtle)",
                  color: on ? "var(--text-primary)" : "var(--text-muted)",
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
            {analyzing ? "Running…" : "Re-run"}
          </button>
        </div>
      </div>

      {/* RAG Pipeline Stepper */}
      {result.rag_trace && result.rag_trace.stages.length > 0 && (
        <div className="border-y py-4" style={{ borderColor: "var(--border-subtle)" }}>
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs" style={{ color: "var(--text-secondary)" }}>
            <span className="font-semibold">RAG Pipeline Execution</span>
            <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
              {result.rag_trace.providers_used.join(" · ")}
            </span>
          </div>
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {result.rag_trace.stages.map((st, idx) => (
              <div
                key={`${st.stage}-${idx}`}
                className="rounded-lg border p-3"
                style={{
                  backgroundColor: "var(--bg-elevated)",
                  borderColor: "var(--border-subtle)",
                }}
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold">
                    {idx + 1}. {st.stage}
                  </span>
                  <span
                    className="font-mono text-xs font-semibold tr-tabular"
                    style={{
                      color: st.status === "DONE" ? "var(--positive-ink)" : "var(--caution-ink)",
                    }}
                  >
                    {st.count}
                  </span>
                </div>
                <p className="mt-1 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                  {st.detail}
                </p>
                {st.latency_ms > 0 && (
                  <p className="mt-1 font-mono text-[10px]" style={{ color: "var(--text-muted)" }}>
                    {Math.round(st.latency_ms)} ms
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Decision, Risk Guard, Coordinator */}
      <div
        className="grid gap-6 border-b pb-5 md:grid-cols-3"
        style={{ borderColor: "var(--border-subtle)" }}
      >
        <div>
          <div className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
            Decision Engine
          </div>
          <div className="mt-1.5 flex items-center gap-2">
            <span
              className="rounded px-2.5 py-0.5 text-xs font-bold"
              style={{ backgroundColor: decSt.bg, color: decSt.fg }}
            >
              {result.decision.action}
            </span>
            <span className="font-mono text-sm tr-tabular">
              Score {result.decision.score >= 0 ? "+" : ""}
              {result.decision.score.toFixed(2)}
            </span>
          </div>
        </div>

        <div>
          <div className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
            Risk Engine Guard
          </div>
          <div className="mt-1.5 flex items-center gap-2">
            <span
              className="rounded px-2.5 py-0.5 text-xs font-bold"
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
              className="font-mono text-xs tr-tabular"
              style={{ color: "var(--text-secondary)" }}
            >
              Max {(result.risk_validation.recommended_position_pct * 100).toFixed(1)}%
            </span>
          </div>
        </div>

        <div>
          <div className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
            Coordinator Synthesis
          </div>
          <p className="mt-1.5 text-sm leading-relaxed">
            {result.coordinator_report.summary}
          </p>
        </div>
      </div>

      {/* Specialist Cards Grid */}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {visibleReports.map((rep) => (
          <AgentCard key={rep.agent} report={rep} />
        ))}
      </div>
    </section>
  );
}

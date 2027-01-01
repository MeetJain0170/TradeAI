"use client";

import type { MultiAgentAnalysisResponse, PipelineNodeEvent } from "@/lib/api";

type FlowNodeStatus = "idle" | "running" | "done" | "fallback" | "error";

type FlowNode = {
  id: string;
  label: string;
  sublabel: string;
  status: FlowNodeStatus;
  direction?: string;
  latencyMs?: number;
  health?: number;
  inspectKey?: string;
};

const SPECIALIST_META: { id: string; label: string; sublabel: string }[] = [
  { id: "TechnicalAnalysisAgent", label: "Technicals", sublabel: "6-Pillar Structure" },
  { id: "ChartPatternAgent", label: "Chartist", sublabel: "Patterns & Traps" },
  { id: "FundamentalAnalysisAgent", label: "Fundamentals", sublabel: "Piotroski & ROIC" },
  { id: "NewsAnalysisAgent", label: "News & Filings", sublabel: "10Y Event Arc" },
  { id: "ForecastAgent", label: "Forecast 4/4", sublabel: "P10/P50/P90 Cone" },
  { id: "MacroAnalysisAgent", label: "Macro & Sector", sublabel: "Dalio & RRG" },
  { id: "CompetitorBenchmarkAgent", label: "Competitors", sublabel: "Peer Standing" },
  { id: "BacktestValidationAgent", label: "Backtester + DSR", sublabel: "15 Presets + Guard" },
  { id: "QuantHedgeFundAgent", label: "Hedge Fund Quant", sublabel: "Markov & 5-Pod" },
];

function fmtMs(ms?: number): string {
  if (ms == null || Number.isNaN(ms)) return "";
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  if (ms < 1) return `${ms.toFixed(1)}ms`;
  return `${Math.round(ms)}ms`;
}

function edgeColor(status: FlowNodeStatus, direction?: string): string {
  if (status === "running") return "var(--accent-primary)";
  if (status === "error") return "var(--bearish)";
  if (status === "fallback") return "var(--caution)";
  const d = (direction || "").toUpperCase();
  if (d === "BULLISH") return "var(--bullish)";
  if (d === "BEARISH") return "var(--bearish)";
  if (status === "done") return "var(--accent-primary)";
  return "var(--border-strong)";
}

function badgeColor(direction?: string, status?: FlowNodeStatus): { bg: string; fg: string } {
  if (status === "running") return { bg: "var(--accent-soft)", fg: "var(--accent-primary)" };
  if (status === "error") return { bg: "var(--negative-soft)", fg: "var(--negative-ink)" };
  if (status === "fallback") return { bg: "var(--caution-soft)", fg: "var(--caution-ink)" };
  const d = (direction || "").toUpperCase();
  if (d === "BULLISH" || d === "BUY" || d === "BULL_PREVAILS") {
    return { bg: "var(--positive-soft)", fg: "var(--positive-ink)" };
  }
  if (d === "BEARISH" || d === "SELL" || d === "BEAR_PREVAILS") {
    return { bg: "var(--negative-soft)", fg: "var(--negative-ink)" };
  }
  return { bg: "var(--glass-tile)", fg: "var(--text-secondary)" };
}

function NodeCard({
  node,
  selected,
  onClick,
}: {
  node: FlowNode;
  selected?: boolean;
  onClick?: () => void;
}) {
  const bc = badgeColor(node.direction, node.status);
  const borderCol =
    selected
      ? "var(--accent-primary)"
      : node.status === "running"
        ? "var(--accent-primary)"
        : node.status === "error"
          ? "var(--bearish)"
          : node.status === "fallback"
            ? "var(--caution)"
            : "var(--glass-border)";

  return (
    <button
      type="button"
      onClick={onClick}
      className="tr-press relative flex w-full flex-col rounded-xl border px-3 py-2 text-left transition-all"
      style={{
        backgroundColor: "var(--bg-elevated)",
        borderColor: borderCol,
        boxShadow:
          node.status === "running"
            ? "0 0 18px -4px rgba(212, 175, 55, 0.55)"
            : selected
              ? "0 0 14px -4px rgba(212, 175, 55, 0.35)"
              : "none",
      }}
    >
      <div className="flex w-full items-center justify-between gap-2">
        <span className="truncate text-[12px] font-semibold" style={{ color: "var(--text-primary)" }}>
          {node.label}
        </span>
        {node.status === "running" ? (
          <span className="inline-block h-2 w-2 shrink-0 animate-pulse rounded-full" style={{ backgroundColor: "var(--accent-primary)" }} />
        ) : node.latencyMs != null ? (
          <span className="shrink-0 font-mono text-[10px] tr-tabular" style={{ color: "var(--text-muted)" }}>
            {fmtMs(node.latencyMs)}
          </span>
        ) : null}
      </div>
      <div className="mt-1 flex w-full items-center justify-between gap-1.5">
        <span className="truncate text-[10.5px]" style={{ color: "var(--text-muted)" }}>
          {node.sublabel}
        </span>
        <span
          className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[9.5px] font-bold"
          style={{ backgroundColor: bc.bg, color: bc.fg }}
        >
          {node.status === "running"
            ? "RUNNING"
            : node.health != null
              ? `H:${Math.round(node.health)}`
              : node.direction
                ? node.direction.replace(/_/g, " ").slice(0, 9)
                : node.status === "done"
                  ? "OK"
                  : "WAIT"}
        </span>
      </div>
    </button>
  );
}

/**
 * Interactive "Flowy Currents" DAG Execution Flowchart (LangGraph Studio / Dify style).
 * Visualizes Context Hub -> 9 Parallel Specialists -> Fact Cancellation -> Bull/Bear ->
 * Presiding Judge -> Meta-Evaluator Supervisor -> Decision & X/100 Conviction.
 */
export default function PipelineFlowCanvas({
  result,
  analyzing,
  progressPct,
  liveNodeEvents,
  selectedAgent,
  onSelectAgent,
}: {
  result: MultiAgentAnalysisResponse | null;
  analyzing: boolean;
  progressPct: number;
  liveNodeEvents?: Record<string, PipelineNodeEvent>;
  selectedAgent?: string | null;
  onSelectAgent?: (agentName: string) => void;
}) {
  const repByName = new Map((result?.agent_reports ?? []).map((r) => [r.agent, r]));
  const healthByName = new Map((result?.system_health?.agents ?? []).map((a) => [a.agent, a]));
  const timings = result?.timings_ms ?? {};
  const debate = result?.debate_result;
  const sysHealth = result?.system_health;

  const ctxEv = liveNodeEvents?.context_hub;
  const isContextRunning = ctxEv ? ctxEv.status === "running" : analyzing && progressPct < 35;
  const isSpecRunning = analyzing && progressPct >= 35 && progressPct < 82;
  const isCourtRunning = analyzing && progressPct >= 82 && progressPct < 96;

  const contextNode: FlowNode = {
    id: "context_hub",
    label: "Data & Evidence Hub",
    sublabel:
      ctxEv?.detail ||
      (result ? `${result.evidence?.length ?? 0} docs · Qdrant RAG` : "OHLCV, KPIs & 10Y News"),
    status: ctxEv ? (ctxEv.status === "queued" ? "idle" : ctxEv.status) : isContextRunning ? "running" : result ? "done" : "idle",
    latencyMs: ctxEv?.elapsed_ms ?? timings.fetch_context,
    direction: ctxEv?.status === "done" || result ? "OK" : undefined,
  };

  const specialistNodes: FlowNode[] = SPECIALIST_META.map((meta) => {
    const rep = repByName.get(meta.id);
    const agH = healthByName.get(meta.id);
    const ev = analyzing ? liveNodeEvents?.[meta.id] : undefined;
    const st: FlowNodeStatus = ev
      ? ev.status === "queued"
        ? "idle"
        : ev.status
      : isSpecRunning
        ? "running"
        : !rep
          ? "idle"
          : rep.direction === "UNAVAILABLE" && rep.error
            ? "error"
            : rep.mode === "FALLBACK"
              ? "fallback"
              : "done";
    return {
      id: meta.id,
      label: meta.label,
      sublabel: meta.sublabel,
      status: st,
      direction: ev?.direction ?? rep?.direction,
      latencyMs: ev?.elapsed_ms ?? rep?.latency_ms,
      health: ev ? undefined : agH?.health_score,
      inspectKey: meta.id,
    };
  });

  const cancelledCount = debate?.cancelled_facts?.length ?? 0;
  const factCancelNode: FlowNode = {
    id: "fact_cancellation",
    label: "Fact Cancellation",
    sublabel:
      cancelledCount > 0
        ? `${cancelledCount} reversed · Toll -${Math.round((debate?.credibility_toll ?? 0) * 100)}pt`
        : "Temporal Contradiction Check",
    status: isCourtRunning ? "running" : debate ? "done" : "idle",
    direction: cancelledCount > 0 ? "BEARISH" : debate ? "OK" : undefined,
  };

  const bullNode: FlowNode = {
    id: "bull_advocate",
    label: "Bull Advocate",
    sublabel: debate ? `${debate.bull_claims.length} grounded claims` : "Upside Thesis Builder",
    status: isCourtRunning ? "running" : debate ? "done" : "idle",
    direction: debate ? "BULLISH" : undefined,
    latencyMs: debate?.latency_ms,
  };

  const bearNode: FlowNode = {
    id: "bear_redteam",
    label: "Bear Red-Team",
    sublabel: debate ? `${debate.bear_claims.length} risk attacks` : "Downside & Trap Audit",
    status: isCourtRunning ? "running" : debate ? "done" : "idle",
    direction: debate ? "BEARISH" : undefined,
  };

  const judgeNode: FlowNode = {
    id: "presiding_judge",
    label: "Presiding Judge",
    sublabel: debate ? `4-Axis Rubric · ${debate.size_multiplier}x` : "Symmetric Adjudicator",
    status: isCourtRunning ? "running" : debate ? "done" : "idle",
    direction: debate?.verdict,
  };

  const supervisorNode: FlowNode = {
    id: "supervisor",
    label: "Meta-Evaluator",
    sublabel: sysHealth
      ? `${sysHealth.monitored_agents - sysHealth.crashed_agents}/${sysHealth.monitored_agents} active`
      : "Health & Circuit Breakers",
    status: isCourtRunning ? "running" : sysHealth ? "done" : "idle",
    health: sysHealth?.system_health_score,
  };

  const decisionNode: FlowNode = {
    id: "decision_conviction",
    label: "Decision & X/100",
    sublabel: result?.conviction
      ? `Conviction ${result.conviction.score_0_100}/100 (${result.conviction.grade})`
      : "Regime-Weighted Verdict",
    status: result ? "done" : isCourtRunning ? "running" : "idle",
    direction: result?.decision?.action,
    latencyMs: timings.decision_and_risk,
  };

  // Flowy SVG Bezier connector helper
  const Connector = ({
    active,
    color,
  }: {
    active: boolean;
    color: string;
  }) => (
    <div className="hidden lg:flex w-8 shrink-0 items-center justify-center self-stretch">
      <svg className="h-full w-8 overflow-visible" viewBox="0 0 32 100" preserveAspectRatio="none" aria-hidden="true">
        <path
          d="M 0 50 C 16 50, 16 50, 32 50"
          fill="none"
          stroke={color}
          strokeWidth={active ? 3 : 1.75}
          strokeOpacity={active ? 0.35 : 0.45}
        />
        <path
          d="M 0 50 C 16 50, 16 50, 32 50"
          fill="none"
          stroke={color}
          strokeWidth={active ? 2.25 : 1.5}
          strokeDasharray={active ? "6 6" : "none"}
          className={active ? "tr-flow-current" : ""}
        />
      </svg>
    </div>
  );

  return (
    <div className="tr-glass-tile p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${analyzing ? "animate-pulse" : ""}`}
            style={{ backgroundColor: analyzing ? "var(--accent-primary)" : "var(--bullish)" }}
          />
          <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
            Live Pipeline Flow · Parallel DAG Execution
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-3 font-mono text-[10.5px]" style={{ color: "var(--text-muted)" }}>
          {timings.fetch_context != null && <span>Data {fmtMs(timings.fetch_context)}</span>}
          {timings.run_specialists != null && <span>9 Agents {fmtMs(timings.run_specialists)}</span>}
          {debate?.latency_ms != null && <span>Courtroom {fmtMs(debate.latency_ms)}</span>}
          {timings.total != null && (
            <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
              Total {fmtMs(timings.total)}
            </span>
          )}
        </div>
      </div>

      {/* Responsive 4-Stage Flowy DAG */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:gap-0">
        {/* Stage 0: Context & Evidence Hub */}
        <div className="lg:w-[155px] shrink-0 space-y-1.5">
          <div className="font-mono text-[9.5px] uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
            Stage 0 · Context
          </div>
          <NodeCard node={contextNode} />
        </div>

        <Connector
          active={isContextRunning || isSpecRunning}
          color={edgeColor(contextNode.status, contextNode.direction)}
        />

        {/* Stage 1: 9 Parallel Specialists */}
        <div className="flex-1 min-w-0 space-y-1.5">
          <div className="flex items-center justify-between font-mono text-[9.5px] uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
            <span>Stage 1 · 9 Specialists (Parallel Fan-Out)</span>
            <span>Click any node to inspect</span>
          </div>
          <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2 xl:grid-cols-3">
            {specialistNodes.map((sn) => (
              <NodeCard
                key={sn.id}
                node={sn}
                selected={selectedAgent === sn.id}
                onClick={() => sn.inspectKey && onSelectAgent?.(sn.inspectKey)}
              />
            ))}
          </div>
        </div>

        <Connector
          active={isSpecRunning || isCourtRunning}
          color={edgeColor(factCancelNode.status, factCancelNode.direction)}
        />

        {/* Stage 2: Always-On Adversarial Courtroom */}
        <div className="lg:w-[190px] shrink-0 space-y-1.5">
          <div className="font-mono text-[9.5px] uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
            Stage 2 · Courtroom
          </div>
          <div className="space-y-1.5">
            <NodeCard node={factCancelNode} />
            <div className="grid grid-cols-2 gap-1.5 lg:grid-cols-1">
              <NodeCard node={bullNode} />
              <NodeCard node={bearNode} />
            </div>
            <NodeCard node={judgeNode} />
          </div>
        </div>

        <Connector
          active={isCourtRunning}
          color={edgeColor(judgeNode.status, judgeNode.direction)}
        />

        {/* Stage 3: Governance & Unified Verdict */}
        <div className="lg:w-[165px] shrink-0 space-y-1.5">
          <div className="font-mono text-[9.5px] uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
            Stage 3 · Verdict
          </div>
          <div className="space-y-1.5">
            <NodeCard node={supervisorNode} />
            <NodeCard node={decisionNode} />
          </div>
        </div>
      </div>
    </div>
  );
}

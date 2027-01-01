"use client";

import { useEffect, useState } from "react";
import {
  fetchMarkovRegime,
  fetchQuantTearsheet,
  fetchRegimeWalkForward,
  fetchTradePlan,
  type ConvictionSummary,
  type HorizonRecommendation,
  type MarkovRegimeResponse,
  type MultiAgentAnalysisResponse,
  type QuantTearsheetResponse,
  type QuickBriefResponse,
  type RegimeSnapshot,
  type TradeHorizon,
  type TradePlan,
} from "@/lib/api";

import type { UIMode } from "@/lib/uiMode";
import Glass3DCard from "@/components/Glass3DCard";
import ResearchDrawer from "@/components/ResearchDrawer";

function ConvictionRing({ score, grade }: { score: number; grade: string }) {
  const clamped = Math.max(0, Math.min(100, score));
  const r = 19;
  const circ = 2 * Math.PI * r;
  const dashOffset = circ - (clamped / 100) * circ;
  const strokeColor =
    clamped >= 68 ? "var(--bullish)" : clamped >= 45 ? "var(--accent-primary)" : "var(--bearish)";

  return (
    <div className="relative flex h-11 w-11 shrink-0 items-center justify-center">
      <svg className="h-11 w-11 -rotate-90" viewBox="0 0 46 46" aria-hidden="true">
        <circle
          cx="23"
          cy="23"
          r={r}
          fill="none"
          stroke="var(--glass-border)"
          strokeWidth="3.25"
        />
        <circle
          cx="23"
          cy="23"
          r={r}
          fill="none"
          stroke={strokeColor}
          strokeWidth="3.25"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={dashOffset}
          style={{ transition: "stroke-dashoffset 600ms cubic-bezier(0.16, 1, 0.3, 1)" }}
        />
      </svg>
      <span
        className="absolute font-mono text-[13.5px] font-bold leading-none tracking-tight"
        style={{ color: "var(--text-primary)" }}
      >
        {grade}
      </span>
    </div>
  );
}

const CHANNEL_LABELS: Record<string, string> = {
  technical: "Technicals",
  chartpattern: "Chart Patterns",
  fundamental: "Fundamentals",
  news: "News & Filings",
  forecast: "Price Outlook",
  macro: "Sector & Macro",
  competitor: "Competitor Standing",
  competitorbenchmark: "Competitor Standing",
  backtest: "Strategy Backtest",
  quanthedgefund: "Hedge Fund Quant (Markov & 5-Pod)",
};

function channelLabel(agentName: string): string {
  const key = agentName
    .replace(/Agent$/i, "")
    .replace(/(Analysis|Validation|Benchmark)$/i, "")
    .toLowerCase();
  return CHANNEL_LABELS[key] ?? agentName.replace(/Agent$/i, "");
}

const HORIZON_TABS: { key: TradeHorizon; label: string }[] = [
  { key: "intraday", label: "Intraday" },
  { key: "swing", label: "1–4 Weeks" },
  { key: "positional", label: "1–6 Months" },
  { key: "long_term", label: "6–12+ Months" },
];

function stripEmDashes(text: string | null | undefined): string {
  if (!text) return "";
  return text.replace(/\s*\u2014\s*/g, " - ").replace(/\u2014/g, "-").trim();
}

function formatReadableAgentSummary(
  agentName: string,
  rawSummary: string,
  uiMode: UIMode,
): { lead: string; detail: string } {
  let text = stripEmDashes(rawSummary);

  if (uiMode === "consumer") {
    // Strip robotic bracket tags & internal score suffixes for clean investor reading
    text = text
      .replace(/\s*\((?:neutral|bullish|bearish)\s+fundamental\s+score[^)]*\)/gi, "")
      .replace(/\s*\[LOW agreement\]/gi, " (models show mixed agreement, so size cautiously)")
      .replace(/\s*\[MODERATE agreement\]/gi, " (moderate agreement across forecast models)")
      .replace(/\s*\[HIGH agreement\]/gi, " (strong agreement across forecast models)")
      .replace(/\s*Playbook\s*\([^)]+\(?[^)]*\)?\):\s*/gi, " Setup pattern: ")
      .replace(/\bADX\(14\)\s+at\s+([\d.]+)/gi, "Trend strength (ADX $1)")
      .replace(/\bOOS Sharpe\b/g, "out-of-sample Sharpe")
      .replace(/\bMax DD\b/g, "max drawdown")
      .replace(/\bCarver forecast\s+[+-]?[\d.]+\/20,\s*/gi, "")
      .replace(/\s*\(\s*\)/g, "")
      .replace(/\s{2,}/g, " ")
      .trim();
  }

  // Split into a crisp boldable lead sentence + readable supporting detail
  const match = text.match(/^(.+?[.!?])(?:\s+(.*))?$/);
  if (match && match[2] && match[2].trim().length > 0) {
    return { lead: match[1].trim(), detail: match[2].trim() };
  }
  return { lead: text, detail: "" };
}

function fmtMoney(value: number | null | undefined, currency: string): string {
  if (value == null || Number.isNaN(value)) return "-";
  return `${currency}${value.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function PriceLadderBar({
  stop,
  current,
  entryZone,
  target1,
  target2,
  cur,
  pricingBasis,
}: {
  stop: number | null;
  current: number | null;
  entryZone: number[];
  target1: number | null;
  target2: number | null;
  cur: string;
  pricingBasis?: string;
}) {
  if (stop == null || current == null || target1 == null) return null;
  const high = Math.max(stop, current, target1, target2 ?? target1);
  const low = Math.min(stop, current, target1) * 0.99;
  const span = Math.max(1e-6, high * 1.01 - low);
  const pos = (v: number) => Math.max(3, Math.min(97, ((v - low) / span) * 100));

  const slPct = pos(stop);
  const nowPct = pos(current);
  const t1Pct = pos(target1);
  const t2Pct = target2 != null ? pos(target2) : null;
  const entryLowPct = entryZone.length >= 2 ? pos(entryZone[0]) : Math.max(slPct + 4, nowPct - 3);
  const entryHighPct = entryZone.length >= 2 ? pos(entryZone[1]) : Math.min(t1Pct - 4, nowPct + 3);
  const entryLeft = Math.min(entryLowPct, entryHighPct);
  const entryWidth = Math.max(3.5, Math.abs(entryHighPct - entryLowPct));

  return (
    <div className="border-t pt-5" style={{ borderColor: "var(--glass-border)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="tr-micro-label">Price Ladder</span>
        <div className="flex flex-wrap items-center gap-3 text-[11px]" style={{ color: "var(--text-secondary)" }}>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--bearish)" }} />
            Stop-Loss
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--accent-primary)" }} />
            Entry Zone
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: "var(--bullish)" }} />
            Target Runway
          </span>
        </div>
      </div>

      {/* 8px-tall continuous segmented track with dots centered strictly on the bar */}
      <div
        className="relative mt-11 mb-10 h-2 w-full rounded-full"
        style={{ backgroundColor: "var(--glass-tile)" }}
      >
        {/* Crimson SL danger zone (left edge -> SL) */}
        <div
          className="absolute inset-y-0 left-0 rounded-l-full"
          style={{
            width: `${Math.max(4, slPct)}%`,
            background: "linear-gradient(90deg, rgba(244,63,94,0.8), rgba(244,63,94,0.3))",
          }}
        />
        {/* Glowing Cyan Entry band */}
        <div
          className="absolute inset-y-0 rounded-full"
          style={{
            left: `${entryLeft}%`,
            width: `${entryWidth}%`,
            backgroundColor: "var(--accent-primary)",
            boxShadow: "var(--accent-glow)",
          }}
        />
        {/* Emerald Target runway (Entry/Now -> T2) */}
        <div
          className="absolute inset-y-0 rounded-r-full"
          style={{
            left: `${Math.min(t1Pct, entryLeft + entryWidth)}%`,
            width: `${Math.max(4, (t2Pct ?? 97) - Math.min(t1Pct, entryLeft + entryWidth))}%`,
            background: "linear-gradient(90deg, rgba(16,185,129,0.28), rgba(16,185,129,0.85))",
          }}
        />

        {/* SL Dot (centered on rail) + Label below */}
        <div
          className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
          style={{ left: `${slPct}%` }}
        >
          <div
            className="h-3.5 w-3.5 rounded-full border-2"
            style={{ backgroundColor: "var(--bearish)", borderColor: "var(--bg-canvas)" }}
          />
          <div
            className="absolute top-full left-1/2 mt-2 -translate-x-1/2 whitespace-nowrap font-mono text-xs font-semibold tr-tabular"
            style={{ color: "var(--negative-ink)" }}
          >
            SL {fmtMoney(stop, cur)}
          </div>
        </div>

        {/* Now Vertical Tick (centered on rail) + Pill above */}
        <div
          className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
          style={{ left: `${nowPct}%` }}
        >
          <div
            className="h-4 w-1 rounded-full"
            style={{
              backgroundColor: "var(--text-primary)",
              boxShadow: "0 0 10px rgba(248, 250, 252, 0.7)",
            }}
          />
          <div
            className="absolute bottom-full left-1/2 mb-2 -translate-x-1/2 whitespace-nowrap rounded-md border px-2 py-0.5 font-mono text-xs font-semibold tr-tabular backdrop-blur-md"
            style={{
              backgroundColor: "var(--glass-bg)",
              borderColor: "var(--glass-highlight)",
              color: "var(--text-primary)",
            }}
          >
            Now {fmtMoney(current, cur)}
          </div>
        </div>

        {/* T1 Dot (centered on rail) + Label below */}
        <div
          className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
          style={{ left: `${t1Pct}%` }}
        >
          <div
            className="h-3.5 w-3.5 rounded-full border-2"
            style={{ backgroundColor: "var(--bullish)", borderColor: "var(--bg-canvas)" }}
          />
          <div
            className="absolute top-full left-1/2 mt-2 -translate-x-1/2 whitespace-nowrap font-mono text-xs font-semibold tr-tabular"
            style={{ color: "var(--positive-ink)" }}
          >
            T1 {fmtMoney(target1, cur)}
          </div>
        </div>

        {/* T2 Dot (centered on rail) + Label above */}
        {target2 != null && t2Pct != null && (
          <div
            className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
            style={{ left: `${t2Pct}%` }}
          >
            <div
              className="h-3.5 w-3.5 rounded-full border-2"
              style={{ backgroundColor: "var(--accent-primary)", borderColor: "var(--bg-canvas)" }}
            />
            <div
              className="absolute bottom-full left-1/2 mb-2 -translate-x-1/2 whitespace-nowrap font-mono text-xs font-semibold tr-tabular"
              style={{ color: "var(--accent-primary)" }}
            >
              T2 {fmtMoney(target2, cur)}
            </div>
          </div>
        )}
      </div>

      {pricingBasis && (
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          {pricingBasis}
        </p>
      )}
    </div>
  );
}

function buildExecutiveThesis(
  symbol: string,
  action: string,
  agentResult: MultiAgentAnalysisResponse | null,
  rec: HorizonRecommendation,
): { title: string; bullPoints: string[]; watchPoints: string[] } {
  const bullPoints: string[] = [];
  const watchPoints: string[] = [];
  const reports = agentResult?.agent_reports ?? [];
  const byName = (sub: string) =>
    reports.find((r) => r.agent.toLowerCase().includes(sub));

  const fund = byName("fundamental");
  const quant = byName("quanthedgefund");
  const comp = byName("competitor");
  const macro = byName("macro");
  const bt = byName("backtest");
  const tech = byName("technical");

  if (quant && quant.direction !== "UNAVAILABLE") {
    bullPoints.push(quant.summary);
  }
  if (fund?.summary && !fund.summary.toLowerCase().includes("unavailable")) {
    const clean = fund.summary.replace(/\s*\(neutral fundamental score[^)]*\)/i, "").trim();
    bullPoints.push(clean);
  }
  if (comp && comp.direction !== "UNAVAILABLE" && !comp.summary.toLowerCase().includes("limited")) {
    bullPoints.push(comp.summary);
  }
  if (bt && bt.direction === "BULLISH") {
    bullPoints.push(bt.summary.split(".")[0] + ".");
  }
  if (tech && tech.direction === "BULLISH" && bullPoints.length < 4) {
    bullPoints.push(tech.summary);
  }
  if (macro && macro.direction === "BULLISH" && bullPoints.length < 4) {
    bullPoints.push(macro.summary.split(".").slice(0, 2).join(".") + ".");
  }

  const isWarningReason = (text: string) =>
    /(weak evidence|no verified news|filing evidence was available|unavailable|insufficient|limited data|no primary filing)/i.test(text);

  if (bullPoints.length === 0) {
    for (const r of rec.simple_reasons) {
      if (isWarningReason(r)) {
        if (watchPoints.length < 4 && !watchPoints.includes(r)) watchPoints.push(r);
      } else {
        bullPoints.push(r);
      }
    }
  }

  for (const w of rec.what_changes_our_mind.slice(0, 2)) {
    watchPoints.push(w);
  }
  for (const r of agentResult?.advisory_risk_report?.risks ?? []) {
    if (!r.toLowerCase().includes("evidence gate") && watchPoints.length < 3) {
      watchPoints.push(r);
    }
  }

  const bullishAgents = reports.filter((r) => r.direction === "BULLISH").length;
  const totalAgents = reports.filter(
    (r) => r.direction !== "UNAVAILABLE" && !r.agent.toLowerCase().includes("marketdata"),
  ).length;
  const title =
    action === "BUY"
      ? `Why Consider ${symbol}${totalAgents > 0 ? ` (${bullishAgents}/${totalAgents} AI Analysts Bullish)` : ""}`
      : action === "SELL" || action === "AVOID"
        ? `Why Hold Off on ${symbol}`
        : `Key Case for ${symbol}${totalAgents > 0 ? ` (${bullishAgents}/${totalAgents} Bullish)` : ""}`;

  return {
    title,
    bullPoints: bullPoints.slice(0, 4),
    watchPoints: watchPoints.slice(0, 3),
  };
}

export default function TradePlanCard({
  uiMode = "consumer",
  symbol,
  externalPlan,
  conviction,
  agentResult = null,
  quickBrief = null,
  onOpenBacktester,
  onOpenNews,
  onOpenChart,
  onOpenCompare,
  onOpenPaperTrade,
}: {
  uiMode?: UIMode;
  symbol: string;
  externalPlan?: TradePlan | null;
  conviction?: ConvictionSummary | null;
  agentResult?: MultiAgentAnalysisResponse | null;
  quickBrief?: QuickBriefResponse | null;
  onOpenBacktester?: () => void;
  onOpenNews?: () => void;
  onOpenChart?: () => void;
  onOpenCompare?: () => void;
  onOpenPaperTrade?: () => void;
}) {
  const [plan, setPlan] = useState<TradePlan | null>(externalPlan ?? null);
  const [regime, setRegime] = useState<RegimeSnapshot | null>(null);
  const [markovOdds, setMarkovOdds] = useState<MarkovRegimeResponse | null>(null);
  const [quantSnap, setQuantSnap] = useState<QuantTearsheetResponse | null>(null);
  const [expandAllChannels, setExpandAllChannels] = useState(false);
  const [drawerAgentName, setDrawerAgentName] = useState<string | null>(null);
  const [simCapital, setSimCapital] = useState<number>(100000);
  const [activeHorizon, setActiveHorizon] = useState<TradeHorizon>("positional");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const isIndia = symbol.toUpperCase().endsWith(".NS") || symbol.toUpperCase().endsWith(".BO");
    setSimCapital(isIndia ? 100000 : 5000);
    setDrawerAgentName(null);
  }, [symbol]);

  useEffect(() => {
    const ctrl = new AbortController();
    setRegime(null);
    setMarkovOdds(null);
    setQuantSnap(null);
    setExpandAllChannels(false);
    Promise.allSettled([
      fetchRegimeWalkForward(symbol, "2y", ctrl.signal),
      fetchQuantTearsheet(symbol, "2y", 250000, ctrl.signal),
      fetchMarkovRegime(symbol, "3y", "vol_normalized", ctrl.signal),
    ]).then(([regRes, quantRes, mkRes]) => {
      if (ctrl.signal.aborted) return;
      if (regRes.status === "fulfilled") setRegime(regRes.value.current_regime);
      if (quantRes.status === "fulfilled") setQuantSnap(quantRes.value);
      if (mkRes.status === "fulfilled" && mkRes.value.available) setMarkovOdds(mkRes.value);
    });
    return () => ctrl.abort();
  }, [symbol]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (externalPlan && externalPlan.symbol === symbol.toUpperCase()) {
      setPlan(externalPlan);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    fetchTradePlan(symbol, controller.signal)
      .then(setPlan)
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : "Could not load trade plan.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [symbol, externalPlan]);

  const rec: HorizonRecommendation | undefined = plan?.horizons?.[activeHorizon];
  const cur = plan?.currency_symbol ?? "₹";

  const actionColors = (action: string) => {
    if (action === "BUY") return { bg: "var(--positive-soft)", fg: "var(--positive-ink)" };
    if (action === "SELL") return { bg: "var(--negative-soft)", fg: "var(--negative-ink)" };
    if (action === "AVOID") return { bg: "var(--caution-soft)", fg: "var(--caution-ink)" };
    return { bg: "var(--accent-soft)", fg: "var(--accent-primary)" };
  };

  return (
    <div className="space-y-4 tr-fade-in">
      {/* Row 1: Full-Width Actionable Trade Command Plan (clean 12-column rhythm, zero right-side void) */}
      <div>
        <Glass3DCard
          as="section"
          tilt={false}
          className="p-4 sm:p-7 space-y-5"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="tr-section-title">Trade Command Plan</h2>
              <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
                Rule-based action, ATR risk levels, and multi-agent conviction
              </p>
            </div>
            <div className="flex w-full min-w-0 flex-wrap items-center gap-2 sm:w-auto sm:gap-2.5">
              <div
                className="tr-no-scrollbar inline-flex max-w-full overflow-x-auto rounded-xl border p-0.5"
                style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
              >
                {HORIZON_TABS.map((tab) => (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => setActiveHorizon(tab.key)}
                    className="tr-press shrink-0 rounded-lg px-2.5 py-1.5 text-xs font-semibold sm:px-3"
                    style={{
                      backgroundColor: activeHorizon === tab.key ? "var(--accent-soft)" : "transparent",
                      color: activeHorizon === tab.key ? "var(--accent-primary)" : "var(--text-secondary)",
                    }}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              {onOpenPaperTrade && (
                <button
                  type="button"
                  onClick={onOpenPaperTrade}
                  className="tr-btn-secondary inline-flex shrink-0 items-center gap-1.5 px-3.5 py-2 text-xs font-semibold"
                  style={{ borderColor: "var(--accent-ring)", color: "var(--accent-primary)" }}
                >
                  <span>Trade</span>
                  <span aria-hidden="true">→</span>
                </button>
              )}
            </div>
          </div>

          {loading && !plan && (
            <div className="py-10 text-center text-[13.5px]" style={{ color: "var(--text-secondary)" }}>
              Computing multi-horizon trade plan for {symbol}…
            </div>
          )}

          {error && !plan && (
            <div
              className="rounded-xl border p-4 text-xs"
              style={{
                borderColor: "var(--bearish)",
                backgroundColor: "var(--negative-soft)",
                color: "var(--negative-ink)",
              }}
            >
              {error}
            </div>
          )}

          {plan && rec && (
            <div className="space-y-5">
              <div
                className="flex flex-wrap items-center justify-between gap-4 border-t pt-4"
                style={{ borderColor: "var(--glass-border)" }}
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-3">
                    <span
                      className="rounded-lg px-3.5 py-1.5 text-xs font-bold tracking-wide"
                      style={{
                        backgroundColor: actionColors(rec.action).bg,
                        color: actionColors(rec.action).fg,
                      }}
                    >
                      {rec.action}
                    </span>
                    {conviction && (
                      <div
                        className="inline-flex items-center gap-3 rounded-xl border px-3 py-1.5"
                        style={{
                          backgroundColor: "var(--glass-tile)",
                          borderColor: "var(--glass-border)",
                        }}
                      >
                        <ConvictionRing score={conviction.score_0_100} grade={conviction.grade} />
                        <div className="leading-tight">
                          <div className="tr-micro-label">Conviction</div>
                          <div className="mt-0.5 flex items-baseline gap-1.5">
                            <span className="font-mono text-sm font-bold tr-tabular" style={{ color: "var(--text-primary)" }}>
                              {conviction.score_0_100}
                              <span className="text-[11px] font-normal" style={{ color: "var(--text-muted)" }}>/100</span>
                            </span>
                            <span className="text-[11.5px] font-medium" style={{ color: "var(--text-secondary)" }}>
                              · {conviction.score_0_100 >= 70 ? "High" : conviction.score_0_100 >= 50 ? "Moderate" : "Cautious"}
                            </span>
                          </div>
                        </div>
                      </div>
                    )}
                    {uiMode === "dev" && (
                      <>
                        <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
                          {rec.confidence.calibrated_pct != null
                            ? `${Math.round(rec.confidence.calibrated_pct)}% historical hit rate`
                            : "Uncalibrated"}
                        </span>
                        <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
                          Evidence:{" "}
                          <strong style={{ color: "var(--text-primary)" }}>{plan.evidence_quality}</strong>
                        </span>
                      </>
                    )}
                  </div>

                  {uiMode === "dev" && conviction && (
                    <div className="flex flex-wrap gap-3.5 text-xs">
                      {conviction.pillars.map((p) => (
                        <span
                          key={p.pillar}
                          className="inline-flex items-center gap-1.5 font-medium"
                          style={{
                            color: p.aligned ? "var(--positive-ink)" : "var(--text-muted)",
                          }}
                        >
                          <span
                            className="h-2 w-2 rounded-full"
                            style={{
                              backgroundColor: p.aligned
                                ? "var(--bullish)"
                                : "var(--border-strong)",
                            }}
                          />
                          <span>{p.pillar}</span>
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                {uiMode === "dev" && (
                  <div className="text-xs" style={{ color: "var(--text-secondary)" }}>
                    Valid until <strong style={{ color: "var(--text-primary)" }}>{rec.valid_until}</strong>
                  </div>
                )}
              </div>

              {/* Impeccable Editorial "Worth Trading Into?" Verdict Card (synthesizes all 9 AI + Quant + Backtest channels) */}
              {agentResult && (() => {
                const activeReps = agentResult.agent_reports.filter(
                  (r) => r.direction !== "UNAVAILABLE" && !r.agent.toLowerCase().includes("marketdata"),
                );
                const bullCnt = activeReps.filter((r) => r.direction === "BULLISH").length;
                const bearCnt = activeReps.filter((r) => r.direction === "BEARISH").length;
                const neuCnt = activeReps.length - bullCnt - bearCnt;
                const verdictTitle =
                  rec.action === "BUY"
                    ? `Worth Trading Into: ${symbol}`
                    : rec.action === "SELL" || rec.action === "AVOID"
                      ? `Not Worth Trading Right Now: ${symbol}`
                      : `Wait for a Clearer Setup: ${symbol}`;
                const verdictAccent =
                  rec.action === "BUY"
                    ? "var(--bullish)"
                    : rec.action === "SELL" || rec.action === "AVOID"
                      ? "var(--bearish)"
                      : "var(--cautious)";
                const verdictSub =
                  rec.action === "BUY"
                    ? `${bullCnt} of ${activeReps.length} unified AI, Backtest & Hedge Fund Quant channels agree on upside momentum with defined downside risk.`
                    : rec.action === "SELL" || rec.action === "AVOID"
                      ? `Risk outweighs reward right now (${bearCnt} bearish vs ${bullCnt} bullish across AI, Backtest & Quant models). Protect capital.`
                      : `Signals are mixed (${bullCnt} bullish, ${neuCnt} neutral, ${bearCnt} bearish) - hold existing positions with stops, or wait for breakout confirmation.`;
                return (
                  <div
                    className="tr-glass-tile border-l-4 p-4 space-y-2.5"
                    style={{ borderLeftColor: verdictAccent }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="tr-micro-label" style={{ color: "var(--text-muted)" }}>
                          Unified AI · Backtest · Hedge Fund Quant Verdict
                        </div>
                        <h3 className="tr-type-editorial mt-1" style={{ color: "var(--text-primary)" }}>
                          {verdictTitle}
                        </h3>
                      </div>
                      <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold">
                        <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--positive-soft)", color: "var(--positive-ink)" }}>
                          {bullCnt} Bullish
                        </span>
                        <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--glass-bg)", color: "var(--text-secondary)" }}>
                          {neuCnt} Neutral
                        </span>
                        {bearCnt > 0 && (
                          <span className="rounded px-2 py-0.5" style={{ backgroundColor: "var(--negative-soft)", color: "var(--negative-ink)" }}>
                            {bearCnt} Bearish
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="text-[14px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {verdictSub}
                    </p>
                    {agentResult.decision?.regime_weighting_note && (
                      <div
                        className="flex flex-wrap items-center gap-2 rounded-lg px-3 py-2 text-[12.5px]"
                        style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-secondary)" }}
                      >
                        <span
                          className="shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-bold"
                          style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
                        >
                          {agentResult.decision.regime_weighting_mode || "ADAPTIVE"} WEIGHTS
                        </span>
                        <span>{stripEmDashes(agentResult.decision.regime_weighting_note)}</span>
                      </div>
                    )}
                  </div>
                );
              })()}

              <PriceLadderBar
                stop={rec.stop_loss}
                current={plan.current_price}
                entryZone={rec.entry_zone}
                target1={rec.target_1}
                target2={uiMode === "dev" ? rec.target_2 : null}
                cur={cur}
                pricingBasis={uiMode === "dev" ? rec.pricing_basis : undefined}
              />

              <div
                className={`grid gap-4 border-y py-4 ${
                  uiMode === "dev"
                    ? "grid-cols-2 sm:grid-cols-3 lg:grid-cols-6"
                    : "grid-cols-3"
                }`}
                style={{ borderColor: "var(--glass-border)" }}
              >
                {[
                  {
                    label: "Entry Zone",
                    val:
                      rec.entry_zone.length >= 2
                        ? `${fmtMoney(rec.entry_zone[0], cur)}–${fmtMoney(rec.entry_zone[1], cur)}`
                        : "-",
                    color: "var(--text-primary)",
                    consumer: true,
                  },
                  { label: "Safety Exit", val: fmtMoney(rec.stop_loss, cur), color: "var(--negative-ink)", consumer: true },
                  { label: "Target", val: fmtMoney(rec.target_1, cur), color: "var(--positive-ink)", consumer: true },
                  { label: "Target 2", val: fmtMoney(rec.target_2, cur), color: "var(--accent-primary)", consumer: false },
                  {
                    label: "Risk / Reward",
                    val: rec.risk_reward_ratio != null ? `${rec.risk_reward_ratio.toFixed(2)}x` : "-",
                    color: "var(--text-primary)",
                    consumer: false,
                  },
                  {
                    label: "Max Position",
                    val: rec.max_position_pct > 0 ? `${(rec.max_position_pct * 100).toFixed(1)}%` : "0% (Wait)",
                    color: "var(--text-primary)",
                    consumer: false,
                  },
                ]
                  .filter((item) => uiMode === "dev" || item.consumer)
                  .map((item) => (
                    <div key={item.label}>
                      <div className="tr-micro-label">{item.label}</div>
                      <div
                        className="mt-1 font-mono text-lg font-semibold tr-tabular"
                        style={{ color: item.color }}
                      >
                        {item.val}
                      </div>
                    </div>
                  ))}
              </div>

              {/* Interactive "What-If Capital" Simulator (real plan levels, zero fake data) */}
              {plan.current_price != null &&
                plan.current_price > 0 &&
                rec.stop_loss != null &&
                rec.target_1 != null && (() => {
                  const isIndia = cur === "₹";
                  const minCap = isIndia ? 25000 : 1000;
                  const maxCap = isIndia ? 1000000 : 50000;
                  const stepCap = isIndia ? 25000 : 1000;
                  const clampedCap = Math.max(minCap, Math.min(maxCap, simCapital));
                  const shares = Math.max(1, Math.floor(clampedCap / plan.current_price));
                  const actualDeployed = shares * plan.current_price;
                  const downside = shares * Math.max(0, plan.current_price - rec.stop_loss);
                  const upside = shares * Math.max(0, rec.target_1 - plan.current_price);
                  const upsidePct = actualDeployed > 0 ? (upside / actualDeployed) * 100 : 0;
                  const downsidePct = actualDeployed > 0 ? (downside / actualDeployed) * 100 : 0;

                  return (
                    <div className="tr-glass-tile p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                            Interactive Capital Simulator
                          </div>
                          <div className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                            Slide your hypothetical position size to preview real target gain vs. stop-loss risk
                          </div>
                        </div>
                        <div className="font-mono text-base font-bold tr-tabular" style={{ color: "var(--text-primary)" }}>
                          {cur}{clampedCap.toLocaleString("en-IN")}
                          <span className="ml-2 text-xs font-normal" style={{ color: "var(--text-muted)" }}>
                            ({shares} shares)
                          </span>
                        </div>
                      </div>

                      <input
                        type="range"
                        aria-label="Hypothetical investment amount"
                        min={minCap}
                        max={maxCap}
                        step={stepCap}
                        value={clampedCap}
                        onChange={(e) => setSimCapital(Number(e.target.value))}
                        className="tr-slider w-full"
                      />

                      <div className="grid grid-cols-3 gap-3 text-xs font-mono tr-tabular">
                        <div className="rounded-lg border px-3 py-2" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                          <div className="font-sans text-[10.5px]" style={{ color: "var(--text-muted)" }}>Deployed</div>
                          <div className="mt-0.5 font-semibold" style={{ color: "var(--text-primary)" }}>
                            {cur}{Math.round(actualDeployed).toLocaleString("en-IN")}
                          </div>
                        </div>
                        <div className="rounded-lg border px-3 py-2" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                          <div className="font-sans text-[10.5px]" style={{ color: "var(--negative-ink)" }}>Max Risk at SL</div>
                          <div className="mt-0.5 font-semibold" style={{ color: "var(--negative-ink)" }}>
                            -{cur}{Math.round(downside).toLocaleString("en-IN")} (-{downsidePct.toFixed(1)}%)
                          </div>
                        </div>
                        <div className="rounded-lg border px-3 py-2" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-canvas)" }}>
                          <div className="font-sans text-[10.5px]" style={{ color: "var(--positive-ink)" }}>Target 1 Upside</div>
                          <div className="mt-0.5 font-semibold" style={{ color: "var(--positive-ink)" }}>
                            +{cur}{Math.round(upside).toLocaleString("en-IN")} (+{upsidePct.toFixed(1)}%)
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })()}

              {/* Action Guidance Cards */}
              <div className="grid gap-3.5 md:grid-cols-2">
                <div
                  className="tr-glass-tile border-l-2 p-4"
                  style={{ borderLeftColor: "var(--bullish)" }}
                >
                  <h3 className="tr-micro-label" style={{ color: "var(--positive-ink)" }}>
                    If you already own {symbol}
                  </h3>
                  <p className="mt-1.5 text-[14px] leading-relaxed">{stripEmDashes(rec.if_you_own)}</p>
                </div>
                <div
                  className="tr-glass-tile border-l-2 p-4"
                  style={{ borderLeftColor: "var(--cautious)" }}
                >
                  <h3 className="tr-micro-label" style={{ color: "var(--caution-ink)" }}>
                    If you don&apos;t own it yet
                  </h3>
                  <p className="mt-1.5 text-[14px] leading-relaxed">{stripEmDashes(rec.if_you_dont_own)}</p>
                </div>
              </div>

              {/* Executive Investment Thesis - immediately visible, zero extra click */}
              {(() => {
                const thesis = buildExecutiveThesis(symbol, rec.action, agentResult, rec);
                return (
                  <div className="grid gap-4 border-t pt-4 md:grid-cols-2" style={{ borderColor: "var(--glass-border)" }}>
                    <div>
                      <h3 className="tr-micro-label" style={{ color: "var(--positive-ink)" }}>
                        {thesis.title}
                      </h3>
                      <ul className="mt-2 space-y-2 text-[14px] leading-relaxed">
                        {thesis.bullPoints.map((pt, i) => (
                          <li key={i} className="flex items-start gap-2.5">
                            <span className="mt-0.5 shrink-0 font-bold" style={{ color: "var(--positive-ink)" }}>✓</span>
                            <span>{stripEmDashes(pt)}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <h3 className="tr-micro-label" style={{ color: "var(--caution-ink)" }}>
                        Key Risks &amp; Exit Triggers
                      </h3>
                      <ul className="mt-2 space-y-2 text-[14px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                        {thesis.watchPoints.map((w, i) => (
                          <li key={i} className="flex items-start gap-2.5">
                            <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full" style={{ backgroundColor: "var(--cautious)" }} />
                            <span>{stripEmDashes(w)}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                );
              })()}
            </div>
          )}
        </Glass3DCard>
      </div>

      {/* Row 2: Full-Width Company Context, Regime & 360° Health (spans all 12 cols - zero empty right div) */}
      {plan && rec && (
        <div className="grid gap-4 lg:grid-cols-12">
          {(agentResult?.company_overview || quickBrief?.overview) && (
            <div className={`tr-surface p-5 ${quantSnap || regime ? "lg:col-span-5" : "lg:col-span-12"}`}>
              <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                About {quickBrief?.company_name || symbol}
              </div>
              <p className="mt-2 text-[14px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {agentResult?.company_overview || quickBrief?.overview}
              </p>
            </div>
          )}

          {(quantSnap || regime) && (
            <div className={`tr-surface p-5 space-y-3 ${(agentResult?.company_overview || quickBrief?.overview) ? "lg:col-span-7" : "lg:col-span-12"}`}>
              {regime && (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2 text-[13.5px]">
                    <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                      Market Regime
                    </span>
                    <span
                      className="rounded px-2 py-0.5 font-mono text-[11px] font-bold"
                      style={{
                        backgroundColor:
                          regime.regime === "TRENDING_UP" || regime.regime === "BREAKOUT_COIL"
                            ? "var(--positive-soft)"
                            : regime.regime === "RANGE"
                              ? "var(--accent-soft)"
                              : "var(--caution-soft)",
                        color:
                          regime.regime === "TRENDING_UP" || regime.regime === "BREAKOUT_COIL"
                            ? "var(--positive-ink)"
                            : regime.regime === "RANGE"
                              ? "var(--accent-primary)"
                              : "var(--caution-ink)",
                      }}
                    >
                      {regime.regime.replace(/_/g, " ")}
                    </span>
                    <span style={{ color: "var(--text-secondary)" }}>{stripEmDashes(regime.explanation)}</span>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono text-xs tr-tabular" style={{ color: "var(--text-muted)" }}>
                      Dynamic R:R {regime.reward_risk_ratio}x
                    </span>
                    {onOpenPaperTrade && (
                      <button
                        type="button"
                        onClick={onOpenPaperTrade}
                        className="tr-btn-secondary px-2.5 py-1 text-xs font-semibold"
                      >
                        Paper Portfolio →
                      </button>
                    )}
                  </div>
                </div>
              )}

              {markovOdds?.available && (
                <div className="border-t pt-3 space-y-2" style={{ borderColor: "var(--glass-border)" }}>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                      Next-Day Regime Odds · {markovOdds.current_state.consensus.replace(/_/g, " ")}
                    </span>
                    <span className="font-mono text-[11.5px] font-semibold tr-tabular" style={{ color: "var(--text-primary)" }}>
                      Bull {markovOdds.next_day_odds_pct.BULL}% · Sideways {markovOdds.next_day_odds_pct.SIDEWAYS}% · Pullback {markovOdds.next_day_odds_pct.BEAR}%
                    </span>
                  </div>
                  <div className="flex h-2 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--bg-canvas)" }}>
                    <div style={{ width: `${markovOdds.next_day_odds_pct.BULL}%`, backgroundColor: "var(--bullish)" }} />
                    <div style={{ width: `${markovOdds.next_day_odds_pct.SIDEWAYS}%`, backgroundColor: "var(--text-muted)" }} />
                    <div style={{ width: `${markovOdds.next_day_odds_pct.BEAR}%`, backgroundColor: "var(--bearish)" }} />
                  </div>
                  <p className="text-[13px] leading-snug" style={{ color: "var(--text-secondary)" }}>
                    {stripEmDashes(markovOdds.plain_english_summary)}
                  </p>
                </div>
              )}

              {quantSnap && quantSnap.investor_badges.length > 0 && (
                <div className="border-t pt-3 space-y-2" style={{ borderColor: "var(--glass-border)" }}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="tr-micro-label" style={{ color: "var(--text-secondary)" }}>
                      360° Financial Health ({quantSnap.exchange_profile.exchange})
                    </span>
                    <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                      Forecast Vol {quantSnap.volatility_econometrics.blended_forecast_annual_vol_pct}%
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {quantSnap.investor_badges.slice(0, 3).map((badge, idx) => (
                      <span
                        key={idx}
                        className="rounded-md border px-2.5 py-1 text-xs font-medium"
                        style={{
                          backgroundColor: "var(--glass-tile)",
                          borderColor: "var(--glass-border)",
                          color: "var(--text-primary)",
                        }}
                      >
                        {badge}
                      </span>
                    ))}
                  </div>
                  {uiMode === "dev" && (
                    <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {quantSnap.barra_factor_model.investor_summary}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Row 2.5: Consumer Adversarial Bull vs. Bear Debate & Committee Health Summary */}
      {agentResult && (agentResult.debate_result?.triggered || agentResult.system_health) && (() => {
        const debate = agentResult.debate_result;
        const sysHealth = agentResult.system_health;
        return (
          <div className="tr-surface p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  {debate?.triggered ? "Bull vs. Bear Committee Debate" : "AI Committee Verification"}
                </span>
                {debate?.triggered && (
                  <span
                    className="rounded px-2 py-0.5 font-mono text-[11px] font-bold"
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
                )}
              </div>
              {sysHealth && (
                <span
                  className="rounded-md px-2.5 py-0.5 font-mono text-[11px] font-semibold tr-tabular"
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
                  Committee Health {sysHealth.system_health_score}/100 ({sysHealth.monitored_agents - sysHealth.crashed_agents}/{sysHealth.monitored_agents} Active)
                </span>
              )}
            </div>

            {debate?.triggered && (
              <details className="group">
                <summary
                  className="cursor-pointer list-none text-[13.5px] leading-relaxed flex items-start justify-between gap-3"
                  style={{ color: "var(--text-secondary)" }}
                >
                  <span>{stripEmDashes(debate.judge_rationale)}</span>
                  <span
                    className="shrink-0 font-mono text-[11px] font-semibold"
                    style={{ color: "var(--accent-primary)" }}
                  >
                    Inspect Debate ▾
                  </span>
                </summary>
                <div className="mt-3 grid gap-3 border-t pt-3 md:grid-cols-2" style={{ borderColor: "var(--glass-border)" }}>
                  <div className="tr-glass-tile p-3 space-y-1.5">
                    <div className="font-mono text-[11px] font-bold" style={{ color: "var(--positive-ink)" }}>
                      BULL CASE ({debate.bull_claims.length} Evidence-Grounded Points)
                    </div>
                    {debate.bull_claims.slice(0, 3).map((c) => (
                      <p key={c.claim_id} className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                        <strong className="font-mono" style={{ color: "var(--text-primary)" }}>[{c.claim_id}]</strong> {stripEmDashes(c.thesis)}
                      </p>
                    ))}
                  </div>
                  <div className="tr-glass-tile p-3 space-y-1.5">
                    <div className="font-mono text-[11px] font-bold" style={{ color: "var(--negative-ink)" }}>
                      BEAR RED-TEAM ({debate.bear_claims.length} Risk Counterpoints)
                    </div>
                    {debate.bear_claims.slice(0, 3).map((c) => (
                      <p key={c.claim_id} className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                        <strong className="font-mono" style={{ color: "var(--text-primary)" }}>[{c.claim_id}]</strong> {stripEmDashes(c.thesis)}
                      </p>
                    ))}
                  </div>
                </div>
              </details>
            )}
          </div>
        );
      })()}

      {/* Row 3: Progressive Disclosure 9-Spoke Analyst Consensus Strip + Slide-Over Evidence Drawer */}
      {agentResult && agentResult.agent_reports.length > 0 && (() => {
        const visibleReports = agentResult.agent_reports.filter(
          (r) => !r.agent.toLowerCase().includes("marketdata"),
        );
        const appliedW = agentResult.decision?.applied_weights ?? {};
        const bullCount = visibleReports.filter((r) => r.direction.toUpperCase() === "BULLISH").length;
        const bearCount = visibleReports.filter((r) => r.direction.toUpperCase() === "BEARISH").length;
        const neuCount = Math.max(0, visibleReports.length - bullCount - bearCount);
        const totalCnt = Math.max(1, visibleReports.length);
        const selectedRep = visibleReports.find((r) => r.agent === drawerAgentName) ?? null;

        const jumpForAgent = (agentName: string): { label: string; action: () => void } | null => {
          const low = agentName.toLowerCase();
          if (low.includes("news") && onOpenNews) return { label: "Open News & Filings →", action: onOpenNews };
          if (low.includes("competitor") && onOpenCompare) return { label: "Open Competitor Benchmark →", action: onOpenCompare };
          if (low.includes("backtest") && onOpenBacktester) return { label: "Open Strategy Tester →", action: onOpenBacktester };
          if ((low.includes("chart") || low.includes("technical")) && onOpenChart) return { label: "Open Interactive Chart →", action: onOpenChart };
          return null;
        };

        return (
          <section className="tr-surface p-5 sm:p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                  {visibleReports.length}-Channel AI, Backtest &amp; Quant Consensus
                </h3>
                <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                  Click any analyst pill to inspect full evidence in a slide-over drawer without losing your place.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setExpandAllChannels((v) => !v)}
                  className="tr-btn-secondary px-3 py-1 text-xs font-semibold"
                >
                  {expandAllChannels ? "Compact Pill View" : `Expand All ${visibleReports.length} Cards`}
                </button>
                {onOpenCompare && (
                  <button type="button" onClick={onOpenCompare} className="tr-btn-secondary px-2.5 py-1 text-xs">
                    Peers →
                  </button>
                )}
                {onOpenBacktester && (
                  <button type="button" onClick={onOpenBacktester} className="tr-btn-secondary px-2.5 py-1 text-xs">
                    Backtester →
                  </button>
                )}
                {onOpenNews && (
                  <button type="button" onClick={onOpenNews} className="tr-btn-secondary px-2.5 py-1 text-xs">
                    News →
                  </button>
                )}
                {onOpenChart && (
                  <button type="button" onClick={onOpenChart} className="tr-btn-secondary px-2.5 py-1 text-xs">
                    Chart →
                  </button>
                )}
              </div>
            </div>

            {/* Visual Consensus Bar */}
            <div className="space-y-1.5">
              <div className="flex h-2 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--bg-canvas)" }}>
                <div style={{ width: `${(bullCount / totalCnt) * 100}%`, backgroundColor: "var(--bullish)" }} />
                <div style={{ width: `${(neuCount / totalCnt) * 100}%`, backgroundColor: "var(--text-muted)" }} />
                <div style={{ width: `${(bearCount / totalCnt) * 100}%`, backgroundColor: "var(--bearish)" }} />
              </div>
              <div className="flex items-center justify-between font-mono text-[11px] tr-tabular" style={{ color: "var(--text-secondary)" }}>
                <span style={{ color: "var(--positive-ink)" }}>{bullCount} Bullish</span>
                <span>{neuCount} Neutral</span>
                <span style={{ color: bearCount > 0 ? "var(--negative-ink)" : "var(--text-muted)" }}>{bearCount} Bearish</span>
              </div>
            </div>

            {/* Symmetrical 3x3 Analyst Grid (Compact Pill View OR Full Readable Cards) */}
            {!expandAllChannels ? (
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {visibleReports.map((rep) => {
                  const dir = rep.direction.toUpperCase();
                  const wVal = appliedW[rep.agent];
                  const wPct = typeof wVal === "number" && wVal > 0 ? Math.round(wVal * 100) : null;
                  const dotColor =
                    dir === "BULLISH"
                      ? "var(--bullish)"
                      : dir === "BEARISH"
                        ? "var(--bearish)"
                        : "var(--text-muted)";
                  const parsed = formatReadableAgentSummary(rep.agent, rep.summary, uiMode);
                  return (
                    <button
                      key={rep.agent}
                      type="button"
                      onClick={() => setDrawerAgentName(rep.agent)}
                      className="tr-glass-tile tr-glass-tile-interactive tr-press flex flex-col justify-between p-4 text-left"
                    >
                      <div>
                        <div className="flex w-full items-center justify-between gap-2">
                          <span className="flex items-center gap-2 text-[14px] font-semibold" style={{ color: "var(--text-primary)" }}>
                            <span className="h-2 w-2 shrink-0 rounded-full" style={{ backgroundColor: dotColor }} />
                            <span className="truncate">{channelLabel(rep.agent)}</span>
                          </span>
                          <span className="shrink-0 font-mono text-[10.5px] font-semibold" style={{ color: "var(--accent-primary)" }}>
                            {wPct != null ? `${wPct}% wt` : dir}
                          </span>
                        </div>
                        <p className="mt-2 line-clamp-2 text-[13.5px] font-medium leading-[1.55]" style={{ color: "var(--text-primary)" }}>
                          {parsed.lead}
                        </p>
                        {parsed.detail && (
                          <p className="mt-1 line-clamp-2 text-[12.5px] leading-[1.55]" style={{ color: "var(--text-secondary)" }}>
                            {parsed.detail}
                          </p>
                        )}
                      </div>
                      <div className="mt-3 flex items-center justify-between border-t pt-2 text-[11px]" style={{ borderColor: "var(--glass-border)", color: "var(--text-muted)" }}>
                        <span className="font-mono font-semibold" style={{ color: dotColor }}>{dir}</span>
                        <span>Inspect evidence →</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            ) : (
              <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
                {visibleReports.map((rep) => {
                  const dir = rep.direction.toUpperCase();
                  const wVal = appliedW[rep.agent];
                  const wPct = typeof wVal === "number" && wVal > 0 ? Math.round(wVal * 100) : null;
                  const pillBg =
                    dir === "BULLISH"
                      ? "var(--positive-soft)"
                      : dir === "BEARISH"
                        ? "var(--negative-soft)"
                        : "var(--glass-tile)";
                  const pillFg =
                    dir === "BULLISH"
                      ? "var(--positive-ink)"
                      : dir === "BEARISH"
                        ? "var(--negative-ink)"
                        : "var(--text-secondary)";
                  const parsed = formatReadableAgentSummary(rep.agent, rep.summary, uiMode);
                  return (
                    <div
                      key={rep.agent}
                      onClick={() => setDrawerAgentName(rep.agent)}
                      className="tr-glass-tile tr-glass-tile-interactive flex cursor-pointer flex-col justify-between p-4.5 space-y-2.5"
                    >
                      <div className="space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <strong className="text-[15px] font-semibold" style={{ color: "var(--text-primary)" }}>
                            {channelLabel(rep.agent)}
                          </strong>
                          <div className="flex items-center gap-1.5">
                            {wPct != null && (
                              <span
                                className="rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                                style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-muted)" }}
                                title="Regime-adaptive weight given to this channel in the final decision"
                              >
                                {wPct}% wt
                              </span>
                            )}
                            <span
                              className="shrink-0 rounded px-2 py-0.5 font-mono text-[10.5px] font-bold"
                              style={{ backgroundColor: pillBg, color: pillFg }}
                            >
                              {dir}
                            </span>
                          </div>
                        </div>
                        <p className="text-[14px] font-medium leading-[1.6]" style={{ color: "var(--text-primary)" }}>
                          {parsed.lead}
                        </p>
                        {parsed.detail && (
                          <p className="text-[13.5px] leading-[1.65]" style={{ color: "var(--text-secondary)" }}>
                            {parsed.detail}
                          </p>
                        )}
                      </div>
                      <div className="border-t pt-2 text-right text-[11px] font-medium" style={{ borderColor: "var(--glass-border)", color: "var(--accent-primary)" }}>
                        View detailed metrics →
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            {/* Layer 3: Non-Destructive Slide-Over Evidence Drawer */}
            <ResearchDrawer
              open={selectedRep != null}
              onClose={() => setDrawerAgentName(null)}
              eyebrow={`${symbol} · Specialist Analyst Channel`}
              title={selectedRep ? channelLabel(selectedRep.agent) : ""}
              badge={selectedRep ? selectedRep.direction.toUpperCase() : undefined}
              badgeTone={
                selectedRep?.direction.toUpperCase() === "BULLISH"
                  ? "bullish"
                  : selectedRep?.direction.toUpperCase() === "BEARISH"
                    ? "bearish"
                    : "neutral"
              }
              footerAction={
                selectedRep && (() => {
                  const jump = jumpForAgent(selectedRep.agent);
                  return (
                    <>
                      <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
                        Confidence {Math.round((selectedRep.confidence ?? 0) * 100)}%
                        {typeof appliedW[selectedRep.agent] === "number"
                          ? ` · ${Math.round(appliedW[selectedRep.agent] * 100)}% decision weight`
                          : ""}
                      </span>
                      {jump && (
                        <button
                          type="button"
                          onClick={() => {
                            setDrawerAgentName(null);
                            jump.action();
                          }}
                          className="tr-btn-primary px-3.5 py-1.5 text-xs"
                        >
                          {jump.label}
                        </button>
                      )}
                    </>
                  );
                })()
              }
            >
              {selectedRep && (() => {
                const humanMetricLabel = (k: string): string => {
                  const map: Record<string, string> = {
                    deflated_sharpe_prob: "Overfitting Guard (DSR)",
                    dalio_quadrant: "Dalio Macro Quadrant",
                    rrg_quadrant: "Relative Rotation (RRG)",
                    sector_cycle_fit: "Sector Cycle Fit",
                    rs_ratio: "Relative Strength Ratio",
                    rs_momentum: "RS Momentum",
                    bullish_pods: "Bullish Quant Pods",
                    carver_forecast: "Carver Forecast (-20..+20)",
                    markov_consensus: "Regime Consensus",
                    source_breadth: "Independent News Sources",
                    canonical_count: "Novel Primary Stories",
                    span_years: "History Span (Years)",
                    quality_grade: "Fundamental Quality Grade",
                    piotroski_score: "Piotroski F-Score",
                  };
                  return map[k] ?? k.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
                };
                const cleanSignals = (selectedRep.signals ?? []).map((s) => stripEmDashes(s)).filter(Boolean);
                const cleanRisks = (selectedRep.risks ?? []).map((r) => stripEmDashes(r)).filter(Boolean);
                const wPct = typeof appliedW[selectedRep.agent] === "number" ? Math.round(appliedW[selectedRep.agent] * 100) : null;
                const evidencePara = cleanSignals.length > 0
                  ? `Key evidence backing this ${selectedRep.direction.toLowerCase()} stance includes: ${cleanSignals.slice(0, 4).join(". ")}.`
                  : "";
                const riskPara = cleanRisks.length > 0
                  ? `To stay objective, the main risks or conditions that would change this view are: ${cleanRisks.slice(0, 3).join(". ")}.`
                  : `No severe red flags were raised by ${channelLabel(selectedRep.agent)} on the current dataset.`;
                const scalarMetrics = Object.entries(selectedRep.supporting_data ?? {})
                  .filter(([, val]) => typeof val === "string" || typeof val === "number" || typeof val === "boolean")
                  .slice(0, 12);

                return (
                  <>
                    <div className="tr-glass-tile p-5 space-y-3.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                          Analyst Brief · Plain-English Reading
                        </div>
                        {wPct != null && (
                          <span className="rounded px-2 py-0.5 font-mono text-[10.5px]" style={{ backgroundColor: "var(--bg-canvas)", color: "var(--text-muted)" }}>
                            {wPct}% Decision Weight
                          </span>
                        )}
                      </div>
                      <p className="text-[14.5px] leading-[1.7]" style={{ color: "var(--text-primary)" }}>
                        {stripEmDashes(selectedRep.summary)}
                      </p>
                      {evidencePara && (
                        <p className="text-[14px] leading-[1.7]" style={{ color: "var(--text-secondary)" }}>
                          {evidencePara}
                        </p>
                      )}
                      <p className="text-[14px] leading-[1.7]" style={{ color: "var(--text-secondary)" }}>
                        {riskPara}
                      </p>
                    </div>

                    {scalarMetrics.length > 0 && (
                      <details open={uiMode === "dev"} className="rounded-xl border p-3.5" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-elevated)" }}>
                        <summary className="cursor-pointer font-mono text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-secondary)" }}>
                          Underlying Quantitative Metrics ({scalarMetrics.length})
                        </summary>
                        <div className="mt-3 grid grid-cols-2 gap-2.5">
                          {scalarMetrics.map(([k, val]) => (
                            <div
                              key={k}
                              className="tr-glass-tile px-3 py-2.5"
                            >
                              <div className="text-[10.5px]" style={{ color: "var(--text-muted)" }}>
                                {humanMetricLabel(k)}
                              </div>
                              <div className="mt-0.5 truncate font-mono text-xs font-semibold tr-tabular" style={{ color: "var(--text-primary)" }}>
                                {typeof val === "number" ? (Number.isInteger(val) ? val : val.toFixed(3)) : String(val)}
                              </div>
                            </div>
                          ))}
                        </div>
                      </details>
                    )}
                  </>
                );
              })()}
            </ResearchDrawer>
          </section>
        );
      })()}

      {/* Quick-jump links before AI analysis (2x2 mobile thumb grid, inline on desktop) */}
      {!agentResult && (onOpenBacktester || onOpenNews || onOpenChart || onOpenCompare) && (
        <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
          {onOpenNews && (
            <button type="button" onClick={onOpenNews} className="tr-btn-secondary min-h-[42px] px-3 py-1.5 text-xs sm:min-h-0">
              Read Latest News →
            </button>
          )}
          {onOpenCompare && (
            <button type="button" onClick={onOpenCompare} className="tr-btn-secondary min-h-[42px] px-3 py-1.5 text-xs sm:min-h-0">
              Compare Competitors →
            </button>
          )}
          {onOpenChart && (
            <button type="button" onClick={onOpenChart} className="tr-btn-secondary min-h-[42px] px-3 py-1.5 text-xs sm:min-h-0">
              View Price Chart →
            </button>
          )}
          {onOpenBacktester && (
            <button type="button" onClick={onOpenBacktester} className="tr-btn-secondary min-h-[42px] px-3 py-1.5 text-xs sm:min-h-0">
              Test Strategies →
            </button>
          )}
        </div>
      )}
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import {
  fetchTradePlan,
  type ConvictionSummary,
  type HorizonRecommendation,
  type TradeHorizon,
  type TradePlan,
} from "@/lib/api";

const HORIZON_TABS: { key: TradeHorizon; label: string }[] = [
  { key: "intraday", label: "Intraday" },
  { key: "swing", label: "1–4 Weeks" },
  { key: "positional", label: "1–6 Months" },
  { key: "long_term", label: "6–12+ Months" },
];

function fmtMoney(value: number | null | undefined, currency: string): string {
  if (value == null || Number.isNaN(value)) return "—";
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

export default function TradePlanCard({
  symbol,
  externalPlan,
  conviction,
}: {
  symbol: string;
  externalPlan?: TradePlan | null;
  conviction?: ConvictionSummary | null;
}) {
  const [plan, setPlan] = useState<TradePlan | null>(externalPlan ?? null);
  const [activeHorizon, setActiveHorizon] = useState<TradeHorizon>("positional");
  const [loading, setLoading] = useState(false);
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
    <section className="tr-surface p-6 space-y-6 tr-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="tr-section-title">Trade Command Plan</h2>
          <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
            Rule-based action, ATR risk levels, and triple-barrier calibration
          </p>
        </div>
        <div
          className="inline-flex rounded-xl border p-0.5"
          style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
        >
          {HORIZON_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveHorizon(tab.key)}
              className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold"
              style={{
                backgroundColor: activeHorizon === tab.key ? "var(--accent-soft)" : "transparent",
                color: activeHorizon === tab.key ? "var(--accent-primary)" : "var(--text-secondary)",
              }}
            >
              {tab.label}
            </button>
          ))}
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
        <div className="space-y-6">
          <div
            className="flex flex-wrap items-center justify-between gap-4 border-t pt-5"
            style={{ borderColor: "var(--glass-border)" }}
          >
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <span
                  className="rounded-lg px-3 py-1 text-xs font-bold tracking-wide"
                  style={{
                    backgroundColor: actionColors(rec.action).bg,
                    color: actionColors(rec.action).fg,
                  }}
                >
                  {rec.action}
                </span>
                {conviction && (
                  <span className="font-mono text-sm font-semibold tr-tabular">
                    Grade {conviction.grade} · {conviction.score_0_100}/100
                  </span>
                )}
                <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
                  {rec.confidence.calibrated_pct != null
                    ? `${Math.round(rec.confidence.calibrated_pct)}% historical hit rate`
                    : "Uncalibrated"}
                </span>
                <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
                  Evidence:{" "}
                  <strong style={{ color: "var(--text-primary)" }}>{plan.evidence_quality}</strong>
                </span>
              </div>

              {conviction && (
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

            <div className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Valid until <strong style={{ color: "var(--text-primary)" }}>{rec.valid_until}</strong>
            </div>
          </div>

          <PriceLadderBar
            stop={rec.stop_loss}
            current={plan.current_price}
            entryZone={rec.entry_zone}
            target1={rec.target_1}
            target2={rec.target_2}
            cur={cur}
            pricingBasis={rec.pricing_basis}
          />

          <div
            className="grid grid-cols-2 gap-4 border-y py-4 sm:grid-cols-3 lg:grid-cols-6"
            style={{ borderColor: "var(--glass-border)" }}
          >
            {[
              {
                label: "Entry Zone",
                val:
                  rec.entry_zone.length >= 2
                    ? `${fmtMoney(rec.entry_zone[0], cur)}–${fmtMoney(rec.entry_zone[1], cur)}`
                    : "—",
                color: "var(--text-primary)",
              },
              { label: "Stop-Loss", val: fmtMoney(rec.stop_loss, cur), color: "var(--negative-ink)" },
              { label: "Target 1", val: fmtMoney(rec.target_1, cur), color: "var(--positive-ink)" },
              { label: "Target 2", val: fmtMoney(rec.target_2, cur), color: "var(--accent-primary)" },
              {
                label: "Risk / Reward",
                val: rec.risk_reward_ratio != null ? `${rec.risk_reward_ratio.toFixed(2)}x` : "—",
                color: "var(--text-primary)",
              },
              {
                label: "Max Position",
                val: rec.max_position_pct > 0 ? `${(rec.max_position_pct * 100).toFixed(1)}%` : "0% (Wait)",
                color: "var(--text-primary)",
              },
            ].map((item) => (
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

          {/* Side-by-side translucent callout cards with 2px left semantic border */}
          <div className="grid gap-4 md:grid-cols-2">
            <div
              className="tr-glass-tile border-l-2 p-4"
              style={{ borderLeftColor: "var(--bullish)" }}
            >
              <h3 className="tr-micro-label" style={{ color: "var(--positive-ink)" }}>
                If you already own {symbol}
              </h3>
              <p className="mt-1.5 text-[13.5px] leading-[1.6]">{rec.if_you_own}</p>
            </div>
            <div
              className="tr-glass-tile border-l-2 p-4"
              style={{ borderLeftColor: "var(--cautious)" }}
            >
              <h3 className="tr-micro-label" style={{ color: "var(--caution-ink)" }}>
                If you don&apos;t own it yet
              </h3>
              <p className="mt-1.5 text-[13.5px] leading-[1.6]">{rec.if_you_dont_own}</p>
            </div>
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            <div>
              <h3 className="tr-micro-label">Key Drivers</h3>
              <ul className="mt-2 space-y-2 text-[13.5px] leading-[1.6]">
                {rec.simple_reasons.slice(0, 3).map((r, i) => (
                  <li key={i} className="flex items-start gap-2.5">
                    <span
                      className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                      style={{ backgroundColor: "var(--bullish)" }}
                    />
                    <span>{r}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h3 className="tr-micro-label" style={{ color: "var(--caution-ink)" }}>
                Triggers to Watch
              </h3>
              <ul
                className="mt-2 space-y-2 text-[13.5px] leading-[1.6]"
                style={{ color: "var(--text-secondary)" }}
              >
                {rec.what_changes_our_mind.slice(0, 2).map((w, i) => (
                  <li key={i} className="flex items-start gap-2.5">
                    <span
                      className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                      style={{ backgroundColor: "var(--cautious)" }}
                    />
                    <span>{w}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

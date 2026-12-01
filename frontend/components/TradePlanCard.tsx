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
  target1,
  target2,
  cur,
}: {
  stop: number | null;
  current: number | null;
  target1: number | null;
  target2: number | null;
  cur: string;
}) {
  if (stop == null || current == null || target1 == null) return null;
  const high = target2 ?? target1;
  const low = Math.min(stop, current) * 0.99;
  const span = Math.max(1e-6, high * 1.01 - low);
  const pct = (v: number) => `${Math.max(3, Math.min(97, ((v - low) / span) * 100))}%`;

  return (
    <div className="border-t pt-5" style={{ borderColor: "var(--border-subtle)" }}>
      <div
        className="flex items-center justify-between text-xs"
        style={{ color: "var(--text-secondary)" }}
      >
        <span className="font-medium" style={{ color: "var(--text-primary)" }}>
          Price Ladder
        </span>
        <span>Stop-Loss to Target Range</span>
      </div>
      <div
        className="relative mt-7 mb-7 h-1.5 rounded-full"
        style={{ backgroundColor: "var(--border-subtle)" }}
      >
        <div
          className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
          style={{ left: pct(stop) }}
        >
          <div className="h-3 w-3 rounded-full" style={{ backgroundColor: "var(--negative)" }} />
          <div
            className="mt-2 -translate-x-1/3 whitespace-nowrap font-mono text-xs tr-tabular"
            style={{ color: "var(--negative-ink)" }}
          >
            SL {fmtMoney(stop, cur)}
          </div>
        </div>
        <div
          className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
          style={{ left: pct(current) }}
        >
          <div
            className="h-3.5 w-3.5 rounded-full border-2"
            style={{
              backgroundColor: "var(--text-primary)",
              borderColor: "var(--bg-surface)",
            }}
          />
          <div
            className="-mt-8 -translate-x-1/3 whitespace-nowrap font-mono text-xs font-semibold tr-tabular"
            style={{ color: "var(--text-primary)" }}
          >
            Now {fmtMoney(current, cur)}
          </div>
        </div>
        <div
          className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
          style={{ left: pct(target1) }}
        >
          <div className="h-3 w-3 rounded-full" style={{ backgroundColor: "var(--positive)" }} />
          <div
            className="mt-2 -translate-x-1/3 whitespace-nowrap font-mono text-xs tr-tabular"
            style={{ color: "var(--positive-ink)" }}
          >
            T1 {fmtMoney(target1, cur)}
          </div>
        </div>
        {target2 != null && (
          <div
            className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2"
            style={{ left: pct(target2) }}
          >
            <div className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: "var(--accent)" }} />
            <div
              className="-mt-8 -translate-x-1/2 whitespace-nowrap font-mono text-xs tr-tabular"
              style={{ color: "var(--accent)" }}
            >
              T2 {fmtMoney(target2, cur)}
            </div>
          </div>
        )}
      </div>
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
    return { bg: "var(--accent-soft)", fg: "var(--accent)" };
  };

  return (
    <section className="tr-surface p-6 space-y-6 tr-fade-in">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-editorial text-xl font-semibold">Trade Command Plan</h2>
          <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
            Rule-based action, ATR risk levels, and triple-barrier calibration
          </p>
        </div>
        <div
          className="inline-flex rounded-lg border p-0.5"
          style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
        >
          {HORIZON_TABS.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setActiveHorizon(tab.key)}
              className="rounded-md px-3 py-1.5 text-xs font-medium transition"
              style={{
                backgroundColor: activeHorizon === tab.key ? "var(--bg-surface)" : "transparent",
                color: activeHorizon === tab.key ? "var(--text-primary)" : "var(--text-secondary)",
              }}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {loading && !plan && (
        <div className="py-8 text-center text-sm" style={{ color: "var(--text-secondary)" }}>
          Computing multi-horizon trade plan for {symbol}…
        </div>
      )}

      {error && !plan && (
        <div
          className="rounded-lg border p-4 text-xs"
          style={{
            borderColor: "var(--negative)",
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
            style={{ borderColor: "var(--border-subtle)" }}
          >
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center gap-2.5">
                <span
                  className="rounded-md px-3 py-1 text-xs font-bold tracking-wide"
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
                <div className="flex flex-wrap gap-3 text-xs">
                  {conviction.pillars.map((p) => (
                    <span
                      key={p.pillar}
                      className="inline-flex items-center gap-1.5"
                      style={{
                        color: p.aligned ? "var(--positive-ink)" : "var(--text-muted)",
                      }}
                    >
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{
                          backgroundColor: p.aligned
                            ? "var(--positive)"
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
            target1={rec.target_1}
            target2={rec.target_2}
            cur={cur}
          />

          <div
            className="grid grid-cols-2 gap-y-4 border-y py-4 sm:grid-cols-3 lg:grid-cols-6"
            style={{ borderColor: "var(--border-subtle)" }}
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
              { label: "Target 2", val: fmtMoney(rec.target_2, cur), color: "var(--accent)" },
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
              <div key={item.label} className="pr-4">
                <div className="text-xs" style={{ color: "var(--text-secondary)" }}>
                  {item.label}
                </div>
                <div
                  className="mt-1 font-mono text-sm font-semibold tr-tabular"
                  style={{ color: item.color }}
                >
                  {item.val}
                </div>
              </div>
            ))}
          </div>

          <div className="grid gap-6 md:grid-cols-2">
            <div className="space-y-4">
              <div>
                <h3 className="text-xs font-semibold" style={{ color: "var(--positive-ink)" }}>
                  If you already own {symbol}
                </h3>
                <p className="mt-1 text-sm leading-relaxed">{rec.if_you_own}</p>
              </div>
              <div className="border-t pt-4" style={{ borderColor: "var(--border-subtle)" }}>
                <h3 className="text-xs font-semibold" style={{ color: "var(--accent)" }}>
                  If you don&apos;t own it yet
                </h3>
                <p className="mt-1 text-sm leading-relaxed">{rec.if_you_dont_own}</p>
              </div>
            </div>

            <div
              className="space-y-4 border-t pt-4 md:border-l md:border-t-0 md:pl-6 md:pt-0"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              <div>
                <h3 className="text-xs font-semibold" style={{ color: "var(--text-secondary)" }}>
                  Key Drivers
                </h3>
                <ul className="mt-1.5 space-y-1.5 text-sm">
                  {rec.simple_reasons.slice(0, 3).map((r, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span
                        className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                        style={{ backgroundColor: "var(--positive)" }}
                      />
                      <span>{r}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="border-t pt-4" style={{ borderColor: "var(--border-subtle)" }}>
                <h3 className="text-xs font-semibold" style={{ color: "var(--caution-ink)" }}>
                  Triggers to Watch
                </h3>
                <ul className="mt-1.5 space-y-1.5 text-sm" style={{ color: "var(--text-secondary)" }}>
                  {rec.what_changes_our_mind.slice(0, 2).map((w, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span
                        className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                        style={{ backgroundColor: "var(--caution)" }}
                      />
                      <span>{w}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

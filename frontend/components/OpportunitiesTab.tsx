"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchMarketRegime,
  fetchOpportunities,
  type MarketRegimeResponse,
  type OpportunityItem,
} from "@/lib/api";

export default function OpportunitiesTab({
  onSelectAndAnalyze,
  onSelectAndTrade,
}: {
  onSelectAndAnalyze: (symbol: string) => void;
  onSelectAndTrade: (symbol: string) => void;
}) {
  const [market, setMarket] = useState<"ALL" | "IN" | "US">("ALL");
  const [qualityFilter, setQualityFilter] = useState<"TOP" | "ALL">("TOP");
  const [regime, setRegime] = useState<MarketRegimeResponse | null>(null);
  const [items, setItems] = useState<OpportunityItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async (mkt: "ALL" | "IN" | "US") => {
    setLoading(true);
    setError(null);
    try {
      const [reg, opp] = await Promise.all([
        fetchMarketRegime(),
        fetchOpportunities(mkt),
      ]);
      setRegime(reg);
      setItems(opp.opportunities);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scanner unavailable.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData(market);
  }, [market, loadData]);

  const regimeColors =
    regime?.regime === "RISK_ON"
      ? { bg: "var(--positive-soft)", fg: "var(--positive-ink)" }
      : regime?.regime === "RISK_OFF"
        ? { bg: "var(--negative-soft)", fg: "var(--negative-ink)" }
        : { bg: "var(--caution-soft)", fg: "var(--caution-ink)" };

  return (
    <section className="space-y-4 tr-fade-in">
      {regime && (
        <div className="tr-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <span
                className="rounded-md px-2.5 py-0.5 text-xs font-bold"
                style={{ backgroundColor: regimeColors.bg, color: regimeColors.fg }}
              >
                {regime.regime.replace("_", " ")}
              </span>
              <span className="text-sm">{regime.guidance}</span>
            </div>
            <div
              className="flex flex-wrap items-center gap-4 font-mono text-xs tr-tabular"
              style={{ color: "var(--text-secondary)" }}
            >
              {regime.india_vix != null && <span>India VIX {regime.india_vix}</span>}
              {regime.us_vix != null && <span>US VIX {regime.us_vix}</span>}
              <span style={{ color: "var(--accent)" }}>
                Size Mult {Math.round(regime.risk_multiplier * 100)}%
              </span>
            </div>
          </div>

          <div
            className="mt-3.5 flex flex-wrap gap-5 border-t pt-3 text-xs"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            {regime.indices.filter((i) => i.available).map((idx) => (
              <div key={idx.symbol} className="flex items-center gap-2">
                <span className="font-semibold">{idx.name}</span>
                <span className="font-mono tr-tabular" style={{ color: "var(--text-secondary)" }}>
                  {idx.price?.toLocaleString("en-IN")}
                </span>
                <span
                  className="font-mono font-medium tr-tabular"
                  style={{
                    color:
                      (idx.day_change_pct ?? 0) >= 0
                        ? "var(--positive-ink)"
                        : "var(--negative-ink)",
                  }}
                >
                  {(idx.day_change_pct ?? 0) >= 0 ? "+" : ""}
                  {idx.day_change_pct}%
                </span>
                <span style={{ color: "var(--text-muted)" }}>({idx.trend})</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="tr-surface p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-editorial text-xl font-semibold">
              Daily AI Opportunity Scanner
            </h2>
            <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Ranked by multi-factor Conviction, 60D Relative Strength vs Index, RSI &amp; Volume
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div
              className="inline-flex rounded-lg border p-0.5"
              style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
            >
              {(
                [
                  { id: "TOP", label: "Top Picks (A & B)" },
                  { id: "ALL", label: "All Scanned" },
                ] as const
              ).map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setQualityFilter(f.id)}
                  className="rounded-md px-2.5 py-1 text-xs font-medium transition"
                  style={{
                    backgroundColor: qualityFilter === f.id ? "var(--bg-surface)" : "transparent",
                    color: qualityFilter === f.id ? "var(--text-primary)" : "var(--text-secondary)",
                  }}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <div
              className="inline-flex rounded-lg border p-0.5"
              style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
            >
              {(["ALL", "IN", "US"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMarket(m)}
                  className="rounded-md px-3 py-1 text-xs font-medium transition"
                  style={{
                    backgroundColor: market === m ? "var(--bg-surface)" : "transparent",
                    color: market === m ? "var(--text-primary)" : "var(--text-secondary)",
                  }}
                >
                  {m === "ALL" ? "All" : m === "IN" ? "India NSE" : "US"}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => void loadData(market)}
              disabled={loading}
              className="tr-btn-secondary px-3 py-1.5 text-xs"
            >
              {loading ? "Scanning…" : "Rescan"}
            </button>
          </div>
        </div>

        {error && (
          <div
            className="mt-4 rounded-lg border p-3 text-xs"
            style={{
              borderColor: "var(--negative)",
              backgroundColor: "var(--negative-soft)",
              color: "var(--negative-ink)",
            }}
          >
            {error}
          </div>
        )}

        {loading && items.length === 0 ? (
          <div className="mt-4 space-y-2">
            {[1, 2, 3, 4].map((n) => (
              <div
                key={n}
                className="h-12 animate-pulse rounded-lg"
                style={{ backgroundColor: "var(--bg-elevated)" }}
              />
            ))}
          </div>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead
                className="border-b text-[11px] font-medium"
                style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
              >
                <tr>
                  <th className="py-2.5 pr-4">Symbol</th>
                  <th className="py-2.5 pr-4">Conviction</th>
                  <th className="py-2.5 pr-4">Price</th>
                  <th className="py-2.5 pr-4">60D RS vs Index</th>
                  <th className="py-2.5 pr-4">RSI</th>
                  <th className="py-2.5 pr-4">R:R</th>
                  <th className="py-2.5 pr-4">Key Signals</th>
                  <th className="py-2.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                {(qualityFilter === "TOP"
                  ? items.filter((r) => r.grade === "A+" || r.grade === "A" || r.grade === "B")
                  : items
                ).map((row) => {
                  const isTop = row.grade === "A+" || row.grade === "A";
                  const isB = row.grade === "B";
                  const isC = row.grade === "C";
                  const badgeBg = isTop
                    ? "var(--positive-soft)"
                    : isB
                      ? "var(--accent-soft)"
                      : isC
                        ? "var(--caution-soft)"
                        : "var(--negative-soft)";
                  const badgeFg = isTop
                    ? "var(--positive-ink)"
                    : isB
                      ? "var(--accent)"
                      : isC
                        ? "var(--caution-ink)"
                        : "var(--negative-ink)";
                  return (
                  <tr
                    key={row.symbol}
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <td className="py-3 pr-4">
                      <div className="font-mono font-semibold">{row.symbol}</div>
                      <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {row.market}
                      </div>
                    </td>
                    <td className="py-3 pr-4">
                      <span
                        className="rounded px-2 py-0.5 font-mono text-xs font-semibold"
                        style={{
                          backgroundColor: badgeBg,
                          color: badgeFg,
                        }}
                      >
                        {row.grade} · {row.conviction_score}
                      </span>
                    </td>
                    <td className="py-3 pr-4 font-mono tr-tabular">
                      <div>
                        {row.currency}
                        {row.price.toLocaleString("en-IN")}
                      </div>
                      <div
                        className="text-[11px]"
                        style={{
                          color:
                            row.day_change_pct >= 0
                              ? "var(--positive-ink)"
                              : "var(--negative-ink)",
                        }}
                      >
                        {row.day_change_pct >= 0 ? "+" : ""}
                        {row.day_change_pct}%
                      </div>
                    </td>
                    <td
                      className="py-3 pr-4 font-mono font-semibold tr-tabular"
                      style={{
                        color:
                          row.relative_strength_60d >= 0
                            ? "var(--positive-ink)"
                            : "var(--negative-ink)",
                      }}
                    >
                      {row.relative_strength_60d >= 0 ? "+" : ""}
                      {row.relative_strength_60d}%
                    </td>
                    <td className="py-3 pr-4 font-mono tr-tabular">{row.rsi}</td>
                    <td
                      className="py-3 pr-4 font-mono font-semibold tr-tabular"
                      style={{ color: "var(--accent)" }}
                    >
                      {row.risk_reward}x
                    </td>
                    <td className="py-3 pr-4">
                      <div className="flex flex-wrap gap-1.5">
                        {row.reasons.map((r, i) => (
                          <span
                            key={i}
                            className="rounded px-2 py-0.5 text-[11px]"
                            style={{
                              backgroundColor: "var(--bg-elevated)",
                              color: "var(--text-secondary)",
                            }}
                          >
                            {r}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-3 text-right">
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => onSelectAndAnalyze(row.symbol)}
                          className="tr-btn-secondary px-2.5 py-1 text-xs"
                        >
                          Open
                        </button>
                        <button
                          type="button"
                          onClick={() => onSelectAndTrade(row.symbol)}
                          className="tr-btn-primary px-2.5 py-1 text-xs"
                        >
                          Trade
                        </button>
                      </div>
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}

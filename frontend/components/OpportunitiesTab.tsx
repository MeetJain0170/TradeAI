"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  fetchMarketRegime,
  fetchOpportunities,
  fetchWatchlistAlerts,
  scanCustomSymbols,
  type MarketRegimeResponse,
  type OpportunityItem,
  type WatchlistAlertItem,
} from "@/lib/api";
import type { WatchlistGroup } from "@/lib/useWatchlist";
import type { UIMode } from "@/lib/uiMode";
import Glass3DCard from "@/components/Glass3DCard";

const _CLIENT_SCAN_CACHE = new Map<"ALL" | "IN" | "US", OpportunityItem[]>();
const _CLIENT_SCAN_META = new Map<"ALL" | "IN" | "US", { elapsedMs?: number; source?: string }>();
let _CLIENT_REGIME_CACHE: MarketRegimeResponse | null = null;

export default function OpportunitiesTab({
  uiMode = "consumer",
  watchlists = [],
  onSelectAndAnalyze,
  onSelectAndTrade,
}: {
  uiMode?: UIMode;
  watchlists?: WatchlistGroup[];
  onSelectAndAnalyze: (symbol: string) => void;
  onSelectAndTrade: (symbol: string) => void;
}) {
  const [market, setMarket] = useState<"ALL" | "IN" | "US">("ALL");
  const [qualityFilter, setQualityFilter] = useState<"TOP" | "ALL">("TOP");
  const [sectorFilter, setSectorFilter] = useState<string>("ALL");
  const [watchlistFilter, setWatchlistFilter] = useState<string>("ALL");
  const [searchTerm, setSearchTerm] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [regime, setRegime] = useState<MarketRegimeResponse | null>(() => _CLIENT_REGIME_CACHE);
  const [items, setItems] = useState<OpportunityItem[]>(() => _CLIENT_SCAN_CACHE.get("ALL") ?? []);
  const [scanMeta, setScanMeta] = useState<{ elapsedMs?: number; source?: string }>(
    () => _CLIENT_SCAN_META.get("ALL") ?? {},
  );
  const [customItems, setCustomItems] = useState<OpportunityItem[]>([]);
  const [loading, setLoading] = useState(() => !_CLIENT_SCAN_CACHE.has("ALL"));
  const [error, setError] = useState<string | null>(null);
  const [wlAlerts, setWlAlerts] = useState<WatchlistAlertItem[]>([]);
  const [alertSummary, setAlertSummary] = useState<string | null>(null);
  const [alertMode, setAlertMode] = useState<string | null>(null);
  const [alertTierFilter, setAlertTierFilter] = useState<"ALL" | "RED" | "ORANGE" | "YELLOW">("ALL");
  const [alertsLoading, setAlertsLoading] = useState(false);
  const [alertsScanned, setAlertsScanned] = useState(false);

  const allWatchedSymbols = useMemo(() => {
    const set = new Set<string>();
    for (const wl of watchlists) {
      for (const s of wl.symbols) set.add(s.toUpperCase());
    }
    return Array.from(set);
  }, [watchlists]);

  const handleScanAlerts = useCallback(async (force = false) => {
    if (allWatchedSymbols.length === 0) return;
    setAlertsLoading(true);
    try {
      const res = await fetchWatchlistAlerts(allWatchedSymbols, force);
      setWlAlerts(res.alerts);
      setAlertSummary(res.summary ?? null);
      setAlertMode(res.mode ?? null);
      setAlertsScanned(true);
    } catch {
      setWlAlerts([]);
      setAlertSummary(null);
    } finally {
      setAlertsLoading(false);
    }
  }, [allWatchedSymbols]);

  const loadData = useCallback(async (mkt: "ALL" | "IN" | "US", force = false) => {
    const cached = _CLIENT_SCAN_CACHE.get(mkt);
    if (!force && cached && _CLIENT_REGIME_CACHE) {
      setRegime(_CLIENT_REGIME_CACHE);
      setItems(cached);
      setScanMeta(_CLIENT_SCAN_META.get(mkt) ?? {});
      setLoading(false);
      setError(null);
      setPage(1);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const [reg, opp] = await Promise.all([
        fetchMarketRegime(force),
        fetchOpportunities(mkt, force),
      ]);
      const meta = {
        elapsedMs: (opp as { scan_elapsed_ms?: number }).scan_elapsed_ms,
        source: (opp as { scan_source?: string }).scan_source,
      };
      _CLIENT_REGIME_CACHE = reg;
      _CLIENT_SCAN_CACHE.set(mkt, opp.opportunities);
      _CLIENT_SCAN_META.set(mkt, meta);
      setRegime(reg);
      setItems(opp.opportunities);
      setScanMeta(meta);
      setPage(1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scanner unavailable.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData(market);
  }, [market, loadData]);

  // If user selects a Watchlist filter and some symbols aren't in the market scan, fetch them directly
  useEffect(() => {
    if (watchlistFilter === "ALL") {
      setCustomItems([]);
      return;
    }
    const wl = watchlists.find((w) => w.id === watchlistFilter);
    if (!wl || wl.symbols.length === 0) {
      setCustomItems([]);
      return;
    }
    const known = new Set(items.map((i) => i.symbol.toUpperCase()));
    const missing = wl.symbols.filter((s) => !known.has(s.toUpperCase()));
    if (missing.length === 0) {
      setCustomItems([]);
      return;
    }
    scanCustomSymbols(missing)
      .then((res) => setCustomItems(res.opportunities))
      .catch(() => setCustomItems([]));
  }, [watchlistFilter, watchlists, items]);

  const mergedItems = useMemo(() => {
    if (customItems.length === 0) return items;
    const seen = new Set(items.map((i) => i.symbol.toUpperCase()));
    return [...items, ...customItems.filter((c) => !seen.has(c.symbol.toUpperCase()))];
  }, [items, customItems]);

  const sectors = useMemo(() => {
    const set = new Set<string>();
    for (const item of mergedItems) {
      if (item.sector) set.add(item.sector);
    }
    return Array.from(set).sort();
  }, [mergedItems]);

  const activeWatchlistSymbols = useMemo(() => {
    if (watchlistFilter === "ALL") return null;
    const wl = watchlists.find((w) => w.id === watchlistFilter);
    return wl ? new Set(wl.symbols.map((s) => s.toUpperCase())) : null;
  }, [watchlistFilter, watchlists]);

  const regimeColors =
    regime?.regime === "RISK_ON"
      ? { bg: "var(--positive-soft)", fg: "var(--positive-ink)" }
      : regime?.regime === "RISK_OFF"
        ? { bg: "var(--negative-soft)", fg: "var(--negative-ink)" }
        : { bg: "var(--caution-soft)", fg: "var(--caution-ink)" };

  const baseScoped = mergedItems.filter((r) => {
    if (activeWatchlistSymbols && !activeWatchlistSymbols.has(r.symbol.toUpperCase())) {
      return false;
    }
    if (sectorFilter !== "ALL" && r.sector !== sectorFilter) {
      return false;
    }
    return true;
  });

  const topCount = baseScoped.filter(
    (r) => r.grade === "A+" || r.grade === "A" || r.grade === "B",
  ).length;

  const q = searchTerm.trim().toUpperCase();
  const filteredItems = (
    qualityFilter === "TOP"
      ? baseScoped.filter((r) => r.grade === "A+" || r.grade === "A" || r.grade === "B")
      : baseScoped
  ).filter(
    (r) =>
      !q ||
      r.symbol.toUpperCase().includes(q) ||
      (r.name && r.name.toUpperCase().includes(q)),
  );

  const totalPages = Math.max(1, Math.ceil(filteredItems.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const visibleItems = filteredItems.slice((safePage - 1) * pageSize, safePage * pageSize);

  return (
    <section className="space-y-5 tr-fade-in">
      {regime && (
        <Glass3DCard as="div" maxTiltDeg={0.75} className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <span
                className="rounded-lg px-2.5 py-1 text-xs font-bold tracking-wide"
                style={{ backgroundColor: regimeColors.bg, color: regimeColors.fg }}
              >
                {regime.regime.replace("_", " ")}
              </span>
              <span className="text-[13.5px] leading-relaxed">{regime.guidance}</span>
            </div>
            <div
              className="flex flex-wrap items-center gap-4 font-mono text-xs tr-tabular"
              style={{ color: "var(--text-secondary)" }}
            >
              {regime.india_vix != null && <span>India VIX {regime.india_vix}</span>}
              {regime.us_vix != null && <span>US VIX {regime.us_vix}</span>}
              <span className="font-semibold" style={{ color: "var(--accent-primary)" }}>
                Size Mult {Math.round(regime.risk_multiplier * 100)}%
              </span>
            </div>
          </div>

          <div
            className="mt-4 flex flex-wrap gap-6 border-t pt-3.5 text-xs"
            style={{ borderColor: "var(--glass-border)" }}
          >
            {regime.indices.filter((i) => i.available).map((idx) => (
              <div key={idx.symbol} className="flex items-center gap-2">
                <span className="font-semibold">{idx.name}</span>
                <span className="font-mono tr-tabular" style={{ color: "var(--text-secondary)" }}>
                  {idx.price?.toLocaleString("en-IN")}
                </span>
                <span
                  className="font-mono font-semibold tr-tabular"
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
        </Glass3DCard>
      )}

      {/* AI Alert Sentinel Agent — Red / Orange / Yellow Severity Monitor */}
      {allWatchedSymbols.length > 0 && (() => {
        const resolveTier = (al: WatchlistAlertItem): "RED" | "ORANGE" | "YELLOW" => {
          if (al.severity_tier === "RED" || al.severity_tier === "ORANGE" || al.severity_tier === "YELLOW") {
            return al.severity_tier;
          }
          if (al.severity === "HIGH") return "RED";
          if (al.severity === "MEDIUM") return "ORANGE";
          return "YELLOW";
        };
        const tierCounts = {
          RED: wlAlerts.filter((a) => resolveTier(a) === "RED").length,
          ORANGE: wlAlerts.filter((a) => resolveTier(a) === "ORANGE").length,
          YELLOW: wlAlerts.filter((a) => resolveTier(a) === "YELLOW").length,
        };
        const visibleAlerts =
          alertTierFilter === "ALL"
            ? wlAlerts
            : wlAlerts.filter((a) => resolveTier(a) === alertTierFilter);

        const tierPalette = {
          RED: {
            border: "rgba(239, 68, 68, 0.55)",
            bg: "rgba(239, 68, 68, 0.12)",
            dot: "#ef4444",
            text: "#fca5a5",
            label: "RED · CRITICAL",
          },
          ORANGE: {
            border: "rgba(249, 115, 22, 0.55)",
            bg: "rgba(249, 115, 22, 0.12)",
            dot: "#f97316",
            text: "#fdba74",
            label: "ORANGE · WARNING",
          },
          YELLOW: {
            border: "rgba(234, 179, 8, 0.50)",
            bg: "rgba(234, 179, 8, 0.11)",
            dot: "#eab308",
            text: "#fde047",
            label: "YELLOW · WATCH",
          },
        } as const;

        return (
          <div className="tr-surface p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="tr-micro-label">AI Alert Sentinel Agent</span>
                  {alertMode === "agentic_llm" && (
                    <span
                      className="rounded-md px-1.5 py-0.5 font-mono text-[10px] font-semibold"
                      style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
                    >
                      Qwen3 Live Reasoning
                    </span>
                  )}
                </div>
                <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                  Monitors your {allWatchedSymbols.length} watched stock{allWatchedSymbols.length === 1 ? "" : "s"} across volatility shifts, price action, news catalysts, ML win probabilities &amp; earnings — graded Red, Orange &amp; Yellow.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void handleScanAlerts(alertsScanned)}
                disabled={alertsLoading}
                className="tr-btn-secondary px-3.5 py-1.5 text-xs"
              >
                {alertsLoading ? "Sentinel Scanning…" : alertsScanned ? "Re-run AI Sentinel" : "Run AI Alert Sentinel"}
              </button>
            </div>

            {alertsScanned && (
              <div className="mt-3 space-y-3">
                {alertSummary && (
                  <div
                    className="rounded-lg border px-3 py-2 text-xs leading-relaxed"
                    style={{
                      borderColor: "var(--glass-border)",
                      backgroundColor: "var(--glass-tile)",
                      color: "var(--text-primary)",
                    }}
                  >
                    {alertSummary}
                  </div>
                )}

                {wlAlerts.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    {(["ALL", "RED", "ORANGE", "YELLOW"] as const).map((tier) => {
                      const active = alertTierFilter === tier;
                      const count = tier === "ALL" ? wlAlerts.length : tierCounts[tier];
                      const pal = tier === "ALL" ? null : tierPalette[tier];
                      return (
                        <button
                          key={tier}
                          type="button"
                          onClick={() => setAlertTierFilter(tier)}
                          className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition-opacity"
                          style={{
                            borderColor: active
                              ? pal?.border ?? "var(--accent-primary)"
                              : "var(--glass-border)",
                            backgroundColor: active
                              ? pal?.bg ?? "var(--accent-soft)"
                              : "var(--glass-tile)",
                            color: active
                              ? pal?.text ?? "var(--accent-primary)"
                              : "var(--text-secondary)",
                            opacity: active ? 1 : 0.8,
                          }}
                        >
                          {pal && (
                            <span
                              className="h-2 w-2 rounded-full"
                              style={{ backgroundColor: pal.dot }}
                            />
                          )}
                          {tier === "ALL" ? `All (${count})` : `${tier} (${count})`}
                        </button>
                      );
                    })}
                  </div>
                )}

                {visibleAlerts.length === 0 ? (
                  <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                    {wlAlerts.length === 0
                      ? "No elevated risks or actionable warnings detected across your watchlists right now."
                      : `No ${alertTierFilter} alerts active right now.`}
                  </p>
                ) : (
                  <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                    {visibleAlerts.slice(0, 12).map((al, idx) => {
                      const tier = resolveTier(al);
                      const pal = tierPalette[tier];
                      return (
                        <div
                          key={`${al.symbol}-${al.type}-${idx}`}
                          className="flex flex-col justify-between rounded-xl border p-3.5"
                          style={{
                            borderColor: pal.border,
                            backgroundColor: pal.bg,
                          }}
                        >
                          <div>
                            <div className="flex items-center justify-between gap-2">
                              <div className="flex items-center gap-2">
                                <span
                                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                                  style={{ backgroundColor: pal.dot, boxShadow: `0 0 8px ${pal.dot}` }}
                                />
                                <span className="font-mono text-xs font-bold">{al.symbol}</span>
                              </div>
                              <span
                                className="rounded px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wide"
                                style={{ backgroundColor: "rgba(0,0,0,0.28)", color: pal.text }}
                              >
                                {pal.label}
                              </span>
                            </div>

                            {al.category && (
                              <div className="mt-1.5 text-[10px] font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                                {al.category}
                              </div>
                            )}

                            <p className="mt-0.5 text-xs font-semibold" style={{ color: pal.text }}>
                              {al.title}
                            </p>
                            <p className="mt-1 text-[11.5px] leading-snug" style={{ color: "var(--text-primary)" }}>
                              {al.detail}
                            </p>
                            {al.recommended_action && (
                              <p
                                className="mt-2 rounded-md px-2 py-1 text-[11px] font-medium"
                                style={{ backgroundColor: "rgba(0,0,0,0.22)", color: "var(--text-secondary)" }}
                              >
                                Action: {al.recommended_action}
                              </p>
                            )}
                          </div>
                          <button
                            type="button"
                            onClick={() => onSelectAndAnalyze(al.symbol)}
                            className="tr-btn-secondary mt-2.5 w-full py-1 text-[11px]"
                          >
                            Analyze {al.symbol}
                          </button>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })()}

      <div className="tr-surface p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="tr-section-title">
                Global AI Opportunity Scanner · Full NSE &amp; US Markets
              </h2>
              {scanMeta.elapsedMs != null && (
                <span
                  className="rounded-md border px-2 py-0.5 font-mono text-[11px]"
                  style={{
                    borderColor: "var(--glass-border)",
                    backgroundColor: "var(--glass-tile)",
                    color: "var(--accent-primary)",
                  }}
                >
                  {baseScoped.length.toLocaleString()} stocks in {(scanMeta.elapsedMs / 1000).toFixed(1)}s
                </span>
              )}
            </div>
            <p className="mt-0.5 text-[13px]" style={{ color: "var(--text-secondary)" }}>
              <strong>Top Picks</strong> shows Grade A+/A/B leaders ·{" "}
              <strong>All Scanned</strong> shows all {baseScoped.length.toLocaleString()} stocks in scope
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value);
                setPage(1);
              }}
              placeholder="Search ticker or name…"
              className="tr-input w-40 px-2.5 py-1.5 font-mono text-xs"
            />

            <select
              aria-label="Filter by sector"
              value={sectorFilter}
              onChange={(e) => {
                setSectorFilter(e.target.value);
                setPage(1);
              }}
              className="tr-input max-w-[170px] px-2.5 py-1.5 text-xs font-medium"
              style={{ backgroundColor: "var(--bg-canvas)" }}
            >
              <option value="ALL">All Sectors ({sectors.length})</option>
              {sectors.map((sec) => (
                <option key={sec} value={sec}>
                  {sec}
                </option>
              ))}
            </select>

            <select
              aria-label="Filter by watchlist"
              value={watchlistFilter}
              onChange={(e) => {
                setWatchlistFilter(e.target.value);
                setPage(1);
              }}
              className="tr-input max-w-[170px] px-2.5 py-1.5 text-xs font-medium"
              style={{ backgroundColor: "var(--bg-canvas)" }}
            >
              <option value="ALL">All Market Stocks</option>
              {watchlists.map((w) => (
                <option key={w.id} value={w.id}>
                  Watchlist: {w.name} ({w.symbols.length})
                </option>
              ))}
            </select>

            <div
              className="inline-flex rounded-xl border p-0.5"
              style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
            >
              {(
                [
                  { id: "TOP", label: `Top Picks (A & B) · ${topCount}` },
                  { id: "ALL", label: `All Scanned · ${baseScoped.length}` },
                ] as const
              ).map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => {
                    setQualityFilter(f.id);
                    setPage(1);
                  }}
                  className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold"
                  style={{
                    backgroundColor: qualityFilter === f.id ? "var(--accent-soft)" : "transparent",
                    color: qualityFilter === f.id ? "var(--accent-primary)" : "var(--text-secondary)",
                  }}
                >
                  {f.label}
                </button>
              ))}
            </div>

            <div
              className="inline-flex rounded-xl border p-0.5"
              style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
            >
              {(["ALL", "IN", "US"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => {
                    setMarket(m);
                    setSectorFilter("ALL");
                  }}
                  className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold"
                  style={{
                    backgroundColor: market === m ? "var(--accent-soft)" : "transparent",
                    color: market === m ? "var(--accent-primary)" : "var(--text-secondary)",
                  }}
                >
                  {m === "ALL" ? "All" : m === "IN" ? "India NSE" : "US"}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => void loadData(market, true)}
              disabled={loading}
              className="tr-btn-secondary px-3.5 py-1.5 text-xs"
            >
              {loading ? "Scanning…" : "Rescan"}
            </button>
          </div>
        </div>

        {error && (
          <div
            className="mt-4 rounded-xl border p-3.5 text-xs"
            style={{
              borderColor: "var(--bearish)",
              backgroundColor: "var(--negative-soft)",
              color: "var(--negative-ink)",
            }}
          >
            {error}
          </div>
        )}

        {loading && items.length === 0 ? (
          <div className="mt-5 space-y-2.5">
            {[1, 2, 3, 4, 5].map((n) => (
              <div
                key={n}
                className="h-12 animate-pulse rounded-xl"
                style={{ backgroundColor: "var(--glass-tile)" }}
              />
            ))}
          </div>
        ) : (
          <div className="mt-5 overflow-x-auto">
            <table className="w-full text-left text-[13px]">
              <thead className="border-b" style={{ borderColor: "var(--glass-border)" }}>
                <tr>
                  <th className="tr-micro-label py-3 pr-4">Symbol &amp; Sector</th>
                  <th className="tr-micro-label py-3 pr-4">Conviction</th>
                  <th className="tr-micro-label py-3 pr-4">Price</th>
                  <th className="tr-micro-label py-3 pr-4">
                    {uiMode === "dev" ? "60D RS vs Index" : "60D vs Market"}
                  </th>
                  <th className="tr-micro-label py-3 pr-4">RSI</th>
                  <th className="tr-micro-label py-3 pr-4">
                    {uiMode === "dev" ? "R:R" : "Reward/Risk"}
                  </th>
                  <th className="tr-micro-label py-3 pr-4">Key Signals</th>
                  <th className="tr-micro-label py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: "var(--glass-border)" }}>
                {visibleItems.map((row) => {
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
                      ? "var(--accent-primary)"
                      : isC
                        ? "var(--caution-ink)"
                        : "var(--negative-ink)";

                  return (
                    <tr
                      key={row.symbol}
                      className="transition-colors duration-150 hover:bg-white/[0.03] light:hover:bg-slate-900/[0.03]"
                      style={{ borderColor: "var(--glass-border)" }}
                    >
                      <td className="py-3.5 pr-4">
                        <div className="font-mono text-sm font-semibold">{row.symbol}</div>
                        <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
                          {row.market} · {row.sector ?? "Equities"}
                        </div>
                      </td>
                      <td className="py-3.5 pr-4">
                        <span
                          className="inline-flex items-center rounded-md px-2.5 py-1 font-mono text-xs font-semibold tr-tabular"
                          style={{
                            backgroundColor: badgeBg,
                            color: badgeFg,
                            boxShadow:
                              row.grade === "A+"
                                ? "0 0 14px rgba(16, 185, 129, 0.20)"
                                : "none",
                          }}
                        >
                          {row.grade} · {row.conviction_score}
                        </span>
                      </td>
                      <td className="py-3.5 pr-4 font-mono tr-tabular">
                        <div className="font-semibold">
                          {row.currency}
                          {row.price.toLocaleString("en-IN")}
                        </div>
                        <div
                          className="text-xs"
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
                        className="py-3.5 pr-4 font-mono font-semibold tr-tabular"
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
                      <td className="py-3.5 pr-4 font-mono tr-tabular">{row.rsi}</td>
                      <td
                        className="py-3.5 pr-4 font-mono font-semibold tr-tabular"
                        style={{ color: "var(--accent-primary)" }}
                      >
                        {row.risk_reward}x
                      </td>
                      <td className="py-3.5 pr-4">
                        <div className="flex flex-wrap gap-1.5">
                          {row.reasons.map((r, i) => (
                            <span
                              key={i}
                              className="tr-glass-tile px-2 py-0.5 text-[11px] font-medium"
                              style={{ color: "var(--text-secondary)" }}
                            >
                              {r}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="py-3.5 text-right">
                        <div className="flex justify-end gap-2">
                          <button
                            type="button"
                            onClick={() => onSelectAndAnalyze(row.symbol)}
                            className="tr-btn-secondary px-3 py-1.5 text-xs"
                          >
                            Open
                          </button>
                          <button
                            type="button"
                            onClick={() => onSelectAndTrade(row.symbol)}
                            className="tr-btn-primary px-3 py-1.5 text-xs"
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

            {totalPages > 1 && (
              <div
                className="mt-4 flex items-center justify-between border-t pt-3 text-xs"
                style={{ borderColor: "var(--glass-border)", color: "var(--text-secondary)" }}
              >
                <span className="font-mono">
                  Showing {(safePage - 1) * pageSize + 1}–{Math.min(safePage * pageSize, filteredItems.length)} of {filteredItems.length} stocks
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={safePage <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    className="tr-btn-secondary px-3 py-1 text-xs disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <span className="font-mono">
                    Page {safePage} / {totalPages}
                  </span>
                  <button
                    type="button"
                    disabled={safePage >= totalPages}
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    className="tr-btn-secondary px-3 py-1 text-xs disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

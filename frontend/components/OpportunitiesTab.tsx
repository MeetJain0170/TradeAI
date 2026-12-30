"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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

// Friendly search aliases so investors searching common terms ("pharma", "banks", "it", "auto", "defense", "fmcg")
// always find matching TradingView / GICS / NIFTY sectors immediately.
const SECTOR_ALIASES: Record<string, string[]> = {
  "health technology": ["pharma", "pharmaceuticals", "healthcare", "biotech", "medtech", "drugs", "hospitals"],
  "health services": ["healthcare", "hospitals", "diagnostics", "pharma", "medical"],
  "healthcare": ["pharma", "pharmaceuticals", "biotech", "hospitals", "medical"],
  "finance": ["bank", "banking", "banks", "nbfc", "insurance", "financial", "fintech", "brokerage"],
  "financial services": ["bank", "banking", "banks", "nbfc", "insurance", "finance", "fintech"],
  "electronic technology": ["tech", "it", "semiconductors", "chips", "hardware", "defense", "aerospace", "electronics"],
  "technology services": ["tech", "it", "software", "saas", "cloud", "ai", "internet", "cybersecurity"],
  "information technology": ["it", "tech", "software", "saas", "cloud", "ai"],
  "producer manufacturing": ["industrials", "manufacturing", "defense", "capital goods", "engineering", "auto", "machinery"],
  "process industries": ["chemicals", "metals", "steel", "cement", "paper", "agri", "materials"],
  "non-energy minerals": ["metals", "mining", "steel", "aluminium", "copper", "gold", "materials"],
  "energy minerals": ["oil", "gas", "energy", "petroleum", "coal", "refining"],
  "utilities": ["power", "electricity", "renewable", "solar", "gas", "water", "energy"],
  "consumer non-durables": ["fmcg", "food", "beverages", "tobacco", "personal care", "consumer"],
  "consumer durables": ["auto", "automobiles", "ev", "appliances", "home", "furniture", "consumer"],
  "consumer services": ["hotels", "travel", "media", "hospitality", "restaurants", "entertainment"],
  "retail trade": ["retail", "ecommerce", "stores", "apparel", "consumer"],
  "communications": ["telecom", "telecommunications", "5g", "wireless", "media"],
  "transportation": ["logistics", "airlines", "shipping", "railways", "ports", "freight"],
  "commercial services": ["b2b", "consulting", "staffing", "services", "advertising"],
  "industrial services": ["infrastructure", "infra", "epc", "construction", "oilfield", "engineering"],
  "distribution services": ["wholesale", "supply chain", "logistics", "distributors"],
  "real estate": ["reit", "realty", "housing", "property", "construction"],
};

function sectorMatchesQuery(sectorName: string, rawQuery: string): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const low = sectorName.toLowerCase();
  if (low.includes(q)) return true;
  const aliases = SECTOR_ALIASES[low];
  if (aliases && aliases.some((a) => a.includes(q) || q.includes(a))) return true;
  return false;
}

function normalizeTickerSet(symbols: string[]): Set<string> {
  const set = new Set<string>();
  for (const raw of symbols) {
    const up = raw.trim().toUpperCase();
    if (!up) continue;
    set.add(up);
    if (up.endsWith(".NS") || up.endsWith(".BO")) {
      set.add(up.slice(0, -3));
    }
  }
  return set;
}

function matchesWatchlist(symbol: string, normalizedSet: Set<string>): boolean {
  const up = symbol.trim().toUpperCase();
  if (normalizedSet.has(up)) return true;
  if ((up.endsWith(".NS") || up.endsWith(".BO")) && normalizedSet.has(up.slice(0, -3))) {
    return true;
  }
  return false;
}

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
  const [sectorFilter, setSectorFilter] = useState<string>("ALL");
  const [sectorMenuOpen, setSectorMenuOpen] = useState(false);
  const [sectorSearch, setSectorSearch] = useState("");
  const [watchlistFilter, setWatchlistFilter] = useState<string>("ALL");
  const [wlMenuOpen, setWlMenuOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const sectorMenuRef = useRef<HTMLDivElement | null>(null);
  const wlMenuRef = useRef<HTMLDivElement | null>(null);
  const scanReqIdRef = useRef(0);

  useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      if (sectorMenuRef.current && !sectorMenuRef.current.contains(e.target as Node)) {
        setSectorMenuOpen(false);
      }
      if (wlMenuRef.current && !wlMenuRef.current.contains(e.target as Node)) {
        setWlMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setSectorMenuOpen(false);
        setWlMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const [regime, setRegime] = useState<MarketRegimeResponse | null>(() => _CLIENT_REGIME_CACHE);
  const [items, setItems] = useState<OpportunityItem[]>(() => _CLIENT_SCAN_CACHE.get("ALL") ?? []);
  const [scanMeta, setScanMeta] = useState<{ elapsedMs?: number; source?: string }>(
    () => _CLIENT_SCAN_META.get("ALL") ?? {},
  );
  const [customItems, setCustomItems] = useState<OpportunityItem[]>([]);
  const [customLoading, setCustomLoading] = useState(false);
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
    const reqId = ++scanReqIdRef.current;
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
      if (reqId !== scanReqIdRef.current) return;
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
      if (reqId !== scanReqIdRef.current) return;
      setError(err instanceof Error ? err.message : "Scanner unavailable.");
    } finally {
      if (reqId === scanReqIdRef.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData(market);
  }, [market, loadData]);

  // If user selects a Watchlist filter and some symbols aren't in the market scan, fetch them directly
  useEffect(() => {
    if (watchlistFilter === "ALL") {
      setCustomItems([]);
      setCustomLoading(false);
      return;
    }
    const wl = watchlists.find((w) => w.id === watchlistFilter);
    if (!wl || wl.symbols.length === 0) {
      setCustomItems([]);
      setCustomLoading(false);
      return;
    }
    const known = normalizeTickerSet(items.map((i) => i.symbol));
    const missing = wl.symbols.filter((s) => !matchesWatchlist(s, known));
    if (missing.length === 0) {
      setCustomItems([]);
      setCustomLoading(false);
      return;
    }
    let cancelled = false;
    setCustomLoading(true);
    scanCustomSymbols(missing)
      .then((res) => {
        if (!cancelled) setCustomItems(res.opportunities ?? []);
      })
      .catch(() => {
        if (!cancelled) setCustomItems([]);
      })
      .finally(() => {
        if (!cancelled) setCustomLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [watchlistFilter, watchlists, items]);

  const mergedItems = useMemo(() => {
    if (customItems.length === 0) return items;
    const seen = new Set(items.map((i) => i.symbol.toUpperCase()));
    return [...items, ...customItems.filter((c) => !seen.has(c.symbol.toUpperCase()))];
  }, [items, customItems]);

  const sectorCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of mergedItems) {
      const sec = (item.sector || "Equities").trim();
      if (sec) counts.set(sec, (counts.get(sec) ?? 0) + 1);
      const ind = String((item as { industry?: string }).industry || "").trim();
      if (ind && ind !== sec) {
        counts.set(ind, (counts.get(ind) ?? 0) + 1);
      }
    }
    // Strictly sorted A -> Z alphabetically
    return Array.from(counts.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  }, [mergedItems]);

  const filteredSectorCounts = useMemo(
    () => sectorCounts.filter(([sec]) => sectorMatchesQuery(sec, sectorSearch)),
    [sectorCounts, sectorSearch],
  );

  const activeWatchlistObj = useMemo(
    () => (watchlistFilter === "ALL" ? null : watchlists.find((w) => w.id === watchlistFilter) ?? null),
    [watchlistFilter, watchlists],
  );

  const activeWatchlistSymbols = useMemo(() => {
    if (!activeWatchlistObj) return null;
    return normalizeTickerSet(activeWatchlistObj.symbols);
  }, [activeWatchlistObj]);

  const regimeColors =
    regime?.regime === "RISK_ON"
      ? { bg: "var(--positive-soft)", fg: "var(--positive-ink)" }
      : regime?.regime === "RISK_OFF"
        ? { bg: "var(--negative-soft)", fg: "var(--negative-ink)" }
        : { bg: "var(--caution-soft)", fg: "var(--caution-ink)" };

  const baseScoped = mergedItems.filter((r) => {
    if (activeWatchlistSymbols && !matchesWatchlist(r.symbol, activeWatchlistSymbols)) {
      return false;
    }
    if (sectorFilter !== "ALL") {
      const sec = (r.sector || "Equities").trim();
      const ind = String((r as { industry?: string }).industry || "").trim();
      if (sec !== sectorFilter && ind !== sectorFilter) {
        return false;
      }
    }
    return true;
  });

  const q = searchTerm.trim().toUpperCase();
  const filteredItems = baseScoped.filter(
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

      {/* AI Alert Sentinel Agent - Red / Orange / Yellow Severity Monitor */}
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
            border: "var(--bearish)",
            bg: "var(--negative-soft)",
            dot: "var(--bearish)",
            text: "var(--negative-ink)",
            label: "RED · CRITICAL",
          },
          ORANGE: {
            border: "var(--caution)",
            bg: "var(--caution-soft)",
            dot: "var(--caution)",
            text: "var(--caution-ink)",
            label: "ORANGE · WARNING",
          },
          YELLOW: {
            border: "var(--accent-ring)",
            bg: "var(--accent-soft)",
            dot: "var(--accent-primary)",
            text: "var(--accent-primary)",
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
                  Monitors your {allWatchedSymbols.length} watched stock{allWatchedSymbols.length === 1 ? "" : "s"} across volatility shifts, price action, news catalysts, ML win probabilities &amp; earnings - graded Red, Orange &amp; Yellow.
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
                                style={{ backgroundColor: "var(--bg-canvas)", color: pal.text, border: "1px solid var(--glass-border)" }}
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
                                className="mt-2 rounded-md border px-2 py-1 text-[11px] font-medium"
                                style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--glass-border)", color: "var(--text-secondary)" }}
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
              Ranked highest conviction first across {baseScoped.length.toLocaleString()} stocks in view
            </p>
          </div>

          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value);
                setPage(1);
              }}
              placeholder="Search ticker or name…"
              className="tr-input w-full px-3 py-2 font-mono text-xs sm:w-44 sm:py-1.5"
            />

            {/* Simple Scope Bar: All Stocks | Watchlist | Sectors */}
            <button
              type="button"
              onClick={() => {
                setWatchlistFilter("ALL");
                setSectorFilter("ALL");
                setSectorSearch("");
                setSectorMenuOpen(false);
                setWlMenuOpen(false);
                setPage(1);
              }}
              className="tr-press rounded-xl border px-3 py-1.5 text-xs font-semibold"
              style={{
                backgroundColor:
                  watchlistFilter === "ALL" && sectorFilter === "ALL"
                    ? "var(--accent-soft)"
                    : "var(--glass-tile)",
                borderColor:
                  watchlistFilter === "ALL" && sectorFilter === "ALL"
                    ? "var(--accent-primary)"
                    : "var(--glass-border)",
                color:
                  watchlistFilter === "ALL" && sectorFilter === "ALL"
                    ? "var(--accent-primary)"
                    : "var(--text-secondary)",
              }}
            >
              All Stocks
            </button>

            {/* Watchlist Dropdown */}
            <div ref={wlMenuRef} className="relative z-30">
              <button
                type="button"
                aria-label="Filter by watchlist"
                aria-expanded={wlMenuOpen}
                onClick={() => {
                  setWlMenuOpen((o) => !o);
                  setSectorMenuOpen(false);
                }}
                className="tr-input tr-press flex min-w-0 max-w-[210px] items-center justify-between gap-2 px-3 py-1.5 text-xs font-medium sm:min-w-[140px]"
                style={{
                  backgroundColor: watchlistFilter !== "ALL" ? "var(--accent-soft)" : undefined,
                  borderColor:
                    watchlistFilter !== "ALL" || wlMenuOpen
                      ? "var(--accent-primary)"
                      : "var(--glass-border)",
                  color: watchlistFilter !== "ALL" ? "var(--accent-primary)" : undefined,
                }}
              >
                <span className="truncate">
                  {activeWatchlistObj
                    ? `${activeWatchlistObj.name} (${activeWatchlistObj.symbols.length})`
                    : "Watchlist"}
                </span>
                <svg
                  className={`h-3.5 w-3.5 shrink-0 transition-transform duration-150 ${wlMenuOpen ? "rotate-180" : ""}`}
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2}
                >
                  <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                </svg>
              </button>

              {wlMenuOpen && (
                <div
                  onWheel={(e) => e.stopPropagation()}
                  className="tr-fade-in absolute left-0 z-[90] mt-2 max-h-72 w-[min(16rem,calc(100vw-2rem))] overflow-y-auto overscroll-contain rounded-xl border p-1.5 space-y-0.5 sm:w-60"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-strong)",
                    boxShadow: "0 22px 52px rgba(0, 0, 0, 0.45)",
                  }}
                >
                  {watchlists.length === 0 ? (
                    <div className="px-3 py-4 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                      No watchlists created yet.
                    </div>
                  ) : (
                    watchlists.map((w) => {
                      const active = watchlistFilter === w.id;
                      return (
                        <button
                          key={w.id}
                          type="button"
                          onClick={() => {
                            setWatchlistFilter(w.id);
                            setSectorFilter("ALL");
                            setSearchTerm("");
                            setWlMenuOpen(false);
                            setPage(1);
                          }}
                          className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-xs font-medium transition-colors"
                          style={{
                            backgroundColor: active ? "var(--accent-soft)" : "transparent",
                            color: active ? "var(--accent-primary)" : "var(--text-primary)",
                          }}
                        >
                          <span className="truncate">{w.name}</span>
                          <span className="shrink-0 font-mono text-[11px] tr-tabular" style={{ color: "var(--text-muted)" }}>
                            {w.symbols.length}
                          </span>
                        </button>
                      );
                    })
                  )}
                </div>
              )}
            </div>

            {/* Alphabetical Searchable Sectors Dropdown */}
            <div ref={sectorMenuRef} className="relative z-30">
              <button
                type="button"
                aria-label="Filter by sector"
                aria-expanded={sectorMenuOpen}
                onClick={() => {
                  setSectorMenuOpen((o) => !o);
                  setWlMenuOpen(false);
                }}
                className="tr-input tr-press flex min-w-0 max-w-[215px] items-center justify-between gap-2 px-3 py-1.5 text-xs font-medium sm:min-w-[155px]"
                style={{
                  backgroundColor: sectorFilter !== "ALL" ? "var(--accent-soft)" : undefined,
                  borderColor:
                    sectorFilter !== "ALL" || sectorMenuOpen
                      ? "var(--accent-primary)"
                      : "var(--glass-border)",
                  color: sectorFilter !== "ALL" ? "var(--accent-primary)" : undefined,
                }}
              >
                <span className="truncate">
                  {sectorFilter === "ALL"
                    ? `Sectors (${sectorCounts.length})`
                    : sectorFilter}
                </span>
                <svg
                  className={`h-3.5 w-3.5 shrink-0 transition-transform duration-150 ${sectorMenuOpen ? "rotate-180" : ""}`}
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={2}
                >
                  <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                </svg>
              </button>

              {sectorMenuOpen && (
                <div
                  className="tr-fade-in absolute right-0 z-[90] mt-2 w-[min(17.5rem,calc(100vw-2.5rem))] overflow-hidden rounded-xl border sm:left-0 sm:right-auto sm:w-72"
                  style={{
                    backgroundColor: "var(--bg-surface)",
                    borderColor: "var(--border-strong)",
                    boxShadow: "0 22px 52px rgba(0, 0, 0, 0.45)",
                  }}
                >
                  <div className="border-b p-2" style={{ borderColor: "var(--glass-border)" }}>
                    <input
                      type="text"
                      autoFocus
                      value={sectorSearch}
                      onChange={(e) => setSectorSearch(e.target.value)}
                      placeholder="Search sectors A-Z (Pharma, Banks, IT…)"
                      className="tr-input w-full px-2.5 py-1.5 text-xs"
                    />
                  </div>
                  <div
                    onWheel={(e) => e.stopPropagation()}
                    className="max-h-72 overflow-y-auto overscroll-contain p-1.5 space-y-0.5"
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setSectorFilter("ALL");
                        setSectorSearch("");
                        setSectorMenuOpen(false);
                        setPage(1);
                      }}
                      className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-xs font-semibold transition-colors"
                      style={{
                        backgroundColor: sectorFilter === "ALL" ? "var(--accent-soft)" : "transparent",
                        color: sectorFilter === "ALL" ? "var(--accent-primary)" : "var(--text-primary)",
                      }}
                    >
                      <span>All Sectors</span>
                      <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {mergedItems.length.toLocaleString()}
                      </span>
                    </button>

                    {filteredSectorCounts.length === 0 ? (
                      <div className="px-3 py-4 text-center text-xs" style={{ color: "var(--text-muted)" }}>
                        No sector matches &ldquo;{sectorSearch}&rdquo;.
                      </div>
                    ) : (
                      filteredSectorCounts.map(([sec, count]) => {
                        const active = sectorFilter === sec;
                        return (
                          <button
                            key={sec}
                            type="button"
                            onClick={() => {
                              setSectorFilter(sec);
                              setWatchlistFilter("ALL");
                              setSectorMenuOpen(false);
                              setPage(1);
                            }}
                            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium transition-colors"
                            style={{
                              backgroundColor: active ? "var(--accent-soft)" : "transparent",
                              color: active ? "var(--accent-primary)" : "var(--text-primary)",
                            }}
                          >
                            <span className="truncate">{sec}</span>
                            <span className="shrink-0 font-mono text-[11px] tr-tabular" style={{ color: "var(--text-muted)" }}>
                              {count}
                            </span>
                          </button>
                        );
                      })
                    )}
                  </div>
                </div>
              )}
            </div>

            {/* India / US Market Switch */}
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
                    setPage(1);
                  }}
                  className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold"
                  style={{
                    backgroundColor: market === m ? "var(--accent-soft)" : "transparent",
                    color: market === m ? "var(--accent-primary)" : "var(--text-secondary)",
                  }}
                >
                  {m === "ALL" ? "All" : m === "IN" ? "India" : "US"}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => void loadData(market, true)}
              disabled={loading}
              className="tr-btn-secondary px-3 py-1.5 text-xs"
            >
              {loading ? "Scanning…" : "Rescan"}
            </button>
          </div>
        </div>

        {(activeWatchlistObj || sectorFilter !== "ALL" || customLoading) && (
          <div className="mt-3.5 flex flex-wrap items-center gap-2 text-xs">
            {activeWatchlistObj && (
              <span
                className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-medium"
                style={{
                  backgroundColor: "var(--accent-soft)",
                  borderColor: "var(--accent-ring)",
                  color: "var(--accent-primary)",
                }}
              >
                <span>
                  Watchlist: {activeWatchlistObj.name} ({baseScoped.length}/{activeWatchlistObj.symbols.length} loaded)
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setWatchlistFilter("ALL");
                    setPage(1);
                  }}
                  aria-label="Clear watchlist filter"
                  className="ml-0.5 font-bold hover:opacity-75"
                >
                  ×
                </button>
              </span>
            )}
            {sectorFilter !== "ALL" && (
              <span
                className="inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 font-medium"
                style={{
                  backgroundColor: "var(--accent-soft)",
                  borderColor: "var(--accent-ring)",
                  color: "var(--accent-primary)",
                }}
              >
                <span>Sector: {sectorFilter}</span>
                <button
                  type="button"
                  onClick={() => {
                    setSectorFilter("ALL");
                    setPage(1);
                  }}
                  aria-label="Clear sector filter"
                  className="ml-0.5 font-bold hover:opacity-75"
                >
                  ×
                </button>
              </span>
            )}
            {customLoading && (
              <span className="font-mono text-[11px]" style={{ color: "var(--text-secondary)" }}>
                Fetching missing watchlist stocks…
              </span>
            )}
          </div>
        )}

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
          <div className="mt-5">
            {/* Native Mobile Card List (<768px) - designed for phone ratio instead of cramped 8-col table */}
            <div className="space-y-3 md:hidden">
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
                  <div
                    key={row.symbol}
                    className="tr-glass-tile p-3.5 space-y-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-sm font-bold">{row.symbol}</span>
                          <span
                            className="rounded-md px-2 py-0.5 font-mono text-[11px] font-bold tr-tabular"
                            style={{ backgroundColor: badgeBg, color: badgeFg }}
                          >
                            {row.grade} · {row.conviction_score}
                          </span>
                        </div>
                        <div className="mt-0.5 truncate text-[11.5px]" style={{ color: "var(--text-muted)" }}>
                          {row.market} · {row.sector ?? "Equities"}
                        </div>
                      </div>
                      <div className="shrink-0 text-right font-mono tr-tabular">
                        <div className="text-sm font-bold">
                          {row.currency}
                          {row.price.toLocaleString("en-IN")}
                        </div>
                        <div
                          className="text-xs font-semibold"
                          style={{
                            color: row.day_change_pct >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
                          }}
                        >
                          {row.day_change_pct >= 0 ? "+" : ""}
                          {row.day_change_pct}%
                        </div>
                      </div>
                    </div>

                    <div
                      className="grid grid-cols-3 gap-2 rounded-xl border px-2.5 py-2 text-center font-mono text-xs tr-tabular"
                      style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--glass-border)" }}
                    >
                      <div>
                        <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>60D vs Mkt</div>
                        <div
                          className="font-semibold"
                          style={{ color: row.relative_strength_60d >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}
                        >
                          {row.relative_strength_60d >= 0 ? "+" : ""}
                          {row.relative_strength_60d}%
                        </div>
                      </div>
                      <div>
                        <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>RSI</div>
                        <div className="font-semibold">{row.rsi}</div>
                      </div>
                      <div>
                        <div className="font-sans text-[10px]" style={{ color: "var(--text-muted)" }}>R:R</div>
                        <div className="font-semibold" style={{ color: "var(--accent-primary)" }}>{row.risk_reward}x</div>
                      </div>
                    </div>

                    {row.reasons.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {row.reasons.slice(0, 3).map((r, i) => (
                          <span
                            key={i}
                            className="rounded-md border px-2 py-0.5 text-[11px]"
                            style={{ borderColor: "var(--glass-border)", color: "var(--text-secondary)" }}
                          >
                            {r}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="grid grid-cols-2 gap-2">
                      <button
                        type="button"
                        onClick={() => onSelectAndAnalyze(row.symbol)}
                        className="tr-btn-secondary min-h-[42px] py-2 text-xs font-semibold"
                      >
                        Open Plan
                      </button>
                      <button
                        type="button"
                        onClick={() => onSelectAndTrade(row.symbol)}
                        className="tr-btn-primary min-h-[42px] py-2 text-xs font-semibold"
                      >
                        Paper Trade
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Tablet & Desktop Table (>=768px) */}
            <div className="hidden overflow-x-auto md:block">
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
            </div>

            {totalPages > 1 && (
              <div
                className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t pt-3 text-xs"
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

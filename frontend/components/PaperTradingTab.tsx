"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  approveTradeProposal,
  executeBasketRebalance,
  executePaperOrder,
  fetchAuditTrail,
  fetchBasketPresets,
  fetchPaperPortfolio,
  fetchPortfolioRiskStatus,
  fetchPortfolioXRay,
  fetchTradeReflection,
  previewBasketRebalance,
  rejectTradeProposal,
  triggerEmergencyKillSwitch,
  type AuditTrailEvent,
  type BasketDiffItem,
  type BasketPreset,
  type MultiAgentAnalysisResponse,
  type PaperPortfolioSnapshot,
  type PortfolioRiskStatus,
  type PortfolioXRayResponse,
  type TradeReflectionResponse,
} from "@/lib/api";
import { currencySymbolFor } from "@/lib/currency";
import type { UIMode } from "@/lib/uiMode";
import Glass3DCard from "@/components/Glass3DCard";

function fmtNum(val: number | null | undefined, symbol = "₹"): string {
  if (val == null || Number.isNaN(val)) return "-";
  const sign = val < 0 ? "-" : "";
  return `${sign}${symbol}${Math.abs(val).toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export default function PaperTradingTab({
  uiMode = "consumer",
  selectedSymbol,
  currentPrice,
  agentResult,
}: {
  uiMode?: UIMode;
  selectedSymbol: string;
  currentPrice: number | null;
  agentResult: MultiAgentAnalysisResponse | null;
}) {
  const [portfolio, setPortfolio] = useState<PaperPortfolioSnapshot | null>(null);
  const [reflection, setReflection] = useState<TradeReflectionResponse | null>(null);
  const [riskStatus, setRiskStatus] = useState<PortfolioRiskStatus | null>(null);
  const [xray, setXray] = useState<PortfolioXRayResponse | null>(null);
  const [confirmKill, setConfirmKill] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [ticketSymbol, setTicketSymbol] = useState<string>(selectedSymbol);
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [qty, setQty] = useState<string>("10");
  const [price, setPrice] = useState<string>("");
  const [stopLoss, setStopLoss] = useState<string>("");
  const [targetPrice, setTargetPrice] = useState<string>("");
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [baskets, setBaskets] = useState<BasketPreset[]>([]);
  const [selectedBasketId, setSelectedBasketId] = useState<string>("");
  const [basketBudget, setBasketBudget] = useState<string>("200000");
  const [basketDiffs, setBasketDiffs] = useState<BasketDiffItem[] | null>(null);
  const [basketBusy, setBasketBusy] = useState(false);
  const [auditEvents, setAuditEvents] = useState<AuditTrailEvent[]>([]);
  const [subTab, setSubTab] = useState<"desk" | "risk" | "history">("desk");
  const [basketMenuOpen, setBasketMenuOpen] = useState(false);
  const ticketRef = useRef<HTMLDivElement | null>(null);
  const basketMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      if (basketMenuRef.current && !basketMenuRef.current.contains(e.target as Node)) {
        setBasketMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setBasketMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const curSym = currencySymbolFor(ticketSymbol);

  const loadPortfolio = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [data, refl, risk, xr, presets, audits] = await Promise.all([
        fetchPaperPortfolio(),
        fetchTradeReflection().catch(() => null),
        fetchPortfolioRiskStatus().catch(() => null),
        fetchPortfolioXRay().catch(() => null),
        fetchBasketPresets().catch(() => []),
        fetchAuditTrail(20).catch(() => []),
      ]);
      setPortfolio(data);
      setReflection(refl);
      setRiskStatus(risk);
      setXray(xr);
      setBaskets(presets);
      if (presets.length > 0) setSelectedBasketId((prev) => prev || presets[0].id);
      setAuditEvents(audits);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load paper portfolio.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPortfolio();
  }, [loadPortfolio]);

  useEffect(() => {
    setTicketSymbol(selectedSymbol);
  }, [selectedSymbol]);

  useEffect(() => {
    if (ticketSymbol !== selectedSymbol) return;
    if (currentPrice != null && currentPrice > 0) {
      setPrice(currentPrice.toFixed(2));
    }
    const rv = agentResult?.risk_validation;
    if (rv?.stop_loss) setStopLoss(rv.stop_loss.toFixed(2));
    if (rv?.take_profit) setTargetPrice(rv.take_profit.toFixed(2));
  }, [ticketSymbol, selectedSymbol, currentPrice, agentResult]);

  const handleDirectExecute = async () => {
    const numQty = Number(qty);
    const numPrice = Number(price);
    if (!Number.isFinite(numQty) || numQty <= 0 || !Number.isFinite(numPrice) || numPrice <= 0) {
      setError("Enter valid positive quantity and price.");
      return;
    }
    if (!confirmed) {
      setError("Check the human-in-the-loop confirmation box before placing the trade.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setStatusMsg(null);
    try {
      const res = await executePaperOrder({
        symbol: ticketSymbol,
        side,
        quantity: numQty,
        price: numPrice,
        stop_loss: stopLoss ? Number(stopLoss) : null,
        target_price: targetPrice ? Number(targetPrice) : null,
        conviction_grade:
          ticketSymbol === selectedSymbol ? (agentResult?.conviction?.grade ?? null) : null,
        notes: `HITL ${side} ${ticketSymbol} @ ${numPrice}`,
        human_confirmed: true,
      });
      setConfirmed(false);
      setStatusMsg(
        `Executed ${res.side} ${res.quantity} ${res.symbol} @ ${fmtNum(res.filled_price, curSym)}` +
          (res.realized_pnl != null ? ` · Realized P&L: ${fmtNum(res.realized_pnl, curSym)}` : ""),
      );
      await loadPortfolio();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Order failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleKillSwitch = async () => {
    setError(null);
    setStatusMsg(null);
    try {
      const res = await triggerEmergencyKillSwitch();
      setConfirmKill(false);
      setStatusMsg(
        `Emergency Kill Switch executed: flattened ${res.positions_flattened} position(s), cancelled ${res.proposals_cancelled} proposal(s), booked P&L ${fmtNum(res.realized_pnl_booked, "₹")}.`,
      );
      await loadPortfolio();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Kill switch failed.");
    }
  };

  const handleApproveProposal = async (id: string, propPrice: number, propQty: number) => {
    setError(null);
    setStatusMsg(null);
    try {
      const res = await approveTradeProposal(id, {
        approved_price: propPrice,
        approved_qty: propQty,
      });
      setStatusMsg(`Approved & executed ${res.side} ${res.quantity} ${res.symbol} @ ${res.filled_price}`);
      await loadPortfolio();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed.");
    }
  };

  const handleRejectProposal = async (id: string) => {
    setError(null);
    try {
      await rejectTradeProposal(id);
      await loadPortfolio();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rejection failed.");
    }
  };

  const acct = portfolio?.account;

  return (
    <section className="space-y-5 tr-fade-in">
      {/* Persistent Equity Summary Strip */}
      <Glass3DCard as="div" maxTiltDeg={0.7} className="grid grid-cols-2 gap-y-4 p-5 sm:p-6 lg:grid-cols-4">
        <div className="pr-4">
          <div className="tr-micro-label">
            Total Equity
          </div>
          <div className="mt-1.5 tr-type-metric">
            {acct ? fmtNum(acct.total_equity, "₹") : "-"}
          </div>
          <div className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
            {uiMode === "dev" ? "Persisted in PostgreSQL" : "Simulated paper balance"}
          </div>
        </div>
        <div className="pr-4">
          <div className="tr-micro-label">
            Available Cash
          </div>
          <div className="mt-1.5 tr-type-metric">
            {acct ? fmtNum(acct.cash_balance, "₹") : "-"}
          </div>
          <div className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
            Invested {acct ? fmtNum(acct.invested_value, "₹") : "-"}
          </div>
        </div>
        <div className="pr-4">
          <div className="tr-micro-label">
            Unrealized P&amp;L
          </div>
          <div
            className="mt-1.5 tr-type-metric"
            style={{
              color: (acct?.unrealized_pnl ?? 0) >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
            }}
          >
            {acct ? `${acct.unrealized_pnl >= 0 ? "+" : ""}${fmtNum(acct.unrealized_pnl, "₹")}` : "-"}
          </div>
          <div className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
            Marked to live price
          </div>
        </div>
        <div>
          <div className="tr-micro-label">
            Realized P&amp;L
          </div>
          <div
            className="mt-1.5 tr-type-metric"
            style={{
              color: (acct?.realized_pnl ?? 0) >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
            }}
          >
            {acct ? `${acct.realized_pnl >= 0 ? "+" : ""}${fmtNum(acct.realized_pnl, "₹")}` : "-"}
          </div>
          <div className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
            Return {acct ? `${acct.total_pnl_pct >= 0 ? "+" : ""}${acct.total_pnl_pct}%` : "-"}
          </div>
        </div>
      </Glass3DCard>

      {/* Clean Sub-View Switcher (reduces information density by grouping secondary panels) */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          className="inline-flex rounded-xl border p-1"
          style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
        >
          {(
            [
              {
                id: "desk" as const,
                label: `Positions & Trade${(portfolio?.positions.length ?? 0) > 0 ? ` (${portfolio?.positions.length})` : ""}`,
              },
              {
                id: "risk" as const,
                label: `Risk & Baskets${xray && xray.alerts.length > 0 ? ` (${xray.alerts.length})` : ""}`,
              },
              {
                id: "history" as const,
                label: `History & Insights${(portfolio?.orders.length ?? 0) > 0 ? ` (${portfolio?.orders.length})` : ""}`,
              },
            ]
          ).map((t) => {
            const active = subTab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setSubTab(t.id)}
                className="tr-press rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all"
                style={{
                  backgroundColor: active ? "var(--accent-soft)" : "transparent",
                  color: active ? "var(--accent-primary)" : "var(--text-secondary)",
                }}
              >
                {t.label}
              </button>
            );
          })}
        </div>

        {xray && (
          <button
            type="button"
            onClick={() => setSubTab("risk")}
            className="inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-semibold transition hover:opacity-90"
            style={{
              borderColor: "var(--glass-border)",
              backgroundColor: "var(--glass-tile)",
              color: "var(--text-secondary)",
            }}
          >
            <span>Portfolio Health:</span>
            <span
              className="font-mono font-bold"
              style={{
                color:
                  xray.health_grade === "A" || xray.health_grade === "B"
                    ? "var(--positive-ink)"
                    : xray.health_grade === "C"
                      ? "var(--caution-ink)"
                      : "var(--negative-ink)",
              }}
            >
              {xray.health_grade} · {xray.diversification_score}/100
            </span>
          </button>
        )}
      </div>

      {/* Portfolio Risk & Concentration X-Ray */}
      {subTab === "risk" && xray && (
        <div className="tr-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-[15px] font-semibold tracking-[-0.02em]">
                Portfolio Risk &amp; Concentration X-Ray
              </h3>
              <p className="mt-0.5 text-xs" style={{ color: "var(--text-secondary)" }}>
                Live sector weights, multi-currency exposure, diversification health, and stop-loss / target proximity checks.
              </p>
            </div>
            <div className="flex items-center gap-2.5">
              <span
                className="rounded-lg px-2.5 py-1 font-mono text-xs font-bold"
                style={{
                  backgroundColor:
                    xray.health_grade === "A" || xray.health_grade === "B"
                      ? "var(--positive-soft)"
                      : xray.health_grade === "C"
                        ? "var(--caution-soft)"
                        : "var(--negative-soft)",
                  color:
                    xray.health_grade === "A" || xray.health_grade === "B"
                      ? "var(--positive-ink)"
                      : xray.health_grade === "C"
                        ? "var(--caution-ink)"
                        : "var(--negative-ink)",
                }}
              >
                Health Grade {xray.health_grade} · {xray.diversification_score}/100
              </span>
              <span
                className="rounded-lg px-2.5 py-1 font-mono text-xs"
                style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-secondary)" }}
              >
                Cash {xray.cash_pct.toFixed(1)}%
              </span>
            </div>
          </div>

          {xray.positions_count === 0 ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              No open paper positions yet - execute a paper trade to inspect sector concentration, currency exposure, and stop-loss alerts.
            </p>
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {/* Sector & Currency Exposure */}
              <div className="tr-glass-tile space-y-3 p-4">
                <span className="tr-micro-label">Sector Exposure</span>
                <div className="space-y-2">
                  {xray.sector_exposure.slice(0, 5).map((s) => (
                    <div key={s.sector} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className="truncate font-medium">{s.sector}</span>
                        <span className="font-mono tr-tabular" style={{ color: "var(--text-secondary)" }}>
                          {s.weight_pct.toFixed(1)}%
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--glass-bg)" }}>
                        <div
                          className="h-full rounded-full"
                          style={{
                            width: `${Math.min(100, s.weight_pct)}%`,
                            backgroundColor: s.weight_pct >= 45 ? "var(--negative)" : "var(--accent-primary)",
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
                {xray.currency_exposure.length > 0 && (() => {
                  // Largest-remainder rounding guarantees integer badges always sum to exactly 100%
                  const exact = xray.currency_exposure.map((c) => c.weight_pct);
                  const floors = exact.map((v) => Math.floor(v));
                  let rem = Math.max(0, 100 - floors.reduce((a, b) => a + b, 0));
                  const order = exact
                    .map((v, i) => ({ i, frac: v - Math.floor(v) }))
                    .sort((a, b) => b.frac - a.frac);
                  for (const item of order) {
                    if (rem <= 0) break;
                    floors[item.i] += 1;
                    rem -= 1;
                  }
                  return (
                    <div className="flex flex-wrap items-center gap-1.5 border-t pt-2.5" style={{ borderColor: "var(--glass-border)" }}>
                      <span className="tr-micro-label mr-1">Currency Split</span>
                      {xray.currency_exposure.map((c, idx) => (
                        <span
                          key={c.currency}
                          className="rounded-md px-2 py-0.5 font-mono text-[11px] font-semibold"
                          style={{ backgroundColor: "var(--glass-bg)", color: "var(--text-primary)" }}
                          title={`${c.weight_pct.toFixed(1)}%`}
                        >
                          {c.currency} {floors[idx]}%
                        </span>
                      ))}
                    </div>
                  );
                })()}
              </div>

              {/* Risk & Proximity Alerts */}
              <div className="tr-glass-tile space-y-2.5 p-4">
                <span className="tr-micro-label">Live Concentration &amp; Stop/Target Alerts</span>
                {xray.alerts.length === 0 ? (
                  <p className="text-xs" style={{ color: "var(--positive-ink)" }}>
                    Portfolio risk looks well balanced - no concentration breaches or imminent stop-loss alerts.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {xray.alerts.slice(0, 5).map((al, idx) => (
                      <div
                        key={`${al.symbol}-${idx}`}
                        className="rounded-lg border px-3 py-2 text-xs"
                        style={{
                          borderColor:
                            al.severity === "HIGH"
                              ? "var(--negative)"
                              : al.severity === "MEDIUM"
                                ? "var(--caution)"
                                : "var(--glass-border)",
                          backgroundColor:
                            al.severity === "HIGH"
                              ? "var(--negative-soft)"
                              : al.severity === "MEDIUM"
                                ? "var(--caution-soft)"
                                : "var(--glass-bg)",
                        }}
                      >
                        <div className="flex items-center justify-between gap-2 font-semibold">
                          <span>{al.title}</span>
                          <span className="font-mono text-[10px]">{al.symbol}</span>
                        </div>
                        <p className="mt-0.5 text-[11.5px]" style={{ color: "var(--text-secondary)" }}>
                          {al.detail}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {error && (
        <div
          className="rounded-lg border px-4 py-2.5 text-xs"
          style={{
            borderColor: "var(--negative)",
            backgroundColor: "var(--negative-soft)",
            color: "var(--negative-ink)",
          }}
        >
          {error}
        </div>
      )}
      {statusMsg && (
        <div
          className="rounded-lg border px-4 py-2.5 text-xs"
          style={{
            borderColor: "var(--positive)",
            backgroundColor: "var(--positive-soft)",
            color: "var(--positive-ink)",
          }}
        >
          {statusMsg}
        </div>
      )}

      {/* Full-Width 2-Column Desk: HITL Order Ticket (5 cols) + Open Positions (7 cols) */}
      {subTab === "desk" && (
      <div className="grid gap-4 xl:grid-cols-12">
        <div ref={ticketRef} className="tr-surface p-5 space-y-4 xl:col-span-5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="tr-section-title">
                Paper Order Ticket · {ticketSymbol}
              </h2>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                Confirm exact price and quantity before execution
              </p>
            </div>
            <div
              className="inline-flex rounded-lg border p-0.5"
              style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
            >
              {(["BUY", "SELL"] as const).map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => setSide(s)}
                  className="rounded-md px-3 py-1 text-xs font-bold transition"
                  style={{
                    backgroundColor:
                      side === s
                        ? s === "BUY"
                          ? "var(--positive-soft)"
                          : "var(--negative-soft)"
                        : "transparent",
                    color:
                      side === s
                        ? s === "BUY"
                          ? "var(--positive-ink)"
                          : "var(--negative-ink)"
                        : "var(--text-secondary)",
                  }}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Quantity
              <input
                type="number"
                min="1"
                step="1"
                value={qty}
                onChange={(e) => setQty(e.target.value)}
                className="tr-input mt-1 w-full px-3 py-2 font-mono text-xs tr-tabular"
              />
            </label>
            <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Price ({curSym})
              <input
                type="number"
                step="0.05"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                className="tr-input mt-1 w-full px-3 py-2 font-mono text-xs tr-tabular"
              />
            </label>
            <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Stop-Loss (optional)
              <input
                type="number"
                step="0.05"
                value={stopLoss}
                onChange={(e) => setStopLoss(e.target.value)}
                className="tr-input mt-1 w-full px-3 py-2 font-mono text-xs tr-tabular"
              />
            </label>
            <label className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Target (optional)
              <input
                type="number"
                step="0.05"
                value={targetPrice}
                onChange={(e) => setTargetPrice(e.target.value)}
                className="tr-input mt-1 w-full px-3 py-2 font-mono text-xs tr-tabular"
              />
            </label>
          </div>

          <label
            className="flex cursor-pointer items-center gap-2 text-xs"
            style={{ color: "var(--text-secondary)" }}
          >
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
              className="h-3.5 w-3.5"
              style={{ accentColor: "var(--accent)" }}
            />
            <span>
              I confirm <strong style={{ color: "var(--text-primary)" }}>{side} {qty || 0} {ticketSymbol}</strong> at{" "}
              <strong style={{ color: "var(--text-primary)" }}>{price ? fmtNum(Number(price), curSym) : "-"}</strong>
            </span>
          </label>

          <button
            type="button"
            disabled={submitting || !confirmed}
            onClick={() => void handleDirectExecute()}
            className="tr-btn-primary w-full py-2.5 text-xs"
          >
            {submitting ? "Executing…" : `Confirm & Paper ${side}`}
          </button>

          {uiMode === "dev" && (
            <div
              className="rounded-lg border px-3 py-2 text-[11px]"
              style={{
                borderColor: "var(--glass-border)",
                backgroundColor: "var(--glass-tile)",
                color: "var(--text-secondary)",
              }}
            >
              <span className="font-semibold" style={{ color: "var(--text-primary)" }}>
                Broker Staging (Phase 5 Standby):
              </span>{" "}
              {ticketSymbol.endsWith(".NS") || ticketSymbol.endsWith(".BO")
                ? `Zerodha Kite / Upstox BRACKET_GTT · ${side} ${qty || 0} ${ticketSymbol}`
                : `Alpaca BRACKET · ${side} ${qty || 0} ${ticketSymbol}`}
              {stopLoss ? ` · SL ${stopLoss}` : ""}
              {targetPrice ? ` · TP ${targetPrice}` : ""}
            </div>
          )}
        </div>

        <div className="tr-surface p-5 xl:col-span-7">
          <div className="flex items-center justify-between">
            <h2 className="tr-section-title">
              Open Positions ({portfolio?.positions.length ?? 0})
            </h2>
            <button
              type="button"
              onClick={() => void loadPortfolio()}
              className="text-xs font-medium hover:underline"
              style={{ color: "var(--text-secondary)" }}
            >
              {loading ? "Refreshing…" : "Refresh Live P&L"}
            </button>
          </div>

          {(portfolio?.positions.length ?? 0) === 0 ? (
            <p className="mt-4 text-sm" style={{ color: "var(--text-secondary)" }}>
              No open positions yet. Confirm a paper BUY on the left to start tracking live P&amp;L.
            </p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead
                  className="border-b text-[11px] font-medium"
                  style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
                >
                  <tr>
                    <th className="py-2 pr-3">Symbol</th>
                    <th className="py-2 pr-3">Qty</th>
                    <th className="py-2 pr-3">Avg Entry</th>
                    <th className="py-2 pr-3">Live Price</th>
                    <th className="py-2 pr-3">Unrealized P&amp;L</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                  {portfolio?.positions.map((pos) => {
                    const sym = pos.currency === "INR" ? "₹" : "$";
                    return (
                      <tr key={pos.id} style={{ borderColor: "var(--border-subtle)" }}>
                        <td className="py-2.5 pr-3 font-mono font-semibold">{pos.symbol}</td>
                        <td className="py-2.5 pr-3 font-mono tr-tabular">{pos.quantity}</td>
                        <td className="py-2.5 pr-3 font-mono tr-tabular">
                          {fmtNum(pos.avg_entry_price, sym)}
                        </td>
                        <td className="py-2.5 pr-3 font-mono tr-tabular">
                          {fmtNum(pos.current_price, sym)}
                        </td>
                        <td
                          className="py-2.5 pr-3 font-mono font-semibold tr-tabular"
                          style={{
                            color: pos.unrealized_pnl >= 0 ? "var(--positive-ink)" : "var(--negative-ink)",
                          }}
                        >
                          {pos.unrealized_pnl >= 0 ? "+" : ""}
                          {fmtNum(pos.unrealized_pnl, sym)} ({pos.unrealized_pnl_pct >= 0 ? "+" : ""}
                          {pos.unrealized_pnl_pct}%)
                        </td>
                        <td className="py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => {
                              setTicketSymbol(pos.symbol);
                              setSide("SELL");
                              setQty(String(pos.quantity));
                              setPrice(pos.current_price.toFixed(2));
                              setStopLoss("");
                              setTargetPrice("");
                              setConfirmed(false);
                              ticketRef.current?.scrollIntoView({
                                behavior: "smooth",
                                block: "nearest",
                              });
                            }}
                            className="rounded-md px-2.5 py-1 text-xs font-semibold"
                            style={{
                              backgroundColor: "var(--negative-soft)",
                              color: "var(--negative-ink)",
                            }}
                          >
                            Sell
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
      )}

      {/* Pending HITL Proposals */}
      {subTab === "desk" && (portfolio?.pending_proposals.length ?? 0) > 0 && (
        <div className="tr-surface p-5">
          <h3 className="tr-section-title" style={{ color: "var(--caution-ink)" }}>
            Pending Human Approvals ({portfolio?.pending_proposals.length})
          </h3>
          <div className="mt-3 divide-y" style={{ borderColor: "var(--border-subtle)" }}>
            {portfolio?.pending_proposals.map((p) => (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <div className="text-xs">
                  <span className="font-bold" style={{ color: "var(--caution-ink)" }}>
                    {p.side}
                  </span>{" "}
                  <strong>{p.proposed_qty} {p.symbol}</strong> @ {p.proposed_price}
                  {p.rationale && (
                    <div className="mt-0.5" style={{ color: "var(--text-secondary)" }}>
                      {p.rationale}
                    </div>
                  )}
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => void handleApproveProposal(p.id, p.proposed_price, p.proposed_qty)}
                    className="tr-btn-primary px-3 py-1 text-xs"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRejectProposal(p.id)}
                    className="tr-btn-secondary px-3 py-1 text-xs"
                  >
                    Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Reflection & Risk Guard */}
      {subTab === "history" && reflection && (
        <div className="tr-surface p-5">
          <div className="flex items-center justify-between">
            <h3 className="tr-section-title">
              Personal Trade Memory &amp; Reflection
            </h3>
            <span className="font-mono text-xs" style={{ color: "var(--text-secondary)" }}>
              {reflection.closed_trades} closed · {reflection.win_rate_pct}% win · {reflection.profit_factor}x PF
            </span>
          </div>
          <ul className="mt-3 space-y-2 text-sm">
            {reflection.lessons.map((lesson, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span
                  className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ backgroundColor: "var(--positive)" }}
                />
                <span>{lesson}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {subTab === "risk" && riskStatus && (
        <div className="tr-surface p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="tr-section-title">
              {uiMode === "dev" ? "Risk Guard & Broker Adapters" : "Safety Controls & Risk Limits"}
            </h3>
            <span className="font-mono text-xs" style={{ color: "var(--text-secondary)" }}>
              Exposure {riskStatus.exposure_pct}% · Max Pos {riskStatus.max_single_position_pct}%
            </span>
          </div>

          {uiMode === "dev" && (
            <div className="flex flex-wrap gap-2">
              {riskStatus.brokers.map((b) => (
                <span
                  key={b.broker}
                  className="rounded px-2.5 py-1 text-xs font-medium"
                  style={{
                    backgroundColor: b.active ? "var(--positive-soft)" : "var(--bg-elevated)",
                    color: b.active ? "var(--positive-ink)" : "var(--text-secondary)",
                  }}
                >
                  {b.broker} · {b.mode}
                </span>
              ))}
            </div>
          )}

          {riskStatus.alerts.length > 0 && (
            <div
              className="rounded-md px-3 py-2 text-xs"
              style={{ backgroundColor: "var(--caution-soft)", color: "var(--caution-ink)" }}
            >
              {riskStatus.alerts.join(" ")}
            </div>
          )}

          <div
            className="flex flex-wrap items-center justify-between gap-2 border-t pt-3"
            style={{ borderColor: "var(--border-subtle)" }}
          >
            <span className="text-xs" style={{ color: "var(--text-secondary)" }}>
              Daily P&amp;L {fmtNum(riskStatus.daily_realized_pnl, "₹")} · Limit{" "}
              {fmtNum(riskStatus.daily_loss_limit, "₹")}
            </span>
            {!confirmKill ? (
              <button
                type="button"
                onClick={() => setConfirmKill(true)}
                className="rounded-md px-3 py-1.5 text-xs font-semibold"
                style={{
                  backgroundColor: "var(--negative-soft)",
                  color: "var(--negative-ink)",
                }}
              >
                Emergency Kill Switch
              </button>
            ) : (
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => void handleKillSwitch()}
                  className="rounded-md px-3 py-1.5 text-xs font-bold text-white"
                  style={{ backgroundColor: "var(--negative)" }}
                >
                  Confirm Flatten All
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmKill(false)}
                  className="tr-btn-secondary px-2.5 py-1.5 text-xs"
                >
                  Cancel
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Persistent Trade History */}
      {subTab === "history" && (
      <div className="tr-surface p-5">
        <h3 className="tr-section-title">
          Trade History ({portfolio?.orders.length ?? 0})
        </h3>
        {(portfolio?.orders.length ?? 0) === 0 ? (
          <p className="mt-3 text-sm" style={{ color: "var(--text-secondary)" }}>
            No trades executed yet.
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead
                className="border-b text-[11px] font-medium"
                style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
              >
                <tr>
                  <th className="py-2 pr-3">Date</th>
                  <th className="py-2 pr-3">Side</th>
                  <th className="py-2 pr-3">Symbol</th>
                  <th className="py-2 pr-3">Qty</th>
                  <th className="py-2 pr-3">Price</th>
                  <th className="py-2 text-right">Realized P&amp;L</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                {portfolio?.orders.map((ord) => {
                  const sym = ord.currency === "INR" ? "₹" : "$";
                  return (
                    <tr key={ord.id} style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="py-2 pr-3 font-mono" style={{ color: "var(--text-secondary)" }}>
                        {new Date(ord.executed_at).toLocaleString("en-IN", {
                          day: "2-digit",
                          month: "short",
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </td>
                      <td className="py-2 pr-3">
                        <span
                          className="rounded px-2 py-0.5 text-[11px] font-semibold"
                          style={{
                            backgroundColor:
                              ord.side === "BUY" ? "var(--positive-soft)" : "var(--negative-soft)",
                            color: ord.side === "BUY" ? "var(--positive-ink)" : "var(--negative-ink)",
                          }}
                        >
                          {ord.side}
                        </span>
                      </td>
                      <td className="py-2 pr-3 font-mono font-semibold">{ord.symbol}</td>
                      <td className="py-2 pr-3 font-mono tr-tabular">{ord.quantity}</td>
                      <td className="py-2 pr-3 font-mono tr-tabular">
                        {fmtNum(ord.filled_price, sym)}
                      </td>
                      <td
                        className="py-2 text-right font-mono font-semibold tr-tabular"
                        style={{
                          color:
                            ord.realized_pnl == null
                              ? "var(--text-muted)"
                              : ord.realized_pnl >= 0
                                ? "var(--positive-ink)"
                                : "var(--negative-ink)",
                        }}
                      >
                        {ord.realized_pnl == null
                          ? "-"
                          : `${ord.realized_pnl >= 0 ? "+" : ""}${fmtNum(ord.realized_pnl, sym)}`}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
      )}

      {/* Pillar 3: Thematic Research Baskets & Target-State Rebalancer */}
      {subTab === "risk" && baskets.length > 0 && (
        <div className="tr-glass-tile p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold">
                {uiMode === "dev"
                  ? "Thematic Research Baskets & Target-State Rebalancer"
                  : "Thematic Baskets & Auto-Rebalance"}
              </h3>
              <p className="text-xs" style={{ color: "var(--text-secondary)" }}>
                {uiMode === "dev"
                  ? "Compute exact target-portfolio diffs (target shares minus current shares) and execute in one confirmed batch."
                  : "Automatically calculate the exact buy/sell trades needed to match a themed basket, then confirm in one click."}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div ref={basketMenuRef} className="relative z-30">
                {(() => {
                  const activeBasket = baskets.find((b) => b.id === selectedBasketId) ?? baskets[0];
                  return (
                    <>
                      <button
                        type="button"
                        onClick={() => setBasketMenuOpen((o) => !o)}
                        className="tr-input flex min-w-[230px] items-center justify-between gap-2 px-3 py-1.5 text-left text-xs font-medium"
                      >
                        <span className="truncate">{activeBasket?.name ?? "Select Basket"}</span>
                        <svg
                          className={`h-3.5 w-3.5 shrink-0 transition-transform ${basketMenuOpen ? "rotate-180" : ""}`}
                          viewBox="0 0 24 24"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth={2}
                        >
                          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                        </svg>
                      </button>
                      {basketMenuOpen && (
                        <div
                          className="tr-fade-in absolute right-0 z-[90] mt-1.5 w-72 overflow-hidden rounded-xl border p-1.5"
                          style={{
                            borderColor: "var(--border-strong)",
                            backgroundColor: "var(--bg-surface)",
                            boxShadow: "0 22px 52px rgba(0, 0, 0, 0.52)",
                          }}
                        >
                          {baskets.map((b) => {
                            const selected = b.id === selectedBasketId;
                            return (
                              <button
                                key={b.id}
                                type="button"
                                onClick={() => {
                                  setSelectedBasketId(b.id);
                                  setBasketDiffs(null);
                                  setBasketMenuOpen(false);
                                }}
                                className="flex w-full flex-col gap-0.5 rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-white/[0.06]"
                                style={{
                                  backgroundColor: selected ? "var(--accent-soft)" : "transparent",
                                }}
                              >
                                <div className="flex items-center justify-between gap-2">
                                  <span
                                    className="text-xs font-semibold"
                                    style={{ color: selected ? "var(--accent-primary)" : "var(--text-primary)" }}
                                  >
                                    {b.name}
                                  </span>
                                  <span
                                    className="rounded px-1.5 py-0.5 font-mono text-[10px]"
                                    style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-muted)" }}
                                  >
                                    {b.symbols.length} stocks
                                  </span>
                                </div>
                                <span className="truncate font-mono text-[10.5px]" style={{ color: "var(--text-secondary)" }}>
                                  {b.symbols.slice(0, 4).join(" · ")}
                                  {b.symbols.length > 4 ? ` +${b.symbols.length - 4}` : ""}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </>
                  );
                })()}
              </div>
              <input
                type="number"
                min={1000}
                value={basketBudget}
                onChange={(e) => setBasketBudget(e.target.value)}
                className="tr-input w-28 px-2.5 py-1.5 text-xs font-mono"
                title="Target allocation budget"
              />
              <button
                type="button"
                disabled={basketBusy}
                onClick={async () => {
                  const preset = baskets.find((b) => b.id === selectedBasketId);
                  if (!preset) return;
                  setBasketBusy(true);
                  setError(null);
                  try {
                    const prev = await previewBasketRebalance({
                      symbols: preset.symbols,
                      weights: preset.weights,
                      capital_budget: Number(basketBudget) || 200000,
                    });
                    setBasketDiffs(prev.diffs);
                  } catch (err) {
                    setError(err instanceof Error ? err.message : "Basket preview failed.");
                  } finally {
                    setBasketBusy(false);
                  }
                }}
                className="tr-btn-secondary px-3 py-1.5 text-xs font-semibold"
              >
                {basketBusy ? "Computing…" : "Preview Diffs"}
              </button>
              {basketDiffs && basketDiffs.some((d) => d.side !== "HOLD") && (
                <button
                  type="button"
                  disabled={basketBusy}
                  onClick={async () => {
                    const preset = baskets.find((b) => b.id === selectedBasketId);
                    if (!preset || !basketDiffs) return;
                    setBasketBusy(true);
                    setError(null);
                    try {
                      const execRes = await executeBasketRebalance({
                        basket_name: preset.name,
                        orders: basketDiffs.filter((d) => d.side !== "HOLD"),
                        human_confirmed: true,
                      });
                      setStatusMsg(
                        `Rebalanced ${execRes.basket_name}: ${execRes.executed.length} orders executed.`
                      );
                      setBasketDiffs(null);
                      await loadPortfolio();
                    } catch (err) {
                      setError(err instanceof Error ? err.message : "Basket rebalance failed.");
                    } finally {
                      setBasketBusy(false);
                    }
                  }}
                  className="tr-btn-primary px-3 py-1.5 text-xs"
                >
                  Confirm &amp; Execute Batch
                </button>
              )}
            </div>
          </div>

          {basketDiffs && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr style={{ color: "var(--text-muted)" }}>
                    <th className="py-1.5">Symbol</th>
                    <th className="py-1.5">Weight</th>
                    <th className="py-1.5">Price</th>
                    <th className="py-1.5">Current → Target</th>
                    <th className="py-1.5">Action Diff</th>
                    <th className="py-1.5">Session</th>
                  </tr>
                </thead>
                <tbody>
                  {basketDiffs.map((d) => (
                    <tr key={d.symbol} className="border-t font-mono" style={{ borderColor: "var(--border-subtle)" }}>
                      <td className="py-1.5 font-semibold">{d.symbol}</td>
                      <td className="py-1.5">{d.weight_pct}%</td>
                      <td className="py-1.5">{d.price}</td>
                      <td className="py-1.5">{d.current_shares} → {d.target_shares}</td>
                      <td className="py-1.5 font-semibold">{d.side} {d.delta_shares}</td>
                      <td className="py-1.5 text-[11px]">
                        {uiMode === "dev"
                          ? d.session_status
                          : /open/i.test(d.session_status)
                            ? "Market Open"
                            : "Closed (Simulated)"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Pillar 4: Event-Sourced Audit Trail (Developer Mode) */}
      {subTab === "history" && uiMode === "dev" && auditEvents.length > 0 && (
        <div className="tr-glass-tile p-4 space-y-2">
          <h3 className="text-sm font-semibold">Event-Sourced OMS &amp; Risk Audit Trail</h3>
          <div className="space-y-1.5 max-h-48 overflow-y-auto text-xs">
            {auditEvents.slice(0, 12).map((ev) => (
              <div
                key={ev.id}
                className="flex flex-wrap items-center justify-between gap-2 border-t pt-1.5"
                style={{ borderColor: "var(--border-subtle)" }}
              >
                <div className="flex items-center gap-2">
                  <span className="tr-pill font-mono text-[10px]">{ev.action}</span>
                  <span className="font-mono font-semibold">{ev.resource_id ?? ev.resource_type}</span>
                </div>
                <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {new Date(ev.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

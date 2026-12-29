"use client";

import { useEffect, useState } from "react";
import { executePaperOrder, type MultiAgentAnalysisResponse } from "@/lib/api";
import { currencySymbolFor } from "@/lib/currency";
import Glass3DCard from "@/components/Glass3DCard";

export default function QuickPaperWidget({
  symbol,
  currentPrice,
  agentResult,
  onOrderExecuted,
}: {
  symbol: string;
  currentPrice: number | null;
  agentResult: MultiAgentAnalysisResponse | null;
  onOrderExecuted: () => void;
}) {
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [qty, setQty] = useState("10");
  const [price, setPrice] = useState("");
  const [stopLoss, setStopLoss] = useState("");
  const [targetPrice, setTargetPrice] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null);

  const isIndia = symbol.toUpperCase().endsWith(".NS") || symbol.toUpperCase().endsWith(".BO");
  const cur = agentResult?.trade_plan?.currency_symbol ?? currencySymbolFor(symbol);

  useEffect(() => {
    if (currentPrice != null && currentPrice > 0) {
      setPrice(currentPrice.toFixed(2));
    }
    const rv = agentResult?.risk_validation;
    const planSwing = agentResult?.trade_plan?.horizons?.swing;
    const recSl = rv?.stop_loss ?? planSwing?.stop_loss ?? null;
    const recTp = rv?.take_profit ?? planSwing?.target_1 ?? null;
    setStopLoss(recSl != null && recSl > 0 ? recSl.toFixed(2) : "");
    setTargetPrice(recTp != null && recTp > 0 ? recTp.toFixed(2) : "");
    setConfirmed(false);
    setFeedback(null);
  }, [symbol, currentPrice, agentResult]);

  const applyPreset = (pct: number) => {
    const px = Number(price);
    if (!Number.isFinite(px) || px <= 0) return;
    // Reference ticket allocation against standard ₹1,00,000 / $10,000 tranche
    const tranche = isIndia ? 100_000 : 10_000;
    const shares = Math.max(1, Math.floor((tranche * pct) / px));
    setQty(String(shares));
  };

  const applyAutoRiskLevels = () => {
    const px = Number(price);
    if (!Number.isFinite(px) || px <= 0) return;
    if (side === "BUY") {
      setStopLoss((px * 0.96).toFixed(2));
      setTargetPrice((px * 1.08).toFixed(2));
    } else {
      setStopLoss((px * 1.04).toFixed(2));
      setTargetPrice((px * 0.92).toFixed(2));
    }
  };

  const estValue = (Number(qty) || 0) * (Number(price) || 0);
  const numPx = Number(price);
  const numSl = Number(stopLoss);
  const numTp = Number(targetPrice);
  const numQty = Number(qty) || 0;
  const riskPerShare =
    Number.isFinite(numPx) && numPx > 0 && Number.isFinite(numSl) && numSl > 0
      ? Math.abs(numPx - numSl)
      : null;
  const rewardPerShare =
    Number.isFinite(numPx) && numPx > 0 && Number.isFinite(numTp) && numTp > 0
      ? Math.abs(numTp - numPx)
      : null;
  const rrRatio =
    riskPerShare != null && riskPerShare > 0 && rewardPerShare != null && rewardPerShare > 0
      ? rewardPerShare / riskPerShare
      : null;

  const handleSubmit = async () => {
    const q = Number(qty);
    const p = Number(price);
    if (!Number.isFinite(q) || q <= 0 || !Number.isFinite(p) || p <= 0 || !confirmed) {
      return;
    }
    const parsedSl = stopLoss.trim() ? Number(stopLoss) : null;
    const parsedTp = targetPrice.trim() ? Number(targetPrice) : null;
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await executePaperOrder({
        symbol,
        side,
        quantity: q,
        price: p,
        stop_loss: parsedSl != null && Number.isFinite(parsedSl) && parsedSl > 0 ? parsedSl : null,
        target_price: parsedTp != null && Number.isFinite(parsedTp) && parsedTp > 0 ? parsedTp : null,
        conviction_grade: agentResult?.conviction?.grade ?? null,
        notes: `Command Center HITL ${side} ${symbol}`,
        human_confirmed: true,
      });
      setConfirmed(false);
      setFeedback({
        ok: true,
        msg:
          `Filled ${res.side} ${res.quantity} ${res.symbol} @ ${cur}${res.filled_price.toFixed(2)}` +
          (parsedSl ? ` · SL ${cur}${parsedSl.toFixed(2)}` : "") +
          (parsedTp ? ` · TP ${cur}${parsedTp.toFixed(2)}` : ""),
      });
      onOrderExecuted();
    } catch (err) {
      setFeedback({
        ok: false,
        msg: err instanceof Error ? err.message : "Order failed.",
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Glass3DCard as="aside" tilt={false} className="p-5 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="tr-section-title">Quick Paper Ticket</h2>
        <span
          className="rounded-md px-2 py-0.5 font-mono text-xs font-semibold"
          style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
        >
          {symbol}
        </span>
      </div>

      {/* Tactile BUY / SELL segmented glass pill */}
      <div
        className="grid grid-cols-2 rounded-xl border p-1"
        style={{ backgroundColor: "var(--glass-tile)", borderColor: "var(--glass-border)" }}
      >
        {(["BUY", "SELL"] as const).map((s) => {
          const active = side === s;
          return (
            <button
              key={s}
              type="button"
              onClick={() => setSide(s)}
              className="tr-press rounded-lg py-2 text-xs font-bold tracking-wide"
              style={{
                backgroundColor: active
                  ? s === "BUY"
                    ? "var(--positive-soft)"
                    : "var(--negative-soft)"
                  : "transparent",
                color: active
                  ? s === "BUY"
                    ? "var(--positive-ink)"
                    : "var(--negative-ink)"
                  : "var(--text-secondary)",
              }}
            >
              {s}
            </button>
          );
        })}
      </div>

      {/* Quick Size Presets */}
      <div className="flex items-center justify-between gap-2">
        <span className="tr-micro-label">Allocation Preset</span>
        <div className="flex items-center gap-1.5">
          {[
            { label: "25%", pct: 0.25 },
            { label: "50%", pct: 0.5 },
            { label: "Max", pct: 1.0 },
          ].map((preset) => (
            <button
              key={preset.label}
              type="button"
              onClick={() => applyPreset(preset.pct)}
              className="tr-press rounded-lg border px-2.5 py-1 font-mono text-[11px] font-semibold"
              style={{
                backgroundColor: "var(--glass-tile)",
                borderColor: "var(--glass-border)",
                color: "var(--text-secondary)",
              }}
            >
              {preset.label}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <label className="space-y-1">
          <span className="tr-micro-label block">Quantity</span>
          <input
            type="number"
            min="1"
            step="1"
            value={qty}
            onChange={(e) => setQty(e.target.value)}
            className="tr-input w-full px-3 py-2 font-mono text-sm font-semibold tr-tabular"
          />
        </label>
        <label className="space-y-1">
          <span className="tr-micro-label block">Price ({cur})</span>
          <input
            type="number"
            step="0.05"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            className="tr-input w-full px-3 py-2 font-mono text-sm font-semibold tr-tabular"
          />
        </label>
      </div>

      {/* Stop-Loss & Target Price Controls */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <span className="tr-micro-label">Risk Guardrails (Optional)</span>
          <button
            type="button"
            onClick={applyAutoRiskLevels}
            className="text-[11px] font-medium underline-offset-2 hover:underline"
            style={{ color: "var(--text-secondary)" }}
          >
            Auto 2:1 (4% / 8%)
          </button>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label className="space-y-1">
            <span className="block text-[11px] font-medium" style={{ color: "var(--negative-ink)" }}>
              Stop-Loss ({cur})
            </span>
            <input
              type="number"
              step="0.05"
              placeholder="Optional"
              value={stopLoss}
              onChange={(e) => setStopLoss(e.target.value)}
              className="tr-input w-full px-3 py-1.5 font-mono text-xs font-semibold tr-tabular"
            />
          </label>
          <label className="space-y-1">
            <span className="block text-[11px] font-medium" style={{ color: "var(--positive-ink)" }}>
              Target ({cur})
            </span>
            <input
              type="number"
              step="0.05"
              placeholder="Optional"
              value={targetPrice}
              onChange={(e) => setTargetPrice(e.target.value)}
              className="tr-input w-full px-3 py-1.5 font-mono text-xs font-semibold tr-tabular"
            />
          </label>
        </div>
        {rrRatio != null && riskPerShare != null && rewardPerShare != null && (
          <div
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 font-mono text-[11px] tr-tabular"
            style={{ backgroundColor: "var(--glass-tile)", color: "var(--text-secondary)" }}
          >
            <span>
              Risk{" "}
              <strong style={{ color: "var(--negative-ink)" }}>
                -{cur}{(riskPerShare * numQty).toLocaleString("en-IN", { maximumFractionDigits: 0 })}
              </strong>
            </span>
            <span>
              Reward{" "}
              <strong style={{ color: "var(--positive-ink)" }}>
                +{cur}{(rewardPerShare * numQty).toLocaleString("en-IN", { maximumFractionDigits: 0 })}
              </strong>
            </span>
            <span>
              R:R <strong style={{ color: "var(--text-primary)" }}>{rrRatio.toFixed(2)}x</strong>
            </span>
          </div>
        )}
      </div>

      <div
        className="tr-glass-tile flex items-center justify-between px-3.5 py-3"
      >
        <span className="tr-micro-label">Estimated Value</span>
        <span className="font-mono text-lg font-semibold tr-tabular" style={{ color: "var(--text-primary)" }}>
          {cur}
          {estValue.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
        </span>
      </div>

      <label
        className="flex cursor-pointer items-start gap-2.5 text-[13px] leading-relaxed"
        style={{ color: "var(--text-secondary)" }}
      >
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)}
          className="mt-1 h-4 w-4 shrink-0"
          style={{ accentColor: "var(--accent-primary)" }}
        />
        <span>
          Confirm human-in-the-loop paper{" "}
          <strong style={{ color: "var(--text-primary)" }}>{side}</strong> for{" "}
          <strong style={{ color: "var(--text-primary)" }}>
            {qty || 0} {symbol}
          </strong>
        </span>
      </label>

      {feedback && (
        <div
          className="rounded-xl px-3.5 py-2.5 text-xs font-medium"
          style={{
            backgroundColor: feedback.ok ? "var(--positive-soft)" : "var(--negative-soft)",
            color: feedback.ok ? "var(--positive-ink)" : "var(--negative-ink)",
          }}
        >
          {feedback.msg}
        </div>
      )}

      <button
        type="button"
        disabled={submitting || !confirmed}
        onClick={() => void handleSubmit()}
        className="tr-btn-primary w-full py-2.5 text-[13px]"
      >
        {submitting ? "Executing…" : `Confirm Paper ${side}`}
      </button>

      <p className="text-center text-xs" style={{ color: "var(--text-muted)" }}>
        Simulated PostgreSQL ledger · Persists across restarts
      </p>
    </Glass3DCard>
  );
}

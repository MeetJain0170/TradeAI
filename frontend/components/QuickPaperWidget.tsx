"use client";

import { useEffect, useState } from "react";
import { executePaperOrder, type MultiAgentAnalysisResponse } from "@/lib/api";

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
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; msg: string } | null>(null);

  const isIndia = symbol.toUpperCase().endsWith(".NS") || symbol.toUpperCase().endsWith(".BO");
  const cur = isIndia ? "₹" : "$";

  useEffect(() => {
    if (currentPrice != null && currentPrice > 0) {
      setPrice(currentPrice.toFixed(2));
    }
    setConfirmed(false);
    setFeedback(null);
  }, [symbol, currentPrice]);

  const estValue = (Number(qty) || 0) * (Number(price) || 0);

  const handleSubmit = async () => {
    const q = Number(qty);
    const p = Number(price);
    if (!Number.isFinite(q) || q <= 0 || !Number.isFinite(p) || p <= 0 || !confirmed) {
      return;
    }
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await executePaperOrder({
        symbol,
        side,
        quantity: q,
        price: p,
        stop_loss: agentResult?.risk_validation.stop_loss ?? null,
        target_price: agentResult?.risk_validation.take_profit ?? null,
        conviction_grade: agentResult?.conviction?.grade ?? null,
        notes: `Command Center HITL ${side} ${symbol}`,
        human_confirmed: true,
      });
      setConfirmed(false);
      setFeedback({
        ok: true,
        msg: `Filled ${res.side} ${res.quantity} ${res.symbol} @ ${cur}${res.filled_price.toFixed(2)}`,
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
    <aside className="tr-surface p-5 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-editorial text-lg font-semibold">Quick Paper Ticket</h2>
        <span className="font-mono text-xs" style={{ color: "var(--text-secondary)" }}>
          {symbol}
        </span>
      </div>

      <div
        className="grid grid-cols-2 rounded-lg border p-0.5"
        style={{ backgroundColor: "var(--bg-elevated)", borderColor: "var(--border-subtle)" }}
      >
        {(["BUY", "SELL"] as const).map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => setSide(s)}
            className="rounded-md py-1.5 text-xs font-semibold transition"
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
          Price ({cur})
          <input
            type="number"
            step="0.05"
            value={price}
            onChange={(e) => setPrice(e.target.value)}
            className="tr-input mt-1 w-full px-3 py-2 font-mono text-xs tr-tabular"
          />
        </label>
      </div>

      <div
        className="flex items-center justify-between border-y py-2.5 text-xs"
        style={{ borderColor: "var(--border-subtle)", color: "var(--text-secondary)" }}
      >
        <span>Estimated Value</span>
        <span className="font-mono font-semibold tr-tabular" style={{ color: "var(--text-primary)" }}>
          {cur}
          {estValue.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
        </span>
      </div>

      <label className="flex cursor-pointer items-start gap-2 text-xs" style={{ color: "var(--text-secondary)" }}>
        <input
          type="checkbox"
          checked={confirmed}
          onChange={(e) => setConfirmed(e.target.checked)}
          className="mt-0.5 h-3.5 w-3.5"
          style={{ accentColor: "var(--accent)" }}
        />
        <span>
          Confirm human-in-the-loop paper <strong style={{ color: "var(--text-primary)" }}>{side}</strong> for{" "}
          <strong style={{ color: "var(--text-primary)" }}>{qty || 0} {symbol}</strong>
        </span>
      </label>

      {feedback && (
        <div
          className="rounded-md px-3 py-2 text-xs"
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
        className="tr-btn-primary w-full py-2.5 text-xs"
      >
        {submitting ? "Executing…" : `Confirm Paper ${side}`}
      </button>
    </aside>
  );
}

"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import type { WorkspaceTab } from "@/components/Sidebar";

interface TutorialStep {
  kicker: string;
  title: string;
  summary: string;
  highlights: string[];
  targetTab?: WorkspaceTab;
  ctaLabel?: string;
}

const TUTORIAL_STEPS: TutorialStep[] = [
  {
    kicker: "Step 1 of 5 · Welcome to TradeAI",
    title: "Your Evidence-Backed Equity Research Desk",
    summary:
      "TradeAI combines institutional technical structure, 9 specialist AI research agents, strategy backtesting, and a persistent paper trading desk in one calm workspace.",
    highlights: [
      "Search any NSE, BSE, NYSE, or NASDAQ stock from the top search bar or press Ctrl+K.",
      "Switch between Dark (Fey Obsidian), Light (Royal Sovereign), or System Default theme anytime in Settings.",
      "Everything runs on real market data with zero simulated placeholder prices.",
    ],
  },
  {
    kicker: "Step 2 of 5 · Discover",
    title: "Find High-Conviction Ideas in Opportunities",
    summary:
      "Start in Opportunities to scan thousands of NSE and US stocks ranked by conviction grade (A+ to D), filtered by All Stocks, your Watchlists, or 140+ sectors.",
    highlights: [
      "Use the Market Regime banner at the top to see whether markets favor aggressive entries or selective leaders.",
      "Click any stock card or row to load it immediately across every tab.",
      "Run the AI Alert Sentinel to monitor your watchlists for volatility shifts and catalysts.",
    ],
    targetTab: "opportunities",
    ctaLabel: "Open Opportunities",
  },
  {
    kicker: "Step 3 of 5 · Analyze with AI",
    title: "Read the Trade Plan & 9-Agent Verdict",
    summary:
      "Click 'Analyze with AI' in the header to run all 9 research channels in parallel: Technicals, Chartist, Fundamentals, News & Filings, Forecast, Macro, Competitors, Backtest, and Hedge Fund Quant.",
    highlights: [
      "Get a plain-English 'Worth Trading Into?' verdict with exact Entry, Stop-Loss, and Target levels.",
      "Inspect multi-timeframe Weekly Stage, Anchored VWAP, and exact structural invalidation prices.",
      "Export an institutional Markdown or PDF Tearsheet with one click.",
    ],
    targetTab: "decision",
    ctaLabel: "Open Trade Plan",
  },
  {
    kicker: "Step 4 of 5 · Test & Automate",
    title: "Validate with Strategy Tester & Algo Bots",
    summary:
      "Never trade on hindsight. Test 9 built-in strategies or multi-stock portfolios in Strategy Tester, then deploy visual or plain-English Algo Bots with human-in-the-loop safety.",
    highlights: [
      "Realistic NSE (26 bps) and US (9 bps) transaction cost and slippage modeling.",
      "Algo Bots support TWAP/VWAP order slicing and one-click Kill-Switch protection.",
      "Practice risk-free in Paper Portfolio with virtual capital before risking real money.",
    ],
    targetTab: "algo",
    ctaLabel: "Open Algo Bots",
  },
  {
    kicker: "Step 5 of 5 · Make It Yours",
    title: "Customize Your Desk in Settings",
    summary:
      "You can replay this tutorial anytime from Settings. Manage your display name, update your password, choose System/Dark/Light theme, or unlock Developer Mode when you want raw quant traces.",
    highlights: [
      "Investor Mode keeps your screen clean and focused on actionable decisions.",
      "Developer Mode (optional, gated inside Settings) unlocks Quant Lab, Agent Trace, and Model Lab.",
      "Educational research workspace only. Always verify risk math before placing real trades.",
    ],
    targetTab: "settings",
    ctaLabel: "Open Settings",
  },
];

export default function NewcomerTutorialModal({
  open,
  onClose,
  onNavigateTab,
}: {
  open: boolean;
  onClose: () => void;
  onNavigateTab?: (tab: WorkspaceTab) => void;
}) {
  const [stepIdx, setStepIdx] = useState(0);

  useEffect(() => {
    if (!open) return;
    setStepIdx(0);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") setStepIdx((i) => Math.min(TUTORIAL_STEPS.length - 1, i + 1));
      if (e.key === "ArrowLeft") setStepIdx((i) => Math.max(0, i - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open || typeof document === "undefined") return null;

  const step = TUTORIAL_STEPS[stepIdx];
  const isFirst = stepIdx === 0;
  const isLast = stepIdx === TUTORIAL_STEPS.length - 1;

  return createPortal(
    <div
      className="fixed inset-0 z-[10000] flex items-center justify-center bg-black/65 p-3 backdrop-blur-md sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="TradeAI Newcomer Tutorial"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="tr-fade-in w-full max-w-[560px] overflow-hidden rounded-2xl border p-5 sm:p-7 space-y-5"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-strong)",
          boxShadow: "0 28px 72px rgba(0, 0, 0, 0.58)",
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              {step.kicker}
            </div>
            <h2 className="mt-1.5 text-xl font-bold tracking-tight" style={{ color: "var(--text-primary)" }}>
              {step.title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close tutorial"
            className="tr-btn-secondary flex h-9 w-9 shrink-0 items-center justify-center text-base"
          >
            ×
          </button>
        </div>

        <p className="text-[14px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
          {step.summary}
        </p>

        <div className="space-y-2">
          {step.highlights.map((h) => (
            <div
              key={h}
              className="tr-glass-tile flex items-start gap-2.5 px-3.5 py-2.5 text-[13px] leading-snug"
              style={{ color: "var(--text-primary)" }}
            >
              <span
                className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full"
                style={{ backgroundColor: "var(--accent-primary)" }}
              />
              <span>{h}</span>
            </div>
          ))}
        </div>

        {/* Step progress indicator */}
        <div className="flex items-center justify-center gap-1.5 pt-1">
          {TUTORIAL_STEPS.map((s, idx) => (
            <button
              key={s.kicker}
              type="button"
              onClick={() => setStepIdx(idx)}
              aria-label={`Go to step ${idx + 1}`}
              className="h-2 rounded-full transition-all"
              style={{
                width: idx === stepIdx ? "24px" : "8px",
                backgroundColor:
                  idx === stepIdx ? "var(--accent-primary)" : "var(--border-strong)",
              }}
            />
          ))}
        </div>

        <div
          className="flex flex-wrap items-center justify-between gap-2 border-t pt-4"
          style={{ borderColor: "var(--glass-border)" }}
        >
          <button
            type="button"
            onClick={onClose}
            className="tr-btn-secondary min-h-[40px] px-3.5 py-2 text-xs"
          >
            Skip for now
          </button>

          <div className="flex items-center gap-2">
            {!isFirst && (
              <button
                type="button"
                onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                className="tr-btn-secondary min-h-[40px] px-3.5 py-2 text-xs"
              >
                Back
              </button>
            )}
            {step.targetTab && onNavigateTab && !isLast && (
              <button
                type="button"
                onClick={() => {
                  onNavigateTab(step.targetTab!);
                  onClose();
                }}
                className="tr-btn-secondary min-h-[40px] px-3.5 py-2 text-xs font-semibold"
                style={{ borderColor: "var(--accent-ring)", color: "var(--accent-primary)" }}
              >
                {step.ctaLabel}
              </button>
            )}
            {!isLast ? (
              <button
                type="button"
                onClick={() => setStepIdx((i) => Math.min(TUTORIAL_STEPS.length - 1, i + 1))}
                className="tr-btn-primary min-h-[40px] px-4 py-2 text-xs"
              >
                Next
              </button>
            ) : (
              <button
                type="button"
                onClick={onClose}
                className="tr-btn-primary min-h-[40px] px-4 py-2 text-xs"
              >
                Start Exploring
              </button>
            )}
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}

"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import type { WorkspaceTab } from "@/components/Sidebar";

interface TourStep {
  selector: string;
  tab?: WorkspaceTab;
  title: string;
  body: string;
  tip: string;
}

const TOUR_STEPS: TourStep[] = [
  {
    selector: '[data-tour="tab-opportunities"]',
    tab: "opportunities",
    title: "1. Opportunities Scanner",
    body: "Scan thousands of NSE and US stocks ranked by conviction grade (A+ to D). Filter by All Stocks, your Watchlists, or 140+ sectors.",
    tip: "Click any stock to load it immediately across every tab.",
  },
  {
    selector: '[data-tour="tab-decision"]',
    tab: "decision",
    title: "2. Trade Plan & Verdict",
    body: "Your main command hub: see a plain-English 'Worth Trading Into?' verdict, multi-horizon Entry / Stop-Loss / Target ladder, and 9-agent consensus.",
    tip: "Check the exact structural invalidation price before sizing any trade.",
  },
  {
    selector: '[data-tour="header-analyze-ai"]',
    tab: "decision",
    title: "3. Analyze with AI",
    body: "Click this button anytime to run all 9 specialist AI channels in parallel (Technicals, Chartist, Fundamentals, News, Forecast, Macro, Competitors, Backtest, and Quant).",
    tip: "You can also export a Markdown or PDF Tearsheet once analysis finishes.",
  },
  {
    selector: '[data-tour="tab-evidence"]',
    tab: "evidence",
    title: "4. News & Filings",
    body: "Multi-source strategic news and regulatory filings filtered to separate real growth catalysts from routine noise, plus an AI Research Copilot.",
    tip: "Use the Strategic / Market / Routine chips to focus on high-impact news.",
  },
  {
    selector: '[data-tour="tab-compare"]',
    tab: "compare",
    title: "5. Compare Stocks",
    body: "Benchmark your selected stock head-to-head against sector rivals on valuation, growth, margins, momentum, and AI standing.",
    tip: "Automatically syncs with your Analyze with AI run.",
  },
  {
    selector: '[data-tour="tab-chart"]',
    tab: "chart",
    title: "6. Price Chart & Indicators",
    body: "Interactive candlestick chart with 34 technical indicators, AI Chartist annotations, SL/Target overlays, and a live 3x3 Markov Matrix HUD.",
    tip: "Tap Indicators to toggle overlays like EMA, VWAP, SuperTrend, or RSI.",
  },
  {
    selector: '[data-tour="tab-backtest"]',
    tab: "backtest",
    title: "7. Strategy Tester",
    body: "Backtest 9 institutional strategies or multi-stock regime-routed portfolios with realistic India (26 bps) and US (9 bps) transaction costs.",
    tip: "Always check out-of-sample Sharpe and max drawdown before trusting a rule.",
  },
  {
    selector: '[data-tour="tab-algo"]',
    tab: "algo",
    title: "8. Algo Bots",
    body: "Build automated rules visually or in plain English, vet stocks through the 9-agent funnel, slice orders with TWAP/VWAP, and control everything with a one-click Kill-Switch.",
    tip: "Every live broker order requires your explicit human-in-the-loop approval.",
  },
  {
    selector: '[data-tour="tab-trading"]',
    tab: "trading",
    title: "9. Paper Portfolio",
    body: "Practice risk-free with virtual capital, track live P&L, manage open positions, and review your closed trade attribution.",
    tip: "Build a 50-trade track record here before risking real money.",
  },
  {
    selector: '[data-tour="tab-settings"]',
    tab: "settings",
    title: "10. Settings & Replay Tutorial",
    body: "Update your username, change your password, switch between System / Dark / Light themes, and replay this tutorial anytime.",
    tip: "Admin-only Developer Mode (Quant Lab, AI Agents, Model Lab) is gated here.",
  },
];

interface TargetRect {
  top: number;
  left: number;
  width: number;
  height: number;
}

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
  const [rect, setRect] = useState<TargetRect | null>(null);

  const step = TOUR_STEPS[stepIdx];

  useEffect(() => {
    if (!open) return;
    setStepIdx(0);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    if (step.tab && onNavigateTab) {
      onNavigateTab(step.tab);
    }

    const measure = () => {
      const el = document.querySelector(step.selector) as HTMLElement | null;
      if (el) {
        const r = el.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          el.scrollIntoView({ block: "nearest", behavior: "smooth" });
          const next = el.getBoundingClientRect();
          setRect({
            top: next.top,
            left: next.left,
            width: next.width,
            height: next.height,
          });
          return;
        }
      }
      setRect(null);
    };

    measure();
    const t = window.setTimeout(measure, 120);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight") setStepIdx((i) => Math.min(TOUR_STEPS.length - 1, i + 1));
      if (e.key === "ArrowLeft") setStepIdx((i) => Math.max(0, i - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.clearTimeout(t);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("keydown", onKey);
    };
  }, [open, stepIdx, step.selector, step.tab, onNavigateTab, onClose]);

  if (!open || typeof document === "undefined") return null;

  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const cardW = Math.min(360, vw - 24);
  const isFirst = stepIdx === 0;
  const isLast = stepIdx === TOUR_STEPS.length - 1;

  // Position floating coachmark card next to the highlighted element with a directional arrow
  let cardTop = Math.max(16, vh / 2 - 130);
  let cardLeft = Math.max(12, (vw - cardW) / 2);
  let arrowSide: "left" | "top" | "bottom" | "none" = "none";

  if (rect) {
    const spaceRight = vw - (rect.left + rect.width);
    if (spaceRight >= cardW + 28) {
      // Sidebar item on desktop: place card to the right with left-pointing arrow
      cardLeft = rect.left + rect.width + 18;
      cardTop = Math.min(Math.max(16, rect.top - 16), vh - 260);
      arrowSide = "left";
    } else if (rect.top + rect.height + 240 < vh) {
      // Top header element (e.g. Analyze with AI): place below with up-pointing arrow
      cardLeft = Math.min(Math.max(12, rect.left + rect.width / 2 - cardW / 2), vw - cardW - 12);
      cardTop = rect.top + rect.height + 16;
      arrowSide = "top";
    } else {
      // Bottom element: place above with down-pointing arrow
      cardLeft = Math.min(Math.max(12, rect.left + rect.width / 2 - cardW / 2), vw - cardW - 12);
      cardTop = Math.max(16, rect.top - 240);
      arrowSide = "bottom";
    }
  }

  const pad = 4;
  const holeTop = rect ? Math.max(0, rect.top - pad) : 0;
  const holeLeft = rect ? Math.max(0, rect.left - pad) : 0;
  const holeW = rect ? rect.width + pad * 2 : 0;
  const holeH = rect ? rect.height + pad * 2 : 0;

  return createPortal(
    <div
      className="fixed inset-0 z-[10000]"
      role="dialog"
      aria-modal="true"
      aria-label="TradeAI Interactive Tour"
    >
      {/* 4-panel blurred backdrop with a crystal-clear unblurred cutout around the highlighted tab */}
      {rect ? (
        <>
          <div
            onClick={onClose}
            className="fixed left-0 right-0 top-0 bg-black/60 backdrop-blur-[3px] transition-all duration-300"
            style={{ height: holeTop }}
          />
          <div
            onClick={onClose}
            className="fixed bottom-0 left-0 right-0 bg-black/60 backdrop-blur-[3px] transition-all duration-300"
            style={{ top: holeTop + holeH }}
          />
          <div
            onClick={onClose}
            className="fixed left-0 bg-black/60 backdrop-blur-[3px] transition-all duration-300"
            style={{ top: holeTop, width: holeLeft, height: holeH }}
          />
          <div
            onClick={onClose}
            className="fixed right-0 bg-black/60 backdrop-blur-[3px] transition-all duration-300"
            style={{ top: holeTop, left: holeLeft + holeW, height: holeH }}
          />
        </>
      ) : (
        <div
          className="fixed inset-0 bg-black/60 backdrop-blur-[3px] transition-opacity"
          onClick={onClose}
        />
      )}

      {/* Glowing spotlight ring around the razor-sharp unblurred tab/button */}
      {rect && (
        <div
          aria-hidden="true"
          className="pointer-events-none fixed rounded-xl border-2 transition-all duration-300"
          style={{
            top: holeTop,
            left: holeLeft,
            width: holeW,
            height: holeH,
            borderColor: "var(--accent-primary)",
            boxShadow:
              "0 0 0 4px rgba(212, 175, 55, 0.22), 0 0 32px rgba(212, 175, 55, 0.45)",
          }}
        />
      )}

      {/* Floating Coachmark Card + Directional Arrow */}
      <div
        onClick={(e) => e.stopPropagation()}
        className="tr-fade-in fixed rounded-2xl border p-5 space-y-3.5 transition-all duration-300"
        style={{
          top: cardTop,
          left: cardLeft,
          width: cardW,
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--accent-primary)",
          boxShadow: "0 24px 64px rgba(0, 0, 0, 0.62)",
        }}
      >
        {arrowSide === "left" && (
          <div
            aria-hidden="true"
            className="absolute -left-2.5 top-6 h-4 w-4 rotate-45 border-b border-l"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--accent-primary)",
            }}
          />
        )}
        {arrowSide === "top" && (
          <div
            aria-hidden="true"
            className="absolute -top-2.5 left-1/2 h-4 w-4 -translate-x-1/2 rotate-45 border-t border-l"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--accent-primary)",
            }}
          />
        )}
        {arrowSide === "bottom" && (
          <div
            aria-hidden="true"
            className="absolute -bottom-2.5 left-1/2 h-4 w-4 -translate-x-1/2 rotate-45 border-r border-b"
            style={{
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--accent-primary)",
            }}
          />
        )}

        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              Tutorial · {stepIdx + 1} / {TOUR_STEPS.length}
            </div>
            <h3 className="mt-1 text-[16px] font-bold tracking-tight" style={{ color: "var(--text-primary)" }}>
              {step.title}
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close tour"
            className="tr-btn-secondary flex h-8 w-8 shrink-0 items-center justify-center text-sm"
          >
            ×
          </button>
        </div>

        <p className="text-[13px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
          {step.body}
        </p>

        <div
          className="tr-glass-tile px-3 py-2 text-[12px]"
          style={{ color: "var(--text-primary)" }}
        >
          <span className="font-semibold" style={{ color: "var(--accent-primary)" }}>
            Tip:{" "}
          </span>
          {step.tip}
        </div>

        <div className="flex items-center justify-between gap-2 pt-1">
          <button
            type="button"
            onClick={onClose}
            className="text-xs font-medium hover:underline"
            style={{ color: "var(--text-muted)" }}
          >
            Skip tour
          </button>
          <div className="flex items-center gap-2">
            {!isFirst && (
              <button
                type="button"
                onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
                className="tr-btn-secondary min-h-[36px] px-3 py-1.5 text-xs"
              >
                Back
              </button>
            )}
            {!isLast ? (
              <button
                type="button"
                onClick={() => setStepIdx((i) => Math.min(TOUR_STEPS.length - 1, i + 1))}
                className="tr-btn-primary min-h-[36px] px-3.5 py-1.5 text-xs"
              >
                Next →
              </button>
            ) : (
              <button
                type="button"
                onClick={onClose}
                className="tr-btn-primary min-h-[36px] px-3.5 py-1.5 text-xs"
              >
                Finish Tour
              </button>
            )}
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}

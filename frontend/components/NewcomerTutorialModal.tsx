"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import type { WorkspaceTab } from "@/components/Sidebar";

interface TourStep {
  selector: string;
  tab?: WorkspaceTab;
  category: string;
  title: string;
  body: string;
  features: string[];
  tip: string;
}

const TOUR_STEPS: TourStep[] = [
  {
    selector: '[data-tour="sidebar-search"]',
    category: "Navigation",
    title: "1. Instant Search & Quick Commands",
    body: "Jump to any NSE, BSE, NYSE, or NASDAQ stock or run workspace actions in milliseconds.",
    features: [
      "Press Ctrl+K (or Cmd+K) anywhere to open Quick Commands",
      "Search by ticker (RELIANCE.NS, NVDA) or company name",
      "Switch tabs, toggle themes, or export tearsheets from keyboard",
    ],
    tip: "Use the search bar above Quick Commands to switch your active stock anytime.",
  },
  {
    selector: '[data-tour="sidebar-watchlist"]',
    category: "Navigation",
    title: "2. Multi-Watchlist Manager",
    body: "Organize stocks into separate watchlists (Swing Ideas, Long-Term, Tech Leaders) synced to your account.",
    features: [
      "Create, rename, or delete custom watchlist groups",
      "Star any stock in the header to add/remove it from the active list",
      "Filter the Opportunities Scanner strictly to any watchlist",
    ],
    tip: "Watchlists persist in PostgreSQL across all your devices.",
  },
  {
    selector: '[data-tour="tab-opportunities"]',
    tab: "opportunities",
    category: "Discover",
    title: "3. Opportunities Scanner & Alert Sentinel",
    body: "Screen 5,000+ NSE and US stocks ranked by conviction grade (A+ to D) in under 2 seconds.",
    features: [
      "Market Regime banner (India VIX, US VIX, NIFTY 50, S&P 500)",
      "AI Alert Sentinel scans your watchlist for volatility & catalyst alerts",
      "Filter by All Stocks, Watchlist, 140+ A-Z Sectors, and India NSE / US",
    ],
    tip: "Click any stock card or table row to load it across every research tab.",
  },
  {
    selector: '[data-tour="header-horizon"]',
    tab: "decision",
    category: "Controls",
    title: "4. Time Horizon & Paper Trade Shortcut",
    body: "Match the AI analysis and trade levels to how long you plan to hold.",
    features: [
      "Short (~2 weeks): swing momentum & near-term catalysts",
      "Medium (~1.5 months): balanced trend, structure & news",
      "Long (~4.5 months): multi-month fundamentals & filings",
    ],
    tip: "Changing the horizon updates your Entry, Stop-Loss, and Target ladder.",
  },
  {
    selector: '[data-tour="header-analyze-ai"]',
    tab: "decision",
    category: "AI Engine",
    title: "5. Analyze with AI (9-Channel Committee)",
    body: "Runs 9 specialist research agents in parallel and synthesizes one evidence-gated decision.",
    features: [
      "Technicals, Chartist, Fundamentals, News & Filings, Forecast",
      "Macro Regime, Competitor Standing, 2Y Backtest & Hedge Fund Quant",
      "Unlocks one-click Export .md and PDF Institutional Tearsheets",
    ],
    tip: "Watch each channel stream in live, then click any analyst card for full evidence.",
  },
  {
    selector: '[data-tour="tab-decision"]',
    tab: "decision",
    category: "Research",
    title: "6. Trade Plan & Risk Ladder",
    body: "Your decision hub: plain-English 'Worth Trading Into?' verdict with exact risk math.",
    features: [
      "Multi-horizon Entry, Stop-Loss, Target 1/2 & Risk:Reward ladder",
      "Interactive Capital Simulator calculates exact share size & max loss",
      "6-pillar Technicals: Weekly Stage, Anchored VWAP & Invalidation Price",
    ],
    tip: "Never risk more than 1% of capital on a single trade stop-loss.",
  },
  {
    selector: '[data-tour="tab-evidence"]',
    tab: "evidence",
    category: "Research",
    title: "7. News, Filings & Research Copilot",
    body: "Multi-source news and regulatory filings scored to separate strategic growth catalysts from routine noise.",
    features: [
      "Filter chips: All, Strategic Catalysts, Market Moves, Routine",
      "12-month historical news & earnings filings coverage",
      "Ask the AI Research Copilot any question grounded in retrieved filings",
    ],
    tip: "Focus on Strategic Catalysts (expansion, capex, guidance) over daily noise.",
  },
  {
    selector: '[data-tour="tab-compare"]',
    tab: "compare",
    category: "Research",
    title: "8. Compare Stocks & Competitor Standing",
    body: "Benchmark your selected stock head-to-head against 2 to 10 sector peers.",
    features: [
      "Auto-synced with Analyze with AI to rank your stock vs rivals",
      "Symmetrical score bars + full valuation, growth & margin matrix",
      "Plain-English breakdown of where the company leads and where it lags",
    ],
    tip: "Add custom tickers anytime to compare any two companies side by side.",
  },
  {
    selector: '[data-tour="tab-chart"]',
    tab: "chart",
    category: "Research",
    title: "9. Price Chart, 34 Indicators & Markov HUD",
    body: "Interactive candlestick chart paired with institutional technical overlays and regime probabilities.",
    features: [
      "34 indicators (EMA, VWAP, SuperTrend, Bollinger, RSI, MACD, ADX)",
      "AI Chartist auto-draws Support/Resistance, Stop-Loss & Target lines",
      "Toggle Markov Matrix HUD for live 3x3 Bull / Sideways / Bear odds",
    ],
    tip: "Check the OHLCV strip and NSE Options PCR / Max Pain right below the chart.",
  },
  {
    selector: '[data-tour="tab-backtest"]',
    tab: "backtest",
    category: "Execution",
    title: "10. Strategy Tester & Portfolio Simulator",
    body: "Validate strategies scientifically before risking capital, with realistic transaction costs.",
    features: [
      "Test 9 built-in strategies + Regime-Routed strategy selection",
      "Multi-Stock Portfolio Simulator with 60-day correlation caps & volatility sizing",
      "Models real India NSE (26 bps) and US (9 bps) costs + Monte Carlo bands",
    ],
    tip: "Evaluate Sharpe ratio, max drawdown, and profit factor together, not return alone.",
  },
  {
    selector: '[data-tour="tab-algo"]',
    tab: "algo",
    category: "Execution",
    title: "11. Algo Bots (Visual + AI Prompt Studio)",
    body: "Build, backtest, and run automated strategies with full white-box transparency and safety.",
    features: [
      "Describe a strategy in plain English or assemble IF/THEN Lego blocks",
      "AI Discovery Funnel screens Opportunities + 9 Agents into your bot universe",
      "TWAP/VWAP order slicing, HITL broker approvals & one-click Kill-Switch",
    ],
    tip: "Use Replay Bar Tick to test order slicing even when markets are closed.",
  },
  {
    selector: '[data-tour="tab-trading"]',
    tab: "trading",
    category: "Execution",
    title: "12. Paper Portfolio & Trade Attribution",
    body: "Practice risk-free with virtual capital and track every order in an event-sourced ledger.",
    features: [
      "Place Market/Limit paper orders with live P&L and open position tracking",
      "Automatic trade attribution by regime, strategy, and conviction grade",
      "Behavioral insights to spot early exits or high-volatility leaks",
    ],
    tip: "Log 50+ paper trades to verify your discipline before trading live capital.",
  },
  {
    selector: '[data-tour="tab-settings"]',
    tab: "settings",
    category: "Preferences",
    title: "13. Settings, Themes & Replay Tour",
    body: "Personalize your account, appearance, security, and replay this tour whenever you need a refresher.",
    features: [
      "Update your Username / Display Name and Change Password",
      "Switch between System Default, Dark (Obsidian), and Light (Sovereign)",
      "Admin-gated Developer Mode (unlocks Quant Lab, AI Agents & Model Lab)",
    ],
    tip: "Click 'Replay Newcomer Tutorial' in Settings anytime to run this tour again.",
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
  const cardW = Math.min(410, vw - 24);
  const isFirst = stepIdx === 0;
  const isLast = stepIdx === TOUR_STEPS.length - 1;
  const pct = Math.round(((stepIdx + 1) / TOUR_STEPS.length) * 100);

  // Position floating coachmark card next to the highlighted element with a directional arrow
  let cardTop = Math.max(16, vh / 2 - 170);
  let cardLeft = Math.max(12, (vw - cardW) / 2);
  let arrowSide: "left" | "top" | "bottom" | "none" = "none";

  if (rect) {
    const spaceRight = vw - (rect.left + rect.width);
    if (spaceRight >= cardW + 28) {
      cardLeft = rect.left + rect.width + 18;
      cardTop = Math.min(Math.max(16, rect.top - 24), Math.max(16, vh - 370));
      arrowSide = "left";
    } else if (rect.top + rect.height + 340 < vh) {
      cardLeft = Math.min(Math.max(12, rect.left + rect.width / 2 - cardW / 2), vw - cardW - 12);
      cardTop = rect.top + rect.height + 16;
      arrowSide = "top";
    } else {
      cardLeft = Math.min(Math.max(12, rect.left + rect.width / 2 - cardW / 2), vw - cardW - 12);
      cardTop = Math.max(16, rect.top - 340);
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
      {/* 4-panel blurred backdrop with a crystal-clear unblurred cutout around the highlighted element */}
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

      {/* Glowing spotlight ring around the razor-sharp unblurred target */}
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
        className="tr-fade-in fixed rounded-2xl border p-5 space-y-3 transition-all duration-300"
        style={{
          top: cardTop,
          left: cardLeft,
          width: cardW,
          maxHeight: "calc(100vh - 32px)",
          overflowY: "auto",
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--accent-primary)",
          boxShadow: "0 24px 64px rgba(0, 0, 0, 0.65)",
        }}
      >
        {arrowSide === "left" && (
          <div
            aria-hidden="true"
            className="absolute -left-2.5 top-7 h-4 w-4 rotate-45 border-b border-l"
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

        {/* Progress bar */}
        <div className="h-1 w-full overflow-hidden rounded-full" style={{ backgroundColor: "var(--glass-tile)" }}>
          <div
            className="h-full rounded-full transition-all duration-300"
            style={{ width: `${pct}%`, backgroundColor: "var(--accent-primary)" }}
          />
        </div>

        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              {step.category} · Step {stepIdx + 1} of {TOUR_STEPS.length}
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

        {/* Key features inside this tab */}
        <div className="space-y-1.5">
          {step.features.map((feat) => (
            <div
              key={feat}
              className="flex items-start gap-2 rounded-lg border px-2.5 py-1.5 text-[12px] leading-snug"
              style={{
                backgroundColor: "var(--glass-tile)",
                borderColor: "var(--glass-border)",
                color: "var(--text-primary)",
              }}
            >
              <span
                className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full"
                style={{ backgroundColor: "var(--accent-primary)" }}
              />
              <span>{feat}</span>
            </div>
          ))}
        </div>

        <div
          className="rounded-lg px-3 py-2 text-[11.5px]"
          style={{ backgroundColor: "var(--accent-soft)", color: "var(--text-primary)" }}
        >
          <span className="font-semibold" style={{ color: "var(--accent-primary)" }}>
            Pro Tip:{" "}
          </span>
          {step.tip}
        </div>

        {/* Clickable step dots */}
        <div className="flex flex-wrap items-center justify-center gap-1 pt-0.5">
          {TOUR_STEPS.map((s, idx) => (
            <button
              key={s.title}
              type="button"
              onClick={() => setStepIdx(idx)}
              aria-label={`Jump to ${s.title}`}
              className="h-1.5 rounded-full transition-all"
              style={{
                width: idx === stepIdx ? "18px" : "6px",
                backgroundColor:
                  idx === stepIdx ? "var(--accent-primary)" : "var(--border-strong)",
              }}
            />
          ))}
        </div>

        <div className="flex items-center justify-between gap-2 border-t pt-2.5" style={{ borderColor: "var(--glass-border)" }}>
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

"use client";

import { useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * Non-destructive Slide-Over Focus Drawer (Progressive Disclosure Layer 3).
 * Lets investors inspect deep analyst evidence, filings, or quant details
 * without losing their scroll position or switching pages.
 */
export default function ResearchDrawer({
  open,
  onClose,
  eyebrow,
  title,
  badge,
  badgeTone = "neutral",
  footerAction,
  children,
}: {
  open: boolean;
  onClose: () => void;
  eyebrow?: string;
  title: string;
  badge?: string;
  badgeTone?: "bullish" | "bearish" | "neutral" | "accent";
  footerAction?: ReactNode;
  children: ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open || typeof document === "undefined") return null;

  const badgeColors =
    badgeTone === "bullish"
      ? { bg: "var(--positive-soft)", fg: "var(--positive-ink)" }
      : badgeTone === "bearish"
        ? { bg: "var(--negative-soft)", fg: "var(--negative-ink)" }
        : badgeTone === "accent"
          ? { bg: "var(--accent-soft)", fg: "var(--accent-primary)" }
          : { bg: "var(--glass-tile)", fg: "var(--text-secondary)" };

  return createPortal(
    <div
      className="fixed inset-0 z-[9980] flex justify-end bg-black/55 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={onClose}
    >
      <aside
        className="tr-drawer-in flex h-full w-full max-w-[520px] flex-col border-l"
        style={{
          backgroundColor: "var(--bg-surface)",
          borderColor: "var(--border-strong)",
          boxShadow: "-24px 0 64px rgba(0, 0, 0, 0.55)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex items-start justify-between gap-4 border-b px-6 py-5"
          style={{ borderColor: "var(--glass-border)" }}
        >
          <div className="min-w-0 space-y-1">
            {eyebrow && (
              <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                {eyebrow}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="tr-type-editorial truncate text-[24px]">{title}</h2>
              {badge && (
                <span
                  className="rounded-md px-2 py-0.5 font-mono text-[10.5px] font-bold"
                  style={{ backgroundColor: badgeColors.bg, color: badgeColors.fg }}
                >
                  {badge}
                </span>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="tr-btn-secondary flex h-8 w-8 shrink-0 items-center justify-center text-base"
          >
            ×
          </button>
        </div>

        <div
          data-lenis-prevent
          onWheel={(e) => e.stopPropagation()}
          className="flex-1 overflow-y-auto overscroll-contain px-6 py-5 space-y-4"
        >
          {children}
        </div>

        {footerAction && (
          <div
            className="flex items-center justify-between gap-3 border-t px-6 py-4"
            style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--bg-elevated)" }}
          >
            {footerAction}
          </div>
        )}
      </aside>
    </div>,
    document.body,
  );
}

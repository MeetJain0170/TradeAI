"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

/**
 * Portal-based Tooltip that mounts directly into document.body with viewport
 * edge clamping so parent overflow:hidden, backdrop-filter, or sibling
 * stacking contexts can NEVER clip or overlap it.
 */
export default function PortalTooltip({
  trigger,
  title,
  description,
}: {
  trigger: ReactNode;
  title: string;
  description?: string;
}) {
  const triggerRef = useRef<HTMLDivElement | null>(null);
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{ top: number; left: number } | null>(null);

  useEffect(() => {
    if (!open || !triggerRef.current) return;
    const updatePosition = () => {
      const el = triggerRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const tooltipWidth = 232;
      const margin = 12;
      const idealLeft = rect.left + rect.width / 2 - tooltipWidth / 2;
      const clampedLeft = Math.max(
        margin,
        Math.min(window.innerWidth - tooltipWidth - margin, idealLeft),
      );
      setCoords({
        top: rect.bottom + 8,
        left: clampedLeft,
      });
    };

    updatePosition();
    window.addEventListener("scroll", updatePosition, true);
    window.addEventListener("resize", updatePosition);
    return () => {
      window.removeEventListener("scroll", updatePosition, true);
      window.removeEventListener("resize", updatePosition);
    };
  }, [open]);

  return (
    <div
      ref={triggerRef}
      className="inline-flex"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onFocus={() => setOpen(true)}
      onBlur={() => setOpen(false)}
    >
      {trigger}
      {open &&
        coords &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            role="tooltip"
            className="pointer-events-none fixed z-[9999] w-[232px] rounded-xl border px-3 py-2 text-center text-[11.5px] leading-snug"
            style={{
              top: `${coords.top}px`,
              left: `${coords.left}px`,
              backgroundColor: "var(--bg-surface)",
              borderColor: "var(--border-strong)",
              color: "var(--text-primary)",
              boxShadow: "0 18px 42px rgba(0, 0, 0, 0.55)",
            }}
          >
            <div className="font-semibold" style={{ color: "var(--accent-primary)" }}>
              {title}
            </div>
            {description && (
              <div className="mt-0.5 text-[11px]" style={{ color: "var(--text-secondary)" }}>
                {description}
              </div>
            )}
          </div>,
          document.body,
        )}
    </div>
  );
}

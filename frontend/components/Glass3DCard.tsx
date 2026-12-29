"use client";

import { useRef, type CSSProperties, type ReactNode } from "react";

/**
 * Principle 6: Real 3D Glassmorphism Surface.
 * Updates GPU CSS custom properties (--mx, --my, --rx, --ry, --sheen-opacity)
 * inside a rAF-throttled pointer handler with ZERO React state re-renders.
 * Respects prefers-reduced-motion and skips tilt on coarse/touch pointers.
 */
export default function Glass3DCard({
  children,
  as = "div",
  className = "",
  style,
  tilt = true,
  maxTiltDeg = 1.35,
}: {
  children: ReactNode;
  as?: "div" | "section" | "aside" | "header" | "article";
  className?: string;
  style?: CSSProperties;
  tilt?: boolean;
  maxTiltDeg?: number;
}) {
  const ref = useRef<HTMLElement | null>(null);
  const rafRef = useRef<number | null>(null);

  const handlePointerMove = (e: React.PointerEvent<HTMLElement>) => {
    if (e.pointerType === "touch") return;
    const el = ref.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const clientX = e.clientX;
    const clientY = e.clientY;

    if (rafRef.current != null) return;
    rafRef.current = window.requestAnimationFrame(() => {
      rafRef.current = null;
      const rect = el.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const px = clientX - rect.left;
      const py = clientY - rect.top;
      const nx = (px / rect.width) - 0.5;
      const ny = (py / rect.height) - 0.5;

      el.style.setProperty("--mx", `${px.toFixed(1)}px`);
      el.style.setProperty("--my", `${py.toFixed(1)}px`);
      el.style.setProperty("--sheen-opacity", "1");

      if (tilt) {
        el.style.setProperty("--rx", `${(-ny * maxTiltDeg * 2).toFixed(2)}deg`);
        el.style.setProperty("--ry", `${(nx * maxTiltDeg * 2).toFixed(2)}deg`);
      }
    });
  };

  const handlePointerLeave = () => {
    const el = ref.current;
    if (!el) return;
    if (rafRef.current != null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    el.style.setProperty("--rx", "0deg");
    el.style.setProperty("--ry", "0deg");
    el.style.setProperty("--sheen-opacity", "0");
  };

  const Tag = as;

  return (
    <Tag
      ref={ref as never}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      className={`tr-glass-3d ${tilt ? "tr-glass-3d-tilt" : ""} ${className}`}
      style={style}
    >
      {children}
    </Tag>
  );
}

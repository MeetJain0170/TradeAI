"use client";

import type { ReactNode } from "react";

/**
 * Native hardware-composited scrolling pass-through.
 * Previously wrapped Lenis, which intercepted wheel events inside nested
 * scrollable popovers (Quick Commands, Technical Indicators) and forced
 * per-frame root style recalculations. Native browser scrolling runs on
 * the compositor thread at full monitor refresh rate with zero wheel hijacking.
 */
export default function SmoothScrollProvider({ children }: { children: ReactNode }) {
  return <>{children}</>;
}

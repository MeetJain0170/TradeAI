"use client";

import { useEffect } from "react";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("[TradeAI] Unhandled route error:", error);
  }, [error]);

  return (
    <main className="tr-shell relative flex min-h-screen items-center justify-center text-white">
      <div className="tr-ambient" />
      <div className="relative z-10 max-w-sm text-center">
        <p className="text-sm text-white/70">Something went wrong.</p>
        <p className="mt-2 text-xs text-white/35">
          The app hit an unexpected error. You can try reloading this view.
        </p>
        <button
          type="button"
          onClick={reset}
          className="mt-5 rounded-lg border border-white/[0.07] px-4 py-2 text-xs text-emerald-300/80 transition-colors hover:bg-white/[0.035]"
        >
          Try again
        </button>
      </div>
    </main>
  );
}
"use client";

import { Component, type ReactNode } from "react";

type Props = {
  children: ReactNode;
  label: string;
};

type State = {
  hasError: boolean;
  isChunkError: boolean;
};

function isStaleChunkError(error: unknown): boolean {
  const msg = error instanceof Error ? error.message : String(error ?? "");
  return /Failed to load chunk|ChunkLoadError|Loading chunk/i.test(msg);
}

export default class PanelErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, isChunkError: false };

  static getDerivedStateFromError(error: unknown): State {
    return { hasError: true, isChunkError: isStaleChunkError(error) };
  }

  componentDidCatch(error: unknown, info: { componentStack: string }) {
    console.error(`[TradeAI] ${this.props.label} crashed:`, error, info.componentStack);
    if (typeof window !== "undefined" && isStaleChunkError(error)) {
      const key = `tradeai_chunk_reload_${this.props.label}`;
      if (!window.sessionStorage.getItem(key)) {
        window.sessionStorage.setItem(key, "1");
        window.location.reload();
      }
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="tr-surface w-full overflow-hidden p-5 tr-fade-in">
          <p className="text-xs font-medium" style={{ color: "var(--text-secondary)" }}>
            {this.state.isChunkError
              ? `${this.props.label} updated in the background - reload to load the latest bundle.`
              : `${this.props.label} failed to render.`}
          </p>
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              onClick={() =>
                this.state.isChunkError && typeof window !== "undefined"
                  ? window.location.reload()
                  : this.setState({ hasError: false, isChunkError: false })
              }
              className="tr-btn-secondary px-3 py-1.5 text-xs"
            >
              {this.state.isChunkError ? "Reload Page" : "Retry"}
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
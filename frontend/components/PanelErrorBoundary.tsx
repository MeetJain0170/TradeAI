"use client";

import { Component, type ReactNode } from "react";

type Props = {
  children: ReactNode;
  label: string;
};

type State = {
  hasError: boolean;
};

export default class PanelErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(): State {
    return { hasError: true };
  }

  componentDidCatch(error: unknown, info: { componentStack: string }) {
    console.error(`[TradeAI] ${this.props.label} crashed:`, error, info.componentStack);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="tr-glass w-full overflow-hidden p-5 tr-fade-in">
          <p className="text-xs text-white/45">
            {this.props.label} failed to render.
          </p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false })}
            className="mt-3 rounded-lg border border-white/[0.07] px-3 py-1.5 text-[11px] text-emerald-300/80 transition-colors hover:bg-white/[0.035]"
          >
            Retry
          </button>
        </div>
      );
    }

    return this.props.children;
  }
}
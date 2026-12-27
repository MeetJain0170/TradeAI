"use client";

export type UIMode = "consumer" | "dev";

const STORAGE_KEY = "tradeai_ui_mode";

export function getUIMode(): UIMode {
  if (typeof window === "undefined") return "consumer";
  try {
    const params = new URLSearchParams(window.location.search);
    const qp = params.get("mode");
    if (qp === "dev" || qp === "consumer") return qp;
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "dev" || saved === "consumer") return saved;
  } catch {
    // ignore storage errors
  }
  return "consumer";
}

export function setUIMode(mode: UIMode): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    // ignore storage errors
  }
}

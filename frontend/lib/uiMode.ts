"use client";

export type UIMode = "consumer" | "dev";

const STORAGE_KEY = "tradeai_ui_mode";
const DEV_UNLOCK_KEY = "tradeai_dev_access_unlocked";
const TUTORIAL_SEEN_KEY = "tradeai_newcomer_tutorial_seen";

export function isDevModeUnlocked(): boolean {
  if (typeof window === "undefined") return false;
  try {
    const params = new URLSearchParams(window.location.search);
    if (params.get("mode") === "dev") return true;
    return window.localStorage.getItem(DEV_UNLOCK_KEY) === "true";
  } catch {
    return false;
  }
}

export function setDevModeUnlocked(unlocked: boolean): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(DEV_UNLOCK_KEY, unlocked ? "true" : "false");
    if (!unlocked) {
      window.localStorage.setItem(STORAGE_KEY, "consumer");
    }
  } catch {
    // ignore storage errors
  }
}

export function hasSeenTutorial(): boolean {
  if (typeof window === "undefined") return true;
  try {
    return window.localStorage.getItem(TUTORIAL_SEEN_KEY) === "true";
  } catch {
    return true;
  }
}

export function markTutorialSeen(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(TUTORIAL_SEEN_KEY, "true");
  } catch {
    // ignore storage errors
  }
}

export function getUIMode(): UIMode {
  if (typeof window === "undefined") return "consumer";
  try {
    const params = new URLSearchParams(window.location.search);
    const qp = params.get("mode");
    if (qp === "dev") return "dev";
    if (qp === "consumer") return "consumer";
    if (!isDevModeUnlocked()) return "consumer";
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
    const safeMode: UIMode = mode === "dev" && !isDevModeUnlocked() ? "consumer" : mode;
    window.localStorage.setItem(STORAGE_KEY, safeMode);
  } catch {
    // ignore storage errors
  }
}

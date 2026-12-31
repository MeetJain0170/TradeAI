export type ThemeMode = "dark" | "light";
export type ThemePreference = "system" | "dark" | "light";

export const THEME_STORAGE_KEY = "tradeai-theme";

export function resolveSystemTheme(): ThemeMode {
  if (typeof window === "undefined") return "dark";
  try {
    return window.matchMedia("(prefers-color-scheme: light)").matches
      ? "light"
      : "dark";
  } catch {
    return "dark";
  }
}

export function getThemePreference(): ThemePreference {
  if (typeof window === "undefined") return "dark";
  const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
  if (saved === "system" || saved === "light" || saved === "dark") return saved;
  return "dark";
}

export function getTheme(): ThemeMode {
  if (typeof window === "undefined") return "dark";
  const attr = document.documentElement.getAttribute("data-theme");
  if (attr === "light" || attr === "dark") return attr;
  const pref = getThemePreference();
  return pref === "system" ? resolveSystemTheme() : pref;
}

function applyResolvedTheme(resolved: ThemeMode): void {
  if (typeof window === "undefined") return;
  const root = document.documentElement;
  root.setAttribute("data-theme", resolved);
  root.classList.remove("dark", "light");
  root.classList.add(resolved);
}

export function setThemePreference(pref: ThemePreference): ThemeMode {
  if (typeof window === "undefined") return "dark";
  window.localStorage.setItem(THEME_STORAGE_KEY, pref);
  const resolved = pref === "system" ? resolveSystemTheme() : pref;
  applyResolvedTheme(resolved);
  return resolved;
}

export function setTheme(mode: ThemeMode): void {
  setThemePreference(mode);
}

export function initSystemThemeListener(): () => void {
  if (typeof window === "undefined") return () => {};
  const pref = getThemePreference();
  applyResolvedTheme(pref === "system" ? resolveSystemTheme() : pref);
  const mq = window.matchMedia("(prefers-color-scheme: light)");
  const onChange = () => {
    if (getThemePreference() === "system") {
      applyResolvedTheme(mq.matches ? "light" : "dark");
    }
  };
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

export function toggleTheme(): ThemeMode {
  const next: ThemeMode = getTheme() === "dark" ? "light" : "dark";
  setThemePreference(next);
  return next;
}

function readVar(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const val = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return val || fallback;
}

export function getChartTheme() {
  const isLight = getTheme() === "light";
  return {
    text: readVar("--tr-chart-text", isLight ? "#0F172A" : "#E5E5E5"),
    textMuted: readVar("--tr-chart-text-muted", isLight ? "#475569" : "#9E9E9E"),
    grid: readVar(
      "--tr-chart-grid",
      isLight ? "rgba(15, 23, 42, 0.06)" : "rgba(255, 255, 255, 0.06)",
    ),
    border: readVar(
      "--tr-chart-border",
      isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(255, 255, 255, 0.10)",
    ),
    crosshair: readVar(
      "--tr-chart-crosshair",
      isLight ? "rgba(2, 132, 199, 0.55)" : "rgba(229, 229, 229, 0.45)",
    ),
    crosshairLabel: readVar(
      "--tr-chart-crosshair-label",
      isLight ? "#0F172A" : "#242424",
    ),
  };
}

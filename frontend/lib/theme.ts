export type ThemeMode = "dark" | "light";

export const THEME_STORAGE_KEY = "tradeai-theme";

export function getTheme(): ThemeMode {
  if (typeof window === "undefined") return "dark";
  const attr = document.documentElement.getAttribute("data-theme");
  if (attr === "light" || attr === "dark") return attr;
  const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
  return saved === "light" ? "light" : "dark";
}

export function setTheme(mode: ThemeMode): void {
  if (typeof window === "undefined") return;
  const root = document.documentElement;
  root.setAttribute("data-theme", mode);
  root.classList.remove("dark", "light");
  root.classList.add(mode);
  window.localStorage.setItem(THEME_STORAGE_KEY, mode);
}

export function toggleTheme(): ThemeMode {
  const next: ThemeMode = getTheme() === "dark" ? "light" : "dark";
  setTheme(next);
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

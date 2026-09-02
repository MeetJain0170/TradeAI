export type TraderAITheme = "dark" | "light";

export const THEME_STORAGE_KEY = "traderai-theme";

export function getStoredTheme(): TraderAITheme {
  if (typeof window === "undefined") return "dark";
  return localStorage.getItem(THEME_STORAGE_KEY) === "light" ? "light" : "dark";
}

export function applyTheme(theme: TraderAITheme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem(THEME_STORAGE_KEY, theme);
  window.dispatchEvent(new CustomEvent("traderai-theme-change", { detail: theme }));
}

export function getChartTheme() {
  const styles = getComputedStyle(document.documentElement);
  return {
    text: styles.getPropertyValue("--tr-chart-text").trim(),
    textMuted: styles.getPropertyValue("--tr-chart-text-muted").trim(),
    grid: styles.getPropertyValue("--tr-chart-grid").trim(),
    border: styles.getPropertyValue("--tr-chart-border").trim(),
    crosshair: styles.getPropertyValue("--tr-chart-crosshair").trim(),
    crosshairLabel: styles.getPropertyValue("--tr-chart-crosshair-label").trim(),
  };
}

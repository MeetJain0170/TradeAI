export type TradeAITheme = "dark" | "light";

export const THEME_STORAGE_KEY = "tradeai-theme";

export function getStoredTheme(): TradeAITheme {
  if (typeof window === "undefined") return "dark";
  return localStorage.getItem(THEME_STORAGE_KEY) === "light" ? "light" : "dark";
}

export function applyTheme(theme: TradeAITheme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem(THEME_STORAGE_KEY, theme);
  window.dispatchEvent(new CustomEvent("traderai-theme-change", { detail: theme }));
}

export function getChartTheme() {
  const isLight =
    typeof document !== "undefined" &&
    document.documentElement.dataset.theme === "light";
  const styles =
    typeof document !== "undefined"
      ? getComputedStyle(document.documentElement)
      : null;

  const read = (prop: string, fallback: string) => {
    const val = styles?.getPropertyValue(prop).trim();
    return val || fallback;
  };

  if (isLight) {
    return {
      text: read("--tr-chart-text", "#2C2824"),
      textMuted: read("--tr-chart-text-muted", "#6B6359"),
      grid: read("--tr-chart-grid", "rgba(44, 40, 36, 0.08)"),
      border: read("--tr-chart-border", "#DDD6CA"),
      crosshair: read("--tr-chart-crosshair", "rgba(181, 91, 52, 0.45)"),
      crosshairLabel: read("--tr-chart-crosshair-label", "#1C1916"),
    };
  }

  return {
    text: read("--tr-chart-text", "#D6CFC5"),
    textMuted: read("--tr-chart-text-muted", "#9D9589"),
    grid: read("--tr-chart-grid", "rgba(235, 227, 213, 0.07)"),
    border: read("--tr-chart-border", "#2B2823"),
    crosshair: read("--tr-chart-crosshair", "rgba(196, 109, 69, 0.55)"),
    crosshairLabel: read("--tr-chart-crosshair-label", "#24211D"),
  };
}

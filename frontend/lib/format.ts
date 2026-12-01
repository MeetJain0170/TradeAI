/**
 * Shared market-data formatting.
 *
 * Single source of truth so every panel renders numbers identically
 * (previously four panels carried their own drift-prone copies).
 */

/** en-IN grouping (1,294.31), at most 2 fraction digits. */
export function formatNumber(
  value: string | number | null | undefined,
): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return String(value);
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(number);
}

/** Signed percent (+1.25% / -0.80%), dash for missing values. */
export function formatPercent(
  value: string | number | null | undefined,
): string {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (Number.isNaN(number)) return `${value}`;
  return `${number >= 0 ? "+" : ""}${number.toFixed(2)}%`;
}

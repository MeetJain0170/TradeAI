const CURRENCY_CODE_MAP: Record<string, string> = {
  INR: "₹",
  USD: "$",
  EUR: "€",
  JPY: "¥",
  CAD: "C$",
  GBP: "£",
  GBp: "£",
  HKD: "HK$",
  CHF: "CHF ",
  AUD: "A$",
  SGD: "S$",
  KRW: "₩",
};

/**
 * Resolve the native currency symbol for any global stock ticker.
 * Uses the provider-reported currency code when available, falling back to exchange suffix.
 */
export function currencySymbolFor(
  symbol: string,
  reportedCurrency?: string | null,
): string {
  if (reportedCurrency) {
    const trimmed = reportedCurrency.trim();
    if (trimmed in CURRENCY_CODE_MAP) return CURRENCY_CODE_MAP[trimmed];
    const upperCode = trimmed.toUpperCase();
    if (upperCode in CURRENCY_CODE_MAP) return CURRENCY_CODE_MAP[upperCode];
  }
  const upper = symbol.trim().toUpperCase();
  if (upper.endsWith(".NS") || upper.endsWith(".BO")) return "₹";
  if (
    upper.endsWith(".AS") ||
    upper.endsWith(".DE") ||
    upper.endsWith(".PA") ||
    upper.endsWith(".MI") ||
    upper.endsWith(".MC") ||
    upper.endsWith(".BR") ||
    upper.endsWith(".HE") ||
    upper.endsWith(".VI") ||
    upper.endsWith(".LS")
  ) {
    return "€";
  }
  if (upper.endsWith(".T") || upper.endsWith(".JP")) return "¥";
  if (upper.endsWith(".TO") || upper.endsWith(".V")) return "C$";
  if (upper.endsWith(".L") || upper.endsWith(".LON")) return "£";
  if (upper.endsWith(".HK")) return "HK$";
  if (upper.endsWith(".SW")) return "CHF ";
  if (upper.endsWith(".AX")) return "A$";
  if (upper.endsWith(".SI")) return "S$";
  if (upper.endsWith(".KS") || upper.endsWith(".KQ")) return "₩";
  return "$";
}

export function exchangeLabelFor(symbol: string): string {
  const upper = symbol.trim().toUpperCase();
  if (upper.endsWith(".NS")) return "NSE INDIA";
  if (upper.endsWith(".BO")) return "BSE INDIA";
  if (upper.endsWith(".AS")) return "EURONEXT AMSTERDAM";
  if (upper.endsWith(".DE")) return "XETRA GERMANY";
  if (upper.endsWith(".PA")) return "EURONEXT PARIS";
  if (upper.endsWith(".L") || upper.endsWith(".LON")) return "LSE UK";
  if (upper.endsWith(".T") || upper.endsWith(".JP")) return "TSE JAPAN";
  if (upper.endsWith(".TO") || upper.endsWith(".V")) return "TSX CANADA";
  if (upper.endsWith(".HK")) return "HKEX HONG KONG";
  if (upper.endsWith(".SW")) return "SIX SWISS";
  if (upper.endsWith(".AX")) return "ASX AUSTRALIA";
  return "US EQUITY";
}

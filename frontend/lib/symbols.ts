export type CatalogSymbol = {
  symbol: string;
  name: string;
  exchange: string;
  verified: boolean;
};

export const SYMBOL_CATALOG: CatalogSymbol[] = [
  // =========================
  // INDIA — NSE
  // =========================
  {
    symbol: "RELIANCE.NS",
    name: "Reliance Industries",
    exchange: "NSE",
    verified: true,
  },
  {
    symbol: "TCS.NS",
    name: "Tata Consultancy Services",
    exchange: "NSE",
    verified: true,
  },
  {
    symbol: "INFY.NS",
    name: "Infosys",
    exchange: "NSE",
    verified: true,
  },
  {
    symbol: "HDFCBANK.NS",
    name: "HDFC Bank",
    exchange: "NSE",
    verified: true,
  },
  {
    symbol: "ICICIBANK.NS",
    name: "ICICI Bank",
    exchange: "NSE",
    verified: true,
  },
  {
    symbol: "SBIN.NS",
    name: "State Bank of India",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "ITC.NS",
    name: "ITC",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "BHARTIARTL.NS",
    name: "Bharti Airtel",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "LT.NS",
    name: "Larsen & Toubro",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "AXISBANK.NS",
    name: "Axis Bank",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "KOTAKBANK.NS",
    name: "Kotak Mahindra Bank",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "ADANIENT.NS",
    name: "Adani Enterprises",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "TATAMOTORS.NS",
    name: "Tata Motors",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "MARUTI.NS",
    name: "Maruti Suzuki",
    exchange: "NSE",
    verified: false,
  },
  {
    symbol: "SUNPHARMA.NS",
    name: "Sun Pharmaceutical",
    exchange: "NSE",
    verified: false,
  },

  // =========================
  // UNITED STATES — NASDAQ
  // =========================
  {
    symbol: "AAPL",
    name: "Apple Inc.",
    exchange: "NASDAQ",
    verified: true,
  },
  {
    symbol: "MSFT",
    name: "Microsoft Corporation",
    exchange: "NASDAQ",
    verified: false,
  },
  {
    symbol: "NVDA",
    name: "NVIDIA Corporation",
    exchange: "NASDAQ",
    verified: false,
  },
  {
    symbol: "AMZN",
    name: "Amazon.com Inc.",
    exchange: "NASDAQ",
    verified: false,
  },
  {
    symbol: "GOOGL",
    name: "Alphabet Inc.",
    exchange: "NASDAQ",
    verified: false,
  },
  {
    symbol: "META",
    name: "Meta Platforms Inc.",
    exchange: "NASDAQ",
    verified: false,
  },
  {
    symbol: "TSLA",
    name: "Tesla Inc.",
    exchange: "NASDAQ",
    verified: false,
  },
  {
    symbol: "AVGO",
    name: "Broadcom Inc.",
    exchange: "NASDAQ",
    verified: false,
  },
  {
    symbol: "NFLX",
    name: "Netflix Inc.",
    exchange: "NASDAQ",
    verified: false,
  },

  // =========================
  // UNITED STATES — NYSE
  // =========================
  {
    symbol: "BRK-B",
    name: "Berkshire Hathaway",
    exchange: "NYSE",
    verified: false,
  },
  {
    symbol: "JPM",
    name: "JPMorgan Chase & Co.",
    exchange: "NYSE",
    verified: false,
  },
  {
    symbol: "V",
    name: "Visa Inc.",
    exchange: "NYSE",
    verified: false,
  },
  {
    symbol: "WMT",
    name: "Walmart Inc.",
    exchange: "NYSE",
    verified: false,
  },
  {
    symbol: "JNJ",
    name: "Johnson & Johnson",
    exchange: "NYSE",
    verified: false,
  },
  {
    symbol: "KO",
    name: "Coca-Cola Company",
    exchange: "NYSE",
    verified: false,
  },

  // =========================
  // UNITED KINGDOM — LSE
  // Yahoo Finance generally uses .L
  // =========================
  {
    symbol: "SHEL.L",
    name: "Shell plc",
    exchange: "LSE",
    verified: false,
  },
  {
    symbol: "AZN.L",
    name: "AstraZeneca plc",
    exchange: "LSE",
    verified: false,
  },
  {
    symbol: "HSBA.L",
    name: "HSBC Holdings plc",
    exchange: "LSE",
    verified: false,
  },

  // =========================
  // JAPAN — TSE
  // Yahoo Finance uses .T
  // =========================
  {
    symbol: "7203.T",
    name: "Toyota Motor Corporation",
    exchange: "TSE",
    verified: false,
  },
  {
    symbol: "6758.T",
    name: "Sony Group Corporation",
    exchange: "TSE",
    verified: false,
  },

  // =========================
  // HONG KONG — HKEX
  // =========================
  {
    symbol: "0700.HK",
    name: "Tencent Holdings",
    exchange: "HKEX",
    verified: false,
  },
  {
    symbol: "9988.HK",
    name: "Alibaba Group",
    exchange: "HKEX",
    verified: false,
  },
];

export function searchCatalog(
  query: string,
  limit = 8,
): CatalogSymbol[] {
  const q = query.trim().toUpperCase();

  if (!q) {
    return [];
  }

  const bySymbol = SYMBOL_CATALOG.filter((s) =>
    s.symbol.toUpperCase().startsWith(q),
  );

  const byName = SYMBOL_CATALOG.filter(
    (s) =>
      !bySymbol.includes(s) &&
      s.name.toUpperCase().includes(q),
  );

  return [...bySymbol, ...byName].slice(0, limit);
}
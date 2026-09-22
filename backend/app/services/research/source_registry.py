"""Country-aware financial source registry and deterministic source scoring."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True, slots=True)
class SourcePolicy:
    name: str
    domains: tuple[str, ...]
    tier: int
    base_quality: float
    regions: tuple[str, ...]
    primary: bool = False


# Quality is a prior, not a claim that every article from a domain is authoritative.
# Primary filings/regulators receive the strongest prior; global media remains useful
# for independent corroboration.
SOURCE_POLICIES: tuple[SourcePolicy, ...] = (
    SourcePolicy("NSE", ("nseindia.com",), 1, 1.00, ("IN",), True),
    SourcePolicy("BSE", ("bseindia.com",), 1, 1.00, ("IN",), True),
    SourcePolicy("SEBI", ("sebi.gov.in",), 1, 1.00, ("IN",), True),
    SourcePolicy("RBI", ("rbi.org.in",), 1, 1.00, ("IN",), True),
    SourcePolicy("CRISIL", ("crisil.com",), 1, 0.98, ("IN", "GLOBAL"), True),
    SourcePolicy(
        "Company IR", (), 1, 0.98, ("IN", "US", "UK", "EU", "JP", "GLOBAL"), True
    ),
    SourcePolicy("Reuters", ("reuters.com",), 2, 0.96, ("GLOBAL",)),
    SourcePolicy("Bloomberg", ("bloomberg.com",), 2, 0.96, ("GLOBAL",)),
    SourcePolicy("Financial Times", ("ft.com",), 2, 0.94, ("GLOBAL",)),
    SourcePolicy("Wall Street Journal", ("wsj.com",), 2, 0.94, ("US", "GLOBAL")),
    SourcePolicy("CNBC", ("cnbc.com", "cnbctv18.com"), 2, 0.90, ("US", "IN", "GLOBAL")),
    SourcePolicy("Yahoo Finance", ("finance.yahoo.com",), 2, 0.86, ("GLOBAL",)),
    SourcePolicy("Moneycontrol", ("moneycontrol.com",), 2, 0.88, ("IN",)),
    SourcePolicy("Economic Times", ("economictimes.indiatimes.com",), 2, 0.87, ("IN",)),
    SourcePolicy("Business Standard", ("business-standard.com",), 2, 0.87, ("IN",)),
    SourcePolicy("Mint", ("livemint.com",), 2, 0.85, ("IN",)),
    SourcePolicy("Financial Express", ("financialexpress.com",), 2, 0.84, ("IN",)),
    SourcePolicy("Screener", ("screener.in",), 3, 0.72, ("IN",)),
    SourcePolicy("Simply Wall St", ("simplywall.st",), 3, 0.65, ("GLOBAL",)),
    SourcePolicy("MarketsMojo", ("marketsmojo.com",), 3, 0.62, ("IN",)),
    SourcePolicy("StockAnalysis", ("stockanalysis.com",), 3, 0.68, ("GLOBAL",)),
    SourcePolicy("MarketWatch", ("marketwatch.com",), 2, 0.82, ("US", "GLOBAL")),
    SourcePolicy("Barron's", ("barrons.com",), 2, 0.88, ("US", "GLOBAL")),
    SourcePolicy("SEC", ("sec.gov",), 1, 1.00, ("US",), True),
    SourcePolicy("NYSE", ("nyse.com",), 1, 1.00, ("US",), True),
    SourcePolicy("NASDAQ", ("nasdaq.com",), 1, 1.00, ("US",), True),
    SourcePolicy("FCA", ("fca.org.uk",), 1, 1.00, ("UK",), True),
    SourcePolicy("LSE", ("londonstockexchange.com",), 1, 1.00, ("UK",), True),
    SourcePolicy("JPX", ("jpx.co.jp",), 1, 1.00, ("JP",), True),
)


def normalize_domain(value: str | None) -> str:
    if not value:
        return ""
    raw = value.strip().lower()
    if "://" in raw:
        raw = urlparse(raw).netloc
    raw = raw.split("@")[-1].split(":")[0]
    return raw.removeprefix("www.")


def region_for_symbol(symbol: str) -> str:
    symbol = symbol.upper()
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return "IN"
    if symbol.endswith((".L", ".LON")):
        return "UK"
    if symbol.endswith((".T", ".JP")):
        return "JP"
    return "US" if "." not in symbol else "GLOBAL"


def policy_for_source(
    source: str | None, source_url: str | None = None
) -> SourcePolicy | None:
    domain = normalize_domain(source_url)
    source_name = (source or "").strip().lower()
    best: SourcePolicy | None = None
    if domain not in {"", "news.google.com", "google.com"}:
        for policy in SOURCE_POLICIES:
            for candidate in policy.domains:
                if (
                    (domain == candidate or domain.endswith("." + candidate))
                    and (best is None or policy.base_quality > best.base_quality)
                ):
                    best = policy
        if best is not None:
            return best

    for policy in SOURCE_POLICIES:
        if source_name == policy.name.lower():
            return policy
    return None


_PRIMARY_SOURCE_NAMES = {
    "nse",
    "nse india",
    "nsearchives",
    "bse",
    "bse india",
    "sebi",
    "rbi",
    "crisil",
    "company ir",
    "investor relations",
    "company filing",
    "exchange filing",
    "sec",
    "nyse",
    "nasdaq",
    "fca",
    "london stock exchange",
    "jpx",
}


def _source_name_is_primary(source: str | None) -> bool:
    normalized = normalize_domain(source).replace("-", " ").replace("_", " ")
    return normalized in _PRIMARY_SOURCE_NAMES or any(
        token in normalized for token in ("investor relations", "company filing")
    )


def source_quality(source: str | None, source_url: str | None, region: str) -> float:
    policy = policy_for_source(source, source_url)
    if policy is None:
        return 0.95 if _source_name_is_primary(source) else 0.50
    local_bonus = 0.05 if region in policy.regions and region != "GLOBAL" else 0.0
    primary_bonus = 0.03 if policy.primary and region in policy.regions else 0.0
    return min(1.0, policy.base_quality + local_bonus + primary_bonus)


def source_tier(source: str | None, source_url: str | None) -> int:
    policy = policy_for_source(source, source_url)
    return policy.tier if policy else (1 if _source_name_is_primary(source) else 3)


def is_primary(source: str | None, source_url: str | None) -> bool:
    policy = policy_for_source(source, source_url)
    return bool((policy and policy.primary) or _source_name_is_primary(source))



def canonical_source(source: str | None, source_url: str | None = None) -> str:
    """Return the normalized publisher identity, not a discovery host."""
    policy = policy_for_source(source, source_url)
    if policy:
        return policy.name
    raw = (source or "").strip()
    domain = normalize_domain(source_url)
    if domain and domain not in {"news.google.com", "google.com"}:
        return domain
    return raw or "Unknown source"


def canonical_domain(source_url: str | None) -> str:
    """Return the normalized publisher domain from the actual source URL."""
    domain = normalize_domain(source_url)
    if domain in {"news.google.com", "google.com"}:
        return ""
    return domain

def preferred_domains(region: str) -> list[str]:
    """Return high-value domains for Google News domain-restricted searches."""
    region = region.upper()
    if region == "IN":
        return [
            "nseindia.com",
            "bseindia.com",
            "sebi.gov.in",
            "crisil.com",
            "moneycontrol.com",
            "economictimes.indiatimes.com",
            "business-standard.com",
            "livemint.com",
            "financialexpress.com",
            "cnbctv18.com",
            "reuters.com",
            "bloomberg.com",
            "finance.yahoo.com",
        ]
    if region == "US":
        return [
            "sec.gov",
            "nyse.com",
            "nasdaq.com",
            "reuters.com",
            "bloomberg.com",
            "wsj.com",
            "cnbc.com",
            "finance.yahoo.com",
            "marketwatch.com",
        ]
    if region == "UK":
        return ["reuters.com", "ft.com", "londonstockexchange.com"]
    if region == "JP":
        return ["reuters.com", "bloomberg.com", "jpx.co.jp"]
    return [
        "reuters.com",
        "bloomberg.com",
        "ft.com",
        "wsj.com",
        "cnbc.com",
        "finance.yahoo.com",
    ]

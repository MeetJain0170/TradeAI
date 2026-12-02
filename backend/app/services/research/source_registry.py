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
    category: str = "secondary_reporting"


SOURCE_POLICIES: tuple[SourcePolicy, ...] = (
    # Tier 0 is an official regulator or exchange. Tier 1 is a primary
    # company/ratings source, Tier 2 established journalism, Tier 3 secondary
    # financial publishing and Tier 4 discovery/unknown material.
    SourcePolicy("NSE", ("nseindia.com",), 0, 1.00, ("IN",), True, "primary"),
    SourcePolicy("BSE", ("bseindia.com",), 0, 1.00, ("IN",), True, "primary"),
    SourcePolicy("SEBI", ("sebi.gov.in",), 0, 1.00, ("IN",), True, "primary"),
    SourcePolicy("RBI", ("rbi.org.in",), 0, 1.00, ("IN",), True, "primary"),
    SourcePolicy("CRISIL", ("crisil.com",), 1, 0.98, ("IN", "GLOBAL"), True, "primary"),
    SourcePolicy(
        "Company IR", (), 1, 0.98, ("IN", "US", "UK", "EU", "JP", "GLOBAL"), True, "primary"
    ),
    SourcePolicy("Reuters", ("reuters.com",), 2, 0.96, ("GLOBAL",), False, "secondary_reporting"),
    SourcePolicy("Bloomberg", ("bloomberg.com",), 2, 0.96, ("GLOBAL",), False, "secondary_reporting"),
    SourcePolicy("Financial Times", ("ft.com",), 2, 0.94, ("GLOBAL",), False, "secondary_reporting"),
    SourcePolicy("Wall Street Journal", ("wsj.com",), 2, 0.94, ("US", "GLOBAL"), False, "secondary_reporting"),
    SourcePolicy("CNBC", ("cnbc.com", "cnbctv18.com"), 2, 0.90, ("US", "IN", "GLOBAL"), False, "secondary_reporting"),
    SourcePolicy("Yahoo Finance", ("finance.yahoo.com",), 2, 0.86, ("GLOBAL",), False, "aggregator"),
    SourcePolicy("Moneycontrol", ("moneycontrol.com",), 2, 0.88, ("IN",), False, "secondary_reporting"),
    SourcePolicy("Economic Times", ("economictimes.indiatimes.com",), 2, 0.87, ("IN",), False, "secondary_reporting"),
    SourcePolicy("Business Standard", ("business-standard.com",), 2, 0.87, ("IN",), False, "secondary_reporting"),
    SourcePolicy("Mint", ("livemint.com",), 2, 0.85, ("IN",), False, "secondary_reporting"),
    SourcePolicy("Financial Express", ("financialexpress.com",), 2, 0.84, ("IN",), False, "secondary_reporting"),
    SourcePolicy("Screener", ("screener.in",), 3, 0.72, ("IN",), False, "aggregator"),
    SourcePolicy("Simply Wall St", ("simplywall.st",), 3, 0.65, ("GLOBAL",), False, "commentary"),
    SourcePolicy("MarketsMojo", ("marketsmojo.com",), 3, 0.62, ("IN",), False, "commentary"),
    SourcePolicy("StockAnalysis", ("stockanalysis.com",), 3, 0.68, ("GLOBAL",), False, "aggregator"),
    SourcePolicy("MarketWatch", ("marketwatch.com",), 2, 0.82, ("US", "GLOBAL"), False, "secondary_reporting"),
    SourcePolicy("Barron's", ("barrons.com",), 2, 0.88, ("US", "GLOBAL"), False, "commentary"),
    SourcePolicy("Wikipedia", ("wikipedia.org",), 4, 0.45, ("GLOBAL",), False, "reference"),
    SourcePolicy("SEC", ("sec.gov",), 0, 1.00, ("US",), True, "primary"),
    SourcePolicy("NYSE", ("nyse.com",), 0, 1.00, ("US",), True, "primary"),
    SourcePolicy("NASDAQ", ("nasdaq.com",), 0, 1.00, ("US",), True, "primary"),
    SourcePolicy("FCA", ("fca.org.uk",), 0, 1.00, ("UK",), True, "primary"),
    SourcePolicy("LSE", ("londonstockexchange.com",), 0, 1.00, ("UK",), True, "primary"),
    SourcePolicy("JPX", ("jpx.co.jp",), 0, 1.00, ("JP",), True, "primary"),
    SourcePolicy("EDINET", ("disclosure2.edinet-fsa.go.jp",), 0, 1.00, ("JP",), True, "primary"),
    SourcePolicy("ESMA", ("esma.europa.eu",), 0, 1.00, ("EU",), True, "primary"),
    SourcePolicy("Euronext", ("euronext.com",), 0, 1.00, ("EU",), True, "primary"),
    SourcePolicy("BaFin", ("bafin.de",), 0, 1.00, ("EU",), True, "primary"),
    SourcePolicy("SEDAR+", ("sedarplus.ca",), 0, 1.00, ("CA",), True, "primary"),
    SourcePolicy("TSX", ("tsx.com", "tmx.com"), 0, 1.00, ("CA",), True, "primary"),
)

DISCOVERY_DOMAINS = {"news.google.com", "google.com"}

_BROKER_OPINION_TERMS = (
    "target price",
    "price target",
    "brokerage",
    "initiates coverage",
    "maintains buy",
    "maintains sell",
    "jefferies",
    "morgan stanley",
    "goldman sachs",
    "motilal oswal",
    "icici direct",
    "kotak securities",
    "jpmorgan",
    "citigroup",
)


def normalize_domain(value: str | None) -> str:
    if not value:
        return ""
    raw = value.strip().lower()
    if "://" in raw:
        raw = urlparse(raw).netloc
    raw = raw.split("@")[-1].split(":")[0]
    return raw.removeprefix("www.")


def is_discovery_url(value: str | None) -> bool:
    """Return whether a URL is an aggregator/discovery link, not a publisher URL."""

    domain = normalize_domain(value)
    return domain in DISCOVERY_DOMAINS or domain.endswith(".google.com")


def canonical_url(
    *,
    source_url: str | None = None,
    supplied_canonical_url: str | None = None,
) -> str | None:
    """Choose only a publisher URL suitable for a user-facing citation."""

    candidate = supplied_canonical_url or source_url
    if not candidate or is_discovery_url(candidate):
        return None
    return candidate


def region_for_symbol(symbol: str) -> str:
    symbol = symbol.upper()
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return "IN"
    if symbol.endswith((".L", ".LON")):
        return "UK"
    if symbol.endswith((".T", ".JP")):
        return "JP"
    if symbol.endswith((".AS", ".DE", ".PA", ".MI", ".MC", ".SW", ".BR", ".HE", ".ST")):
        return "EU"
    if symbol.endswith((".TO", ".V")):
        return "CA"
    if symbol.endswith(".HK"):
        return "HK"
    if symbol.endswith(".AX"):
        return "AU"
    return "US" if "." not in symbol else "GLOBAL"


def policy_for_source(
    source: str | None, source_url: str | None = None
) -> SourcePolicy | None:
    domain = normalize_domain(source_url)
    source_name = (source or "").strip().lower()
    best: SourcePolicy | None = None
    if domain and not is_discovery_url(source_url):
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


def source_category(
    source: str | None,
    source_url: str | None = None,
    *,
    title: str = "",
    content: str = "",
) -> str:
    """Classify source into primary/secondary/analyst_opinion/commentary/aggregator/reference."""
    policy = policy_for_source(source, source_url)
    if policy and policy.primary:
        return "primary"
    if _source_name_is_primary(source):
        return "primary"
    lowered = f"{title} {content[:600]}".lower()
    if any(term in lowered for term in _BROKER_OPINION_TERMS):
        return "analyst_opinion"
    if is_discovery_url(source_url):
        return "aggregator"
    if policy:
        return policy.category
    return "secondary_reporting"


def source_quality(source: str | None, source_url: str | None, region: str) -> float:
    policy = policy_for_source(source, source_url)
    if policy is None:
        return 0.70 if _source_name_is_primary(source) else 0.40
    local_bonus = 0.05 if region in policy.regions and region != "GLOBAL" else 0.0
    primary_bonus = 0.03 if policy.primary and region in policy.regions else 0.0
    return min(1.0, policy.base_quality + local_bonus + primary_bonus)


def source_tier(source: str | None, source_url: str | None) -> int:
    policy = policy_for_source(source, source_url)
    return policy.tier if policy else (1 if _source_name_is_primary(source) else 4)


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
    if domain and not is_discovery_url(source_url):
        return domain
    return raw or "Unknown source"


def canonical_domain(source_url: str | None) -> str:
    """Return the normalized publisher domain from the actual source URL."""
    domain = normalize_domain(source_url)
    if is_discovery_url(source_url):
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

"""Deterministic company/entity resolution and contamination-resistant relevance checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

_DIRECTORY_TITLE_PATTERNS = (
    re.compile(r"\blist of companies\b", re.IGNORECASE),
    re.compile(r"\bcompanies listed on\b", re.IGNORECASE),
    re.compile(r"\bdirectory of\b", re.IGNORECASE),
    re.compile(r"\bindex constituents\b", re.IGNORECASE),
    re.compile(r"\bconstituents of\b", re.IGNORECASE),
    re.compile(r"\bmarket cap list\b", re.IGNORECASE),
    re.compile(r"\bstock screener\b", re.IGNORECASE),
)

_COMPANY_SUFFIX_PATTERN = re.compile(
    r"\b[A-Z][A-Za-z0-9&.\- ]{2,40}\b(?:Limited|Ltd\.?|Inc\.?|Corp\.?|Corporation|PLC|LLP)\b"
)

_FINANCIAL_DECISION_TERMS = (
    "earnings",
    "revenue",
    "profit",
    "margin",
    "ebitda",
    "quarter",
    "q1",
    "q2",
    "q3",
    "q4",
    "fy",
    "guidance",
    "cash flow",
    "debt",
    "shareholding",
    "promoter",
    "dividend",
    "capex",
    "filing",
    "exchange",
    "valuation",
    "stock",
    "shares",
    "investor",
)

_NON_FINANCIAL_PRODUCT_TERMS = (
    "physx",
    "game ready driver",
    "geforce driver",
    "patch notes",
    "download driver",
    "release notes",
    "sdk download",
    "graphics driver",
)


@dataclass(frozen=True)
class CompanyIdentity:
    canonical_name: str
    ticker: str
    canonical_id: str
    nse: str | None = None
    bse: str | None = None
    isin: str | None = None
    aliases: tuple[str, ...] = ()
    domain: str | None = None
    entity_anchors: tuple[str, ...] = ()
    region: str = "GLOBAL"
    country: str | None = None
    exchange: str | None = None
    subsidiaries: tuple[str, ...] = ()

    @property
    def anchors(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                (
                    self.canonical_name,
                    self.ticker,
                    self.nse or "",
                    self.bse or "",
                    self.isin or "",
                    *self.aliases,
                    *self.entity_anchors,
                )
            )
        )


@dataclass(frozen=True)
class EntityRelevance:
    score: float
    exact_ticker_match: bool
    exact_company_match: bool
    isin_match: bool
    alias_match: bool
    domain_match: bool
    pipeline_entity_match: bool
    negative_entity_match: bool
    rejection_reason: str | None = None
    is_directory_or_list: bool = False
    document_category: str = "unrelated"
    mention_count: int = 0
    entity_confidence: float = 0.0
    ambiguity_detected: bool = False


_NVIDIA_IDENTITY = CompanyIdentity(
    canonical_name="NVIDIA Corporation",
    ticker="NVDA",
    canonical_id="nvidia_corporation",
    nse="NVDA",
    aliases=(
        "NVDA",
        "NVIDIA",
        "NVIDIA Corporation",
        "Nvidia Corp",
    ),
    domain="nvidia.com",
    region="US",
    country="US",
    exchange="NASDAQ",
    entity_anchors=(
        "Blackwell",
        "CUDA",
        "Data Center",
        "H100",
        "H200",
        "B200",
        "Hopper",
    ),
)

_NVIDIA_NS_COMPAT = CompanyIdentity(
    canonical_name="NVIDIA Corporation",
    ticker="NVDA.NS",
    canonical_id="nvidia_corporation",
    nse="NVDA",
    aliases=(
        "NVDA",
        "NVIDIA",
        "NVIDIA Corporation",
        "Nvidia Corp",
    ),
    domain="nvidia.com",
    region="US",
    country="US",
    exchange="NASDAQ",
    entity_anchors=(
        "Blackwell",
        "CUDA",
        "Data Center",
        "H100",
        "H200",
        "B200",
        "Hopper",
    ),
)


KNOWN_IDENTITIES: dict[str, CompanyIdentity] = {
    "RELIANCE.NS": CompanyIdentity(
        canonical_name="Reliance Industries Limited",
        ticker="RELIANCE.NS",
        canonical_id="reliance_industries",
        nse="RELIANCE",
        bse="500325",
        isin="INE002A01018",
        aliases=(
            "RELIANCE",
            "RIL",
            "Reliance Industries",
            "Reliance Industries Limited",
        ),
        domain="ril.com",
        region="IN",
        country="IN",
        exchange="NSE",
        entity_anchors=(
            "Jio",
            "Reliance Retail",
            "Reliance Industries",
        ),
    ),
    "NVDA": _NVIDIA_IDENTITY,
    "NVDA.NS": _NVIDIA_NS_COMPAT,
    "RTNPOWER.NS": CompanyIdentity(
        canonical_name="RattanIndia Power Limited",
        ticker="RTNPOWER.NS",
        canonical_id="rattanindia_power",
        nse="RTNPOWER",
        bse="533122",
        isin="INE399K01017",
        aliases=(
            "RTNPOWER",
            "RattanIndia Power",
            "RattanIndia Power Limited",
            "RattanIndia Power Ltd",
        ),
        domain="rattanindiapower.com",
        region="IN",
        country="IN",
        exchange="NSE",
        entity_anchors=(
            "Amravati Thermal Power",
            "Nashik Thermal Power",
            "RattanIndia Power",
        ),
    ),
    "SPARC.NS": CompanyIdentity(
        canonical_name="Sun Pharma Advanced Research Company Limited",
        ticker="SPARC.NS",
        canonical_id="sun_pharma_advanced_research_company",
        nse="SPARC",
        bse="532872",
        isin="INE232I01014",
        aliases=(
            "SPARC",
            "Sun Pharma Advanced Research",
            "Sun Pharma Advanced Research Company",
            "SUN PHARMA ADV. RES. CO. LTD",
        ),
        region="IN",
        country="IN",
        exchange="NSE",
        entity_anchors=(
            "PDP-716",
            "SDN-037",
            "Vodobatinib",
            "Vibozilimod",
            "SCD-153",
            "SCO-155",
            "SBO-154",
            "SPARC121",
        ),
    ),
    "HDFCBANK.NS": CompanyIdentity(
        canonical_name="HDFC Bank Limited",
        ticker="HDFCBANK.NS",
        canonical_id="hdfc_bank",
        nse="HDFCBANK",
        bse="500180",
        isin="INE040A01034",
        aliases=("HDFCBANK", "HDFC Bank", "HDFC Bank Limited", "HDFC Bank Ltd"),
        domain="hdfcbank.com",
        region="IN",
        country="IN",
        exchange="NSE",
        entity_anchors=("HDFC Bank", "HDB Financial Services"),
    ),
    "INFY.NS": CompanyIdentity(
        canonical_name="Infosys Limited",
        ticker="INFY.NS",
        canonical_id="infosys",
        nse="INFY",
        bse="500209",
        isin="INE009A01021",
        aliases=("INFY", "Infosys", "Infosys Limited", "Infosys Ltd"),
        domain="infosys.com",
        region="IN",
        country="IN",
        exchange="NSE",
        entity_anchors=("Infosys", "Infosys Topaz", "Project Maximus"),
    ),
    "TCS.NS": CompanyIdentity(
        canonical_name="Tata Consultancy Services Limited",
        ticker="TCS.NS",
        canonical_id="tata_consultancy_services",
        nse="TCS",
        bse="532540",
        isin="INE467B01029",
        aliases=(
            "TCS",
            "Tata Consultancy Services",
            "Tata Consultancy Services Limited",
        ),
        domain="tcs.com",
        region="IN",
        country="IN",
        exchange="NSE",
        entity_anchors=("TCS", "Tata Consultancy Services"),
    ),
    "AAPL": CompanyIdentity(
        canonical_name="Apple Inc.",
        ticker="AAPL",
        canonical_id="apple_inc",
        aliases=("AAPL", "Apple", "Apple Inc", "Apple Inc."),
        domain="apple.com",
        region="US",
        country="US",
        exchange="NASDAQ",
        entity_anchors=("Apple", "iPhone", "App Store", "Apple Intelligence"),
    ),
    "TSLA": CompanyIdentity(
        canonical_name="Tesla, Inc.",
        ticker="TSLA",
        canonical_id="tesla_inc",
        aliases=("TSLA", "Tesla", "Tesla Inc", "Tesla, Inc."),
        domain="tesla.com",
        region="US",
        country="US",
        exchange="NASDAQ",
        entity_anchors=("Tesla", "Megapack", "Megafactory", "Full Self-Driving"),
    ),
    "MSFT": CompanyIdentity(
        canonical_name="Microsoft Corporation",
        ticker="MSFT",
        canonical_id="microsoft_corporation",
        aliases=("MSFT", "Microsoft", "Microsoft Corporation"),
        domain="microsoft.com",
        region="US",
        country="US",
        exchange="NASDAQ",
        entity_anchors=("Microsoft", "Azure", "Copilot"),
    ),
}


def normalize_symbol(symbol: str) -> str:
    value = symbol.strip().upper()
    if value in KNOWN_IDENTITIES:
        return value
    if "." not in value and f"{value}.NS" in KNOWN_IDENTITIES:
        return f"{value}.NS"
    return value


def _normalize_text(value: str) -> str:
    value = value.lower().replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _canonical_id(value: str) -> str:
    normalised = _normalize_text(value)
    return normalised.replace(" ", "_") or "unknown_company"


def resolve_company(
    symbol: str,
    company: str | None = None,
) -> CompanyIdentity:
    normalized_symbol = normalize_symbol(symbol)
    known = KNOWN_IDENTITIES.get(normalized_symbol)
    if known:
        return known

    display_name = (
        company or normalized_symbol.removesuffix(".NS").removesuffix(".BO")
    ).strip()
    nse = normalized_symbol.split(".")[0]
    alias_list: list[str] = [nse, display_name]
    if company:
        stripped = re.sub(
            r"\b(?:Limited|Ltd\.?|Inc\.?|Corp\.?|Corporation|N\.V\.?|S\.A\.?|SE|PLC|AG|LLP|Co\.?)\b\.?",
            "",
            display_name,
            flags=re.IGNORECASE,
        )
        stripped = re.sub(r"^The\s+", "", stripped, flags=re.IGNORECASE)
        stripped = " ".join(stripped.replace(",", " ").split()).strip(" .-&")
        if stripped and len(stripped) >= 3:
            alias_list.append(stripped)
            # Also add a tighter brand anchor (e.g. "ASML Holding" -> "ASML", "Toyota Motor" -> "Toyota")
            no_holding = re.sub(
                r"\b(?:Holdings?|Group|Industries|Enterprises|Services|Technologies|Systems|International)\b",
                "",
                stripped,
                flags=re.IGNORECASE,
            )
            no_holding = " ".join(no_holding.split()).strip(" .-&")
            if no_holding and len(no_holding) >= 4 and no_holding.lower() not in _COMMON_WORD_ALIASES:
                alias_list.append(no_holding)
    aliases = tuple(dict.fromkeys(a for a in alias_list if a))

    if normalized_symbol.endswith(".NS") or normalized_symbol.endswith(".BO"):
        region = "IN"
        country = "IN"
        exchange = "NSE" if normalized_symbol.endswith(".NS") else "BSE"
    elif normalized_symbol.endswith((".L", ".LON")):
        region, country, exchange = "UK", "GB", "LSE"
    elif normalized_symbol.endswith((".T", ".JP")):
        region, country, exchange = "JP", "JP", "JPX"
    elif normalized_symbol.endswith((".AS", ".DE", ".PA", ".MI", ".MC", ".SW", ".BR", ".HE", ".ST")):
        region, country, exchange = "EU", "EU", "EURONEXT/XETRA"
    elif normalized_symbol.endswith((".TO", ".V")):
        region, country, exchange = "CA", "CA", "TSX"
    elif normalized_symbol.endswith(".HK"):
        region, country, exchange = "HK", "HK", "HKEX"
    elif normalized_symbol.endswith(".AX"):
        region, country, exchange = "AU", "AU", "ASX"
    elif "." not in normalized_symbol:
        region, country, exchange = "US", "US", "NASDAQ/NYSE"
    else:
        region, country, exchange = "GLOBAL", None, None
    return CompanyIdentity(
        canonical_name=display_name,
        ticker=normalized_symbol,
        canonical_id=_canonical_id(display_name),
        nse=nse,
        aliases=aliases,
        region=region,
        country=country,
        exchange=exchange,
    )


_COMMON_WORD_ALIASES = frozenset(
    {
        "reliance",
        "apple",
        "power",
        "sun",
        "titan",
        "idea",
        "meta",
        "target",
        "block",
        "square",
        "visa",
        "ford",
        "shell",
        "coal",
        "gas",
        "oil",
        "bank",
    }
)


def _contains_anchor(text: str, anchor: str) -> bool:
    raw_anchor = (anchor or "").strip()
    normalized_anchor = _normalize_text(raw_anchor)
    if not normalized_anchor:
        return False

    # Single-word common English words (e.g. "reliance", "apple", "power") or
    # short 2-4 char uppercase tickers (e.g. "RIL", "TCS", "NVDA", "AAPL") must
    # match case-sensitively as whole words so phrases like "reduce reliance on
    # collateral" never false-match Reliance Industries. Distinct brand names
    # >= 5 chars (e.g. "NVIDIA", "Tesla", "Infosys") match case-insensitively.
    is_single_word = " " not in normalized_anchor
    if is_single_word and (
        normalized_anchor in _COMMON_WORD_ALIASES
        or (raw_anchor.isupper() and len(raw_anchor) <= 4)
    ):
        return bool(re.search(rf"\b{re.escape(raw_anchor)}\b", text or ""))

    normalized_text = _normalize_text(text)
    if len(normalized_anchor) <= 4:
        return bool(re.search(rf"\b{re.escape(normalized_anchor)}\b", normalized_text))
    if is_single_word:
        return bool(re.search(rf"\b{re.escape(normalized_anchor)}\b", normalized_text))
    return normalized_anchor in normalized_text


def _count_mentions(text: str, identity: CompanyIdentity) -> int:
    normalized = _normalize_text(text)
    candidates = [
        _normalize_text(anchor)
        for anchor in (
            identity.canonical_name,
            identity.nse or "",
            *identity.aliases,
        )
        if anchor and len(_normalize_text(anchor)) >= 3
    ]
    total = 0
    for anchor in dict.fromkeys(candidates):
        if len(anchor) <= 4:
            total += len(re.findall(rf"\b{re.escape(anchor)}\b", normalized))
        else:
            total += len(re.findall(re.escape(anchor), normalized))
    return total


def is_multi_entity_directory(
    *,
    title: str,
    content: str,
    identity: CompanyIdentity,
) -> bool:
    """Detect generic stock directories or multi-company index listings.

    Prevents large index/directory documents (such as ``List of companies listed
    on the National Stock Exchange of India``) from passing as company-specific
    evidence merely because the target ticker appears inside a table.
    """
    if any(pattern.search(title or "") for pattern in _DIRECTORY_TITLE_PATTERNS):
        return True

    sample = content[:30_000]
    distinct_companies = {
        match.group(0).strip().lower()
        for match in _COMPANY_SUFFIX_PATTERN.finditer(sample)
    }
    mentions = _count_mentions(f"{title} {content[:20_000]}", identity)
    title_has_target = _contains_anchor(title, identity.canonical_name) or any(
        _contains_anchor(title, alias) for alias in identity.aliases if len(alias) >= 3
    )

    if len(distinct_companies) >= 12 and not title_has_target:
        return True
    if len(content) > 15_000 and len(distinct_companies) >= 8 and mentions <= 3:
        return True
    return len(distinct_companies) >= 20 and mentions <= 5


def classify_document_category(
    *,
    title: str,
    content: str,
    document_type: str = "",
    source: str = "",
    identity: CompanyIdentity | None = None,
    is_directory: bool = False,
) -> str:
    """Classify a document into one of the seven architecture categories."""
    if is_directory:
        return "entity_discovery"

    doc_type = (document_type or "").upper()
    lowered = f"{title} {content[:2500]}".lower()
    src = (source or "").lower()

    if doc_type in {"FILING", "FUNDAMENTAL"}:
        return "company_financial"
    if doc_type == "COMPANY_PROFILE" or "wikipedia" in src:
        return "company_profile"
    if any(term in lowered for term in _NON_FINANCIAL_PRODUCT_TERMS) and not any(
        term in lowered for term in _FINANCIAL_DECISION_TERMS
    ):
        return "unrelated"
    if doc_type in {"NEWS", "EVENT"}:
        if identity and _count_mentions(f"{title} {content[:3000]}", identity) > 0:
            return "news_event"
        return "general_market"
    if any(term in lowered for term in ("industry", "sector outlook", "peer comparison")):
        return "industry_research"
    if any(term in lowered for term in _FINANCIAL_DECISION_TERMS):
        return "company_financial"
    return "general_market"


def entity_relevance(
    identity: CompanyIdentity,
    *,
    content: str,
    title: str = "",
    symbol: str | None = None,
    company: str | None = None,
    source: str = "",
    source_url: str | None = None,
    document_type: str = "",
) -> EntityRelevance:
    text = " ".join(filter(None, (title, content)))
    metadata_text = " ".join(filter(None, (company or "", symbol or "")))

    directory_detected = is_multi_entity_directory(
        title=title,
        content=content,
        identity=identity,
    )
    category = classify_document_category(
        title=title,
        content=content,
        document_type=document_type,
        source=source,
        identity=identity,
        is_directory=directory_detected,
    )

    if directory_detected:
        return EntityRelevance(
            score=0.0,
            exact_ticker_match=False,
            exact_company_match=False,
            isin_match=False,
            alias_match=False,
            domain_match=False,
            pipeline_entity_match=False,
            negative_entity_match=False,
            rejection_reason="directory_or_multi_entity_list",
            is_directory_or_list=True,
            document_category="entity_discovery",
            mention_count=_count_mentions(text, identity),
            entity_confidence=0.0,
            ambiguity_detected=True,
        )

    # Caller-provided symbol/company metadata can be stale or incorrectly
    # stamped onto an unrelated article. Textual identity is therefore the
    # primary safety boundary; metadata alone cannot admit evidence.
    exact_ticker_text = _contains_anchor(text, identity.ticker)
    exact_nse_text = bool(identity.nse and _contains_anchor(text, identity.nse))
    exact_bse_text = bool(identity.bse and _contains_anchor(text, identity.bse))
    exact_isin_text = bool(identity.isin and _contains_anchor(text, identity.isin))
    exact_company = _contains_anchor(text, identity.canonical_name)
    alias_match = any(_contains_anchor(text, alias) for alias in identity.aliases)
    pipeline_match = any(
        _contains_anchor(text, anchor)
        for anchor in identity.entity_anchors
    )

    metadata_id_match = bool(
        symbol and normalize_symbol(symbol) == identity.ticker
    ) or bool(company and _contains_anchor(metadata_text, identity.canonical_name))

    domain_match = False
    if identity.domain and source_url:
        try:
            domain = urlparse(source_url).netloc.lower()
            domain_match = identity.domain.lower() in domain
        except ValueError:
            domain_match = False

    mentions = _count_mentions(text, identity)
    title_or_lead = f"{title} {content[:600]}"
    title_or_lead_match = (
        _contains_anchor(title_or_lead, identity.canonical_name)
        or _contains_anchor(title_or_lead, identity.ticker)
        or bool(identity.nse and _contains_anchor(title_or_lead, identity.nse))
        or any(_contains_anchor(title_or_lead, alias) for alias in identity.aliases)
    )

    # Reject technical/product release notes (e.g. Nvidia PhysX SDK/driver notes)
    # when they have zero financial/business context for investment research.
    lowered = text.lower()
    is_non_financial_product_doc = (
        any(term in lowered for term in _NON_FINANCIAL_PRODUCT_TERMS)
        and not any(term in lowered for term in _FINANCIAL_DECISION_TERMS)
    )
    if is_non_financial_product_doc:
        return EntityRelevance(
            score=0.15,
            exact_ticker_match=exact_ticker_text,
            exact_company_match=exact_company,
            isin_match=exact_isin_text,
            alias_match=alias_match,
            domain_match=domain_match,
            pipeline_entity_match=pipeline_match,
            negative_entity_match=False,
            rejection_reason="non_financial_product_document",
            is_directory_or_list=False,
            document_category="unrelated",
            mention_count=mentions,
            entity_confidence=0.15,
            ambiguity_detected=False,
        )

    # Incidental footer/trailing mention check: long document where target is absent
    # from title & lead and only appears once in the tail.
    incidental_only = (
        len(content) > 2_500
        and not title_or_lead_match
        and not exact_isin_text
        and not exact_bse_text
        and mentions <= 1
    )

    normalized_combined = _normalize_text(text)
    negative_entities = {"toyota motor corporation", "toyota"}
    negative_match = any(
        _contains_anchor(normalized_combined, negative)
        for negative in negative_entities
    ) and not (
        exact_ticker_text
        or exact_nse_text
        or exact_bse_text
        or exact_isin_text
        or exact_company
        or alias_match
        or pipeline_match
    )

    ambiguity_detected = False
    if negative_match:
        score = 0.0
        reason: str | None = "entity_mismatch"
    elif incidental_only:
        score = 0.25
        reason = "incidental_mention_only"
        ambiguity_detected = True
    elif exact_isin_text or exact_bse_text:
        score = 1.0
        reason = None
    elif exact_ticker_text or exact_nse_text:
        score = 0.98
        reason = None
    elif exact_company:
        score = 0.96
        reason = None
    elif alias_match:
        score = 0.92
        reason = None
    elif pipeline_match:
        score = 0.82
        reason = None
    elif metadata_id_match and domain_match:
        score = 0.80
        reason = None
    else:
        score = 0.0
        reason = "missing_entity_anchor"

    return EntityRelevance(
        score=score,
        exact_ticker_match=exact_ticker_text,
        exact_company_match=exact_company,
        isin_match=exact_isin_text,
        alias_match=alias_match,
        domain_match=domain_match,
        pipeline_entity_match=pipeline_match,
        negative_entity_match=negative_match,
        rejection_reason=reason,
        is_directory_or_list=False,
        document_category=category,
        mention_count=mentions,
        entity_confidence=score,
        ambiguity_detected=ambiguity_detected,
    )


def enrich_evidence_metadata(
    evidence: object,
    identity: CompanyIdentity,
) -> EntityRelevance:
    """Score an Evidence-like object and return the inspectable result."""
    metadata = getattr(evidence, "metadata", {})
    doc_type = getattr(evidence, "document_type", "")
    doc_type_str = getattr(doc_type, "value", str(doc_type or ""))
    relevance = entity_relevance(
        identity,
        content=str(getattr(evidence, "content", "")),
        title=str(getattr(evidence, "title", "")),
        symbol=getattr(evidence, "symbol", None) or metadata.get("symbol"),
        company=metadata.get("company"),
        source=str(getattr(evidence, "source", "")),
        source_url=getattr(evidence, "source_url", None),
        document_type=doc_type_str,
    )
    metadata.update(
        {
            "entity_relevance_score": relevance.score,
            "entity_confidence": relevance.entity_confidence,
            "document_category": relevance.document_category,
            "is_directory_or_list": relevance.is_directory_or_list,
            "ambiguity_detected": relevance.ambiguity_detected,
            "entity_relevance": {
                "exact_ticker_match": relevance.exact_ticker_match,
                "exact_company_match": relevance.exact_company_match,
                "isin_match": relevance.isin_match,
                "alias_match": relevance.alias_match,
                "domain_match": relevance.domain_match,
                "pipeline_entity_match": relevance.pipeline_entity_match,
                "negative_entity_match": relevance.negative_entity_match,
            },
            "entity_rejection_reason": relevance.rejection_reason,
            "canonical_company": identity.canonical_name,
            "canonical_company_id": identity.canonical_id,
            "canonical_ticker": identity.ticker,
        }
    )
    return relevance

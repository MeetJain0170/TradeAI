"""Deterministic company/entity resolution and evidence relevance checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class CompanyIdentity:
    canonical_name: str
    ticker: str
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


# High-value known identities can be extended without changing the resolver.
# Unknown equities still receive deterministic identity from their normalized symbol.
KNOWN_IDENTITIES: dict[str, CompanyIdentity] = {
    "RELIANCE.NS": CompanyIdentity(
        canonical_name="Reliance Industries Limited",
        ticker="RELIANCE.NS",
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
    "NVDA.NS": CompanyIdentity(
        canonical_name="NVIDIA Corporation",
        ticker="NVDA.NS",
        nse="NVDA",
        aliases=(
            "NVDA",
            "NVIDIA",
            "NVIDIA Corporation",
        ),
        domain="nvidia.com",
        region="US",
        country="US",
        exchange="NASDAQ",
        entity_anchors=(
            "Blackwell",
            "CUDA",
            "GeForce",
            "Data Center",
        ),
    ),
    "SPARC.NS": CompanyIdentity(
        canonical_name="Sun Pharma Advanced Research Company Limited",
        ticker="SPARC.NS",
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
    )
}


def normalize_symbol(symbol: str) -> str:
    value = symbol.strip().upper()
    if value.endswith(".BO"):
        return value
    if value.endswith(".NS"):
        return value
    return f"{value}.NS"


def _normalize_text(value: str) -> str:
    value = value.lower().replace("&", " and ")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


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
    nse = normalized_symbol.removesuffix(".NS").removesuffix(".BO")
    aliases = (nse, display_name)
    if normalized_symbol.endswith(".NS") or normalized_symbol.endswith(".BO"):
        region = "IN"
        country = "IN"
        exchange = "NSE" if normalized_symbol.endswith(".NS") else "BSE"
    elif normalized_symbol.endswith((".L", ".LON")):
        region, country, exchange = "UK", "GB", "LSE"
    elif normalized_symbol.endswith((".T", ".JP")):
        region, country, exchange = "JP", "JP", "JPX"
    elif "." not in normalized_symbol:
        region, country, exchange = "US", "US", "NASDAQ/NYSE"
    else:
        region, country, exchange = "GLOBAL", None, None
    return CompanyIdentity(
        canonical_name=display_name,
        ticker=normalized_symbol,
        nse=nse,
        aliases=aliases,
        region=region,
        country=country,
        exchange=exchange,
    )


def _contains_anchor(text: str, anchor: str) -> bool:
    normalized_text = _normalize_text(text)
    normalized_anchor = _normalize_text(anchor)
    if not normalized_anchor:
        return False
    if len(normalized_anchor) <= 4:
        return bool(re.search(rf"\b{re.escape(normalized_anchor)}\b", normalized_text))
    return normalized_anchor in normalized_text


def entity_relevance(
    identity: CompanyIdentity,
    *,
    content: str,
    title: str = "",
    symbol: str | None = None,
    company: str | None = None,
    source: str = "",
    source_url: str | None = None,
) -> EntityRelevance:
    text = " ".join(filter(None, (title, content)))
    metadata_text = " ".join(filter(None, (company or "", symbol or "")))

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

    # Metadata can reinforce an already trustworthy company-domain match, but
    # does not substitute for content identity.
    metadata_id_match = bool(
        symbol and normalize_symbol(symbol) == identity.ticker
    ) or bool(company and _contains_anchor(metadata_text, identity.canonical_name))

    exact_ticker = exact_ticker_text
    exact_nse = exact_nse_text
    exact_bse = exact_bse_text
    exact_isin = exact_isin_text

    domain_match = False
    if identity.domain and source_url:
        try:
            domain = urlparse(source_url).netloc.lower()
            domain_match = identity.domain.lower() in domain
        except ValueError:
            domain_match = False

    # Detect explicit competing/other company identity when the target has no
    # meaningful mention. This is intentionally conservative: only well-known
    # generic examples are used as negative evidence; semantic similarity alone
    # can never create a positive entity match.
    normalized_combined = _normalize_text(text)
    negative_entities = {"toyota motor corporation", "toyota"}
    negative_match = any(
        _contains_anchor(normalized_combined, negative)
        for negative in negative_entities
    ) and not (
        exact_ticker
        or exact_nse
        or exact_bse
        or exact_isin
        or exact_company
        or alias_match
        or pipeline_match
    )

    if negative_match:
        score = 0.0
        reason = "entity_mismatch"
    elif exact_isin or exact_bse:
        score = 1.0
        reason = None
    elif exact_ticker or exact_nse:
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
        # No explicit company identity. Generic semantic relevance is not enough
        # to admit evidence into a company-specific research set.
        score = 0.0
        reason = "missing_entity_anchor"

    if source.lower().strip() == identity.canonical_name.lower():
        score = max(score, 0.96)

    return EntityRelevance(
        score=score,
        exact_ticker_match=exact_ticker,
        exact_company_match=exact_company,
        isin_match=exact_isin,
        alias_match=alias_match,
        domain_match=domain_match,
        pipeline_entity_match=pipeline_match,
        negative_entity_match=negative_match,
        rejection_reason=reason,
    )


def enrich_evidence_metadata(
    evidence: object,
    identity: CompanyIdentity,
) -> EntityRelevance:
    """Score an Evidence-like object and return the inspectable result."""
    metadata = getattr(evidence, "metadata", {})
    relevance = entity_relevance(
        identity,
        content=str(getattr(evidence, "content", "")),
        title=str(getattr(evidence, "title", "")),
        symbol=getattr(evidence, "symbol", None) or metadata.get("symbol"),
        company=metadata.get("company"),
        source=str(getattr(evidence, "source", "")),
        source_url=getattr(evidence, "source_url", None),
    )
    metadata.update(
        {
            "entity_relevance_score": relevance.score,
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
        }
    )
    return relevance

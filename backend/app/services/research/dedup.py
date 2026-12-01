"""Financial-news deduplication, syndication collapse, and event clustering."""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher

from app.domain.schemas.research import NewsArticle
from app.services.research.source_registry import canonical_source, canonical_url

_STOP = {
    "the",
    "a",
    "an",
    "and",
    "of",
    "to",
    "in",
    "on",
    "for",
    "with",
    "is",
    "its",
    "as",
    "by",
    "from",
    "at",
    "after",
    "over",
    "into",
    "says",
}

_WIRE_PREFIXES = (
    "reuters",
    "pti",
    "ani",
    "ians",
    "bloomberg",
    "associated press",
    "afp",
    "dow jones",
)


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _tokens(value: str) -> set[str]:
    return {w for w in _norm(value).split() if w not in _STOP and len(w) > 2}


def _wire_origin(article: NewsArticle) -> str | None:
    lead = f"{article.title} {article.content[:240]}".lower()
    for wire in _WIRE_PREFIXES:
        if re.search(rf"\b{re.escape(wire)}\b", lead):
            return wire
    return None


def _similar(a: NewsArticle, b: NewsArticle) -> float:
    ta = _norm(a.title)
    tb = _norm(b.title)
    title_ratio = SequenceMatcher(None, ta, tb).ratio()
    wa = _tokens(f"{a.title} {a.content[:700]}")
    wb = _tokens(f"{b.title} {b.content[:700]}")
    jaccard = len(wa & wb) / max(1, len(wa | wb))
    return 0.65 * title_ratio + 0.35 * jaccard


def deduplicate(articles: list[NewsArticle]) -> list[NewsArticle]:
    """Remove exact/near duplicate or syndicated reports while tracking independence."""
    ordered = sorted(
        articles,
        key=lambda item: (item.published_at or item.retrieved_at,),
        reverse=True,
    )
    output: list[NewsArticle] = []
    clusters: list[list[NewsArticle]] = []
    seen_exact: set[str] = set()
    seen_urls: set[str] = set()
    seen_source_titles: set[str] = set()

    for article in ordered:
        key = hashlib.sha256(
            f"{_norm(article.title)}|{_norm(article.content)[:1600]}".encode()
        ).hexdigest()
        resolved_url = canonical_url(
            source_url=article.source_url,
            supplied_canonical_url=article.canonical_url,
        )
        url_key = resolved_url.rstrip("/").lower() if resolved_url else ""
        publisher = canonical_source(article.source, resolved_url or article.source_url)
        source_title_key = f"{publisher.lower()}|{_norm(article.title)}"
        if (
            key in seen_exact
            or (url_key and url_key in seen_urls)
            or source_title_key in seen_source_titles
        ):
            continue

        wire_a = _wire_origin(article)
        match_index = None
        for idx, cluster in enumerate(clusters):
            for existing in cluster:
                similarity = _similar(article, existing)
                same_event_type = article.metadata.get(
                    "event_type"
                ) and article.metadata.get("event_type") == existing.metadata.get(
                    "event_type"
                )
                numbers_a = set(re.findall(r"\d[\d,.]*", article.title))
                numbers_b = set(re.findall(r"\d[\d,.]*", existing.title))
                shared_numbers = bool(numbers_a & numbers_b)
                event_terms = {
                    "loan",
                    "pledge",
                    "ndu",
                    "release",
                    "released",
                    "shares",
                    "promoter",
                    "promoters",
                    "facility",
                    "governance",
                }
                terms_a = _tokens(article.title) & event_terms
                terms_b = _tokens(existing.title) & event_terms
                shared_event_terms = terms_a & terms_b
                strong_event_anchor = (
                    same_event_type and shared_numbers and len(shared_event_terms) >= 2
                )
                wire_b = _wire_origin(existing)
                same_wire_syndication = bool(
                    wire_a and wire_b and wire_a == wire_b and similarity >= 0.55
                )
                threshold = 0.60 if strong_event_anchor else 0.78 if wire_a else 0.90
                if strong_event_anchor or same_wire_syndication or similarity >= threshold:
                    match_index = idx
                    break
            if match_index is not None:
                break

        if match_index is None:
            clusters.append([article])
            output.append(article)
        else:
            clusters[match_index].append(article)

        seen_exact.add(key)
        if url_key:
            seen_urls.add(url_key)
        seen_source_titles.add(source_title_key)

    enriched: list[NewsArticle] = []
    for cluster in clusters:
        representative = max(
            cluster,
            key=lambda item: (
                float(item.metadata.get("source_quality", 0.5)),
                item.published_at or item.retrieved_at,
            ),
        )
        cluster_id = hashlib.sha256(
            "|".join(sorted(item.id for item in cluster)).encode()
        ).hexdigest()[:20]
        # Syndicated copies citing the same wire origin count as one independent
        # origin, not N separate confirmations.
        wire_origins = {_wire_origin(item) for item in cluster if _wire_origin(item)}
        publishers = sorted(
            {
                canonical_source(
                    item.source,
                    item.canonical_url or item.source_url,
                )
                for item in cluster
                if item.source
            }
        )
        if wire_origins and len(wire_origins) == 1 and len(cluster) > 1:
            independent_count = 1
            is_syndicated = True
        else:
            independent_count = len(publishers)
            is_syndicated = False
        discovery_urls = sorted(
            {
                item.discovery_url
                for item in cluster
                if item.discovery_url
            }
        )
        updated = representative.model_copy(
            update={
                "metadata": {
                    **representative.metadata,
                    "event_cluster_id": cluster_id,
                    "corroboration_count": independent_count,
                    "independent_source_count": independent_count,
                    "corroborating_sources": publishers,
                    "discovery_urls": discovery_urls,
                    "syndicated_cluster": is_syndicated,
                    "syndicated_wire": next(iter(wire_origins), None)
                    if is_syndicated
                    else None,
                }
            }
        )
        enriched.append(updated)

    return enriched

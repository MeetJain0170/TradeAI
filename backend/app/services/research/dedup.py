"""Financial-news deduplication and underlying-event clustering."""

from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher

from app.domain.schemas.research import NewsArticle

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


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _tokens(value: str) -> set[str]:
    return {w for w in _norm(value).split() if w not in _STOP and len(w) > 2}


def _event_key(article: NewsArticle) -> str:
    """Create a coarse event fingerprint for materially similar reports."""
    title_tokens = _tokens(article.title)
    # Keep company/event terms and a small content sample. This is intentionally
    # conservative; semantic similarity is used only as a second-stage signal.
    content_tokens = _tokens(article.content[:1200])
    material = " ".join(sorted(title_tokens | (content_tokens & title_tokens)))
    date = (
        article.published_at.date().isoformat() if article.published_at else "unknown"
    )
    return hashlib.sha256(f"{material}|{date}".encode()).hexdigest()


def _similar(a: NewsArticle, b: NewsArticle) -> float:
    ta = _norm(a.title)
    tb = _norm(b.title)
    title_ratio = SequenceMatcher(None, ta, tb).ratio()
    wa = _tokens(f"{a.title} {a.content[:700]}")
    wb = _tokens(f"{b.title} {b.content[:700]}")
    jaccard = len(wa & wb) / max(1, len(wa | wb))
    return 0.65 * title_ratio + 0.35 * jaccard


def deduplicate(articles: list[NewsArticle]) -> list[NewsArticle]:
    """Remove exact/near duplicate reports while retaining the best source.

    The function also annotates surviving articles with a deterministic
    ``event_cluster_id`` and ``corroboration_count``. This allows downstream
    scoring to reward independent corroboration without double-counting copies.
    """
    ordered = sorted(
        articles,
        key=lambda item: (item.published_at or item.retrieved_at,),
        reverse=True,
    )
    output: list[NewsArticle] = []
    clusters: list[list[NewsArticle]] = []
    seen_exact: set[str] = set()
    seen_urls: set[str] = set()

    for article in ordered:
        key = hashlib.sha256(
            f"{_norm(article.title)}|{_norm(article.content)[:1600]}".encode()
        ).hexdigest()
        url_key = article.source_url.rstrip("/").lower() if article.source_url else ""
        if key in seen_exact or (url_key and url_key in seen_urls):
            continue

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

                # Different publishers frequently paraphrase the same event. A
                # shared concrete numeric anchor plus multiple event terms is a
                # strong identity signal, so allow lower lexical similarity in
                # that case without treating a number alone as a duplicate.
                strong_event_anchor = (
                    same_event_type and shared_numbers and len(shared_event_terms) >= 2
                )
                threshold = 0.60 if strong_event_anchor else 0.90
                if strong_event_anchor or similarity >= threshold:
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

    enriched: list[NewsArticle] = []
    for cluster in clusters:
        # Prefer the strongest source as the representative. Keep corroborating
        # source names in metadata so the UI/score can expose them.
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
        sources = sorted({item.source for item in cluster if item.source})
        updated = representative.model_copy(
            update={
                "metadata": {
                    **representative.metadata,
                    "event_cluster_id": cluster_id,
                    "corroboration_count": len(cluster),
                    "corroborating_sources": sources,
                }
            }
        )
        enriched.append(updated)

    return enriched

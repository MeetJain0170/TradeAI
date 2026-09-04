from __future__ import annotations

import hashlib
import re

from app.domain.schemas.research import NewsArticle


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def deduplicate(articles: list[NewsArticle]) -> list[NewsArticle]:
    seen: set[str] = set()
    output: list[NewsArticle] = []
    for article in sorted(articles, key=lambda item: item.published_at or item.retrieved_at, reverse=True):
        key = hashlib.sha256(f"{_norm(article.title)}|{_norm(article.content)[:1200]}".encode()).hexdigest()
        url_key = article.source_url.rstrip("/").lower() if article.source_url else ""
        if key in seen or (url_key and url_key in seen):
            continue
        seen.add(key)
        if url_key:
            seen.add(url_key)
        output.append(article)
    return output

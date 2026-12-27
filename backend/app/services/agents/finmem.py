"""Wave 1: FinMem 3-Tier Time-Weighted Agent Memory (Short / Mid / Long Term)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

MemoryTier = Literal["short_term", "mid_term", "long_term"]

# Exponential decay half-lives in days (FinMem layered memory decay)
TIER_HALF_LIFE_DAYS: dict[MemoryTier, float] = {
    "short_term": 5.0,
    "mid_term": 30.0,
    "long_term": 365.0,
}


@dataclass
class MemoryEntry:
    symbol: str
    tier: MemoryTier
    text: str
    importance: float = 0.7
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    tags: tuple[str, ...] = ()

    def relevance_score(self, now: datetime | None = None) -> float:
        ref = now or datetime.now(UTC)
        age_days = max(0.0, (ref - self.created_at).total_seconds() / 86400.0)
        hl = TIER_HALF_LIFE_DAYS[self.tier]
        decay = math.exp(-math.log(2.0) * age_days / hl)
        return round(self.importance * decay, 4)


class FinMemLayeredStore:
    """In-memory 3-tier FinMem store with time-weighted retrieval per symbol."""

    def __init__(self, max_per_tier: int = 40) -> None:
        self._max_per_tier = max_per_tier
        self._entries: list[MemoryEntry] = []

    def add(
        self,
        symbol: str,
        tier: MemoryTier,
        text: str,
        *,
        importance: float = 0.7,
        tags: tuple[str, ...] = (),
        created_at: datetime | None = None,
    ) -> MemoryEntry:
        entry = MemoryEntry(
            symbol=symbol.strip().upper(),
            tier=tier,
            text=text.strip(),
            importance=max(0.1, min(1.0, importance)),
            created_at=created_at or datetime.now(UTC),
            tags=tags,
        )
        self._entries.append(entry)
        tier_items = [e for e in self._entries if e.tier == tier]
        if len(tier_items) > self._max_per_tier:
            oldest = tier_items[0]
            self._entries.remove(oldest)
        return entry

    def retrieve(
        self,
        symbol: str,
        *,
        limit: int = 6,
        now: datetime | None = None,
    ) -> list[dict[str, Any]]:
        sym = symbol.strip().upper()
        matched = [e for e in self._entries if e.symbol in {sym, "GLOBAL"}]
        ranked = sorted(matched, key=lambda e: e.relevance_score(now), reverse=True)
        return [
            {
                "symbol": e.symbol,
                "tier": e.tier,
                "text": e.text,
                "score": e.relevance_score(now),
                "tags": list(e.tags),
            }
            for e in ranked[:limit]
        ]

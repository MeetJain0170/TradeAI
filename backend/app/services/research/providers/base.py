from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.schemas.research import NewsArticle


class NewsProvider(ABC):
    name: str

    @abstractmethod
    async def search(
        self, symbol: str, company: str | None = None, limit: int = 20
    ) -> list[NewsArticle]:
        raise NotImplementedError

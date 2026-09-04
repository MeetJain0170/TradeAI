"""Reranker provider abstraction."""

from __future__ import annotations

from abc import ABC, abstractmethod


class RerankerProvider(ABC):
    """Interface for replaceable local cross-encoder rerankers."""

    @abstractmethod
    def rerank(self, query: str, documents: list[str]) -> list[float]:
        raise NotImplementedError

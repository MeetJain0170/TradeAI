"""Local BGE reranker provider."""

from __future__ import annotations

from math import exp
from threading import Lock
from typing import TYPE_CHECKING, ClassVar, cast

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

from app.core.exceptions import ConfigurationError, InfrastructureError
from app.services.rag.reranking.base import RerankerProvider


class BGERerankerProvider(RerankerProvider):
    """Lazy-loading BAAI/bge-reranker-v2-m3 cross encoder."""

    _model: ClassVar[CrossEncoder | None] = None
    _model_name: str | None = None
    _lock = Lock()

    def __init__(self, model_name: str, device: str, batch_size: int) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size

    def _load(self) -> CrossEncoder:
        if (
            self.__class__._model is not None
            and self.__class__._model_name == self.model_name
        ):
            return self.__class__._model
        with self.__class__._lock:
            if (
                self.__class__._model is not None
                and self.__class__._model_name == self.model_name
            ):
                return self.__class__._model
            try:
                from sentence_transformers import CrossEncoder
            except ImportError as exc:
                raise ConfigurationError(
                    "The BGE reranker requires sentence-transformers. "
                    "Install the RAG dependencies with uv."
                ) from exc
            try:
                device = None if self.device == "auto" else self.device
                model = cast(
                    CrossEncoder,
                    CrossEncoder(self.model_name, device=device),
                )
            except Exception as exc:
                raise InfrastructureError(
                    f"Unable to load reranker model '{self.model_name}'."
                ) from exc
            self.__class__._model = model
            self.__class__._model_name = self.model_name
            return model

    @staticmethod
    def _sigmoid(value: float) -> float:
        """Map CrossEncoder logits to a stable 0-1 relevance score."""
        if value >= 0:
            return 1.0 / (1.0 + exp(-value))
        positive = exp(value)
        return positive / (1.0 + positive)

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        model = self._load()
        try:
            scores = model.predict(
                [(query, document) for document in documents],
                batch_size=self.batch_size,
                show_progress_bar=False,
            )
        except Exception as exc:
            raise InfrastructureError("BGE reranking failed.") from exc
        return [self._sigmoid(float(score)) for score in scores]

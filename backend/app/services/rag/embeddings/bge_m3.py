"""Local BGE-M3 embedding provider."""

from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING, ClassVar, cast

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

from app.core.exceptions import ConfigurationError, InfrastructureError
from app.services.rag.embeddings.base import EmbeddingProvider


class BGEEmbeddingProvider(EmbeddingProvider):
    """Lazy-loading BAAI/bge-m3 provider using sentence-transformers."""

    _model: ClassVar[SentenceTransformer | None] = None
    _model_name: str | None = None
    _lock = Lock()

    def __init__(self, model_name: str, device: str, batch_size: int) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size

    def _load(self) -> SentenceTransformer:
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
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise ConfigurationError(
                    "BGE-M3 requires sentence-transformers. "
                    "Install the RAG dependencies with uv."
                ) from exc
            try:
                device = None if self.device == "auto" else self.device
                model = SentenceTransformer(self.model_name, device=device)
            except Exception as exc:
                raise InfrastructureError(
                    f"Unable to load embedding model '{self.model_name}'."
                ) from exc
            self.__class__._model = model
            self.__class__._model_name = self.model_name
            return model

    @property
    def dimension(self) -> int:
        model = self._load()
        dimension = model.get_sentence_embedding_dimension()
        if dimension is None:
            raise InfrastructureError(
                "Embedding model did not expose its vector dimension."
            )
        return int(dimension)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        try:
            vectors = model.encode(
                texts,
                batch_size=self.batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        except Exception as exc:
            raise InfrastructureError("BGE-M3 embedding generation failed.") from exc
        return cast(list[list[float]], vectors.tolist())

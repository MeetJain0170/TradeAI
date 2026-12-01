"""Process-scoped local BGE-M3 embedding provider.

The model is loaded and warmed once for a ``(model, device)`` runtime key.
Requests share both the model and a bounded embedding-result cache; they never
move the model between CPU and GPU after construction.
"""

from __future__ import annotations

import hashlib
from collections import OrderedDict
from dataclasses import dataclass, field
from threading import Lock
from time import perf_counter
from typing import TYPE_CHECKING, Any, ClassVar, cast

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

from app.core.exceptions import ConfigurationError, InfrastructureError
from app.services.rag.embeddings.base import EmbeddingProvider


def _resolved_device(requested: str) -> str:
    """Choose a stable device without competing with the local Qwen GPU model."""

    # ``auto`` deliberately resolves to CPU. GPU use is an explicit operator
    # decision through RAG_EMBEDDING_DEVICE=cuda, which avoids surprise VRAM
    # contention with Qwen3-8B on a 12 GB card.
    return "cpu" if requested == "auto" else requested


def _text_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()


@dataclass(slots=True)
class _EmbeddingRuntime:
    model: Any | None = None
    dimension: int | None = None
    initialized_at: float | None = None
    initialization_ms: float = 0.0
    warmup_ms: float = 0.0
    load_count: int = 0
    warm_count: int = 0
    encode_calls: int = 0
    encoded_texts: int = 0
    cache_hits: int = 0
    last_error: str | None = None
    load_lock: Lock = field(default_factory=Lock)
    inference_lock: Lock = field(default_factory=Lock)
    cache: OrderedDict[str, list[float]] = field(default_factory=OrderedDict)


class BGEEmbeddingProvider(EmbeddingProvider):
    """Thread-safe, lazy BAAI/bge-m3 provider with process-level reuse."""

    _runtimes: ClassVar[dict[tuple[str, str], _EmbeddingRuntime]] = {}
    _registry_lock: ClassVar[Lock] = Lock()

    def __init__(
        self,
        model_name: str,
        device: str,
        batch_size: int,
        cache_size: int = 4_096,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.cache_size = cache_size
        self.resolved_device = _resolved_device(device)

    @property
    def _runtime_key(self) -> tuple[str, str]:
        return (self.model_name, self.resolved_device)

    def _runtime(self) -> _EmbeddingRuntime:
        with self.__class__._registry_lock:
            runtime = self.__class__._runtimes.get(self._runtime_key)
            if runtime is None:
                runtime = _EmbeddingRuntime()
                self.__class__._runtimes[self._runtime_key] = runtime
            return runtime

    def load(self) -> SentenceTransformer:
        """Load this runtime's model once, safely across concurrent requests."""

        runtime = self._runtime()
        if runtime.model is not None:
            return cast("SentenceTransformer", runtime.model)
        with runtime.load_lock:
            if runtime.model is not None:
                return cast("SentenceTransformer", runtime.model)
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                runtime.last_error = "sentence-transformers is not installed"
                raise ConfigurationError(
                    "BGE-M3 requires sentence-transformers. "
                    "Install the RAG dependencies with uv."
                ) from exc
            started = perf_counter()
            try:
                model = SentenceTransformer(
                    self.model_name,
                    device=self.resolved_device,
                )
                # ``get_embedding_dimension`` replaced the old
                # ``get_sentence_embedding_dimension`` name; prefer the new API
                # while remaining compatible with older sentence-transformers.
                dimension_getter = getattr(
                    model, "get_embedding_dimension", None
                ) or getattr(model, "get_sentence_embedding_dimension", None)
                if dimension_getter is None:
                    raise InfrastructureError(
                        "Embedding model does not expose a dimension method."
                    )
                dimension = dimension_getter()
                if dimension is None:
                    raise InfrastructureError(
                        "Embedding model did not expose its vector dimension."
                    )
            except InfrastructureError:
                raise
            except Exception as exc:
                runtime.last_error = f"{type(exc).__name__}: {exc}"
                raise InfrastructureError(
                    f"Unable to load embedding model '{self.model_name}'."
                ) from exc
            runtime.model = model
            runtime.dimension = int(dimension)
            runtime.initialization_ms = (perf_counter() - started) * 1000
            runtime.initialized_at = perf_counter()
            runtime.load_count += 1
            runtime.last_error = None
            return model

    # Kept for compatibility with callers that previously used the private
    # method, while new code should use ``load``.
    def _load(self) -> SentenceTransformer:
        return self.load()

    def warm(self) -> None:
        """Run exactly one inexpensive inference before serving real batches."""

        runtime = self._runtime()
        model = self.load()
        if runtime.warm_count:
            return
        with runtime.inference_lock:
            if runtime.warm_count:
                return
            started = perf_counter()
            try:
                model.encode(
                    ["TradeAI embedding warm-up."],
                    batch_size=1,
                    normalize_embeddings=True,
                    convert_to_numpy=True,
                    show_progress_bar=False,
                )
            except Exception as exc:
                runtime.last_error = f"{type(exc).__name__}: {exc}"
                raise InfrastructureError("BGE-M3 warm-up failed.") from exc
            runtime.warmup_ms = (perf_counter() - started) * 1000
            runtime.warm_count = 1
            runtime.last_error = None

    @property
    def dimension(self) -> int:
        runtime = self._runtime()
        if runtime.dimension is not None:
            return runtime.dimension
        self.load()
        if runtime.dimension is None:
            raise InfrastructureError("Embedding model dimension is unavailable.")
        return runtime.dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed text in batches, reusing model and deterministic text vectors."""

        if not texts:
            return []
        runtime = self._runtime()
        self.warm()
        model = self.load()
        hashes = [_text_hash(text) for text in texts]
        vectors: list[list[float] | None] = [None] * len(texts)
        missing_indexes: list[int] = []
        missing_texts: list[str] = []
        # First pass: check cache for all texts (outside inference lock to allow concurrency)
        for index, text_hash in enumerate(hashes):
            cached = runtime.cache.get(text_hash)
            if cached is None:
                missing_indexes.append(index)
                missing_texts.append(texts[index])
            else:
                vectors[index] = list(cached)
                # Note: cache_hits updated later under lock to avoid race condition

        # Second pass: handle cache misses and update statistics under lock
        with runtime.inference_lock:
            # Update cache hit count for texts found in cache (thread-safe increment)
            runtime.cache_hits += len(hashes) - len(missing_texts)

            if missing_texts:
                try:
                    encoded = model.encode(
                        missing_texts,
                        batch_size=self.batch_size,
                        normalize_embeddings=True,
                        convert_to_numpy=True,
                        show_progress_bar=False,
                    )
                except Exception as exc:
                    runtime.last_error = f"{type(exc).__name__}: {exc}"
                    raise InfrastructureError(
                        "BGE-M3 embedding generation failed."
                    ) from exc
                generated = cast(list[list[float]], encoded.tolist())
                if len(generated) != len(missing_indexes):
                    raise InfrastructureError(
                        "BGE-M3 returned an invalid embedding batch length."
                    )
                for index, vector in zip(missing_indexes, generated, strict=True):
                    value = [float(component) for component in vector]
                    vectors[index] = value
                    runtime.cache[hashes[index]] = value
                    runtime.cache.move_to_end(hashes[index])
                while len(runtime.cache) > self.cache_size:
                    runtime.cache.popitem(last=False)
                runtime.encode_calls += 1
                runtime.encoded_texts += len(missing_texts)
                runtime.last_error = None

        if any(vector is None for vector in vectors):
            raise InfrastructureError("BGE-M3 returned incomplete embeddings.")
        return [cast(list[float], vector) for vector in vectors]

    def status(self) -> dict[str, object]:
        """Return non-secret runtime diagnostics without forcing model loading."""

        runtime = self._runtime()
        return {
            "status": "READY" if runtime.model is not None else "NOT_LOADED",
            "model": self.model_name,
            "requested_device": self.device,
            "device": self.resolved_device,
            "dimension": runtime.dimension,
            "initialization_ms": round(runtime.initialization_ms, 3),
            "warmup_ms": round(runtime.warmup_ms, 3),
            "load_count": runtime.load_count,
            "warm_count": runtime.warm_count,
            "encode_calls": runtime.encode_calls,
            "encoded_texts": runtime.encoded_texts,
            "embedding_cache_size": len(runtime.cache),
            "embedding_cache_hits": runtime.cache_hits,
            "cache_hit": runtime.model is not None,
            "last_error": runtime.last_error,
        }

    @classmethod
    def reset_runtime_for_tests(cls) -> None:
        """Clear process state for isolated unit tests only."""

        with cls._registry_lock:
            cls._runtimes.clear()

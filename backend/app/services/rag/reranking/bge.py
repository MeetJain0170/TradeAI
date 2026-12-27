"""Process-scoped local BGE cross-encoder reranker with caching."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import exp
from hashlib import sha256
from collections import OrderedDict
from threading import Lock
from time import perf_counter
from typing import TYPE_CHECKING, Any, ClassVar, cast, List

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

from app.core.exceptions import ConfigurationError, InfrastructureError
from app.services.rag.reranking.base import RerankerProvider


def _resolved_device(requested: str) -> str:
    # Local Qwen owns the GPU by default. ``cuda`` remains an explicit
    # configuration choice; ``auto`` never silently consumes VRAM.
    return "cpu" if requested == "auto" else requested


def _pair_hash(query: str, documents: list[str]) -> str:
    """Generate a hash key for a query-document pair list."""
    # Normalize whitespace and create a deterministic string representation
    normalized_query = " ".join(query.split())
    normalized_docs = [" ".join(doc.split()) for doc in documents]
    combined = normalized_query + "||" + "||".join(normalized_docs)
    return sha256(combined.encode("utf-8")).hexdigest()


@dataclass(frozen=True, slots=True)
class RerankScore:
    raw_score: float
    normalized_score: float


@dataclass(slots=True)
class _RerankerRuntime:
    model: Any | None = None
    initialization_ms: float = 0.0
    warmup_ms: float = 0.0
    load_count: int = 0
    warm_count: int = 0
    rerank_calls: int = 0
    reranked_documents: int = 0
    last_error: str | None = None
    load_lock: Lock = field(default_factory=Lock)
    inference_lock: Lock = field(default_factory=Lock)
    # Cache for query-document pair scores
    cache: OrderedDict[str, List[float]] = field(default_factory=OrderedDict)
    cache_hits: int = 0


def bounded_rerank_text(document: str, max_chars: int) -> str:
    """Whitespace-normalized, length-capped rerank input.

    CrossEncoder cost is dominated by pair length. Full article bodies make
    CPU reranking pathologically slow while adding little ranking signal, so
    every pair is bounded here — the single enforcement point shared by all
    call sites.
    """

    normalized = " ".join(document.split())
    if max_chars <= 0 or len(normalized) <= max_chars:
        return normalized
    return normalized[:max_chars]


class BGERerankerProvider(RerankerProvider):
    """Thread-safe BAAI/bge-reranker-v2-m3 provider with batched scoring."""

    _runtimes: ClassVar[dict[tuple[str, str, int], _RerankerRuntime]] = {}
    _registry_lock: ClassVar[Lock] = Lock()

    def __init__(
        self,
        model_name: str,
        device: str,
        batch_size: int,
        max_length: int = 8_192,
        document_chars: int = 24_000,
        cache_size: int = 4_096,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self.max_length = max_length
        self.document_chars = document_chars
        self.cache_size = cache_size
        self.resolved_device = _resolved_device(device)

    @property
    def _runtime_key(self) -> tuple[str, str, int, int]:
        return (self.model_name, self.resolved_device, self.max_length, self.cache_size)

    def _runtime(self) -> _RerankerRuntime:
        with self.__class__._registry_lock:
            runtime = self.__class__._runtimes.get(self._runtime_key)
            if runtime is None:
                runtime = _RerankerRuntime()
                self.__class__._runtimes[self._runtime_key] = runtime
            return runtime

    def load(self) -> CrossEncoder:
        runtime = self._runtime()
        if runtime.model is not None:
            return cast("CrossEncoder", runtime.model)
        with runtime.load_lock:
            if runtime.model is not None:
                return cast("CrossEncoder", runtime.model)
            try:
                from sentence_transformers import CrossEncoder
            except ImportError as exc:
                runtime.last_error = "sentence-transformers is not installed"
                raise ConfigurationError(
                    "The BGE reranker requires sentence-transformers. "
                    "Install the RAG dependencies with uv."
                ) from exc
            started = perf_counter()
            try:
                model = CrossEncoder(self.model_name, device=self.resolved_device)
            except Exception as exc:
                runtime.last_error = f"{type(exc).__name__}: {exc}"
                raise InfrastructureError(
                    f"Unable to load reranker model '{self.model_name}'."
                ) from exc
            # Cap every sequence at the configured length. Without this the
            # tokenizer's model_max_length (up to 8192 for bge-reranker-v2-m3)
            # applies and CPU reranking becomes minutes instead of seconds.
            model.max_length = self.max_length
            runtime.model = model
            runtime.initialization_ms = (perf_counter() - started) * 1000
            runtime.load_count += 1
            runtime.last_error = None
            return cast("CrossEncoder", model)

    def _load(self) -> CrossEncoder:
        return self.load()

    def warm(self) -> None:
        runtime = self._runtime()
        model = self.load()
        if runtime.warm_count:
            return
        with runtime.inference_lock:
            if runtime.warm_count:
                return
            started = perf_counter()
            try:
                model.predict(
                    [("TradeAI reranker warm-up", "TradeAI evidence warm-up")],
                    batch_size=1,
                    show_progress_bar=False,
                )
            except Exception as exc:
                runtime.last_error = f"{type(exc).__name__}: {exc}"
                raise InfrastructureError("BGE reranker warm-up failed.") from exc
            runtime.warmup_ms = (perf_counter() - started) * 1000
            runtime.warm_count = 1
            runtime.last_error = None

    @staticmethod
    def _sigmoid(value: float) -> float:
        """Map CrossEncoder logits to a stable and inspectable 0-1 score."""

        if value >= 0:
            return 1.0 / (1.0 + exp(-value))
        positive = exp(value)
        return positive / (1.0 + positive)

    def rerank_with_scores(
        self,
        query: str,
        documents: list[str],
    ) -> list[RerankScore]:
        """Score all candidate pairs in one CrossEncoder batch with caching."""

        if not documents:
            return []
        runtime = self._runtime()
        self.warm()
        model = self.load()

        # Generate cache key for this query-document pair
        cache_key = _pair_hash(query, documents)

        # Check if result is already cached (outside inference lock to allow concurrency for cache reads)
        cached_result = runtime.cache.get(cache_key)
        if cached_result is not None:
            # Cache hit: update LRU and statistics under lock
            with runtime.inference_lock:
                # Double-check cache still has the item (race condition protection)
                if cache_key in runtime.cache:
                    runtime.cache.move_to_end(cache_key)
                    runtime.cache_hits += 1
                    return [
                        RerankScore(raw_score=value, normalized_score=self._sigmoid(value))
                        for value in runtime.cache[cache_key]
                    ]
                # If cache entry was removed concurrently, fall through to compute

            # Not cached or cache entry was removed, compute normally
            bounded_documents = [
                bounded_rerank_text(document, self.document_chars)
                for document in documents
            ]
            try:
                scores = model.predict(
                    [(query, document) for document in bounded_documents],
                    batch_size=self.batch_size,
                    show_progress_bar=False,
                )
            except Exception as exc:
                runtime.last_error = f"{type(exc).__name__}: {exc}"
                raise InfrastructureError("BGE reranking failed.") from exc
            values = [float(score) for score in scores]
            runtime.rerank_calls += 1
            runtime.reranked_documents += len(values)

            # Store in cache and update statistics under lock
            with runtime.inference_lock:
                runtime.cache[cache_key] = values
                runtime.cache.move_to_end(cache_key)

                # Enforce cache size limit
                while len(runtime.cache) > self.cache_size:
                    runtime.cache.popitem(last=False)

                runtime.last_error = None
        else:
            # Cache miss: compute normally
            bounded_documents = [
                bounded_rerank_text(document, self.document_chars)
                for document in documents
            ]
            try:
                scores = model.predict(
                    [(query, document) for document in bounded_documents],
                    batch_size=self.batch_size,
                    show_progress_bar=False,
                )
            except Exception as exc:
                runtime.last_error = f"{type(exc).__name__}: {exc}"
                raise InfrastructureError("BGE reranking failed.") from exc
            values = [float(score) for score in scores]
            runtime.rerank_calls += 1
            runtime.reranked_documents += len(values)

            # Store in cache and update statistics under lock
            with runtime.inference_lock:
                runtime.cache[cache_key] = values
                runtime.cache.move_to_end(cache_key)

                # Enforce cache size limit
                while len(runtime.cache) > self.cache_size:
                    runtime.cache.popitem(last=False)

                runtime.last_error = None
        return [
            RerankScore(raw_score=value, normalized_score=self._sigmoid(value))
            for value in values
        ]

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        """Backwards-compatible normalized score API."""

        return [
            result.normalized_score
            for result in self.rerank_with_scores(query, documents)
        ]

    def status(self) -> dict[str, object]:
        runtime = self._runtime()
        return {
            "status": "READY" if runtime.model is not None else "NOT_LOADED",
            "model": self.model_name,
            "requested_device": self.device,
            "device": self.resolved_device,
            "max_length": self.max_length,
            "document_chars": self.document_chars,
            "initialization_ms": round(runtime.initialization_ms, 3),
            "warmup_ms": round(runtime.warmup_ms, 3),
            "load_count": runtime.load_count,
            "warm_count": runtime.warm_count,
            "rerank_calls": runtime.rerank_calls,
            "reranked_documents": runtime.reranked_documents,
            "rerank_cache_size": len(runtime.cache),
            "rerank_cache_hits": runtime.cache_hits,
            "cache_hit": runtime.model is not None,
            "last_error": runtime.last_error,
        }

    @classmethod
    def reset_runtime_for_tests(cls) -> None:
        with cls._registry_lock:
            cls._runtimes.clear()

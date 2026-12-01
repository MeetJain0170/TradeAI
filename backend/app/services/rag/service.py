"""Production RAG orchestration service for TradeAI."""

from __future__ import annotations

import asyncio
import re
from datetime import UTC, datetime
from time import perf_counter
from typing import Any, ClassVar

from app.domain.schemas.rag import (
    CorpusOrigin,
    DocumentChunk,
    DocumentType,
    Evidence,
    RAGDocument,
    RAGIngestResponse,
    RAGSearchRequest,
    RAGSearchResponse,
)
from app.services.rag.chunking import chunk_document, content_hash, document_id_for
from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from app.services.research.entity import resolve_company
from app.services.research.evidence_quality import (
    assess_content_quality,
    decision_relevance,
)
from app.services.research.source_registry import (
    canonical_source,
    is_primary,
    source_category,
    source_quality,
    source_tier,
)
from app.services.research.source_registry import (
    canonical_url as registry_canonical_url,
)

_VALID_DOCUMENT_TYPES = {item.value for item in DocumentType}


def _coerce_datetime(value: datetime | str | None) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


class RAGService:
    """Coordinate persistent ingestion, retrieval, reranking and evidence quality."""

    def __init__(
        self,
        *,
        vector_store: QdrantVectorStore,
        embedding_provider: BGEEmbeddingProvider,
        reranker_provider: BGERerankerProvider,
        chunk_size: int,
        chunk_overlap: int,
    ) -> None:
        self.vector_store = vector_store
        self.embedding_provider = embedding_provider
        self.reranker_provider = reranker_provider
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    @staticmethod
    def _document_origin(document: RAGDocument) -> str:
        return str(
            document.metadata.get("corpus_origin")
            or document.corpus_origin
            or CorpusOrigin.PERSISTENT
        )

    async def ingest(self, document: RAGDocument) -> RAGIngestResponse:
        result = (await self.ingest_many([document]))[0]
        return result

    async def _existing_content_hashes(
        self, document_ids: list[str]
    ) -> dict[str, set[str]]:
        """Return content hashes already stored for the given documents.

        This enables incremental ingestion: unchanged documents are skipped
        entirely rather than re-embedded and re-upserted on every request.
        """

        if not document_ids:
            return {}
        try:
            points = await self.vector_store.scroll(
                query_filter={
                    "must": [
                        {
                            "key": "document_id",
                            "match": {"any": list(dict.fromkeys(document_ids))},
                        }
                    ]
                },
                limit=max(1, len(document_ids) * 40),
            )
        except Exception:
            # Deduplication is an optimization; a scroll failure must never stop
            # ingestion.
            return {}
        hashes: dict[str, set[str]] = {}
        for point in points:
            payload = point.get("payload") or {}
            document_id = str(payload.get("document_id", ""))
            value = payload.get("content_hash")
            if document_id and value:
                hashes.setdefault(document_id, set()).add(str(value))
        return hashes

    async def ingest_many(
        self, documents: list[RAGDocument]
    ) -> list[RAGIngestResponse]:
        """Persist documents in one embedding/upsert operation.

        Ingestion is incremental: documents whose stored ``content_hash`` is
        unchanged are skipped, so re-running a scan never re-embeds the same
        filings. Chunk IDs are deterministic, keeping upserts idempotent.
        """
        if not documents:
            return []

        started = perf_counter()
        prepared: list[RAGDocument] = []
        for document in documents:
            retrieved_at = document.retrieved_at or datetime.now(UTC)
            metadata = {
                **document.metadata,
                "corpus_origin": self._document_origin(document),
            }
            prepared.append(
                document.model_copy(
                    update={"retrieved_at": retrieved_at, "metadata": metadata}
                )
            )

        keys = {document_id_for(document): document for document in prepared}
        existing = await self._existing_content_hashes(list(keys))
        skipped: dict[str, int] = {}
        chunks_by_document: list[tuple[RAGDocument, list[DocumentChunk]]] = []
        all_chunks: list[DocumentChunk] = []
        for document in prepared:
            key = document_id_for(document)
            value = content_hash(document.content)
            if existing.get(key) and value in existing[key]:
                skipped[key] = 1
                continue
            chunks = chunk_document(
                document,
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
            )
            chunks_by_document.append((document, chunks))
            all_chunks.extend(chunks)

        if not all_chunks:
            dimension = self.embedding_provider.dimension
            return [
                RAGIngestResponse(
                    document_id=key,
                    chunks_ingested=0,
                    embedding_dimension=dimension,
                    collection=self.vector_store.collection,
                    status="SKIPPED" if key in skipped else "EMPTY_DOCUMENT",
                    corpus_origin=self._document_origin(document),
                    content_hash=content_hash(document.content),
                    chunks_skipped=1 if key in skipped else 0,
                    timings={"total_ms": (perf_counter() - started) * 1000},
                )
                for key, document in keys.items()
            ]

        embedding_started = perf_counter()
        vectors = await asyncio.to_thread(
            self.embedding_provider.embed,
            [chunk.content for chunk in all_chunks],
        )
        embedding_ms = (perf_counter() - embedding_started) * 1000
        if len(vectors) != len(all_chunks):
            raise RuntimeError(
                "Embedding provider returned a different number of vectors "
                "than input chunks."
            )

        dimension = len(vectors[0]) if vectors else self.embedding_provider.dimension
        expected_dimension = self.embedding_provider.dimension
        if dimension != expected_dimension:
            raise RuntimeError(
                f"Embedding dimension mismatch: provider reports "
                f"{expected_dimension}, generated {dimension}."
            )

        await self.vector_store.ensure_collection(dimension)

        points: list[dict[str, Any]] = []
        counts: dict[str, int] = {}
        vector_iter = iter(vectors)
        for document, chunks in chunks_by_document:
            document_key = document_id_for(document)
            for chunk in chunks:
                vector = next(vector_iter)
                payload: dict[str, Any] = {
                    "document_id": chunk.document_id,
                    "chunk_id": chunk.chunk_id,
                    "title": chunk.title,
                    "content": chunk.content,
                }
                payload.update(chunk.metadata)
                points.append(
                    {
                        "id": chunk.chunk_id,
                        "vector": vector,
                        "payload": payload,
                    }
                )
                counts[document_key] = counts.get(document_key, 0) + 1

        upsert_started = perf_counter()
        await self.vector_store.upsert(points)
        upsert_ms = (perf_counter() - upsert_started) * 1000
        total_ms = (perf_counter() - started) * 1000
        return [
            RAGIngestResponse(
                document_id=key,
                chunks_ingested=counts.get(key, 0),
                embedding_dimension=dimension,
                collection=self.vector_store.collection,
                status="SKIPPED" if key in skipped else "SUCCESS",
                corpus_origin=self._document_origin(document),
                content_hash=content_hash(document.content),
                chunks_skipped=1 if key in skipped else 0,
                timings={
                    "embedding_ms": round(embedding_ms, 3),
                    "upsert_ms": round(upsert_ms, 3),
                    "total_ms": round(total_ms, 3),
                },
            )
            for key, document in keys.items()
        ]

    @staticmethod
    def _build_filter(request: RAGSearchRequest) -> dict[str, Any] | None:
        must: list[dict[str, Any]] = []
        if request.symbol:
            must.append({"key": "symbol", "match": {"value": request.symbol}})
        if request.source:
            must.append({"key": "source", "match": {"value": request.source}})
        if request.corpus_origin:
            must.append(
                {
                    "key": "corpus_origin",
                    "match": {"value": request.corpus_origin},
                }
            )
        if request.corpus_origins:
            must.append(
                {
                    "key": "corpus_origin",
                    "match": {"any": list(request.corpus_origins)},
                }
            )
        if request.source_tier is not None:
            must.append(
                {"key": "source_tier", "match": {"value": request.source_tier}}
            )
        if request.region:
            must.append(
                {"key": "region", "match": {"value": request.region.upper()}}
            )
        if request.document_type:
            must.append(
                {
                    "key": "document_type",
                    "match": {"value": request.document_type.value},
                }
            )
        if request.published_after or request.published_before:
            range_filter: dict[str, str] = {}
            if request.published_after:
                range_filter["gte"] = request.published_after.isoformat()
            if request.published_before:
                range_filter["lte"] = request.published_before.isoformat()
            must.append({"key": "published_at", "range": range_filter})
        return {"must": must} if must else None

    @staticmethod
    def _recency_score(
        published_at: datetime | str | None,
        *,
        freshness_days: int | None = None,
    ) -> float:
        if not published_at:
            return 0.30
        try:
            if isinstance(published_at, str):
                dt = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            elif isinstance(published_at, datetime):
                dt = published_at
            else:
                return 0.30
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            age_days = max(
                0.0,
                (datetime.now(UTC) - dt.astimezone(UTC)).total_seconds() / 86400,
            )
            horizon = float(freshness_days or 365)
            half_life = max(30.0, horizon * 0.30)
            score = 0.5 ** (age_days / half_life)
            if freshness_days is not None and age_days > freshness_days:
                score *= 0.35
            return max(0.01, min(1.0, float(score)))
        except (TypeError, ValueError, AttributeError):
            return 0.30

    @staticmethod
    def _lexical_overlap(query: str, content: str) -> float:
        stop = {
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
            "are",
            "what",
            "how",
            "why",
            "this",
            "that",
            "company",
            "stock",
            "share",
            "shares",
        }
        query_terms = {
            word
            for word in re.findall(r"[a-z0-9]+", query.lower())
            if word not in stop and len(word) > 2
        }
        content_terms = {
            word
            for word in re.findall(r"[a-z0-9]+", content.lower())
            if word not in stop and len(word) > 2
        }
        if not query_terms:
            return 0.0
        return len(query_terms & content_terms) / len(query_terms)

    # Deterministic evidence-combination weights. Kept in one place so every
    # retrieval channel (persistent vector, entity, lexical and fresh discovery)
    # is scored with the same transparent policy.
    SCORE_WEIGHTS: ClassVar[dict[str, float]] = {
        "retrieval": 0.14,
        "rerank": 0.16,
        "source_quality": 0.14,
        "recency": 0.12,
        "specificity": 0.05,
        "corroboration": 0.05,
        "decision": 0.15,
        "entity": 0.06,
        "primary": 0.04,
        "content_quality": 0.09,
    }

    @staticmethod
    def build_evidence(
        *,
        document_id: str,
        chunk_id: str,
        title: str,
        content: str,
        source: str,
        source_url: str | None,
        canonical_url: str | None,
        discovery_url: str | None,
        document_type: str,
        symbol: str | None,
        published_at: datetime | str | None,
        retrieved_at: datetime | str | None,
        retrieval_score: float,
        raw_rerank_score: float | None,
        rank: int,
        region: str,
        query: str,
        horizon: str = "medium",
        freshness_days: int | None = None,
        entity_score: float = 0.0,
        corpus_origin: str = CorpusOrigin.PERSISTENT,
        event_cluster_id: str | None = None,
        corroboration_count: int = 1,
        content_hash_value: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Evidence:
        """Build one scored ``Evidence`` item from any retrieval channel.

        Content quality is measured on the raw text, so a headline-only RSS
        snippet cannot inherit the decision weight of an extracted filing even
        when both are entity-relevant and highly ranked.
        """

        citation_url = registry_canonical_url(
            source_url=source_url,
            supplied_canonical_url=canonical_url,
        )
        resolved_document_type = (
            document_type
            if isinstance(document_type, DocumentType)
            else DocumentType(document_type)
            if document_type in _VALID_DOCUMENT_TYPES
            else DocumentType.OTHER
        )
        resolved_published_at = _coerce_datetime(published_at)
        resolved_retrieved_at = _coerce_datetime(retrieved_at)
        quality = float(source_quality(source, citation_url or source_url, region))
        tier = int(source_tier(source, citation_url or source_url))
        primary = bool(is_primary(source, citation_url or source_url))
        category = source_category(
            source,
            citation_url or source_url,
            title=title,
            content=content,
        )
        content_assessment = assess_content_quality(
            title=title,
            content=content,
            document_type=document_type,
            source=source,
            canonical_url=citation_url,
            discovery_url=discovery_url,
            extraction_status=(metadata or {}).get("extraction_status"),
            boilerplate_ratio=(metadata or {}).get("boilerplate_ratio"),
            published_at=resolved_published_at,
        )
        retrieval = max(0.0, min(1.0, float(retrieval_score)))
        lexical = RAGService._lexical_overlap(query, f"{title} {content}")
        recency = RAGService._recency_score(
            published_at,
            freshness_days=freshness_days,
        )
        rerank = max(
            0.0, min(1.0, float(raw_rerank_score or 0.0))
        )
        decision = decision_relevance(
            title=title,
            content=content,
            document_type=str(document_type),
            published_at=published_at,
            horizon=horizon,
            content_quality_score=content_assessment.score,
            question=query,
        )
        entity = max(0.0, min(1.0, float(entity_score)))
        corroboration = min(1.0, max(1, int(corroboration_count)) / 3.0)
        weights = RAGService.SCORE_WEIGHTS
        final_score = (
            weights["retrieval"] * retrieval
            + weights["rerank"] * rerank
            + weights["source_quality"] * quality
            + weights["recency"] * recency
            + weights["specificity"] * lexical
            + weights["corroboration"] * corroboration
            + weights["decision"] * decision
            + weights["entity"] * entity
            + weights["primary"] * float(primary)
            + weights["content_quality"] * content_assessment.score
        )
        return Evidence(
            document_id=document_id,
            chunk_id=chunk_id,
            content=content,
            title=title,
            source=source,
            source_url=source_url,
            canonical_source=canonical_source(source, citation_url or source_url),
            canonical_url=citation_url,
            discovery_url=discovery_url,
            document_type=resolved_document_type,
            symbol=symbol,
            published_at=resolved_published_at,
            retrieved_at=resolved_retrieved_at,
            retrieval_score=retrieval,
            rerank_score=rerank,
            raw_rerank_score=raw_rerank_score,
            rank=rank,
            final_evidence_score=min(1.0, final_score),
            source_quality=quality,
            source_tier=tier,
            corroboration_count=int(corroboration_count),
            source_primary=primary,
            freshness_score=recency,
            temporal_relevance_score=recency,
            entity_relevance_score=entity,
            decision_relevance_score=decision,
            content_quality_score=content_assessment.score,
            content_quality_status=content_assessment.status,
            content_hash=content_hash_value,
            corpus_origin=corpus_origin,
            event_cluster_id=event_cluster_id,
            metadata={
                **(metadata or {}),
                "decision_relevance_score": decision,
                "content_quality_score": content_assessment.score,
                "content_quality_status": content_assessment.status,
                "content_quality_reasons": list(content_assessment.reasons),
                "boilerplate_ratio": content_assessment.boilerplate_ratio,
                "substantive_text_ratio": content_assessment.substantive_text_ratio,
                "source_category": category,
                "normalized_reranker_score": rerank,
                "retrieval_query": query,
                "corpus_origin": corpus_origin,
            },
        )

    @staticmethod
    def _evidence_from_payload(
        result: dict[str, Any],
        *,
        rank: int,
        query: str,
        region: str,
        rerank_score: float,
        freshness_days: int | None = None,
        horizon: str = "medium",
    ) -> Evidence:
        payload = result.get("payload") or {}
        source = str(payload.get("source", ""))
        return RAGService.build_evidence(
            document_id=str(payload.get("document_id", "")),
            chunk_id=str(payload.get("chunk_id", result.get("id", ""))),
            title=str(payload.get("title", "")),
            content=str(payload.get("content", "")),
            source=source,
            source_url=payload.get("source_url"),
            canonical_url=payload.get("canonical_url"),
            discovery_url=payload.get("discovery_url"),
            document_type=str(payload.get("document_type", "OTHER")),
            symbol=payload.get("symbol"),
            published_at=payload.get("published_at"),
            retrieved_at=payload.get("retrieved_at"),
            retrieval_score=float(result.get("score", 0.0)),
            raw_rerank_score=(
                float(rerank_score) if rerank_score else None
            ),
            rank=rank,
            region=region,
            query=query,
            horizon=horizon,
            freshness_days=freshness_days,
            entity_score=float(payload.get("entity_relevance_score", 0.0)),
            corpus_origin=str(
                payload.get("corpus_origin", CorpusOrigin.PERSISTENT)
            ),
            event_cluster_id=payload.get("event_cluster_id"),
            corroboration_count=int(payload.get("corroboration_count", 1)),
            content_hash_value=payload.get("content_hash"),
            metadata=payload,
        )

    @staticmethod
    def build_fresh_evidence(
        *,
        articles: list[Any],
        identity: Any,
        query: str,
        region: str,
        horizon: str = "medium",
        freshness_days: int | None = None,
        rerank_scores: list[float] | None = None,
        limit: int = 40,
    ) -> list[Evidence]:
        """Turn in-request fresh discovery items into scored evidence directly.

        Fresh news is evaluated as evidence in this request and never has to be
        embedded and re-retrieved to be considered. This removes the ingestion
        feedback loop where retrieval only ever rediscovered what it just wrote.
        """

        results: list[Evidence] = []
        scores = rerank_scores or []
        for index, article in enumerate(articles[:limit]):
            metadata = dict(getattr(article, "metadata", {}) or {})
            title = str(getattr(article, "title", "") or "")
            content = str(getattr(article, "content", "") or "")
            source = str(getattr(article, "source", "") or "Unknown source")
            source_url = getattr(article, "source_url", None)
            canonical_url = getattr(article, "canonical_url", None)
            discovery_url = getattr(article, "discovery_url", None)
            document_id = str(getattr(article, "id", "") or content_hash(content))
            query_overlap = RAGService._lexical_overlap(query, f"{title} {content}")
            rerank_score = float(scores[index]) if index < len(scores) else 0.0
            results.append(
                RAGService.build_evidence(
                    document_id=document_id,
                    chunk_id=document_id,
                    title=title,
                    content=content,
                    source=source,
                    source_url=source_url,
                    canonical_url=canonical_url,
                    discovery_url=discovery_url,
                    document_type=str(
                        getattr(article, "document_type", "NEWS") or "NEWS"
                    ),
                    symbol=getattr(article, "symbol", None),
                    published_at=getattr(article, "published_at", None),
                    retrieved_at=getattr(article, "retrieved_at", None),
                    retrieval_score=query_overlap,
                    raw_rerank_score=rerank_score or None,
                    rank=index + 1,
                    region=region,
                    query=query,
                    horizon=horizon,
                    freshness_days=freshness_days,
                    entity_score=float(
                        metadata.get("entity_relevance_score", 0.0)
                    ),
                    corpus_origin=str(
                        metadata.get("corpus_origin", CorpusOrigin.FRESH_NEWS)
                    ),
                    event_cluster_id=metadata.get("event_cluster_id"),
                    corroboration_count=int(
                        metadata.get("corroboration_count", 1)
                    ),
                    content_hash_value=content_hash(content),
                    metadata=metadata,
                )
            )
        return results

    @staticmethod
    def evidence_score_with_entity(evidence: Evidence, entity_score: float) -> float:
        retrieval = max(0.0, min(1.0, evidence.retrieval_score))
        rerank = max(0.0, min(1.0, evidence.rerank_score or 0.0))
        quality = max(0.0, min(1.0, evidence.source_quality or 0.0))
        recency = max(0.0, min(1.0, evidence.freshness_score or 0.0))
        specificity = RAGService._lexical_overlap(
            str(evidence.metadata.get("retrieval_query", evidence.title)),
            evidence.content,
        )
        corroboration = min(1.0, max(1, evidence.corroboration_count) / 3.0)
        decision = max(0.0, min(1.0, evidence.decision_relevance_score))
        content_quality = max(0.0, min(1.0, evidence.content_quality_score))
        primary = float(evidence.source_primary)
        weights = RAGService.SCORE_WEIGHTS
        return min(
            1.0,
            weights["retrieval"] * retrieval
            + weights["rerank"] * rerank
            + weights["source_quality"] * quality
            + weights["recency"] * recency
            + weights["specificity"] * specificity
            + weights["corroboration"] * corroboration
            + weights["decision"] * decision
            + weights["entity"] * max(0.0, min(1.0, entity_score))
            + weights["primary"] * primary
            + weights["content_quality"] * content_quality,
        )

    async def search_many(
        self,
        requests: list[RAGSearchRequest],
    ) -> list[RAGSearchResponse]:
        """Retrieve many queries with one batched embedding operation."""
        if not requests:
            return []

        diagnostics_base: dict[str, Any] = {
            "embedding_started": False,
            "embedding_completed": False,
            "qdrant_started": False,
            "qdrant_completed": False,
            "filtered_search_attempted": False,
            "fallback_search_attempted": False,
            "reranking_started": False,
            "reranking_completed": False,
            "entity_filter_started": False,
        }

        diagnostics_base["embedding_started"] = True
        try:
            vectors = await asyncio.to_thread(
                self.embedding_provider.embed,
                [request.query for request in requests],
            )
            diagnostics_base["embedding_completed"] = True
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            return [
                RAGSearchResponse(
                    query=request.query,
                    candidates=0,
                    evidence=[],
                    collection=self.vector_store.collection,
                    errors=[message],
                    retrieval_status="FAILED",
                    diagnostics={
                        **diagnostics_base,
                        "stage": "embedding",
                        "status": "EMBEDDING_FAILURE",
                    },
                )
                for request in requests
            ]

        if len(vectors) != len(requests):
            message = "Embedding provider returned an invalid batch length."
            return [
                RAGSearchResponse(
                    query=request.query,
                    candidates=0,
                    evidence=[],
                    collection=self.vector_store.collection,
                    errors=[message],
                    retrieval_status="FAILED",
                    diagnostics={
                        **diagnostics_base,
                        "stage": "embedding",
                        "status": "EMBEDDING_FAILURE",
                    },
                )
                for request in requests
            ]

        infrastructure = await self.vector_store.validate(len(vectors[0]))
        diagnostics_base["qdrant_started"] = True
        diagnostics_base["qdrant_completed"] = True
        if infrastructure["status"] not in {"READY", "EMPTY_CORPUS"}:
            message = "; ".join(infrastructure.get("errors", []))
            status = str(infrastructure["status"])
            return [
                RAGSearchResponse(
                    query=request.query,
                    candidates=int(infrastructure.get("vector_count", 0)),
                    evidence=[],
                    collection=self.vector_store.collection,
                    errors=[message or status],
                    retrieval_status="FAILED",
                    diagnostics={
                        **diagnostics_base,
                        "stage": "qdrant_validation",
                        "status": status,
                        "qdrant": infrastructure,
                    },
                )
                for request in requests
            ]

        if infrastructure["status"] == "EMPTY_CORPUS":
            return [
                RAGSearchResponse(
                    query=request.query,
                    candidates=0,
                    evidence=[],
                    collection=self.vector_store.collection,
                    errors=["RAG corpus is empty."],
                    retrieval_status="EMPTY",
                    diagnostics={
                        **diagnostics_base,
                        "stage": "qdrant_search",
                        "status": "EMPTY_CORPUS",
                        "qdrant": infrastructure,
                    },
                )
                for request in requests
            ]

        async def one(
            index: int,
            request: RAGSearchRequest,
        ) -> RAGSearchResponse:
            region = (
                request.region
                or (
                    resolve_company(request.symbol).region
                    if request.symbol
                    else "GLOBAL"
                )
            ).upper()
            query_filter = self._build_filter(request)
            candidate_limit = min(80, max(request.top_k * 2, 20))
            retrieval_error: str | None = None
            fallback_error: str | None = None
            filtered_attempted = query_filter is not None
            filtered_failed = bool(
                filtered_attempted and infrastructure.get("missing_payload_indexes")
            )
            fallback_attempted = filtered_failed

            try:
                results = await self.vector_store.search(
                    vectors[index],
                    limit=candidate_limit,
                    score_threshold=request.score_threshold,
                    query_filter=query_filter,
                )
            except Exception as exc:
                retrieval_error = f"{type(exc).__name__}: {exc}"
                if query_filter is not None:
                    fallback_attempted = True
                    try:
                        results = await self.vector_store.search(
                            vectors[index],
                            limit=candidate_limit,
                            score_threshold=request.score_threshold,
                        )
                    except Exception as fallback_exc:
                        fallback_error = (
                            f"{type(fallback_exc).__name__}: {fallback_exc}"
                        )
                        results = []
                else:
                    results = []

            entity_retrieval_count = 0
            lexical_retrieval_count = 0
            if request.symbol and len(results) < max(request.top_n * 2, 8):
                identity = resolve_company(request.symbol)
                entity_filter = {
                    "must": [
                        {
                            "key": "canonical_company_id",
                            "match": {"value": identity.ticker},
                        }
                    ]
                }
                try:
                    entity_points = await self.vector_store.search(
                        vectors[index],
                        limit=candidate_limit,
                        score_threshold=request.score_threshold,
                        query_filter=entity_filter,
                    )
                    entity_retrieval_count = len(entity_points)
                    by_id = {
                        str(point.get("id")): point
                        for point in results
                    }
                    for point in entity_points:
                        by_id.setdefault(str(point.get("id")), point)
                    results = list(by_id.values())
                except Exception:
                    entity_retrieval_count = 0

                if len(results) < max(request.top_n * 2, 8):
                    try:
                        lexical_points = await self.vector_store.scroll(
                            query_filter=entity_filter,
                            limit=200,
                        )
                        lexical_ranked: list[tuple[float, dict[str, Any]]] = []
                        for point in lexical_points:
                            payload = point.get("payload") or {}
                            overlap = self._lexical_overlap(
                                request.query,
                                f"{payload.get('title', '')} "
                                f"{payload.get('content', '')}",
                            )
                            if overlap > 0:
                                lexical_ranked.append((overlap, point))
                        lexical_ranked.sort(key=lambda item: item[0], reverse=True)
                        lexical_retrieval_count = len(lexical_ranked)
                        by_id = {
                            str(point.get("id")): point
                            for point in results
                        }
                        for overlap, point in lexical_ranked[:candidate_limit]:
                            point_copy = dict(point)
                            point_copy["score"] = max(
                                float(point_copy.get("score", 0.0)),
                                overlap,
                            )
                            by_id.setdefault(str(point.get("id")), point_copy)
                        results = list(by_id.values())
                    except Exception:
                        lexical_retrieval_count = 0

            if not results:
                errors = [
                    error
                    for error in (retrieval_error, fallback_error)
                    if error
                ]
                status = "FAILED" if errors else "EMPTY"
                return RAGSearchResponse(
                    query=request.query,
                    candidates=0,
                    evidence=[],
                    collection=self.vector_store.collection,
                    errors=errors,
                    retrieval_status=status,
                    diagnostics={
                        **diagnostics_base,
                        "stage": "qdrant_search",
                        "status": status,
                        "candidate_count": 0,
                        "entity_retrieval_count": entity_retrieval_count,
                        "lexical_retrieval_count": lexical_retrieval_count,
                        "filtered_search_attempted": filtered_attempted,
                        "filtered_search_failed": filtered_failed,
                        "fallback_search_attempted": fallback_attempted,
                        "retrieval_error": retrieval_error,
                        "fallback_error": fallback_error,
                        "qdrant": infrastructure,
                    },
                )

            candidates = [
                self._evidence_from_payload(
                    result,
                    rank=position + 1,
                    query=request.query,
                    region=region,
                    rerank_score=0.0,
                    freshness_days=request.freshness_days,
                    horizon=request.horizon,
                )
                for position, result in enumerate(results)
            ]

            # Query planning can submit many retrieval requests.  Do not run a
            # separate CrossEncoder pass for every sub-query: the orchestrator
            # can request retrieval-only candidates and perform one global,
            # diversity-aware rerank pass after candidate fusion.
            rerank_limit = min(len(candidates), max(request.top_n * 4, 16))
            rerank_error: str | None = None
            rerank_scores: list[float] = []
            if request.rerank:
                try:
                    rerank_scores = await asyncio.to_thread(
                        self.reranker_provider.rerank,
                        request.query,
                        [item.content for item in candidates[:rerank_limit]],
                    )
                except Exception as exc:
                    rerank_error = f"{type(exc).__name__}: {exc}"
                    rerank_scores = [0.0] * rerank_limit

            score_map = {
                position: float(rerank_scores[position])
                for position in range(min(rerank_limit, len(rerank_scores)))
            }
            rescored = [
                self._evidence_from_payload(
                    result,
                    rank=position + 1,
                    query=request.query,
                    region=region,
                    rerank_score=score_map.get(position, 0.0),
                    freshness_days=request.freshness_days,
                    horizon=request.horizon,
                )
                for position, result in enumerate(results)
            ]
            rescored.sort(
                key=lambda item: (
                    item.final_evidence_score or 0.0,
                    item.retrieval_score,
                ),
                reverse=True,
            )

            selected: list[Evidence] = []
            source_counts: dict[str, int] = {}
            cluster_counts: dict[str, int] = {}
            document_type_counts: dict[str, int] = {}
            for item in rescored:
                source_key = item.source.lower().strip() or "unknown"
                cluster_key = str(
                    item.metadata.get("event_cluster_id") or item.document_id
                )
                type_key = str(item.document_type)
                source_limit = 3 if item.source_tier == 1 else 2
                if source_counts.get(source_key, 0) >= source_limit:
                    continue
                if cluster_counts.get(cluster_key, 0) >= 1:
                    continue
                if document_type_counts.get(type_key, 0) >= 3:
                    continue
                selected.append(item)
                source_counts[source_key] = source_counts.get(source_key, 0) + 1
                cluster_counts[cluster_key] = cluster_counts.get(cluster_key, 0) + 1
                document_type_counts[type_key] = (
                    document_type_counts.get(type_key, 0) + 1
                )
                if len(selected) >= request.top_n:
                    break

            if len(selected) < request.top_n:
                selected_ids = {item.chunk_id for item in selected}
                for item in rescored:
                    if item.chunk_id in selected_ids:
                        continue
                    selected.append(item)
                    selected_ids.add(item.chunk_id)
                    if len(selected) >= request.top_n:
                        break

            evidence = [
                item.model_copy(update={"rank": position + 1})
                for position, item in enumerate(selected[: request.top_n])
            ]
            errors = [
                error
                for error in (retrieval_error, fallback_error, rerank_error)
                if error
            ]
            status = "DEGRADED" if errors else "SUCCESS"
            return RAGSearchResponse(
                query=request.query,
                candidates=len(results),
                evidence=evidence,
                collection=self.vector_store.collection,
                errors=errors,
                retrieval_status=status,
                diagnostics={
                    **diagnostics_base,
                    "stage": "reranking",
                    "status": status,
                    "candidate_count": len(results),
                    "selected_count": len(evidence),
                    "entity_retrieval_count": entity_retrieval_count,
                    "lexical_retrieval_count": lexical_retrieval_count,
                    "filtered_search_attempted": filtered_attempted,
                    "filtered_search_failed": filtered_failed,
                    "fallback_search_attempted": fallback_attempted,
                    "retrieval_error": retrieval_error,
                    "fallback_error": fallback_error,
                    "reranking_started": True,
                    "reranking_completed": not bool(rerank_error),
                    "reranker_failed": bool(rerank_error),
                    "rerank_candidates": rerank_limit,
                    "source_diversity": len(
                        {item.source for item in evidence if item.source}
                    ),
                    "primary_source_count": sum(
                        1 for item in evidence if item.source_primary
                    ),
                    "qdrant": infrastructure,
                },
            )

        return await asyncio.gather(
            *(one(index, request) for index, request in enumerate(requests))
        )

    async def search(self, request: RAGSearchRequest) -> RAGSearchResponse:
        """Single-query wrapper over the production batch retrieval path."""
        return (await self.search_many([request]))[0]

    @staticmethod
    def _provider_status(provider: Any) -> dict[str, Any]:
        status_method = getattr(provider, "status", None)
        if callable(status_method):
            try:
                return dict(status_method())
            except Exception as exc:  # pragma: no cover - defensive
                return {"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}
        return {}

    async def corpus_status(self) -> dict[str, Any]:
        """Lightweight corpus diagnostics safe for the research request path.

        Unlike :meth:`diagnostics`, this never forces an embedding or reranker
        load, so the research report can show the real collection/vector count
        without paying for model initialization.
        """
        try:
            return await self.vector_store.quick_status()
        except Exception as exc:
            return {
                "status": "DIAGNOSTIC_FAILED",
                "collection": getattr(self.vector_store, "collection", None),
                "error": f"{type(exc).__name__}: {exc}",
            }

    async def diagnostics(self) -> dict[str, Any]:
        """Run an explicit RAG infrastructure diagnostic."""
        diagnostics: dict[str, Any] = {
            "status": "UNKNOWN",
            "embedding": {},
            "reranker": {},
            "qdrant": {},
        }
        try:
            dimension = self.embedding_provider.dimension
            diagnostics["embedding"] = {
                **self._provider_status(self.embedding_provider),
                "status": "READY",
                "model": self.embedding_provider.model_name,
                "device": self.embedding_provider.device,
                "dimension": dimension,
            }
        except Exception as exc:
            diagnostics["embedding"] = {
                "status": "FAILED",
                "error": f"{type(exc).__name__}: {exc}",
            }
            diagnostics["status"] = "EMBEDDING_FAILURE"
            return diagnostics

        diagnostics["qdrant"] = await self.vector_store.validate(dimension)
        if diagnostics["qdrant"]["status"] not in {"READY", "EMPTY_CORPUS"}:
            diagnostics["status"] = diagnostics["qdrant"]["status"]
            return diagnostics

        try:
            await asyncio.to_thread(
                self.reranker_provider.rerank,
                "RAG health check",
                ["RAG health check document"],
            )
            diagnostics["reranker"] = {
                **self._provider_status(self.reranker_provider),
                "status": "READY",
                "model": self.reranker_provider.model_name,
                "device": self.reranker_provider.device,
            }
        except Exception as exc:
            diagnostics["reranker"] = {
                **self._provider_status(self.reranker_provider),
                "status": "FAILED",
                "model": self.reranker_provider.model_name,
                "device": self.reranker_provider.device,
                "error": f"{type(exc).__name__}: {exc}",
            }
            diagnostics["status"] = "RERANKER_FAILURE"
            return diagnostics

        diagnostics["status"] = (
            "EMPTY_CORPUS"
            if diagnostics["qdrant"]["status"] == "EMPTY_CORPUS"
            else "READY"
        )
        return diagnostics

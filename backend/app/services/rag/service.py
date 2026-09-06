"""Phase 6 RAG orchestration service."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any, cast

from app.domain.schemas.rag import (
    DocumentChunk,
    Evidence,
    RAGDocument,
    RAGIngestResponse,
    RAGSearchRequest,
    RAGSearchResponse,
)
from app.services.rag.chunking import chunk_document, document_id_for
from app.services.rag.embeddings.bge_m3 import BGEEmbeddingProvider
from app.services.rag.reranking.bge import BGERerankerProvider
from app.services.rag.vector_store.qdrant import QdrantVectorStore
from app.services.research.source_registry import (
    is_primary,
    region_for_symbol,
    source_quality,
    source_tier,
)


class RAGService:
    """Coordinates chunking, embeddings, vector retrieval and reranking."""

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

    async def ingest(self, document: RAGDocument) -> RAGIngestResponse:
        if document.retrieved_at is None:
            document = document.model_copy(
                update={"retrieved_at": datetime.now(UTC)}
            )
        chunks = chunk_document(
            document,
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
        )
        vectors = await asyncio.to_thread(
            self.embedding_provider.embed,
            [chunk.content for chunk in chunks],
        )
        dimension = len(vectors[0]) if vectors else self.embedding_provider.dimension
        await self.vector_store.ensure_collection(dimension)
        points: list[dict[str, Any]] = []
        for chunk, vector in zip(chunks, vectors, strict=True):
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
        await self.vector_store.upsert(points)
        return RAGIngestResponse(
            document_id=document_id_for(document),
            chunks_ingested=len(chunks),
            embedding_dimension=dimension,
            collection=self.vector_store.collection,
        )

    async def ingest_many(
        self, documents: list[RAGDocument]
    ) -> list[RAGIngestResponse]:
        """Bulk-ingest documents: chunk all, batch-embed, then upsert once/batched.

        This avoids the previous article -> embed -> collection check -> upsert
        loop and is the preferred path for fresh-news ingestion.
        """
        if not documents:
            return []

        prepared: list[RAGDocument] = []
        for document in documents:
            if document.retrieved_at is None:
                document = document.model_copy(
                    update={"retrieved_at": datetime.now(UTC)}
                )
            prepared.append(document)

        chunks_by_document: list[tuple[RAGDocument, list[DocumentChunk]]] = []
        all_chunks: list[DocumentChunk] = []
        for document in prepared:
            chunks = chunk_document(
                document,
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
            )
            chunks_by_document.append((document, chunks))
            all_chunks.extend(chunks)

        if not all_chunks:
            return [
                RAGIngestResponse(
                    document_id=document_id_for(document),
                    chunks_ingested=0,
                    embedding_dimension=self.embedding_provider.dimension,
                    collection=self.vector_store.collection,
                )
                for document in prepared
            ]

        vectors = await asyncio.to_thread(
            self.embedding_provider.embed,
            [chunk.content for chunk in all_chunks],
        )
        dimension = len(vectors[0]) if vectors else self.embedding_provider.dimension
        await self.vector_store.ensure_collection(dimension)

        points: list[dict[str, Any]] = []
        vector_iter = iter(vectors)
        counts: dict[str, int] = {}
        for document, chunks in chunks_by_document:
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
                counts[document_id_for(document)] = (
                    counts.get(document_id_for(document), 0) + 1
                )

        await self.vector_store.upsert(points)
        return [
            RAGIngestResponse(
                document_id=document_id_for(document),
                chunks_ingested=counts.get(document_id_for(document), 0),
                embedding_dimension=dimension,
                collection=self.vector_store.collection,
            )
            for document in prepared
        ]

    @staticmethod
    def _build_filter(request: RAGSearchRequest) -> dict[str, Any] | None:
        must: list[dict[str, Any]] = []
        if request.symbol:
            must.append({"key": "symbol", "match": {"value": request.symbol}})
        if request.source:
            must.append({"key": "source", "match": {"value": request.source}})
        if request.source_tier is not None:
            must.append({"key": "source_tier", "match": {"value": request.source_tier}})
        if request.region:
            must.append({"key": "region", "match": {"value": request.region.upper()}})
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
        published_at: datetime | str | None, *, freshness_days: int | None = None
    ) -> float:
        """Return a freshness score with a meaningful long-tail decay.

        Current research should strongly prefer recent evidence. We keep a small
        non-zero floor only when the caller explicitly requests a broad historical
        window; otherwise very old documents should not remain competitive merely
        because their embeddings are similar.
        """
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
                (
                    datetime.now(UTC) - dt.astimezone(UTC)
                ).total_seconds()
                / 86400,
            )
            horizon = float(freshness_days or 365)
            # Half-life is roughly 30% of the requested horizon. A 2-year-old
            # article therefore receives very little freshness credit in current
            # research while historical queries can explicitly widen the window.
            half_life = max(30.0, horizon * 0.30)
            score = 0.5 ** (age_days / half_life)
            if freshness_days is not None and age_days > freshness_days:
                score *= 0.35
            return max(0.01, min(1.0, cast(float, score)))
        except (TypeError, ValueError, AttributeError):
            return 0.30

    @staticmethod
    def _lexical_overlap(query: str, content: str) -> float:
        import re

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
        q = {
            w
            for w in re.findall(r"[a-z0-9]+", query.lower())
            if w not in stop and len(w) > 2
        }
        c = {
            w
            for w in re.findall(r"[a-z0-9]+", content.lower())
            if w not in stop and len(w) > 2
        }
        if not q:
            return 0.0
        # Recall-oriented overlap: important query terms should appear in the
        # retrieved passage, while not punishing long financial documents.
        return len(q & c) / len(q)

    @staticmethod
    def _evidence_from_payload(
        result: dict[str, Any],
        *,
        rank: int,
        query: str,
        region: str,
        rerank_score: float,
        freshness_days: int | None = None,
    ) -> Evidence:
        payload = result.get("payload") or {}
        document_type = payload.get("document_type", "OTHER")
        source = str(payload.get("source", ""))
        url = payload.get("source_url")
        quality = float(
            payload.get("source_quality", source_quality(source, url, region))
        )
        tier = int(payload.get("source_tier", source_tier(source, url)))
        primary = bool(payload.get("source_primary", is_primary(source, url)))
        retrieval = max(0.0, min(1.0, float(result.get("score", 0.0))))
        lexical = RAGService._lexical_overlap(query, str(payload.get("content", "")))
        recency = RAGService._recency_score(
            payload.get("published_at"),
            freshness_days=freshness_days,
        )
        specificity = min(1.0, 0.35 + 0.65 * lexical)
        corroboration = min(1.0, float(payload.get("corroboration_count", 1)) / 3.0)
        rerank = max(0.0, min(1.0, float(rerank_score)))
        # Ranking deliberately gives recency + authority enough influence to
        # prevent old low-authority pages from dominating a current research task.
        final_score = (
            0.24 * retrieval
            + 0.28 * rerank
            + 0.18 * quality
            + 0.16 * recency
            + 0.08 * specificity
            + 0.04 * corroboration
            + (0.035 if primary else 0.0)
        )
        return Evidence(
            document_id=str(payload.get("document_id", "")),
            chunk_id=str(payload.get("chunk_id", result.get("id", ""))),
            content=str(payload.get("content", "")),
            title=str(payload.get("title", "")),
            source=source,
            source_url=url,
            document_type=document_type,
            symbol=payload.get("symbol"),
            published_at=payload.get("published_at"),
            retrieved_at=payload.get("retrieved_at"),
            retrieval_score=retrieval,
            rerank_score=rerank_score,
            rank=rank,
            final_evidence_score=min(1.0, final_score),
            source_quality=quality,
            source_tier=tier,
            corroboration_count=int(payload.get("corroboration_count", 1)),
            source_primary=primary,
            freshness_score=recency,
            metadata=payload,
        )

    async def search_many(
        self, requests: list[RAGSearchRequest]
    ) -> list[RAGSearchResponse]:
        """Batch query embeddings, then retrieve/rerank requests concurrently.

        This preserves per-query filtering while collapsing N embedding calls
        into one local model invocation.
        """
        if not requests:
            return []

        vectors = await asyncio.to_thread(
            self.embedding_provider.embed,
            [request.query for request in requests],
        )

        async def one(index: int, request: RAGSearchRequest) -> RAGSearchResponse:
            region = (request.region or region_for_symbol(request.symbol or "")).upper()
            candidate_limit = min(60, max(request.top_k * 2, 12))
            results = await self.vector_store.search(
                vectors[index],
                limit=candidate_limit,
                score_threshold=request.score_threshold,
                query_filter=self._build_filter(request),
            )
            if not results:
                return RAGSearchResponse(
                    query=request.query,
                    candidates=0,
                    evidence=[],
                    collection=self.vector_store.collection,
                )

            candidates = [
                self._evidence_from_payload(
                    result,
                    rank=position + 1,
                    query=request.query,
                    region=region,
                    rerank_score=0.0,
                    freshness_days=request.freshness_days,
                )
                for position, result in enumerate(results)
            ]

            # Cheap pre-rerank pruning keeps expensive cross-encoder work bounded.
            rerank_limit = min(
                len(candidates),
                max(request.top_n * 4, 16),
            )
            candidate_order = sorted(
                range(len(candidates)),
                key=lambda i: (
                    candidates[i].final_evidence_score or 0.0,
                    candidates[i].retrieval_score,
                ),
                reverse=True,
            )[:rerank_limit]

            try:
                scores_head = await asyncio.to_thread(
                    self.reranker_provider.rerank,
                    request.query,
                    [candidates[i].content for i in candidate_order],
                )
            except Exception:
                scores_head = [0.0] * len(candidate_order)

            score_map = {
                candidate_order[i]: float(scores_head[i])
                for i in range(min(len(candidate_order), len(scores_head)))
            }
            rescored = []
            for index, result in enumerate(results):
                rescored.append(
                    self._evidence_from_payload(
                        result,
                        rank=index + 1,
                        query=request.query,
                        region=region,
                        rerank_score=score_map.get(index, 0.0),
                        freshness_days=request.freshness_days,
                    )
                )
            rescored.sort(
                key=lambda item: item.final_evidence_score or 0.0,
                reverse=True,
            )

            selected: list[Evidence] = []
            source_counts: dict[str, int] = {}
            cluster_counts: dict[str, int] = {}
            for item in rescored:
                source_key = item.source.lower().strip() or "unknown"
                cluster_key = str(
                    item.metadata.get("event_cluster_id") or item.document_id
                )
                source_limit = 2 if item.source_tier != 1 else 3
                if source_counts.get(source_key, 0) >= source_limit:
                    continue
                if cluster_counts.get(cluster_key, 0) >= 1:
                    continue
                selected.append(item)
                source_counts[source_key] = source_counts.get(source_key, 0) + 1
                cluster_counts[cluster_key] = cluster_counts.get(cluster_key, 0) + 1
                if len(selected) >= max(request.top_n, 8):
                    break
            return RAGSearchResponse(
                query=request.query,
                candidates=len(results),
                evidence=selected,
                collection=self.vector_store.collection,
            )

        return await asyncio.gather(
            *(one(index, request) for index, request in enumerate(requests)),
            return_exceptions=False,
        )

    async def search(self, request: RAGSearchRequest) -> RAGSearchResponse:
        region = (request.region or region_for_symbol(request.symbol or "")).upper()
        query_vector = await asyncio.to_thread(
            self.embedding_provider.embed,
            [request.query],
        )
        # Over-retrieve so quality, freshness, reranking and diversity have room
        # to reject repetitive/low-authority candidates.
        candidate_limit = min(60, max(request.top_k * 2, request.top_k))
        results = await self.vector_store.search(
            query_vector[0],
            limit=candidate_limit,
            score_threshold=request.score_threshold,
            query_filter=self._build_filter(request),
        )
        if not results:
            return RAGSearchResponse(
                query=request.query,
                candidates=0,
                evidence=[],
                collection=self.vector_store.collection,
            )

        # Reranking is an enhancement, not a single point of failure. If the
        # local reranker fails, semantic retrieval remains usable.
        candidates = [
            self._evidence_from_payload(
                result,
                rank=index + 1,
                query=request.query,
                region=region,
                rerank_score=0.0,
                freshness_days=request.freshness_days,
            )
            for index, result in enumerate(results)
        ]
        rerank_limit = min(len(candidates), max(request.top_n * 4, 16))
        try:
            rerank_scores_head = await asyncio.to_thread(
                self.reranker_provider.rerank,
                request.query,
                [candidate.content for candidate in candidates[:rerank_limit]],
            )
        except Exception:
            rerank_scores_head = [0.0] * rerank_limit
        rerank_scores = list(rerank_scores_head) + [0.0] * (
            len(candidates) - rerank_limit
        )

        rescored = [
            self._evidence_from_payload(
                results[index],
                rank=index + 1,
                query=request.query,
                region=region,
                rerank_score=float(rerank_scores[index])
                if index < len(rerank_scores)
                else 0.0,
                freshness_days=request.freshness_days,
            )
            for index in range(len(results))
        ]
        rescored.sort(
            key=lambda item: item.final_evidence_score or 0.0,
            reverse=True,
        )

        selected: list[Evidence] = []
        source_counts: dict[str, int] = {}
        cluster_counts: dict[str, int] = {}

        # First pass: select high-quality, fresh, diverse evidence.
        for item in rescored:
            source_key = item.source.lower().strip() or "unknown"
            cluster_key = str(item.metadata.get("event_cluster_id") or item.document_id)
            source_limit = 2 if item.source_tier != 1 else 3
            if source_counts.get(source_key, 0) >= source_limit:
                continue
            if cluster_counts.get(cluster_key, 0) >= 1:
                continue
            selected.append(item)
            source_counts[source_key] = source_counts.get(source_key, 0) + 1
            cluster_counts[cluster_key] = cluster_counts.get(cluster_key, 0) + 1
            if len(selected) >= request.top_n:
                break

        # If there is a relevant Tier-1 source in the candidate set, ensure one
        # is visible unless it is materially worse than the best evidence.
        if selected and not any(item.source_tier == 1 for item in selected):
            primary = next((item for item in rescored if item.source_tier == 1), None)
            if (
                primary
                and (selected[-1].final_evidence_score or 0)
                - (primary.final_evidence_score or 0)
                <= 0.18
            ):
                selected[-1] = primary

        if len(selected) < request.top_n:
            selected_ids = {item.chunk_id for item in selected}
            for item in rescored:
                if item.chunk_id not in selected_ids:
                    selected.append(item)
                    selected_ids.add(item.chunk_id)
                if len(selected) >= request.top_n:
                    break

        evidence = [
            item.model_copy(update={"rank": index + 1})
            for index, item in enumerate(selected[: request.top_n])
        ]
        return RAGSearchResponse(
            query=request.query,
            candidates=len(results),
            evidence=evidence,
            collection=self.vector_store.collection,
        )

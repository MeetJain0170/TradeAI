"""Qdrant REST adapter with explicit RAG health and compatibility diagnostics."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx

from app.core.exceptions import InfrastructureError


class QdrantVectorStore:
    """Small, dependency-light Qdrant REST adapter.

    The adapter deliberately keeps Qdrant details out of the domain layer while
    exposing enough infrastructure diagnostics to distinguish connectivity,
    collection, dimension, indexing, and retrieval failures.
    """

    PAYLOAD_INDEXES = (
        ("symbol", "keyword"),
        ("document_type", "keyword"),
        ("source", "keyword"),
        ("event_type", "keyword"),
        ("published_at", "datetime"),
        ("region", "keyword"),
        ("source_tier", "integer"),
        ("source_primary", "bool"),
        ("source_quality", "float"),
        ("canonical_company_id", "keyword"),
        ("entity_aliases", "keyword"),
        ("entity_anchors", "keyword"),
        ("corpus_origin", "keyword"),
        ("canonical_source", "keyword"),
        ("event_cluster_id", "keyword"),
        ("content_hash", "keyword"),
    )

    def __init__(
        self,
        base_url: str,
        collection: str,
        timeout: float,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.collection = collection
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None
        self._collection_ready = False

    def _get_client(self) -> httpx.AsyncClient:
        """Return the reusable HTTP client.

        This method is intentionally synchronous. Creating an AsyncClient does
        not require awaiting it. Keeping this synchronous also makes the REST
        adapter compatible with lightweight fake clients used in unit tests.
        """
        if self._client is None or getattr(self._client, "is_closed", False):
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTP client safely."""
        if self._client is not None:
            is_closed = getattr(self._client, "is_closed", False)
            if not is_closed:
                await self._client.aclose()

        self._client = None
        self._collection_ready = False

    @staticmethod
    def _qdrant_point_id(point_id: str | int) -> str | int:
        """Normalize a point ID into a Qdrant-compatible ID."""
        if isinstance(point_id, int):
            if point_id < 0:
                raise InfrastructureError(
                    "Qdrant point IDs must be non-negative integers."
                )
            return point_id

        value = str(point_id).strip()
        if not value:
            raise InfrastructureError("Qdrant point ID cannot be empty.")

        try:
            return str(UUID(value))
        except ValueError:
            pass

        normalized = value.replace("-", "")
        if len(normalized) >= 32:
            try:
                return str(UUID(hex=normalized[:32]))
            except ValueError:
                pass

        raise InfrastructureError(
            f"Invalid Qdrant point ID '{value}'. Expected an unsigned integer, "
            "UUID, or hexadecimal hash ID."
        )

    def _normalize_points(
        self,
        points: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Validate and normalize points before sending them to Qdrant."""
        normalized: list[dict[str, Any]] = []

        for point in points:
            if not isinstance(point, dict):
                raise InfrastructureError(
                    "Each Qdrant point must be a dictionary."
                )

            if "id" not in point:
                raise InfrastructureError(
                    "Every Qdrant point needs an id."
                )

            if "vector" not in point:
                raise InfrastructureError(
                    "Every Qdrant point needs a vector."
                )

            item = dict(point)
            item["id"] = self._qdrant_point_id(point["id"])

            vector = item["vector"]

            if hasattr(vector, "tolist"):
                vector = vector.tolist()

            if not isinstance(vector, list):
                raise InfrastructureError(
                    "Qdrant vectors must be JSON lists."
                )

            item["vector"] = vector

            payload = item.get("payload")

            if payload is None:
                item["payload"] = {}
            elif not isinstance(payload, dict):
                raise InfrastructureError(
                    "Qdrant point payload must be a dictionary."
                )

            normalized.append(item)

        return normalized

    async def health(self) -> bool:
        """Return whether Qdrant is reachable."""
        try:
            client = self._get_client()

            response = await client.get(
                f"{self.base_url}/collections"
            )

            return response.is_success

        except httpx.HTTPError:
            return False

    async def collection_info(self) -> dict[str, Any] | None:
        """Return the raw collection result.

        Returns:
            Collection information when the collection exists.
            None when Qdrant returns HTTP 404.
        """
        try:
            client = self._get_client()

            response = await client.get(
                f"{self.base_url}/collections/{self.collection}"
            )

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                f"Unable to inspect Qdrant collection "
                f"'{self.collection}'."
            ) from exc

        if response.status_code == 404:
            return None

        if not response.is_success:
            raise InfrastructureError(
                "Qdrant collection inspection failed with HTTP "
                f"{response.status_code}: {response.text}"
            )

        body = response.json()

        result = (
            body.get("result", {})
            if isinstance(body, dict)
            else {}
        )

        if not isinstance(result, dict):
            raise InfrastructureError(
                "Qdrant returned malformed collection data."
            )

        return result

    @staticmethod
    def _vector_dimension(
        info: dict[str, Any],
    ) -> int | None:
        """Extract vector dimension from Qdrant collection information."""
        config = info.get("config", {})

        params = (
            config.get("params", {})
            if isinstance(config, dict)
            else {}
        )

        vectors = (
            params.get("vectors", {})
            if isinstance(params, dict)
            else {}
        )

        if not isinstance(vectors, dict):
            return None

        size = vectors.get("size")

        return int(size) if size is not None else None

    async def count(
        self,
        query_filter: dict[str, Any] | None = None,
    ) -> int:
        """Count points in the collection."""
        try:
            client = self._get_client()

            payload: dict[str, Any] = {
                "exact": True,
            }

            if query_filter:
                payload["filter"] = query_filter

            response = await client.post(
                f"{self.base_url}/collections/"
                f"{self.collection}/points/count",
                json=payload,
            )

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                "Unable to count Qdrant points."
            ) from exc

        if not response.is_success:
            raise InfrastructureError(
                "Qdrant point count failed with HTTP "
                f"{response.status_code}: {response.text}"
            )

        body = response.json()

        result = (
            body.get("result", {})
            if isinstance(body, dict)
            else {}
        )

        if isinstance(result, dict):
            return int(result.get("count", 0))

        return 0

    async def _ensure_payload_index(
        self,
        client: httpx.AsyncClient,
        field: str,
        schema: str,
    ) -> None:
        """Create one Qdrant payload index if necessary."""
        response = await client.put(
            f"{self.base_url}/collections/"
            f"{self.collection}/index",
            json={
                "field_name": field,
                "field_schema": schema,
            },
        )

        if response.is_success or response.status_code == 409:
            return

        if (
            response.status_code == 400
            and "already exists" in response.text.lower()
        ):
            return

        raise InfrastructureError(
            f"Unable to create Qdrant payload index '{field}' "
            f"(HTTP {response.status_code}): {response.text}"
        )

    async def _ensure_payload_indexes(
        self,
        client: httpx.AsyncClient,
    ) -> None:
        """Ensure all required payload indexes exist."""
        for field, schema in self.PAYLOAD_INDEXES:
            await self._ensure_payload_index(
                client,
                field,
                schema,
            )

    async def ensure_collection(
        self,
        dimension: int,
    ) -> None:
        """Create/validate the collection and ensure payload indexes."""
        if dimension <= 0:
            raise InfrastructureError(
                "Embedding dimension must be positive."
            )

        info = await self.collection_info()
        client = self._get_client()

        if info is not None:
            existing_size = self._vector_dimension(info)

            if existing_size is None:
                raise InfrastructureError(
                    f"Qdrant collection '{self.collection}' "
                    "does not expose a vector dimension."
                )

            if existing_size != dimension:
                raise InfrastructureError(
                    f"Qdrant collection '{self.collection}' has "
                    f"vector size {existing_size}, expected {dimension}."
                )

            await self._ensure_payload_indexes(client)

            self._collection_ready = True
            return

        try:
            response = await client.put(
                f"{self.base_url}/collections/"
                f"{self.collection}",
                json={
                    "vectors": {
                        "size": dimension,
                        "distance": "Cosine",
                    }
                },
            )

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                "Unable to create Qdrant collection."
            ) from exc

        if (
            not response.is_success
            and response.status_code != 409
        ):
            raise InfrastructureError(
                f"Unable to create Qdrant collection "
                f"'{self.collection}' "
                f"(HTTP {response.status_code}): "
                f"{response.text}"
            )

        await self._ensure_payload_indexes(client)

        self._collection_ready = True

    async def validate(
        self,
        expected_dimension: int,
    ) -> dict[str, Any]:
        """Validate infrastructure without mutating Qdrant."""
        diagnostics: dict[str, Any] = {
            "status": "UNKNOWN",
            "collection": self.collection,
            "expected_dimension": expected_dimension,
            "actual_dimension": None,
            "vector_count": 0,
            "collection_exists": False,
            "qdrant_reachable": False,
            "payload_schema": {},
            "missing_payload_indexes": [],
            "errors": [],
        }

        try:
            diagnostics["qdrant_reachable"] = await self.health()

            if not diagnostics["qdrant_reachable"]:
                diagnostics["status"] = "QDRANT_UNAVAILABLE"
                diagnostics["errors"] = [
                    "Qdrant is not reachable."
                ]
                return diagnostics

            info = await self.collection_info()

            if info is None:
                diagnostics["status"] = "COLLECTION_MISSING"
                diagnostics["errors"] = [
                    f"Collection '{self.collection}' "
                    "does not exist."
                ]
                return diagnostics

            diagnostics["collection_exists"] = True

            actual = self._vector_dimension(info)

            diagnostics["actual_dimension"] = actual

            if actual != expected_dimension:
                diagnostics["status"] = "DIMENSION_MISMATCH"
                diagnostics["errors"] = [
                    f"Expected {expected_dimension} dimensions "
                    f"but Qdrant contains {actual}."
                ]
                return diagnostics

            diagnostics["vector_count"] = await self.count()

            config = info.get("config", {})

            if isinstance(config, dict):
                params = config.get("params", {})

                if isinstance(params, dict):
                    vectors = params.get("vectors", {})

                    if isinstance(vectors, dict):
                        diagnostics["distance"] = vectors.get(
                            "distance"
                        )

            payload_schema = info.get(
                "payload_schema",
                {},
            )

            if isinstance(payload_schema, dict):
                diagnostics["payload_schema"] = payload_schema

            missing = [
                field
                for field, _schema in self.PAYLOAD_INDEXES
                if field not in diagnostics["payload_schema"]
            ]

            diagnostics["missing_payload_indexes"] = missing

            diagnostics["status"] = (
                "EMPTY_CORPUS"
                if diagnostics["vector_count"] == 0
                else "READY"
            )

            return diagnostics

        except Exception as exc:
            diagnostics["status"] = "QDRANT_DIAGNOSTIC_FAILED"
            diagnostics["errors"] = [
                f"{type(exc).__name__}: {exc}"
            ]
            return diagnostics

    async def quick_status(self) -> dict[str, Any]:
        """Report collection/dimension/count without needing the expected size.

        Used on the research request path so diagnostics can show the real
        corpus state without forcing an embedding-model load.
        """
        diagnostics: dict[str, Any] = {
            "status": "UNKNOWN",
            "collection": self.collection,
            "collection_exists": False,
            "vector_count": 0,
            "dimension": None,
            "actual_dimension": None,
            "expected_dimension": None,
            "qdrant_reachable": False,
            "errors": [],
        }
        try:
            diagnostics["qdrant_reachable"] = await self.health()
            if not diagnostics["qdrant_reachable"]:
                diagnostics["status"] = "QDRANT_UNAVAILABLE"
                diagnostics["errors"] = ["Qdrant is not reachable."]
                return diagnostics
            info = await self.collection_info()
            if info is None:
                diagnostics["status"] = "COLLECTION_MISSING"
                diagnostics["errors"] = [
                    f"Collection '{self.collection}' does not exist."
                ]
                return diagnostics
            diagnostics["collection_exists"] = True
            dimension = self._vector_dimension(info)
            diagnostics["dimension"] = dimension
            diagnostics["actual_dimension"] = dimension
            diagnostics["expected_dimension"] = dimension
            diagnostics["vector_count"] = await self.count()
            diagnostics["status"] = (
                "EMPTY_CORPUS" if diagnostics["vector_count"] == 0 else "READY"
            )
        except Exception as exc:
            diagnostics["status"] = "DIAGNOSTIC_FAILED"
            diagnostics["errors"] = [f"{type(exc).__name__}: {exc}"]
        return diagnostics

    async def upsert(
        self,
        points: list[dict[str, Any]],
    ) -> None:
        """Upsert vectors into Qdrant."""
        if not points:
            return

        normalized_points = self._normalize_points(points)

        try:
            client = self._get_client()

            response = await client.put(
                f"{self.base_url}/collections/"
                f"{self.collection}/points?wait=true",
                json={
                    "points": normalized_points,
                },
            )

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                "Unable to write vectors to Qdrant."
            ) from exc

        if not response.is_success:
            raise InfrastructureError(
                "Qdrant upsert failed with HTTP "
                f"{response.status_code}: {response.text}"
            )

    async def scroll(
        self,
        *,
        query_filter: dict[str, Any] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Return payload-bearing points for lexical fallback."""
        if limit <= 0:
            return []

        payload: dict[str, Any] = {
            "limit": min(limit, 500),
            "with_payload": True,
            "with_vector": False,
        }

        if query_filter:
            payload["filter"] = query_filter

        try:
            client = self._get_client()

            response = await client.post(
                f"{self.base_url}/collections/"
                f"{self.collection}/points/scroll",
                json=payload,
            )

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                f"Unable to scroll Qdrant collection "
                f"'{self.collection}'."
            ) from exc

        if not response.is_success:
            raise InfrastructureError(
                "Qdrant scroll failed with HTTP "
                f"{response.status_code}: {response.text}"
            )

        body = response.json()

        result = (
            body.get("result", {})
            if isinstance(body, dict)
            else {}
        )

        points = (
            result.get("points", [])
            if isinstance(result, dict)
            else []
        )

        return points if isinstance(points, list) else []

    async def search(
        self,
        vector: list[float],
        *,
        limit: int,
        score_threshold: float | None = None,
        query_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Search Qdrant using the modern API with legacy fallback."""
        if limit <= 0:
            raise InfrastructureError(
                "Qdrant search limit must be positive."
            )

        if hasattr(vector, "tolist"):
            vector = vector.tolist()

        if not isinstance(vector, list):
            raise InfrastructureError(
                "Qdrant search vector must be a JSON list."
            )

        payload: dict[str, Any] = {
            "query": vector,
            "limit": limit,
            "with_payload": True,
        }

        if score_threshold is not None:
            payload["score_threshold"] = score_threshold

        if query_filter:
            payload["filter"] = query_filter

        try:
            client = self._get_client()

            response = await client.post(
                f"{self.base_url}/collections/"
                f"{self.collection}/points/query",
                json=payload,
            )

            # A 400 with a filter can indicate an unavailable or
            # stale payload index. Retry without the filter so the
            # caller can apply deterministic entity validation.
            if response.status_code == 400 and query_filter:
                fallback_payload: dict[str, Any] = {
                    "query": vector,
                    "limit": limit,
                    "with_payload": True,
                }

                if score_threshold is not None:
                    fallback_payload["score_threshold"] = (
                        score_threshold
                    )

                response = await client.post(
                    f"{self.base_url}/collections/"
                    f"{self.collection}/points/query",
                    json=fallback_payload,
                )

            # Older Qdrant versions expose /points/search instead
            # of /points/query.
            if response.status_code in {404, 405}:
                legacy_payload: dict[str, Any] = {
                    "vector": vector,
                    "limit": limit,
                    "with_payload": True,
                }

                if score_threshold is not None:
                    legacy_payload["score_threshold"] = (
                        score_threshold
                    )

                if query_filter:
                    legacy_payload["filter"] = query_filter

                response = await client.post(
                    f"{self.base_url}/collections/"
                    f"{self.collection}/points/search",
                    json=legacy_payload,
                )

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                f"Unable to search Qdrant collection "
                f"'{self.collection}': {exc}"
            ) from exc

        if not response.is_success:
            raise InfrastructureError(
                "Qdrant search failed with HTTP "
                f"{response.status_code}: {response.text}"
            )

        body = response.json()

        result = (
            body.get("result", {})
            if isinstance(body, dict)
            else {}
        )

        # Modern Qdrant:
        #
        # {
        #     "result": {
        #         "points": [...]
        #     }
        # }
        if isinstance(result, dict):
            points = result.get("points", [])

            return (
                points
                if isinstance(points, list)
                else []
            )

        # Legacy Qdrant:
        #
        # {
        #     "result": [...]
        # }
        if isinstance(result, list):
            return result

        raise InfrastructureError(
            "Qdrant returned a malformed search response: "
            "expected result.points or result[]."
        )
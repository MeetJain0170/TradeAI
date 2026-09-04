"""Small Qdrant REST adapter without coupling the domain to qdrant-client."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import httpx

from app.core.exceptions import InfrastructureError


class QdrantVectorStore:
    """Qdrant REST infrastructure adapter.

    The domain/application layer may use deterministic SHA-256 identifiers for
    documents and chunks. Qdrant point IDs, however, must be either an unsigned
    integer or a UUID. This adapter therefore converts deterministic hash IDs
    into deterministic UUIDs before writing them to Qdrant.
    """

    PAYLOAD_INDEXES = (
        ("symbol", "keyword"),
        ("document_type", "keyword"),
        ("source", "keyword"),
        ("event_type", "keyword"),
        ("published_at", "datetime"),
    )

    def __init__(self, base_url: str, collection: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.collection = collection
        self.timeout = timeout

    @staticmethod
    def _qdrant_point_id(point_id: str | int) -> str | int:
        """Return a Qdrant-compatible deterministic point ID.

        Integer IDs are already valid and are returned unchanged.

        UUID strings are returned unchanged.

        Hash-based application IDs (for example SHA-256 hex strings) are
        deterministically converted into UUIDs. The original application ID
        should remain in the payload as `chunk_id` / `document_id`.
        """
        if isinstance(point_id, int):
            if point_id < 0:
                raise InfrastructureError(
                    "Qdrant point IDs must be non-negative integers."
                )
            return point_id

        value = str(point_id).strip()

        if not value:
            raise InfrastructureError("Qdrant point ID cannot be empty.")

        # Already a valid UUID.
        try:
            return str(UUID(value))
        except ValueError:
            pass

        # Deterministic hash/application identifier.
        # SHA-256 IDs are at least 32 hexadecimal characters. We use the
        # first 128 bits to construct a valid UUID while retaining the full
        # original ID in the payload.
        try:
            normalized = value.replace("-", "")

            if len(normalized) >= 32:
                uuid_value = UUID(hex=normalized[:32])
                return str(uuid_value)

        except ValueError:
            pass

        raise InfrastructureError(
            f"Invalid Qdrant point ID '{value}'. "
            "Expected an unsigned integer, UUID, or hexadecimal hash ID."
        )

    def _normalize_points(
        self,
        points: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Normalize application points into Qdrant-compatible points."""
        normalized: list[dict[str, Any]] = []

        for point in points:
            if not isinstance(point, dict):
                raise InfrastructureError(
                    "Each Qdrant point must be a dictionary."
                )

            if "id" not in point:
                raise InfrastructureError(
                    "Every Qdrant point must contain an 'id'."
                )

            normalized_point = dict(point)
            normalized_point["id"] = self._qdrant_point_id(point["id"])

            if "vector" not in normalized_point:
                raise InfrastructureError(
                    "Every Qdrant point must contain a 'vector'."
                )

            vector = normalized_point["vector"]

            # Convert tuples / array-like values that expose tolist().
            if hasattr(vector, "tolist"):
                vector = vector.tolist()

            if not isinstance(vector, list):
                raise InfrastructureError(
                    "Qdrant vectors must be JSON-compatible lists."
                )

            normalized_point["vector"] = vector

            if "payload" in normalized_point:
                payload = normalized_point["payload"]

                if payload is None:
                    normalized_point["payload"] = {}
                elif not isinstance(payload, dict):
                    raise InfrastructureError(
                        "Qdrant point payload must be a dictionary."
                    )

            normalized.append(normalized_point)

        return normalized

    async def health(self) -> bool:
        """Return whether Qdrant is reachable."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    f"{self.base_url}/collections"
                )

            return response.is_success

        except httpx.HTTPError:
            return False

    async def _ensure_payload_index(
        self,
        client: httpx.AsyncClient,
        field: str,
        schema: str,
    ) -> None:
        """Create a Qdrant payload index if it does not already exist."""
        response = await client.put(
            f"{self.base_url}/collections/{self.collection}/index",
            json={
                "field_name": field,
                "field_schema": schema,
            },
        )

        if response.is_success or response.status_code == 409:
            return

        raise InfrastructureError(
            f"Unable to create Qdrant payload index '{field}' "
            f"(HTTP {response.status_code}): {response.text}"
        )

    async def _ensure_payload_indexes(
        self,
        client: httpx.AsyncClient,
    ) -> None:
        """Ensure all RAG filtering indexes exist."""
        for field, schema in self.PAYLOAD_INDEXES:
            await self._ensure_payload_index(
                client,
                field,
                schema,
            )

    async def ensure_collection(self, dimension: int) -> None:
        """Ensure the collection exists and has the expected vector size."""
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    f"{self.base_url}/collections/{self.collection}"
                )

                if response.is_success:
                    existing = (
                        response.json()
                        .get("result", {})
                        .get("config", {})
                        .get("params", {})
                    )

                    vectors = existing.get("vectors", {})

                    existing_size = (
                        vectors.get("size")
                        if isinstance(vectors, dict)
                        else None
                    )

                    if (
                        existing_size is not None
                        and int(existing_size) != dimension
                    ):
                        raise InfrastructureError(
                            f"Qdrant collection '{self.collection}' "
                            f"has vector size {existing_size}, "
                            f"expected {dimension}."
                        )

                    await self._ensure_payload_indexes(client)
                    return

                if response.status_code != 404:
                    raise InfrastructureError(
                        "Qdrant collection check failed with "
                        f"HTTP {response.status_code}: {response.text}"
                    )

                create = await client.put(
                    f"{self.base_url}/collections/{self.collection}",
                    json={
                        "vectors": {
                            "size": dimension,
                            "distance": "Cosine",
                        }
                    },
                )

                if not create.is_success:
                    raise InfrastructureError(
                        f"Unable to create Qdrant collection "
                        f"'{self.collection}' "
                        f"(HTTP {create.status_code}): {create.text}"
                    )

                await self._ensure_payload_indexes(client)

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                "Unable to connect to Qdrant."
            ) from exc

    async def upsert(
        self,
        points: list[dict[str, Any]],
    ) -> None:
        """Insert or replace vectors in Qdrant."""
        if not points:
            return

        normalized_points = self._normalize_points(points)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.put(
                    f"{self.base_url}/collections/"
                    f"{self.collection}/points?wait=true",
                    json={
                        "points": normalized_points,
                    },
                )

            if not response.is_success:
                raise InfrastructureError(
                    "Qdrant upsert failed with "
                    f"HTTP {response.status_code}: {response.text}"
                )

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                "Unable to write vectors to Qdrant."
            ) from exc

    async def search(
        self,
        vector: list[float],
        *,
        limit: int,
        score_threshold: float | None = None,
        query_filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Search Qdrant using cosine similarity."""
        if limit <= 0:
            raise InfrastructureError(
                "Qdrant search limit must be greater than zero."
            )

        if hasattr(vector, "tolist"):
            vector = vector.tolist()

        if not isinstance(vector, list):
            raise InfrastructureError(
                "Qdrant search vector must be a JSON-compatible list."
            )

        payload: dict[str, Any] = {
            "vector": vector,
            "limit": limit,
            "with_payload": True,
        }

        if score_threshold is not None:
            payload["score_threshold"] = score_threshold

        if query_filter:
            payload["filter"] = query_filter

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/collections/"
                    f"{self.collection}/points/search",
                    json=payload,
                )

            if not response.is_success:
                raise InfrastructureError(
                    "Qdrant search failed with "
                    f"HTTP {response.status_code}: {response.text}"
                )

            result = response.json().get("result", [])

            return result if isinstance(result, list) else []

        except httpx.HTTPError as exc:
            raise InfrastructureError(
                "Unable to search Qdrant."
            ) from exc
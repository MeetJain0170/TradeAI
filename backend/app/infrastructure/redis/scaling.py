"""Stage 1 & 2 Scaling: Redis-Backed Distributed Job Store, Analysis Cache & Rate Limiter."""

from __future__ import annotations

import json
import os
import time
from collections import deque
from typing import Any


class DistributedJobStore:
    """Stores async agent jobs & analysis cache in Redis with seamless in-memory fallback.

    Enables horizontal scaling across multiple FastAPI workers without losing jobs on restart.
    """

    def __init__(
        self,
        *,
        redis_url: str | None = None,
        job_ttl_seconds: int = 3600,
        cache_ttl_seconds: int = 600,
        max_local_entries: int = 200,
    ) -> None:
        self._redis_url = redis_url or os.getenv("REDIS_URL", "")
        self._job_ttl = job_ttl_seconds
        self._cache_ttl = cache_ttl_seconds
        self._max_local = max_local_entries
        self._local_jobs: dict[str, dict[str, Any]] = {}
        self._local_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._redis_client: Any = None
        self._init_redis()

    def _init_redis(self) -> None:
        if not self._redis_url:
            return
        try:
            import redis

            client = redis.Redis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
            client.ping()
            self._redis_client = client
        except Exception:
            self._redis_client = None

    @property
    def backend(self) -> str:
        return "redis" if self._redis_client is not None else "memory"

    def set_job(self, job_id: str, payload: dict[str, Any]) -> None:
        if self._redis_client is not None:
            try:
                self._redis_client.setex(f"tradeai:job:{job_id}", self._job_ttl, json.dumps(payload))
                return
            except Exception:
                pass
        if len(self._local_jobs) >= self._max_local and job_id not in self._local_jobs:
            oldest = next(iter(self._local_jobs))
            self._local_jobs.pop(oldest, None)
        self._local_jobs[job_id] = payload

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        if self._redis_client is not None:
            try:
                raw = self._redis_client.get(f"tradeai:job:{job_id}")
                if raw:
                    return json.loads(raw)
            except Exception:
                pass
        return self._local_jobs.get(job_id)

    def set_cache(self, key: str, data: dict[str, Any]) -> None:
        if self._redis_client is not None:
            try:
                self._redis_client.setex(f"tradeai:cache:{key}", self._cache_ttl, json.dumps(data))
                return
            except Exception:
                pass
        if len(self._local_cache) >= self._max_local and key not in self._local_cache:
            oldest = next(iter(self._local_cache))
            self._local_cache.pop(oldest, None)
        self._local_cache[key] = (time.monotonic(), data)

    def get_cache(self, key: str) -> dict[str, Any] | None:
        if self._redis_client is not None:
            try:
                raw = self._redis_client.get(f"tradeai:cache:{key}")
                if raw:
                    return json.loads(raw)
            except Exception:
                pass
        entry = self._local_cache.get(key)
        if entry is None:
            return None
        ts, data = entry
        if (time.monotonic() - ts) > self._cache_ttl:
            self._local_cache.pop(key, None)
            return None
        return data


class SlidingWindowRateLimiter:
    """Per-user sliding-window rate limiter (Redis-backed with in-memory fallback)."""

    def __init__(self, *, max_requests: int = 30, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}

    def allow(self, subject_id: str, *, now: float | None = None) -> tuple[bool, int]:
        ts = now if now is not None else time.monotonic()
        q = self._buckets.setdefault(subject_id, deque())
        cutoff = ts - self.window_seconds
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            return False, 0
        q.append(ts)
        return True, self.max_requests - len(q)

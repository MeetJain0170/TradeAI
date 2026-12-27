"""Unit tests for Stage 1 & 2 Scaling (Redis Job Store, Rate Limiter, int8 Quantization, Cloud Burst)."""

from __future__ import annotations

from app.infrastructure.redis.scaling import DistributedJobStore, SlidingWindowRateLimiter
from app.services.agents.llm_router import select_llm_route
from app.services.rag.quantization import build_int8_quantization_config, build_tenant_filter


def test_distributed_job_store_memory_fallback() -> None:
    store = DistributedJobStore(redis_url="", job_ttl_seconds=60, cache_ttl_seconds=60)
    assert store.backend == "memory"
    store.set_job("j1", {"status": "RUNNING", "progress_pct": 20})
    assert store.get_job("j1") == {"status": "RUNNING", "progress_pct": 20}
    store.set_cache("k1", {"symbol": "RELIANCE.NS"})
    assert store.get_cache("k1") == {"symbol": "RELIANCE.NS"}


def test_sliding_window_rate_limiter() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=10)
    assert limiter.allow("u1", now=100.0) == (True, 2)
    assert limiter.allow("u1", now=101.0) == (True, 1)
    assert limiter.allow("u1", now=102.0) == (True, 0)
    assert limiter.allow("u1", now=103.0) == (False, 0)
    # After 10s window expires, requests are allowed again
    assert limiter.allow("u1", now=113.0) == (True, 2)


def test_qdrant_int8_quantization_and_tenant_filter() -> None:
    q = build_int8_quantization_config()
    assert q["scalar"]["type"] == "int8"
    assert q["scalar"]["always_ram"] is True

    flt = build_tenant_filter("RELIANCE.NS", user_id="user-42", include_public=True)
    assert flt["must"][0]["match"]["value"] == "RELIANCE.NS"
    assert len(flt["must"][1]["should"]) == 2


def test_llm_router_cloud_burst_under_high_queue_depth() -> None:
    normal = select_llm_route("TechnicalAnalysisAgent", default_model="qwen3:8b", fast_model="qwen3:4b", burst_model="gemini-2.5-flash", queue_depth=2)
    burst = select_llm_route("TechnicalAnalysisAgent", default_model="qwen3:8b", fast_model="qwen3:4b", burst_model="gemini-2.5-flash", queue_depth=8)
    assert normal.tier == "fast"
    assert burst.tier == "cloud_burst"
    assert burst.model == "gemini-2.5-flash"

from datetime import UTC, datetime, timedelta

from app.domain.schemas.rag import RAGSearchRequest
from app.services.rag.service import RAGService
from app.services.research.dedup import deduplicate
from app.services.research.source_registry import (
    is_primary,
    source_quality,
    source_tier,
)


def test_source_registry_prefers_primary_sources():
    # Tier 0 marks official exchanges/regulators, which outrank every publisher.
    assert source_tier("NSE", "https://www.nseindia.com/example") == 0
    assert is_primary("NSE", "https://www.nseindia.com/example")
    assert source_quality("NSE", "https://www.nseindia.com/example", "IN") > 0.95


def test_rag_request_supports_freshness_and_tier():
    request = RAGSearchRequest(
        query="RattanIndia debt",
        symbol="RTNPOWER.NS",
        source_tier=1,
        freshness_days=365,
        top_k=20,
        top_n=8,
    )
    assert request.source_tier == 1
    assert request.freshness_days == 365


def test_recency_decay_penalizes_old_documents():
    now = datetime.now(UTC)
    fresh = RAGService._recency_score(now.isoformat(), freshness_days=365)
    old = RAGService._recency_score(
        (now - timedelta(days=365 * 5)).isoformat(),
        freshness_days=365,
    )
    assert fresh > old
    assert old < 0.10


def test_dedup_clusters_paraphrased_same_event_with_numeric_anchor():
    from app.domain.schemas.research import NewsArticle

    now = datetime.now(UTC)
    common = {
        "symbol": "RTNPOWER.NS",
        "company": "RattanIndia Power",
        "retrieved_at": now,
        "published_at": now,
        "metadata": {"event_type": "governance", "source_quality": 0.9},
    }
    articles = [
        NewsArticle(
            id="a",
            title="RattanIndia Power promoters release 2,097,598,310 shares from NDU",
            content="Shares linked to the Rs 550 crore loan were released.",
            source="Business Standard",
            source_url="https://example.com/a",
            **common,
        ),
        NewsArticle(
            id="b",
            title=(
                "RattanIndia promoters' 2,097,598,310 shares released from "
                "NDU linked to Rs 550 crore loan"
            ),
            content="The promoter shares were released following the loan obligation.",
            source="Sahi",
            source_url="https://example.com/b",
            **common,
        ),
    ]
    result = deduplicate(articles)
    assert len(result) == 1
    assert result[0].metadata["corroboration_count"] == 2


def test_lexical_overlap_does_not_get_artificial_specificity_floor():
    assert RAGService._lexical_overlap(
        "Reliance earnings revenue",
        "Toyota vehicle production and sales",
    ) == 0.0

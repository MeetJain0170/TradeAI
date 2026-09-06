from datetime import UTC, datetime

from app.domain.schemas.research import NewsArticle, ResearchRequest
from app.services.research.dedup import deduplicate
from app.services.research.sentiment import analyze


def article(title: str, content: str, url: str) -> NewsArticle:
    return NewsArticle(
        id=title,
        title=title,
        content=content,
        source="test",
        source_url=url,
        symbol="TEST.NS",
        retrieved_at=datetime.now(UTC),
    )


def test_deduplicate_removes_same_title_and_content() -> None:
    items = [
        article("Strong growth", "profits rise", "https://a.example/1"),
        article("Strong growth", "profits rise", "https://b.example/2"),
    ]
    assert len(deduplicate(items)) == 1


def test_sentiment_aggregation_is_deterministic() -> None:
    items, summary = analyze(
        [
            article(
                "Strong profit growth",
                "record gains and expansion",
                "https://a.example",
            )
        ]
    )
    assert items[0].sentiment_label == "positive"
    assert summary.positive == 1
    assert summary.negative == 0


def test_research_request_rejects_top_n_above_top_k() -> None:
    try:
        ResearchRequest(symbol="TEST.NS", question="outlook", top_k=2, top_n=3)
    except ValueError:
        return
    raise AssertionError("Expected validation error")

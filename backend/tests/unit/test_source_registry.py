from app.services.research.source_registry import source_quality, source_tier


def test_indian_primary_source_ranks_above_aggregator() -> None:
    assert source_quality(
        "NSE", "https://www.nseindia.com/example", "IN"
    ) > source_quality("Simply Wall St", "https://simplywall.st/example", "IN")
    assert source_tier("NSE", "https://www.nseindia.com/example") == 1
    assert source_tier("Moneycontrol", "https://www.moneycontrol.com/example") == 2


def test_known_nvidia_identity_uses_us_region() -> None:
    from app.services.research.entity import resolve_company

    assert resolve_company("NVDA.NS").region == "US"
    assert resolve_company("RELIANCE.NS").region == "IN"


def test_source_name_resolves_when_discovery_url_is_google_news() -> None:
    from app.services.research.source_registry import (
        canonical_source,
        source_quality,
    )

    assert canonical_source(
        "Reuters", "https://news.google.com/rss/articles/example"
    ) == "Reuters"
    assert source_quality(
        "Reuters", "https://news.google.com/rss/articles/example", "IN"
    ) > 0.9

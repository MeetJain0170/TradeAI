from app.services.research.source_registry import source_quality, source_tier


def test_indian_primary_source_ranks_above_aggregator() -> None:
    assert source_quality(
        "NSE", "https://www.nseindia.com/example", "IN"
    ) > source_quality("Simply Wall St", "https://simplywall.st/example", "IN")
    assert source_tier("NSE", "https://www.nseindia.com/example") == 1
    assert source_tier("Moneycontrol", "https://www.moneycontrol.com/example") == 2

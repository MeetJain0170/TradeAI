"""Unit tests for QA polish & Strategic News Intelligence improvements."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.exceptions import ValidationError
from app.services.market_data.types import RawOHLCV
from app.services.market_data.validator import MarketDataValidator
from app.services.research.evidence_selection import (
    SelectionPolicy,
    classify_evidence_role,
    classify_strategic_tier,
    select_evidence,
)


def _make_bar(
    *,
    o: str,
    h: str,
    l: str,
    c: str,
    symbol: str = "CUBEXTUB.NS",
    vol: int = 50000,
    offset_days: int = 1,
) -> RawOHLCV:
    return RawOHLCV(
        symbol=symbol,
        timestamp=datetime.now(UTC) - timedelta(days=offset_days),
        open=Decimal(o),
        high=Decimal(h),
        low=Decimal(l),
        close=Decimal(c),
        volume=vol,
        interval="1d",
        provider="yahoo",
        provider_symbol=symbol,
    )


def test_sanitize_cubextub_minor_ohlc_drift() -> None:
    """Exact CUBEXTUB.NS failing bar (open=215.60 < low=216.60) sanitizes cleanly."""
    bar = _make_bar(o="215.60", h="224.16", l="216.60", c="220.10")
    cleaned = MarketDataValidator.sanitize_bar(bar)
    assert cleaned.low == Decimal("215.60")
    assert cleaned.high == Decimal("224.16")
    MarketDataValidator.validate_bar(cleaned)


def test_validate_batch_skips_corrupt_bar_instead_of_crashing_chart() -> None:
    """Corrupt negative-volume bar is skipped while valid & sanitized bars survive."""
    good = _make_bar(o="215.60", h="224.16", l="216.60", c="220.10", offset_days=2)
    corrupt = _make_bar(o="200.00", h="210.00", l="195.00", c="205.00", vol=-10, offset_days=1)
    result = MarketDataValidator.validate_batch([good, corrupt])
    assert len(result) == 1
    assert result[0].low == Decimal("215.60")


def test_sanitize_still_rejects_extreme_corruption() -> None:
    """Extreme >25% single-bar envelope jump is NOT silently hidden."""
    extreme = _make_bar(o="50.00", h="224.16", l="216.60", c="220.10")
    cleaned = MarketDataValidator.sanitize_bar(extreme)
    with pytest.raises(ValidationError):
        MarketDataValidator.validate_bar(cleaned)


def test_strategic_tier_separates_growth_from_routine_nse_noise() -> None:
    """Acquisitions & order wins = STRATEGIC_HIGH; General Updates & Scrutinizers = ROUTINE_NOISE."""
    acq = SimpleNamespace(
        title="Cubex Tubings Limited NSE Filing: Outcome of Board Meeting",
        content="Proposed Acquisition Of A Controlling Stake In Ram Copper Tube Private Limited.",
        source="NSE India",
        document_type="EXCHANGE_FILING",
        source_tier=1,
        metadata={},
    )
    order = SimpleNamespace(
        title="Cubex Tubings Limited NSE Filing: Bagging/Receiving of orders/contracts",
        content="Company has received new export order contract.",
        source="NSE India",
        document_type="EXCHANGE_FILING",
        source_tier=1,
        metadata={},
    )
    routine_1 = SimpleNamespace(
        title="Cubex Tubings Limited NSE Filing: General Updates",
        content="Cubex Tubings Limited has informed the Exchange about General Updates.",
        source="NSE India",
        document_type="EXCHANGE_FILING",
        source_tier=1,
        metadata={},
    )
    routine_2 = SimpleNamespace(
        title="Cubex Tubings Limited NSE Filing: Shareholders meeting",
        content="Submitted Scrutinizers report of Extraordinary General Meeting regarding voting results.",
        source="NSE India",
        document_type="EXCHANGE_FILING",
        source_tier=1,
        metadata={},
    )
    assert classify_strategic_tier(acq) == "STRATEGIC_HIGH"
    assert classify_evidence_role(acq) == "DECISION"
    assert classify_strategic_tier(order) == "STRATEGIC_HIGH"
    assert classify_evidence_role(order) == "DECISION"
    assert classify_strategic_tier(routine_1) == "ROUTINE_NOISE"
    assert classify_evidence_role(routine_1) == "CONTEXT"
    assert classify_strategic_tier(routine_2) == "ROUTINE_NOISE"
    assert classify_evidence_role(routine_2) == "CONTEXT"


def test_source_diversity_cap_prevents_single_source_monopoly() -> None:
    """When >=3 distinct sources exist, no single source can monopolize selected evidence."""
    now = datetime.now(UTC)
    items = []
    # 8 NSE items + 2 Economic Times + 2 Moneycontrol + 2 Mint = 14 total
    for i in range(8):
        items.append(
            SimpleNamespace(
                document_id=f"nse-{i}",
                title=f"Order win #{i} capacity expansion",
                content="Company announced major capacity expansion and new export order book win." * 4,
                source="NSE India",
                canonical_source="NSE India",
                published_at=now - timedelta(days=i + 1),
                content_quality_status="SUBSTANTIVE",
                content_quality_score=0.9,
                decision_relevance_score=0.85,
                final_evidence_score=0.95 - i * 0.01,
                metadata={"entity_relevance_score": 0.95},
            )
        )
    for pub in ("Economic Times", "Moneycontrol", "LiveMint"):
        for j in range(2):
            items.append(
                SimpleNamespace(
                    document_id=f"{pub}-{j}",
                    title=f"{pub} covers expansion plan {j}",
                    content="Detailed analysis of capex plans, order book, and margin expansion trajectory." * 4,
                    source=pub,
                    canonical_source=pub,
                    published_at=now - timedelta(days=30 + j * 15),
                    content_quality_status="SUBSTANTIVE",
                    content_quality_score=0.85,
                    decision_relevance_score=0.80,
                    final_evidence_score=0.80 - j * 0.01,
                    metadata={"entity_relevance_score": 0.95},
                )
            )

    res = select_evidence(items, policy=SelectionPolicy(max_selected=20, max_per_source=10))
    nse_count = sum(1 for x in res.selected if x.source == "NSE India")
    other_count = len(res.selected) - nse_count
    assert nse_count <= 6  # Capped at int(14 * 0.45) = 6 instead of taking all 8
    assert other_count == 6
    assert res.stats["source_diversity"] == 4

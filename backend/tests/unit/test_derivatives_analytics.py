from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.domain.schemas.market_data import FutureItem, OptionItem
from app.services.derivatives import build_derivatives_analytics


def _option(
    side: str,
    strike: float,
    oi: int,
    prev_oi: int,
    ltp: float,
    close: float,
    volume: int = 1000,
) -> OptionItem:
    return OptionItem(
        symbol=f"R {strike} {side}",
        expiry=date(2026, 9, 29),
        strike=Decimal(str(strike)),
        option_type=side,
        last_price=Decimal(str(ltp)),
        volume=volume,
        open_interest=oi,
        provider="upstox",
        provider_symbol=f"NSE_FO|{strike}{side}",
        iv=20.0,
        previous_open_interest=prev_oi,
        previous_close=Decimal(str(close)),
    )


def test_derivatives_analytics_calculates_pcr_and_zones() -> None:
    options = [
        _option("call", 1300, 1000, 900, 20, 21),
        _option("put", 1300, 1800, 1600, 18, 17),
        _option("call", 1320, 1500, 1200, 10, 11),
        _option("put", 1320, 500, 600, 8, 9),
    ]
    result = build_derivatives_analytics(
        "RELIANCE.NS", options, [], ["2026-09-29"], "2026-09-29", 1302.5
    )
    assert result.pcr_oi == 2300 / 2500
    assert result.support_strike == 1300
    assert result.resistance_strike == 1320
    assert result.max_pain is not None


def test_derivatives_analytics_handles_empty_data() -> None:
    result = build_derivatives_analytics("RELIANCE.NS", [], [], [], None, None)
    assert result.market_bias is None
    assert result.pcr_oi is None
    assert result.options == []


def _future(
    last: float, close: float, oi: int, prev_oi: int, expiry: str = "2026-09-29"
) -> FutureItem:
    return FutureItem(
        symbol="RELIANCE FUT",
        expiry=date.fromisoformat(expiry),
        last_price=Decimal(str(last)),
        previous_close=Decimal(str(close)),
        volume=1000,
        open_interest=oi,
        previous_open_interest=prev_oi,
        oi_day_high=oi,
        oi_day_low=prev_oi,
        lot_size=500,
        tick_size=Decimal("0.05"),
        underlying_symbol="RELIANCE",
        provider="upstox",
        provider_symbol="NSE_FO|FUT",
    )


def test_flat_futures_price_does_not_become_short_buildup() -> None:
    result = build_derivatives_analytics(
        "RELIANCE.NS",
        [],
        [_future(1314.2, 1314.2, 130216000, 129042000)],
        ["2026-09-29"],
        "2026-09-29",
        1302.5,
    )
    assert result.positioning == "OI buildup — Direction unclear"
    assert result.market_bias is None


def test_futures_positioning_uses_price_and_oi_direction() -> None:
    cases = [
        (("101", "100", 1200, 1000), "Long buildup"),
        (("99", "100", 1200, 1000), "Short buildup"),
        (("101", "100", 800, 1000), "Short covering"),
        (("99", "100", 800, 1000), "Long unwinding"),
    ]
    for (last, close, oi, prev_oi), expected in cases:
        result = build_derivatives_analytics(
            "RELIANCE.NS",
            [],
            [_future(float(last), float(close), oi, prev_oi)],
            [],
            None,
            None,
        )
        assert result.positioning == expected


def test_option_positioning_uses_weighted_premium_and_oi_change() -> None:
    options = [
        _option("call", 1300, 2000, 1500, 24, 20),
        _option("call", 1320, 1000, 700, 12, 10),
        _option("put", 1300, 2000, 2500, 18, 20),
        _option("put", 1320, 1000, 1500, 8, 10),
    ]
    result = build_derivatives_analytics(
        "RELIANCE.NS", options, [], ["2026-09-29"], "2026-09-29", 1302.5
    )
    assert result.call_positioning == "Long buildup"
    assert result.put_positioning == "Long unwinding"


def test_futures_positioning_selects_nearest_expiry() -> None:
    far = _future(101, 100, 1200, 1000, "2026-11-23")
    near = _future(99, 100, 1200, 1000, "2026-09-29")
    result = build_derivatives_analytics("RELIANCE.NS", [], [far, near], [], None, None)
    assert result.positioning == "Short buildup"


def test_derivatives_analytics_exposes_data_quality_and_signed_oi_change() -> None:
    options = [_option("put", 1300, 800, 1000, 10, 10)]
    result = build_derivatives_analytics(
        "RELIANCE.NS", options, [], ["2026-09-29"], "2026-09-29", 1302.5
    )
    assert result.data_quality.status == "partial"
    assert result.data_quality.futures_count == 0
    assert result.highest_put_oi_change is not None
    assert result.highest_put_oi_change.open_interest_change == -200
    assert result.highest_put_oi_change.open_interest_change_pct == -20


def test_flat_option_premium_does_not_force_positioning_direction() -> None:
    options = [_option("call", 1300, 1200, 1000, 10, 10)]
    result = build_derivatives_analytics("RELIANCE.NS", options, [], [], None, None)
    assert result.call_positioning == "OI buildup — Premium direction unclear"

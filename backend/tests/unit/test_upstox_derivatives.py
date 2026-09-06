from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.services.feature_engineering.options import calculate_max_pain, calculate_pcr
from app.services.market_data.providers.upstox import UpstoxDerivativesProvider


def test_max_pain_uses_open_interest() -> None:
    options = [
        SimpleNamespace(option_type="call", strike=100, open_interest=100),
        SimpleNamespace(option_type="call", strike=110, open_interest=200),
        SimpleNamespace(option_type="put", strike=90, open_interest=150),
        SimpleNamespace(option_type="put", strike=100, open_interest=250),
        SimpleNamespace(option_type="put", strike=110, open_interest=100),
    ]
    assert calculate_max_pain(options) in {100.0, 110.0}


def test_pcr_preserves_zero_volume_as_zero() -> None:
    options = [
        SimpleNamespace(option_type="call", open_interest=10, volume=0),
        SimpleNamespace(option_type="put", open_interest=20, volume=0),
    ]
    result = calculate_pcr(options)
    assert result["put_call_ratio_oi"] == 2.0
    assert result["put_call_ratio_volume"] is None


@pytest.mark.asyncio
async def test_upstox_provider_normalizes_option_chain(monkeypatch) -> None:
    class FakeClient:
        def find_underlying(self, symbol):
            return {"instrument_key": "NSE_EQ|INE002A01018"}

        def get_option_contracts(self, key):
            return [{"expiry": "2026-09-24"}]

        def get_option_chain(self, key, expiry):
            return [
                {
                    "expiry": "2026-09-24",
                    "strike_price": 1500,
                    "call_options": {
                        "instrument_key": "NSE_FO|1",
                        "trading_symbol": "RELIANCE 1500 CE",
                        "market_data": {
                            "ltp": 20,
                            "volume": 100,
                            "oi": 1000,
                            "bid_price": 19,
                            "ask_price": 21,
                            "prev_oi": 900,
                        },
                        "option_greeks": {
                            "delta": 0.5,
                            "gamma": 0.01,
                            "theta": -0.2,
                            "vega": 0.1,
                            "iv": 0.22,
                        },
                    },
                    "put_options": {
                        "instrument_key": "NSE_FO|2",
                        "trading_symbol": "RELIANCE 1500 PE",
                        "market_data": {
                            "ltp": 18,
                            "volume": 200,
                            "oi": 1200,
                            "bid_price": 17,
                            "ask_price": 19,
                            "prev_oi": 1100,
                        },
                        "option_greeks": {
                            "delta": -0.5,
                            "gamma": 0.01,
                            "theta": -0.2,
                            "vega": 0.1,
                            "iv": 0.24,
                        },
                    },
                }
            ]

        def get_futures(self, symbol):
            return [
                {
                    "expiry": "2026-09-24",
                    "instrument_key": "NSE_FO|3",
                    "trading_symbol": "RELIANCE FUT 24 SEP 26",
                    "lot_size": 500,
                    "tick_size": 0.05,
                    "underlying_symbol": "RELIANCE",
                    "market_quote": {
                        "last_price": 1510,
                        "volume": 5000,
                        "oi": 30000,
                        "prev_oi": 29000,
                        "oi_day_high": 32000,
                        "oi_day_low": 28000,
                        "ohlc": {"close": 1495},
                    },
                }
            ]

    provider = UpstoxDerivativesProvider.__new__(UpstoxDerivativesProvider)
    provider.client = FakeClient()
    options, note = await provider.get_options_chain("RELIANCE.NS")
    assert note is None
    assert len(options) == 2
    assert options[0].iv == 0.22
    assert options[0].previous_close is None
    futures, note = await provider.get_futures("RELIANCE.NS")
    assert note is None
    assert len(futures) == 1
    assert futures[0].open_interest == 30000
    assert futures[0].previous_open_interest == 29000


def test_relative_expiry_resolution_uses_calendar_months() -> None:
    from app.services.market_data.providers.upstox import UpstoxDerivativesProvider

    expiries = ["2026-09-03", "2026-09-10", "2026-09-29", "2026-10-29", "2026-11-26"]
    assert (
        UpstoxDerivativesProvider._resolve_relative_expiry("current_week", expiries)
        == "2026-09-03"
    )
    assert (
        UpstoxDerivativesProvider._resolve_relative_expiry("next_week", expiries)
        == "2026-09-10"
    )
    assert (
        UpstoxDerivativesProvider._resolve_relative_expiry("current_month", expiries)
        == "2026-09-03"
    )
    assert (
        UpstoxDerivativesProvider._resolve_relative_expiry("next_month", expiries)
        == "2026-10-29"
    )

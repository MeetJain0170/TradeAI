from __future__ import annotations

from types import SimpleNamespace

from app.services.feature_engineering.options import calculate_pcr
from app.services.market_data.providers.upstox import UpstoxDerivativesProvider


def test_pcr_does_not_convert_missing_oi_to_zero() -> None:
    options = [
        SimpleNamespace(option_type="call", open_interest=None, volume=100),
        SimpleNamespace(option_type="put", open_interest=None, volume=200),
    ]
    result = calculate_pcr(options)
    assert result["put_call_ratio_oi"] is None
    assert result["put_open_interest"] is None
    assert result["call_open_interest"] is None
    assert result["put_call_ratio_volume"] == 2.0
    assert result["available"] is True


def test_upstox_provider_supports_nse_equities() -> None:
    assert UpstoxDerivativesProvider.supports("RELIANCE.NS")
    assert not UpstoxDerivativesProvider.supports("AAPL")


def test_pcr_preserves_zero_volume_as_unavailable_ratio() -> None:
    options = [
        SimpleNamespace(option_type="call", open_interest=10, volume=0),
        SimpleNamespace(option_type="put", open_interest=20, volume=0),
    ]
    result = calculate_pcr(options)
    assert result["put_call_ratio_oi"] == 2.0
    assert result["put_call_ratio_volume"] is None



def test_max_pain_requires_both_option_sides() -> None:
    from app.services.feature_engineering.options import calculate_max_pain

    calls_only = [SimpleNamespace(option_type="call", strike=100, open_interest=100)]
    assert calculate_max_pain(calls_only) is None

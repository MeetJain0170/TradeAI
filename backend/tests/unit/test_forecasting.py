from datetime import UTC, datetime, timedelta

import pytest
from app.services.forecasting.providers import NaiveForecastProvider
from app.services.forecasting.service import ForecastingService


@pytest.mark.asyncio
async def test_naive_forecast_is_deterministic_and_bounded() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    timestamps = [start + timedelta(days=i) for i in range(60)]
    values = [100.0 + i * 0.5 for i in range(60)]
    result = await NaiveForecastProvider().forecast(
        "TEST.NS", values, timestamps, "medium"
    )
    assert result.status == "AVAILABLE"
    assert len(result.point_forecast) == 30
    assert result.direction == "BULLISH"
    assert result.lower_bound[-1] <= result.point_forecast[-1] <= result.upper_bound[-1]


@pytest.mark.asyncio
async def test_forecasting_service_degrades_without_optional_models() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    timestamps = [start + timedelta(days=i) for i in range(60)]
    values = [100.0 + i * 0.2 for i in range(60)]
    result = await ForecastingService(providers=[NaiveForecastProvider()]).forecast(
        "TEST.NS", values, timestamps, "short"
    )
    assert result.ensemble.status == "AVAILABLE"
    assert result.ensemble.available_model_count == 1
    assert result.ensemble.model_count == 1
    assert result.ensemble.expected_return is not None

"""Technical-analysis API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.dependencies import (
    CurrentActiveUserDep,
    MarketDataServiceDep,
)
from app.api.envelope import (
    SuccessResponse,
    success_response,
)
from app.domain.schemas.features import (
    FeatureBar,
    FeaturesResponse,
)
from app.services.feature_engineering.calculator import (
    calculate_features,
)


router = APIRouter(
    prefix="/analytics",
    tags=["Technical Analysis"],
)


@router.get(
    "/indicators/{symbol}",
    response_model=SuccessResponse[FeaturesResponse],
)
async def get_indicators(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
    period: str = Query(
        default="1mo",
        description="Historical period.",
    ),
    interval: str = Query(
        default="1d",
        description="OHLCV interval.",
    ),
) -> SuccessResponse[FeaturesResponse]:

    history = await market_data_service.get_history(
        symbol,
        period=period,
        interval=interval,
    )

    calculated = calculate_features(
        history.bars
    )

    response = FeaturesResponse(
        symbol=history.symbol,
        interval=history.interval,
        period=history.period,
        count=len(calculated),
        bars=[
            FeatureBar(**bar)
            for bar in calculated
        ],
    )

    return success_response(response)
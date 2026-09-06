from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.dependencies import CurrentActiveUserDep, MarketDataServiceDep
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.features import PCRSummary
from app.domain.schemas.market_data import (
    DerivativeAnalyticsResponse,
    FuturesResponse,
    OptionsResponse,
)
from app.services.derivatives import build_derivatives_analytics
from app.services.feature_engineering.options import calculate_max_pain, calculate_pcr

router = APIRouter(prefix="/derivatives", tags=["Derivatives"])


@router.get(
    "/{symbol}/futures",
    response_model=SuccessResponse[FuturesResponse],
)
async def get_futures(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
) -> SuccessResponse[FuturesResponse]:
    return success_response(await market_data_service.get_futures(symbol))


@router.get(
    "/{symbol}/options",
    response_model=SuccessResponse[OptionsResponse],
)
async def get_options(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
    expiry: str | None = Query(default=None),
) -> SuccessResponse[OptionsResponse]:
    return success_response(
        await market_data_service.get_options_chain(symbol, expiry=expiry)
    )


@router.get(
    "/{symbol}/pcr",
    response_model=SuccessResponse[PCRSummary],
)
async def get_pcr(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
    expiry: str | None = Query(
        default=None,
        description="Explicit expiry date or supported relative expiry alias.",
    ),
) -> SuccessResponse[PCRSummary]:
    options = await market_data_service.get_options_chain(symbol, expiry=expiry)
    data = calculate_pcr(options.options, options.provider_note)
    data["max_pain"] = calculate_max_pain(options.options)
    data["expiry"] = options.expiry
    return success_response(PCRSummary(**data))


@router.get(
    "/{symbol}/analytics",
    response_model=SuccessResponse[DerivativeAnalyticsResponse],
)
async def get_derivatives_analytics(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
    expiry: str | None = Query(default=None),
) -> SuccessResponse[DerivativeAnalyticsResponse]:
    options = await market_data_service.get_options_chain(symbol, expiry=expiry)
    futures = await market_data_service.get_futures(symbol)

    spot_price: float | None = None
    try:
        quote = await market_data_service.get_quote(symbol)
        spot_price = float(quote.price)
    except Exception:
        if options.options:
            # Upstox supplies the underlying spot in its option-chain rows.
            # The option response has no separate spot field, so leave it
            # unset here when the quote source is unavailable.
            spot_price = None

    return success_response(
        build_derivatives_analytics(
            symbol=symbol,
            options=options.options,
            futures=futures.futures,
            expiries=options.expiries,
            selected_expiry=options.expiry,
            spot_price=spot_price,
            provider_note=options.provider_note or futures.provider_note,
        )
    )

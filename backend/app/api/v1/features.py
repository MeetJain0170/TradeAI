"""Technical-analysis and feature-engineering API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.dependencies import CurrentActiveUserDep, MarketDataServiceDep
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.features import (
    FeatureBar,
    FeatureSchemaResponse,
    FeaturesResponse,
    PCRSummary,
)
from app.services.feature_engineering.options import calculate_max_pain, calculate_pcr
from app.services.feature_engineering.pipeline import FeaturePipeline
from app.services.feature_engineering.schema import (
    FEATURE_SCHEMA_VERSION,
    feature_schema,
)

router = APIRouter(prefix="/analytics", tags=["Technical Analysis"])


@router.get("/schema", response_model=SuccessResponse[FeatureSchemaResponse])
async def get_feature_schema(
    _user: CurrentActiveUserDep,
) -> SuccessResponse[FeatureSchemaResponse]:
    schema = feature_schema()
    return success_response(FeatureSchemaResponse(**schema))


@router.get("/indicators/{symbol}", response_model=SuccessResponse[FeaturesResponse])
async def get_indicators(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
    period: str = Query(default="1mo", pattern=r"^(1d|5d|1mo|3mo|6mo|1y|5y|max)$"),
    interval: str = Query(default="1d", pattern=r"^(1m|5m|15m|1h|1d|1wk)$"),
    include_options: bool = Query(
        default=False,
        description="Include current options PCR summary when available.",
    ),
    expiry: str | None = Query(
        default=None,
        description="Option expiry date or supported relative expiry alias.",
    ),
) -> SuccessResponse[FeaturesResponse]:
    pipeline = FeaturePipeline(period=period, interval=interval)
    history = await market_data_service.get_history(
        symbol, period=pipeline.warmup_period, interval=interval
    )
    calculated = pipeline.prepare(history.bars)

    options_summary = None
    if include_options:
        try:
            options = await market_data_service.get_options_chain(symbol, expiry=expiry)
            data = calculate_pcr(options.options, options.provider_note)
            data["max_pain"] = calculate_max_pain(options.options)
            data["expiry"] = min(
                (o.expiry.isoformat() for o in options.options), default=None
            )
            options_summary = PCRSummary(**data)
        except Exception:
            options_summary = None

    response = FeaturesResponse(
        symbol=history.symbol,
        interval=history.interval,
        period=period,
        count=len(calculated),
        feature_schema_version=FEATURE_SCHEMA_VERSION,
        warmup_period=pipeline.warmup_period,
        bars=[FeatureBar(**bar) for bar in calculated],
        options=options_summary,
    )
    return success_response(response)


@router.get("/pcr/{symbol}", response_model=SuccessResponse[PCRSummary])
async def get_put_call_ratio(
    symbol: str,
    _user: CurrentActiveUserDep,
    market_data_service: MarketDataServiceDep,
    expiry: str | None = Query(
        default=None,
        description="Option expiry date or supported relative expiry alias.",
    ),
) -> SuccessResponse[PCRSummary]:
    """Calculate put/call ratios from the available options chain."""
    options = await market_data_service.get_options_chain(symbol, expiry=expiry)
    summary_data = calculate_pcr(options.options, options.provider_note)
    summary_data["max_pain"] = calculate_max_pain(options.options)
    summary_data["expiry"] = min(
        (o.expiry.isoformat() for o in options.options), default=None
    )
    summary = PCRSummary(**summary_data)
    return success_response(summary)

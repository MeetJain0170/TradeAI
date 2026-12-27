"""Forecasting orchestration and deterministic model fusion."""
from __future__ import annotations

import os
import time
from collections.abc import Iterable
from datetime import UTC, datetime

from app.domain.schemas.forecasting import (
    ForecastEnsemble,
    ForecastHorizon,
    ForecastResponse,
    ForecastResult,
)
from app.services.forecasting.ml_alpha import GradientBoostedAlphaProvider
from app.services.forecasting.providers import (
    ChronosProvider,
    DampedETSProvider,
    ForecastProvider,
    RidgeLagProvider,
    TimesFMProvider,
    VolatilityBootstrapProvider,
)

_CHRONOS_SINGLETON = ChronosProvider()
_TIMESFM_SINGLETON = TimesFMProvider()


def _default_providers() -> list[ForecastProvider]:
    """Return 4 fast Quant + ML models plus pre-warmed Foundation Time-Series models (Chronos & TimesFM)."""
    providers: list[ForecastProvider] = [
        DampedETSProvider(),
        RidgeLagProvider(),
        VolatilityBootstrapProvider(),
        GradientBoostedAlphaProvider(),
    ]
    if os.getenv("ENABLE_CHRONOS", "true").strip().lower() not in {"0", "false", "no"}:
        providers.append(_CHRONOS_SINGLETON)
    if os.getenv("ENABLE_TIMESFM", "true").strip().lower() not in {"0", "false", "no"}:
        providers.append(_TIMESFM_SINGLETON)
    return providers


class ForecastingService:
    """Runs local forecast providers with safe fallbacks and model agreement."""

    def __init__(
        self,
        providers: Iterable[ForecastProvider] | None = None,
    ) -> None:
        self.providers = list(
            providers if providers is not None else _default_providers()
        )

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
        *,
        current_price: float | None = None,
    ) -> ForecastResponse:
        started = time.perf_counter()
        valid = [
            (timestamp, value)
            for timestamp, value in zip(timestamps, values, strict=False)
            if value == value and abs(value) != float("inf")
        ]
        clean_timestamps = [item[0] for item in valid]
        clean_values = [float(item[1]) for item in valid]

        # Run sequentially to avoid loading Chronos and TimesFM onto the same
        # 12GB GPU simultaneously. The baseline is effectively instantaneous;
        # optional foundation models remain lazy-loaded and cached by provider.
        results: list[ForecastResult] = []
        for provider in self.providers:
            results.append(
                await provider.forecast(
                    symbol,
                    clean_values,
                    clean_timestamps,
                    horizon,
                )
            )
        ensemble = self._ensemble(symbol, horizon, results)
        quality = {
            "history": "available" if len(clean_values) >= 20 else "insufficient",
            **{item.model_name: item.status.lower() for item in results},
        }
        if current_price is None and clean_values:
            current_price = clean_values[-1]
        return ForecastResponse(
            symbol=symbol,
            horizon=horizon,
            current_price=current_price,
            ensemble=ensemble.model_copy(
                update={"latency_ms": (time.perf_counter() - started) * 1000}
            ),
            generated_at=datetime.now(UTC),
            data_quality=quality,
        )

    @staticmethod
    def _status(results: list[ForecastResult], model: str) -> str:
        item = next((result for result in results if result.model_name == model), None)
        return item.status if item else "UNAVAILABLE"

    @staticmethod
    def _ensemble(
        symbol: str,
        horizon: ForecastHorizon,
        results: list[ForecastResult],
    ) -> ForecastEnsemble:
        available = [item for item in results if item.status == "AVAILABLE"]
        failed_models = [
            item.model_name for item in results if item.status != "AVAILABLE"
        ]
        individual_confidences = {
            item.model_name: round(float(item.confidence), 4)
            for item in available
        }
        if not available:
            return ForecastEnsemble(
                symbol=symbol,
                horizon=horizon,
                status="UNAVAILABLE",
                models=results,
                individual_confidences=individual_confidences,
                failed_models=failed_models,
                agreement="UNAVAILABLE",
                consensus_status="UNAVAILABLE",
                single_model_only=False,
                model_count=len(results),
                available_model_count=0,
            )

        # Baseline has intentionally low influence. Model outputs are weighted
        # by provider reliability until walk-forward evaluation supplies learned
        # weights. Missing optional models never make the baseline disappear.
        provider_weights = {
            "naive": 0.10,
            "damped_ets": 0.14,
            "ridge_lag": 0.15,
            "vol_bootstrap": 0.12,
            "gbt_alpha": 0.19,
            "chronos": 0.20,
            "timesfm": 0.20,
        }
        max_length = min(len(item.point_forecast) for item in available)
        weighted_paths = [0.0] * max_length
        weighted_lower = [0.0] * max_length
        weighted_upper = [0.0] * max_length
        total_weight = 0.0
        expected_values: list[float] = []
        directions: list[str] = []
        for item in available:
            weight = provider_weights.get(item.model_name, 0.20)
            if not item.point_forecast:
                continue
            total_weight += weight
            for index in range(max_length):
                weighted_paths[index] += weight * item.point_forecast[index]
                if index < len(item.lower_bound):
                    weighted_lower[index] += weight * item.lower_bound[index]
                if index < len(item.upper_bound):
                    weighted_upper[index] += weight * item.upper_bound[index]
            if item.expected_return is not None:
                expected_values.append(item.expected_return)
                directions.append(item.direction)
        if total_weight <= 0:
            return ForecastEnsemble(
                symbol=symbol,
                horizon=horizon,
                status="UNAVAILABLE",
                models=results,
                individual_confidences=individual_confidences,
                failed_models=failed_models,
                agreement="UNAVAILABLE",
                consensus_status="UNAVAILABLE",
                single_model_only=len(available) == 1,
                model_count=len(results),
                available_model_count=len(available),
            )

        path = [value / total_weight for value in weighted_paths]
        lower = [value / total_weight for value in weighted_lower]
        upper = [value / total_weight for value in weighted_upper]
        expected = (
            sum(expected_values) / len(expected_values)
            if expected_values
            else None
        )
        single_model_only = len(available) < 2
        if single_model_only:
            # Never claim multi-model consensus when only one model succeeded.
            agreement = "SINGLE_MODEL"
            consensus_status = "SINGLE_MODEL_ONLY"
        else:
            unique_directions = set(directions)
            if len(unique_directions) == 1:
                agreement = "HIGH"
            elif "BULLISH" in unique_directions and "BEARISH" in unique_directions:
                agreement = "LOW"
            else:
                agreement = "MODERATE"
            consensus_status = "MULTI_MODEL"

        if expected is None:
            direction = "NEUTRAL"
        elif expected >= 0.02:
            direction = "BULLISH"
        elif expected <= -0.02:
            direction = "BEARISH"
        else:
            direction = "NEUTRAL"
        score = max(-1.0, min(1.0, expected / 0.10)) if expected is not None else 0.0
        model_confidence = sum(item.confidence for item in available) / len(available)
        agreement_factor = {
            "HIGH": 1.0,
            "MODERATE": 0.80,
            "NEUTRAL": 0.80,
            "SINGLE_MODEL": 0.65,
            "LOW": 0.55,
        }.get(agreement, 0.5)
        ensemble_conf = max(0.0, min(1.0, model_confidence * agreement_factor))
        if single_model_only:
            ensemble_conf = min(ensemble_conf, 0.65)
        return ForecastEnsemble(
            symbol=symbol,
            horizon=horizon,
            status="AVAILABLE"
            if len(available) == len(results)
            else "PARTIAL",
            models=results,
            point_forecast=path,
            lower_bound=lower,
            upper_bound=upper,
            expected_return=expected,
            direction=direction,
            confidence=ensemble_conf,
            ensemble_confidence=ensemble_conf,
            individual_confidences=individual_confidences,
            agreement=agreement,
            consensus_status=consensus_status,
            single_model_only=single_model_only,
            failed_models=failed_models,
            score=score,
            model_count=len(results),
            available_model_count=len(available),
        )

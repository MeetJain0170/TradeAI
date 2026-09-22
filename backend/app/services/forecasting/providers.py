"""Forecast provider adapters.

Heavy third-party forecasting packages are optional at import time. This keeps
the API bootable and the test suite deterministic when model weights/packages
are not installed, while the adapters use the supplied Chronos/TimesFM APIs
when enabled in a runtime that has them installed.
"""
from __future__ import annotations

import importlib
import time
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Any

import numpy as np

from app.domain.schemas.forecasting import ForecastHorizon, ForecastResult


def horizon_steps(horizon: ForecastHorizon) -> int:
    return {"short": 10, "medium": 30, "long": 90}[horizon]


def _direction(expected_return: float | None) -> str:
    if expected_return is None:
        return "NEUTRAL"
    if expected_return >= 0.02:
        return "BULLISH"
    if expected_return <= -0.02:
        return "BEARISH"
    return "NEUTRAL"


def _confidence(expected_return: float | None, dispersion: float) -> float:
    if expected_return is None:
        return 0.0
    magnitude = min(1.0, abs(expected_return) / 0.10)
    uncertainty = max(0.0, 1.0 - min(1.0, dispersion / 0.05))
    return max(0.0, min(1.0, 0.35 + 0.45 * magnitude + 0.20 * uncertainty))


class ForecastProvider(ABC):
    """Normalized interface implemented by all forecasting models."""

    name: str

    @abstractmethod
    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        """Produce a normalized probabilistic forecast."""

    async def health(self) -> bool:
        return True


class NaiveForecastProvider(ForecastProvider):
    """Fast deterministic baseline used as a safety net and evaluation baseline."""

    name = "naive"

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        started = time.perf_counter()
        steps = horizon_steps(horizon)
        if len(values) < 20 or not np.isfinite(values[-1]):
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(values),
                error="At least 20 finite historical closes are required.",
            )
        close = float(values[-1])
        recent = np.asarray(values[-20:], dtype=float)
        returns = np.diff(recent) / np.maximum(np.abs(recent[:-1]), 1e-9)
        drift = float(np.clip(np.mean(returns), -0.02, 0.02))
        path = close * np.cumprod(np.full(steps, 1.0 + drift))
        volatility = float(np.std(returns)) if len(returns) > 1 else 0.02
        spread = max(0.01, volatility * 1.96)
        lower = path * np.cumprod(np.full(steps, max(0.01, 1.0 - spread)))
        upper = path * np.cumprod(np.full(steps, 1.0 + spread))
        expected = float(path[-1] / close - 1.0)
        step_days = 1 if len(timestamps) < 2 else max(
            1, round((timestamps[-1] - timestamps[-2]).total_seconds() / 86400)
        )
        last_ts = timestamps[-1] if timestamps else datetime.now(UTC)
        out_ts = [
            last_ts + timedelta(days=step_days * (index + 1))
            for index in range(steps)
        ]
        return ForecastResult(
            symbol=symbol,
            horizon=horizon,
            model_name=self.name,
            model_version="deterministic-drift-v1",
            timestamps=out_ts,
            point_forecast=path.tolist(),
            lower_bound=lower.tolist(),
            upper_bound=upper.tolist(),
            expected_return=expected,
            direction=_direction(expected),
            confidence=_confidence(expected, volatility),
            latency_ms=(time.perf_counter() - started) * 1000,
            context_points=len(values),
        )


class ChronosProvider(ForecastProvider):
    """Lazy adapter for Chronos-2 from the supplied Amazon reference."""

    name = "chronos"

    def __init__(self, model_id: str = "amazon/chronos-2") -> None:
        self.model_id = model_id
        self._pipeline: Any | None = None
        self._lock = Lock()

    def _load(self) -> Any:
        if self._pipeline is not None:
            return self._pipeline
        with self._lock:
            if self._pipeline is not None:
                return self._pipeline
            module = importlib.import_module("chronos")
            pipeline_cls = module.Chronos2Pipeline
            self._pipeline = pipeline_cls.from_pretrained(
                self.model_id,
                device_map="auto",
            )
            return self._pipeline

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        started = time.perf_counter()
        try:
            import pandas as pd

            pipeline = await _to_thread(self._load)
            frame = pd.DataFrame(
                {
                    "id": [symbol] * len(values),
                    "timestamp": timestamps,
                    "target": values,
                }
            )
            predicted = await _to_thread(
                pipeline.predict_df,
                frame,
                prediction_length=horizon_steps(horizon),
                quantile_levels=[0.1, 0.5, 0.9],
                id_column="id",
                timestamp_column="timestamp",
                target="target",
            )
            row = predicted[predicted["id"] == symbol]
            point = row["0.5"].to_numpy(dtype=float).tolist()
            lower = row["0.1"].to_numpy(dtype=float).tolist()
            upper = row["0.9"].to_numpy(dtype=float).tolist()
            current = float(values[-1])
            expected = float(point[-1] / current - 1.0) if point else None
            out_ts = row["timestamp"].tolist()
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                model_version=self.model_id,
                timestamps=out_ts,
                point_forecast=point,
                lower_bound=lower,
                upper_bound=upper,
                expected_return=expected,
                direction=_direction(expected),
                confidence=_confidence(
                    expected,
                    float(
                        np.std(np.asarray(upper) - np.asarray(lower))
                        / max(current, 1e-9)
                    ),
                ),
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(values),
            )
        except Exception as exc:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                model_version=self.model_id,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(values),
                error=f"Chronos unavailable: {exc}",
            )


class TimesFMProvider(ForecastProvider):
    """Lazy adapter for TimesFM 2.5 using the supplied Google reference."""

    name = "timesfm"

    def __init__(self, model_id: str = "google/timesfm-2.5-200m-pytorch") -> None:
        self.model_id = model_id
        self._model: Any | None = None
        self._lock = Lock()

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            module = importlib.import_module("timesfm")
            model_cls = module.TimesFM_2p5_200M_torch
            model = model_cls.from_pretrained(self.model_id)
            model.compile(
                module.ForecastConfig(
                    max_context=1024,
                    max_horizon=256,
                    normalize_inputs=True,
                    use_continuous_quantile_head=True,
                    force_flip_invariance=True,
                    infer_is_positive=True,
                    fix_quantile_crossing=True,
                )
            )
            self._model = model
            return model

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        started = time.perf_counter()
        try:
            model = await _to_thread(self._load)
            point, quantiles = await _to_thread(
                model.forecast,
                horizon_steps(horizon),
                [np.asarray(values[-1024:], dtype=float)],
            )
            point_values = np.asarray(point[0], dtype=float).tolist()
            quantile_values = np.asarray(quantiles[0], dtype=float)
            # TimesFM 2.5 returns mean + 10th..90th percentile columns.
            lower = quantile_values[:, 1].tolist()
            upper = quantile_values[:, -1].tolist()
            current = float(values[-1])
            expected = float(point_values[-1] / current - 1.0)
            step_days = 1 if len(timestamps) < 2 else max(
                1,
                round(
                    (timestamps[-1] - timestamps[-2]).total_seconds() / 86400
                ),
            )
            last_ts = timestamps[-1] if timestamps else datetime.now(UTC)
            out_ts = [
                last_ts + timedelta(days=step_days * (index + 1))
                for index in range(len(point_values))
            ]
            spread = float(np.mean(quantile_values[:, -1] - quantile_values[:, 1]))
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                model_version=self.model_id,
                timestamps=out_ts,
                point_forecast=point_values,
                lower_bound=lower,
                upper_bound=upper,
                expected_return=expected,
                direction=_direction(expected),
                confidence=_confidence(expected, spread / max(current, 1e-9)),
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=min(len(values), 1024),
            )
        except Exception as exc:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                model_version=self.model_id,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(values),
                error=f"TimesFM unavailable: {exc}",
            )


async def _to_thread(function: Any, *args: Any, **kwargs: Any) -> Any:
    import asyncio

    return await asyncio.to_thread(function, *args, **kwargs)

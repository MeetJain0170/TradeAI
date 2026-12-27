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
        window = min(len(values), 120)
        recent = np.asarray(values[-window:], dtype=float)
        positive_mask = (recent[:-1] > 0) & (recent[1:] > 0)
        if np.any(positive_mask):
            log_returns = np.log(recent[1:][positive_mask] / recent[:-1][positive_mask])
        else:
            log_returns = np.diff(recent) / np.maximum(np.abs(recent[:-1]), 1e-9)

        # Shrink mean daily log-return toward zero and cap annualized drift at +/-25%
        # so short-term rallies never compound into unrealistic +30% 30-day baselines.
        raw_annual_drift = float(np.mean(log_returns)) * 252.0 if len(log_returns) else 0.0
        shrunk_annual_drift = float(np.clip(raw_annual_drift * 0.45, -0.25, 0.25))
        daily_drift = shrunk_annual_drift / 252.0

        daily_vol = float(np.std(log_returns)) if len(log_returns) > 1 else 0.015
        daily_vol = float(np.clip(daily_vol, 0.004, 0.045))

        step_indices = np.arange(1, steps + 1, dtype=float)
        path = close * np.exp(daily_drift * step_indices)
        band = np.minimum(0.45, daily_vol * np.sqrt(step_indices) * 1.645)
        lower = np.maximum(0.01, path * (1.0 - band))
        upper = path * (1.0 + band)
        expected = float(path[-1] / close - 1.0)
        volatility = daily_vol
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
    """Fast CPU-safe adapter for Amazon Chronos-Bolt-Tiny (~90ms warm inference)."""

    name = "chronos"

    def __init__(self, model_id: str = "amazon/chronos-bolt-tiny") -> None:
        self.model_id = model_id
        self._pipeline: Any | None = None
        self._lock = Lock()

    def _load(self) -> Any:
        if self._pipeline is not None:
            return self._pipeline
        with self._lock:
            if self._pipeline is not None:
                return self._pipeline
            import torch

            module = importlib.import_module("chronos")
            pipeline_cls = getattr(module, "BaseChronosPipeline", None) or module.Chronos2Pipeline
            self._pipeline = pipeline_cls.from_pretrained(
                self.model_id,
                device_map="cpu",
                torch_dtype=torch.float32,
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
            import torch

            if len(values) < 20:
                raise ValueError("Need at least 20 observations for Chronos")
            pipeline = await _to_thread(self._load)
            steps = horizon_steps(horizon)
            ctx = torch.tensor(np.asarray(values[-256:], dtype=np.float32), dtype=torch.float32)

            def _infer() -> tuple[list[float], list[float], list[float]]:
                quantiles, _mean = pipeline.predict_quantiles(
                    inputs=ctx,
                    prediction_length=steps,
                    quantile_levels=[0.1, 0.5, 0.9],
                )
                arr = quantiles[0].detach().cpu().numpy()
                return arr[:, 0].tolist(), arr[:, 1].tolist(), arr[:, 2].tolist()

            lower, point, upper = await _to_thread(_infer)
            current = float(values[-1])
            expected = float(point[-1] / current - 1.0) if point and current > 0 else None
            step_days = 1 if len(timestamps) < 2 else max(1, round((timestamps[-1] - timestamps[-2]).total_seconds() / 86400))
            last_ts = timestamps[-1] if timestamps else datetime.now(UTC)
            out_ts = [last_ts + timedelta(days=step_days * (i + 1)) for i in range(len(point))]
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
                    float(np.std(np.asarray(upper) - np.asarray(lower)) / max(current, 1e-9)),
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


class DampedETSProvider(ForecastProvider):
    """Holt's damped-trend exponential smoothing on log-prices."""

    name = "damped_ets"

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        started = time.perf_counter()
        steps = horizon_steps(horizon)
        if len(values) < 30 or not np.isfinite(values[-1]) or values[-1] <= 0:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(values),
                error="At least 30 positive historical closes are required.",
            )
        arr = np.asarray(values[-252:], dtype=float)
        arr = arr[arr > 0]
        if len(arr) < 30:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(values),
                error="Insufficient positive closes for Damped ETS.",
            )
        log_p = np.log(arr)
        alpha, beta, phi = 0.25, 0.08, 0.90
        level = float(log_p[0])
        trend = float(np.mean(np.diff(log_p[:10])))
        residuals: list[float] = []
        for obs in log_p[1:]:
            pred = level + phi * trend
            err = float(obs - pred)
            residuals.append(err)
            prev_level = level
            level = alpha * float(obs) + (1.0 - alpha) * pred
            trend = beta * (level - prev_level) + (1.0 - beta) * phi * trend
        # Cap trend to realistic daily bounds (+/- 0.15% per day)
        trend = float(np.clip(trend, -0.0015, 0.0015))
        sigma = float(np.clip(np.std(residuals[-60:]) if residuals else 0.015, 0.005, 0.045))

        phi_sums = np.cumsum(phi ** np.arange(1, steps + 1, dtype=float))
        log_path = level + trend * phi_sums
        path = np.exp(log_path)
        band = np.minimum(0.40, sigma * np.sqrt(np.arange(1, steps + 1, dtype=float)) * 1.645)
        lower = np.maximum(0.01, path * (1.0 - band))
        upper = path * (1.0 + band)
        close = float(arr[-1])
        expected = float(path[-1] / close - 1.0)
        step_days = 1 if len(timestamps) < 2 else max(
            1, round((timestamps[-1] - timestamps[-2]).total_seconds() / 86400)
        )
        last_ts = timestamps[-1] if timestamps else datetime.now(UTC)
        out_ts = [last_ts + timedelta(days=step_days * (i + 1)) for i in range(steps)]
        return ForecastResult(
            symbol=symbol,
            horizon=horizon,
            model_name=self.name,
            model_version="holt-damped-ets-v1",
            timestamps=out_ts,
            point_forecast=path.tolist(),
            lower_bound=lower.tolist(),
            upper_bound=upper.tolist(),
            expected_return=expected,
            direction=_direction(expected),
            confidence=_confidence(expected, sigma),
            latency_ms=(time.perf_counter() - started) * 1000,
            context_points=len(arr),
        )


class RidgeLagProvider(ForecastProvider):
    """L2-regularized multi-factor lagged-return & volatility-regime forecaster."""

    name = "ridge_lag"

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        started = time.perf_counter()
        steps = horizon_steps(horizon)
        arr = np.asarray([v for v in values[-400:] if np.isfinite(v) and v > 0], dtype=float)
        if len(arr) < 80:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(arr),
                error="At least 80 positive closes are required for RidgeLag.",
            )
        log_p = np.log(arr)
        log_r = np.diff(log_p)
        target_h = min(steps, 20)
        n = len(log_p)
        xs: list[list[float]] = []
        ys: list[float] = []
        for idx in range(50, n - target_h):
            r5 = float(log_p[idx] - log_p[idx - 5])
            r20 = float(log_p[idx] - log_p[idx - 20])
            r50 = float(log_p[idx] - log_p[idx - 50])
            vol20 = float(np.std(log_r[idx - 20 : idx]))
            sma50 = float(np.mean(arr[idx - 49 : idx + 1]))
            dist_sma = float(arr[idx] / max(sma50, 1e-9) - 1.0)
            xs.append([r5, r20, r50, vol20, dist_sma])
            ys.append(float(log_p[idx + target_h] - log_p[idx]))
        if len(xs) < 20:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(arr),
                error="Insufficient training windows for RidgeLag.",
            )
        X = np.asarray(xs, dtype=float)
        y = np.asarray(ys, dtype=float)
        mean_x = np.mean(X, axis=0)
        std_x = np.where(np.std(X, axis=0) > 1e-8, np.std(X, axis=0), 1.0)
        Xn = np.hstack([np.ones((len(X), 1)), (X - mean_x) / std_x])
        reg = np.eye(Xn.shape[1]) * 12.0
        reg[0, 0] = 0.0
        weights = np.linalg.solve(Xn.T @ Xn + reg, Xn.T @ y)
        preds = Xn @ weights
        resid_std = float(np.clip(np.std(y - preds) / np.sqrt(target_h), 0.005, 0.045))

        cur_r5 = float(log_p[-1] - log_p[-6])
        cur_r20 = float(log_p[-1] - log_p[-21])
        cur_r50 = float(log_p[-1] - log_p[-51])
        cur_vol20 = float(np.std(log_r[-20:]))
        cur_sma50 = float(np.mean(arr[-50:]))
        cur_feat = np.array([cur_r5, cur_r20, cur_r50, cur_vol20, float(arr[-1] / max(cur_sma50, 1e-9) - 1.0)])
        cur_x = np.concatenate(([1.0], (cur_feat - mean_x) / std_x))
        pred_target = float(cur_x @ weights)
        daily_rate = float(np.clip(pred_target / target_h, -0.0018, 0.0018))

        close = float(arr[-1])
        step_indices = np.arange(1, steps + 1, dtype=float)
        path = close * np.exp(daily_rate * step_indices)
        band = np.minimum(0.45, resid_std * np.sqrt(step_indices) * 1.645)
        lower = np.maximum(0.01, path * (1.0 - band))
        upper = path * (1.0 + band)
        expected = float(path[-1] / close - 1.0)
        step_days = 1 if len(timestamps) < 2 else max(
            1, round((timestamps[-1] - timestamps[-2]).total_seconds() / 86400)
        )
        last_ts = timestamps[-1] if timestamps else datetime.now(UTC)
        out_ts = [last_ts + timedelta(days=step_days * (i + 1)) for i in range(steps)]
        return ForecastResult(
            symbol=symbol,
            horizon=horizon,
            model_name=self.name,
            model_version="ridge-lag-v1",
            timestamps=out_ts,
            point_forecast=path.tolist(),
            lower_bound=lower.tolist(),
            upper_bound=upper.tolist(),
            expected_return=expected,
            direction=_direction(expected),
            confidence=_confidence(expected, resid_std),
            latency_ms=(time.perf_counter() - started) * 1000,
            context_points=len(arr),
        )


class VolatilityBootstrapProvider(ForecastProvider):
    """Volatility-scaled block-bootstrap Monte Carlo quantile forecaster."""

    name = "vol_bootstrap"

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        started = time.perf_counter()
        steps = horizon_steps(horizon)
        arr = np.asarray([v for v in values[-252:] if np.isfinite(v) and v > 0], dtype=float)
        if len(arr) < 30:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(arr),
                error="At least 30 positive closes are required for VolatilityBootstrap.",
            )
        log_r = np.diff(np.log(arr))
        # Shrink mean slightly toward 0 to prevent runaway momentum extrapolation
        centered = log_r - 0.55 * float(np.mean(log_r))
        seed = abs(hash((symbol.upper(), horizon, len(arr)))) % (2**31 - 1)
        rng = np.random.default_rng(seed)
        block = 5
        n_blocks = max(1, len(centered) - block)
        n_paths = 300
        blocks_needed = (steps + block - 1) // block
        starts = rng.integers(0, n_blocks, size=(n_paths, blocks_needed))
        offsets = np.arange(block)
        idx = starts[:, :, None] + offsets[None, None, :]
        sampled = centered[idx].reshape(n_paths, blocks_needed * block)[:, :steps]
        cum_log = np.cumsum(sampled, axis=1)
        close = float(arr[-1])
        paths = close * np.exp(np.clip(cum_log, -0.8, 0.8))
        lower = np.quantile(paths, 0.10, axis=0)
        point = np.quantile(paths, 0.50, axis=0)
        upper = np.quantile(paths, 0.90, axis=0)
        expected = float(point[-1] / close - 1.0)
        daily_vol = float(np.clip(np.std(log_r[-60:]), 0.005, 0.045))
        step_days = 1 if len(timestamps) < 2 else max(
            1, round((timestamps[-1] - timestamps[-2]).total_seconds() / 86400)
        )
        last_ts = timestamps[-1] if timestamps else datetime.now(UTC)
        out_ts = [last_ts + timedelta(days=step_days * (i + 1)) for i in range(steps)]
        return ForecastResult(
            symbol=symbol,
            horizon=horizon,
            model_name=self.name,
            model_version="vol-bootstrap-v1",
            timestamps=out_ts,
            point_forecast=point.tolist(),
            lower_bound=lower.tolist(),
            upper_bound=upper.tolist(),
            expected_return=expected,
            direction=_direction(expected),
            confidence=_confidence(expected, daily_vol),
            latency_ms=(time.perf_counter() - started) * 1000,
            context_points=len(arr),
        )


async def _to_thread(function: Any, *args: Any, **kwargs: Any) -> Any:
    import asyncio

    return await asyncio.to_thread(function, *args, **kwargs)

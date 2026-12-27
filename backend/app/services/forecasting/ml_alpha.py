"""Walk-forward Gradient-Boosted Decision Stump ML Alpha Forecaster (Stage 3).

Pure NumPy boosted-tree ensemble trained causally on multi-horizon momentum,
RSI, realized volatility, and moving-average distance — runs in <40ms on CPU
with zero external C++ build dependencies.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import numpy as np

from app.domain.schemas.forecasting import ForecastHorizon, ForecastResult
from app.services.forecasting.providers import (
    ForecastProvider,
    _confidence,
    _direction,
    horizon_steps,
)


def _fit_boosted_stumps(
    X: np.ndarray,
    y: np.ndarray,
    *,
    n_estimators: int = 12,
    lr: float = 0.15,
) -> tuple[float, list[tuple[int, float, float, float]]]:
    base = float(np.mean(y))
    pred = np.full(len(y), base, dtype=float)
    stumps: list[tuple[int, float, float, float]] = []
    n_features = X.shape[1]

    for _ in range(n_estimators):
        resid = y - pred
        best_loss = float("inf")
        best_stump: tuple[int, float, float, float] | None = None
        for j in range(n_features):
            col = X[:, j]
            qs = np.quantile(col, [0.25, 0.50, 0.75])
            for thr in qs:
                left = col <= thr
                right = ~left
                if np.sum(left) < 5 or np.sum(right) < 5:
                    continue
                l_val = float(np.mean(resid[left]))
                r_val = float(np.mean(resid[right]))
                est = np.where(left, l_val, r_val)
                loss = float(np.mean((resid - est) ** 2))
                if loss < best_loss:
                    best_loss = loss
                    best_stump = (j, float(thr), l_val, r_val)
        if best_stump is None:
            break
        j, thr, l_val, r_val = best_stump
        stumps.append(best_stump)
        pred += lr * np.where(X[:, j] <= thr, l_val, r_val)

    return base, stumps


def _predict_stumps(
    x_row: np.ndarray,
    base: float,
    stumps: list[tuple[int, float, float, float]],
    lr: float = 0.15,
) -> float:
    out = base
    for j, thr, l_val, r_val in stumps:
        out += lr * (l_val if x_row[j] <= thr else r_val)
    return float(out)


class GradientBoostedAlphaProvider(ForecastProvider):
    """Causal walk-forward Gradient-Boosted Decision Stump ML forecaster."""

    name = "gbdt_alpha"

    async def forecast(
        self,
        symbol: str,
        values: list[float],
        timestamps: list[datetime],
        horizon: ForecastHorizon,
    ) -> ForecastResult:
        started = time.perf_counter()
        steps = horizon_steps(horizon)
        arr = np.asarray(
            [v for v in values[-450:] if np.isfinite(v) and v > 0], dtype=float
        )
        if len(arr) < 90:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(arr),
                error="At least 90 positive closes are required for GBDTAlpha.",
            )

        log_p = np.log(arr)
        log_r = np.diff(log_p)
        target_h = min(steps, 20)
        n = len(log_p)

        def _features_at(idx: int) -> list[float]:
            r5 = float(log_p[idx] - log_p[idx - 5])
            r20 = float(log_p[idx] - log_p[idx - 20])
            r50 = float(log_p[idx] - log_p[idx - 50])
            vol20 = float(np.std(log_r[idx - 20 : idx]))
            sma50 = float(np.mean(arr[idx - 49 : idx + 1]))
            dist50 = float(arr[idx] / max(sma50, 1e-9) - 1.0)
            diffs = np.diff(arr[idx - 14 : idx + 1])
            g = float(np.mean(np.maximum(diffs, 0.0)))
            loss = float(np.mean(np.maximum(-diffs, 0.0)))
            rsi = 100.0 if loss <= 1e-9 else 100.0 - (100.0 / (1.0 + g / loss))
            return [r5, r20, r50, vol20, dist50, rsi / 100.0]

        xs = [_features_at(i) for i in range(55, n - target_h)]
        ys = [float(log_p[i + target_h] - log_p[i]) for i in range(55, n - target_h)]
        if len(xs) < 25:
            return ForecastResult(
                symbol=symbol,
                horizon=horizon,
                model_name=self.name,
                status="UNAVAILABLE",
                latency_ms=(time.perf_counter() - started) * 1000,
                context_points=len(arr),
                error="Insufficient windows for GBDTAlpha.",
            )

        X = np.asarray(xs, dtype=float)
        y = np.asarray(ys, dtype=float)
        base, stumps = _fit_boosted_stumps(X, y)
        cur_feat = np.asarray(_features_at(n - 1), dtype=float)
        pred_target = _predict_stumps(cur_feat, base, stumps)
        daily_rate = float(np.clip(pred_target / target_h, -0.0018, 0.0018))
        sigma = float(np.clip(np.std(log_r[-60:]), 0.005, 0.045))

        close = float(arr[-1])
        step_idx = np.arange(1, steps + 1, dtype=float)
        path = close * np.exp(daily_rate * step_idx)
        band = np.minimum(0.45, sigma * np.sqrt(step_idx) * 1.645)
        lower = np.maximum(0.01, path * (1.0 - band))
        upper = path * (1.0 + band)
        expected = float(path[-1] / close - 1.0)
        step_days = (
            1
            if len(timestamps) < 2
            else max(1, round((timestamps[-1] - timestamps[-2]).total_seconds() / 86400))
        )
        last_ts = timestamps[-1] if timestamps else datetime.now(UTC)
        out_ts = [last_ts + timedelta(days=step_days * (i + 1)) for i in range(steps)]
        return ForecastResult(
            symbol=symbol,
            horizon=horizon,
            model_name=self.name,
            model_version="gbdt-stumps-alpha-v1",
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

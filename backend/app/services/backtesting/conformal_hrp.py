"""Wave 2: Sliding-Window Conformal Risk Control & Hierarchical Risk Parity (HRP)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def conformal_return_interval(
    residuals: list[float],
    point_forecast_pct: float,
    *,
    alpha: float = 0.10,
) -> dict[str, Any]:
    """Distribution-free split/sliding conformal prediction interval at (1 - alpha) coverage.

    Also computes a bounded position-size scalar [0.35, 1.0] that shrinks allocation
    automatically when interval width (nonconformity) widens during regime shifts.
    """
    if len(residuals) < 5:
        width = 4.5
        return {
            "alpha": alpha,
            "target_coverage": round(1.0 - alpha, 2),
            "quantile_radius_pct": width,
            "lower_pct": round(point_forecast_pct - width, 2),
            "upper_pct": round(point_forecast_pct + width, 2),
            "conformal_size_scalar": 0.75,
        }

    abs_res = np.abs(np.array(residuals, dtype=float))
    n = len(abs_res)
    q_level = min(1.0, math.ceil((n + 1) * (1.0 - alpha)) / n)
    radius = float(np.quantile(abs_res, q_level))
    # Shrink sizing smoothly when 90% radius exceeds 5%
    size_scalar = max(0.35, min(1.0, 5.0 / max(radius, 5.0)))

    return {
        "alpha": alpha,
        "target_coverage": round(1.0 - alpha, 2),
        "quantile_radius_pct": round(radius, 2),
        "lower_pct": round(point_forecast_pct - radius, 2),
        "upper_pct": round(point_forecast_pct + radius, 2),
        "conformal_size_scalar": round(size_scalar, 3),
    }


def _ivp_weights(cov: np.ndarray) -> np.ndarray:
    diag = np.maximum(np.diag(cov), 1e-10)
    inv = 1.0 / diag
    return inv / np.sum(inv)


def _cluster_var(cov: np.ndarray, indices: list[int]) -> float:
    sub = cov[np.ix_(indices, indices)]
    w = _ivp_weights(sub)
    return float(w @ sub @ w)


def compute_hrp_weights(returns_df: pd.DataFrame) -> dict[str, float]:
    """López de Prado Hierarchical Risk Parity (HRP) without covariance inversion.

    Uses correlation-distance ordering + recursive inverse-variance bisection.
    """
    cols = list(returns_df.columns)
    n = len(cols)
    if n == 0:
        return {}
    if n == 1:
        return {cols[0]: 1.0}

    clean = returns_df.fillna(0.0)
    cov = clean.cov().to_numpy(dtype=float)
    corr = clean.corr().fillna(0.0).to_numpy(dtype=float)
    corr = np.clip(corr, -1.0, 1.0)
    dist = np.sqrt(np.maximum(0.0, 0.5 * (1.0 - corr)))

    # Greedy nearest-neighbor quasi-diagonalization (zero scipy dependency required)
    order = [0]
    remaining = set(range(1, n))
    while remaining:
        last = order[-1]
        nxt = min(remaining, key=lambda j: dist[last, j])
        order.append(nxt)
        remaining.remove(nxt)

    weights = np.ones(n, dtype=float)
    clusters: list[list[int]] = [order]
    while clusters:
        next_clusters: list[list[int]] = []
        for cl in clusters:
            if len(cl) <= 1:
                continue
            mid = len(cl) // 2
            left = cl[:mid]
            right = cl[mid:]
            v_left = _cluster_var(cov, left)
            v_right = _cluster_var(cov, right)
            alpha = 1.0 - v_left / max(v_left + v_right, 1e-12)
            weights[left] *= alpha
            weights[right] *= 1.0 - alpha
            if len(left) > 1:
                next_clusters.append(left)
            if len(right) > 1:
                next_clusters.append(right)
        clusters = next_clusters

    weights = weights / max(float(np.sum(weights)), 1e-12)
    return {cols[i]: round(float(weights[i]), 4) for i in range(n)}

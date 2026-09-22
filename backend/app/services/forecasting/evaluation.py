"""Leakage-aware forecasting evaluation utilities."""
from __future__ import annotations

from collections.abc import Sequence
from math import isfinite, sqrt


def _pairs(
    actual: Sequence[float],
    predicted: Sequence[float],
) -> list[tuple[float, float]]:
    return [
        (float(a), float(p))
        for a, p in zip(actual, predicted, strict=False)
        if isfinite(float(a)) and isfinite(float(p))
    ]


def mae(actual: Sequence[float], predicted: Sequence[float]) -> float:
    pairs = _pairs(actual, predicted)
    return sum(abs(a - p) for a, p in pairs) / len(pairs) if pairs else 0.0


def rmse(actual: Sequence[float], predicted: Sequence[float]) -> float:
    pairs = _pairs(actual, predicted)
    return sqrt(sum((a - p) ** 2 for a, p in pairs) / len(pairs)) if pairs else 0.0


def mape(actual: Sequence[float], predicted: Sequence[float]) -> float:
    pairs = [(a, p) for a, p in _pairs(actual, predicted) if a != 0]
    return (
        sum(abs((a - p) / a) for a, p in pairs) / len(pairs)
        if pairs
        else 0.0
    )

def _direction(value: float) -> int:
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0

def directional_accuracy(
    actual: Sequence[float],
    predicted: Sequence[float],
    previous: Sequence[float] | None = None,
) -> float:
    """Return the proportion of forecasts with the correct price direction."""
    if len(actual) != len(predicted):
        raise ValueError("actual and predicted must have the same length")

    if not actual:
        return 0.0

    if previous is not None:
        if len(previous) != len(actual):
            raise ValueError(
                "previous must have the same length as actual and predicted"
            )

        actual_directions = [
            _direction(float(a) - float(prev))
            for a, prev in zip(actual, previous, strict=True)
        ]
        predicted_directions = [
            _direction(float(p) - float(prev))
            for p, prev in zip(predicted, previous, strict=True)
        ]
    else:
        if len(actual) < 2:
            return 0.0

        actual_directions = [
            _direction(float(actual[i]) - float(actual[i - 1]))
            for i in range(1, len(actual))
        ]
        predicted_directions = [
            _direction(float(predicted[i]) - float(predicted[i - 1]))
            for i in range(1, len(predicted))
        ]

    return sum(
        actual_direction == predicted_direction
        for actual_direction, predicted_direction in zip(
            actual_directions,
            predicted_directions,
            strict=True,
        )
    ) / len(actual_directions)
    
def forecast_bias(actual: Sequence[float], predicted: Sequence[float]) -> float:
    pairs = _pairs(actual, predicted)
    return sum(p - a for a, p in pairs) / len(pairs) if pairs else 0.0


def interval_coverage(
    actual: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
) -> float:
    rows = [
        (a, lo, hi)
        for a, lo, hi in zip(actual, lower, upper, strict=False)
        if lo <= hi
    ]
    if not rows:
        return 0.0
    return sum(lo <= a <= hi for a, lo, hi in rows) / len(rows)


def walk_forward_slices(
    values: Sequence[float],
    *,
    context_size: int,
    horizon: int,
    step: int | None = None,
) -> list[tuple[list[float], list[float]]]:
    """Create non-overlapping point-in-time evaluation windows.

    The caller performs inference only on each context slice and evaluates it
    against the immediately following future slice.
    """
    if context_size < 1 or horizon < 1:
        return []
    stride = step or horizon
    output: list[tuple[list[float], list[float]]] = []
    cursor = context_size
    while cursor + horizon <= len(values):
        output.append(
            (
                list(values[cursor - context_size : cursor]),
                list(values[cursor : cursor + horizon]),
            )
        )
        cursor += stride
    return output

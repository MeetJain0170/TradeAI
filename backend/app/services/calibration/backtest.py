"""Zero-leakage walk-forward signal calibration engine (Phase C).

Computes historical hit rates strictly from past price windows (index ``<= t``)
and forward outcomes (index ``t + forward_days``) so confidence percentages
reflect empirical historical accuracy rather than synthetic heuristics.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from app.domain.schemas.trade_plan import TradeHorizon
from app.services.decision.horizons import CalibrationLookup

_HORIZON_FORWARD_DAYS: dict[TradeHorizon, int] = {
    "intraday": 1,
    "swing": 10,
    "positional": 45,
    "long_term": 120,
}

_HORIZON_MIN_MOVE: dict[TradeHorizon, float] = {
    "intraday": 0.002,
    "swing": 0.010,
    "positional": 0.025,
    "long_term": 0.050,
}


@dataclass(frozen=True, slots=True)
class CalibrationBucketStats:
    horizon: TradeHorizon
    score_bucket: str
    hit_rate_pct: float
    sample_size: int
    avg_return_pct: float
    max_drawdown_pct: float


def score_bucket_for(score: float) -> str:
    if score >= 0.35:
        return "strong_bull"
    if score >= 0.15:
        return "bull"
    if score <= -0.35:
        return "strong_bear"
    if score <= -0.15:
        return "bear"
    return "neutral"


def _backward_signal_at(closes: np.ndarray, idx: int) -> float:
    """Strictly causal technical signal using only ``closes[: idx + 1]``."""
    price = float(closes[idx])
    if price <= 0 or idx < 50:
        return 0.0
    sma20 = float(np.mean(closes[idx - 19 : idx + 1]))
    sma50 = float(np.mean(closes[idx - 49 : idx + 1]))
    roc20 = (price - float(closes[idx - 20])) / max(1e-9, float(closes[idx - 20]))

    # 14-day causal RSI
    diffs = np.diff(closes[idx - 14 : idx + 1])
    gains = float(np.mean(np.maximum(diffs, 0.0)))
    losses = float(np.mean(np.maximum(-diffs, 0.0)))
    rsi = 100.0 - (100.0 / (1.0 + gains / losses)) if losses > 1e-9 else 100.0

    score = 0.0
    score += 0.30 if price > sma20 else -0.30
    score += 0.30 if price > sma50 else -0.30
    score += 0.20 if sma20 > sma50 else -0.20
    score += 0.15 if roc20 > 0.01 else (-0.15 if roc20 < -0.01 else 0.0)
    if 50 <= rsi < 72:
        score += 0.10
    elif rsi < 40:
        score -= 0.10
    return max(-1.0, min(1.0, score))


def compute_walk_forward_calibration(
    closes: Sequence[float],
    *,
    current_scores: dict[TradeHorizon, float] | None = None,
    min_samples: int = 15,
    scope: str = "symbol_walk_forward",
) -> tuple[dict[TradeHorizon, CalibrationLookup], list[CalibrationBucketStats]]:
    """Run causal walk-forward backtest across all 4 horizons.

    Returns both per-horizon lookups matching ``current_scores`` and full
    bucket statistics suitable for persisting into ``signal_calibration``.
    """
    arr = np.asarray([float(x) for x in closes if x and np.isfinite(x)], dtype=float)
    n = len(arr)
    if n < 70:
        empty: dict[TradeHorizon, CalibrationLookup] = {
            hz: CalibrationLookup(hit_rate_pct=None, sample_size=0, scope="uncalibrated")
            for hz in _HORIZON_FORWARD_DAYS
        }
        return empty, []

    causal_scores = np.array(
        [_backward_signal_at(arr, i) for i in range(n)], dtype=float
    )
    lookups: dict[TradeHorizon, CalibrationLookup] = {}
    all_buckets: list[CalibrationBucketStats] = []

    for hz, fwd in _HORIZON_FORWARD_DAYS.items():
        if n <= 55 + fwd:
            lookups[hz] = CalibrationLookup(
                hit_rate_pct=None, sample_size=0, scope="uncalibrated"
            )
            continue

        min_move = _HORIZON_MIN_MOVE[hz]
        buckets: dict[str, list[tuple[bool, float, float]]] = {}

        for t in range(50, n - fwd):
            sig = float(causal_scores[t])
            bucket = score_bucket_for(sig)
            entry = float(arr[t])
            future_window = arr[t + 1 : t + fwd + 1]
            exit_px = float(future_window[-1])
            ret = (exit_px - entry) / max(1e-9, entry)

            # Causal 14-day volatility for triple-barrier target/stop levels
            recent_diffs = np.abs(np.diff(arr[t - 14 : t + 1]))
            atr_proxy = float(np.mean(recent_diffs)) / max(1e-9, entry)
            target_pct = max(min_move, min(0.15, atr_proxy * 2.2))
            stop_pct = max(min_move * 0.8, min(0.10, atr_proxy * 1.6))

            if sig >= 0.15:
                up_px = entry * (1.0 + target_pct)
                dn_px = entry * (1.0 - stop_pct)
                hit_up = np.flatnonzero(future_window >= up_px)
                hit_dn = np.flatnonzero(future_window <= dn_px)
                if len(hit_up) and (not len(hit_dn) or hit_up[0] <= hit_dn[0]):
                    hit = True
                elif len(hit_dn):
                    hit = False
                else:
                    hit = ret > 0.0
                adverse = float((np.min(future_window) - entry) / max(1e-9, entry))
            elif sig <= -0.15:
                dn_px = entry * (1.0 - target_pct)
                up_px = entry * (1.0 + stop_pct)
                hit_dn = np.flatnonzero(future_window <= dn_px)
                hit_up = np.flatnonzero(future_window >= up_px)
                if len(hit_dn) and (not len(hit_up) or hit_dn[0] <= hit_up[0]):
                    hit = True
                elif len(hit_up):
                    hit = False
                else:
                    hit = ret < 0.0
                adverse = float((entry - np.max(future_window)) / max(1e-9, entry))
            else:
                hit = abs(ret) < max(0.04, min_move * 3.0)
                adverse = -abs(ret)
            buckets.setdefault(bucket, []).append((hit, ret * 100.0, adverse * 100.0))

        bucket_map: dict[str, CalibrationBucketStats] = {}
        for bname, rows in buckets.items():
            cnt = len(rows)
            if cnt == 0:
                continue
            hits = sum(1 for h, _, _ in rows if h)
            stats = CalibrationBucketStats(
                horizon=hz,
                score_bucket=bname,
                hit_rate_pct=round(100.0 * hits / cnt, 2),
                sample_size=cnt,
                avg_return_pct=round(sum(r for _, r, _ in rows) / cnt, 2),
                max_drawdown_pct=round(min(dd for _, _, dd in rows), 2),
            )
            bucket_map[bname] = stats
            all_buckets.append(stats)

        target_score = (
            float(current_scores[hz])
            if current_scores and hz in current_scores
            else float(causal_scores[-1])
        )
        target_bucket = score_bucket_for(target_score)
        matched = bucket_map.get(target_bucket)
        if matched is not None and matched.sample_size >= min_samples:
            lookups[hz] = CalibrationLookup(
                hit_rate_pct=matched.hit_rate_pct,
                sample_size=matched.sample_size,
                scope=scope,
            )
        else:
            # Fall back to pooled same-direction buckets if single bucket is small
            same_dir = (
                [b for k, b in bucket_map.items() if "bull" in k]
                if target_score >= 0.15
                else [b for k, b in bucket_map.items() if "bear" in k]
                if target_score <= -0.15
                else [b for k, b in bucket_map.items() if k == "neutral"]
            )
            pooled_n = sum(b.sample_size for b in same_dir)
            if pooled_n >= min_samples:
                pooled_hit = sum(b.hit_rate_pct * b.sample_size for b in same_dir) / pooled_n
                lookups[hz] = CalibrationLookup(
                    hit_rate_pct=round(pooled_hit, 2),
                    sample_size=pooled_n,
                    scope=f"{scope}_pooled",
                )
            else:
                lookups[hz] = CalibrationLookup(
                    hit_rate_pct=None,
                    sample_size=pooled_n,
                    scope="uncalibrated",
                )

    return lookups, all_buckets

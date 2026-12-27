"""Phase 2: López de Prado Triple-Barrier Meta-Labeler with Purged & Embargoed CV."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def generate_triple_barrier_labels(
    df: pd.DataFrame,
    signal_indices: list[int],
    *,
    stop_atr_mult: float = 1.8,
    target_atr_mult: float = 3.2,
    max_hold_bars: int = 20,
) -> list[dict[str, Any]]:
    """Label each primary signal: 1 if target hit before stop, else 0."""
    close = df["Close"].astype(float).to_numpy()
    high = df["High"].astype(float).to_numpy()
    low = df["Low"].astype(float).to_numpy()
    prev_c = np.roll(close, 1)
    prev_c[0] = close[0]
    tr = np.maximum(high - low, np.maximum(np.abs(high - prev_c), np.abs(low - prev_c)))
    atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().to_numpy()

    labels: list[dict[str, Any]] = []
    n = len(close)
    for idx in signal_indices:
        if idx < 20 or idx >= n - 2:
            continue
        entry = close[idx]
        cur_atr = atr[idx] if atr[idx] > 0 else entry * 0.02
        tp = entry + target_atr_mult * cur_atr
        sl = entry - stop_atr_mult * cur_atr
        end_idx = min(n - 1, idx + max_hold_bars)

        outcome = 0
        exit_bar = end_idx
        barrier = "TIME"
        for j in range(idx + 1, end_idx + 1):
            if low[j] <= sl:
                outcome = 0
                exit_bar = j
                barrier = "STOP"
                break
            if high[j] >= tp:
                outcome = 1
                exit_bar = j
                barrier = "TARGET"
                break
        else:
            outcome = 1 if close[end_idx] > entry else 0

        ret_20 = (close[idx] / close[idx - 20]) - 1.0
        vol_20 = float(np.std(np.diff(close[idx - 20 : idx + 1]) / np.maximum(close[idx - 20 : idx], 1e-9)))
        labels.append(
            {
                "bar_idx": idx,
                "exit_idx": exit_bar,
                "label": outcome,
                "barrier": barrier,
                "ret_20": float(ret_20),
                "vol_20": float(vol_20),
                "atr_pct": float(cur_atr / max(entry, 1e-9)),
            }
        )
    return labels


class TripleBarrierMetaLabeler:
    """Lightweight L2-regularized logistic meta-labeler with purged/embargoed CV."""

    def __init__(self, threshold: float = 0.55) -> None:
        self.threshold = threshold
        self.weights: np.ndarray | None = None
        self.bias: float = 0.0
        self.mean_: np.ndarray | None = None
        self.std_: np.ndarray | None = None

    @staticmethod
    def _sigmoid(z: np.ndarray) -> np.ndarray:
        return 1.0 / (1.0 + np.exp(-np.clip(z, -20.0, 20.0)))

    def _fit_raw(self, x: np.ndarray, y: np.ndarray, lr: float = 0.1, l2: float = 0.05, epochs: int = 200) -> None:
        self.mean_ = np.mean(x, axis=0)
        self.std_ = np.maximum(np.std(x, axis=0), 1e-6)
        xn = (x - self.mean_) / self.std_
        w = np.zeros(xn.shape[1], dtype=float)
        b = 0.0
        n = len(y)
        for _ in range(epochs):
            p = self._sigmoid(xn @ w + b)
            err = p - y
            w -= lr * ((xn.T @ err) / n + l2 * w)
            b -= lr * float(np.mean(err))
        self.weights = w
        self.bias = b

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        if self.weights is None or self.mean_ is None or self.std_ is None:
            return np.full(len(x), 0.5, dtype=float)
        xn = (x - self.mean_) / self.std_
        return self._sigmoid(xn @ self.weights + self.bias)

    def fit_and_evaluate_purged(
        self,
        labeled_events: list[dict[str, Any]],
        *,
        n_splits: int = 4,
        embargo_bars: int = 10,
    ) -> dict[str, Any]:
        """Train and evaluate with purged + embargoed K-fold CV (zero label overlap)."""
        if len(labeled_events) < 12:
            return {
                "samples": len(labeled_events),
                "base_win_rate": round(float(np.mean([e["label"] for e in labeled_events])), 3) if labeled_events else 0.0,
                "filtered_win_rate": 0.0,
                "brier_score": 0.25,
                "passed_ratio": 0.0,
                "status": "INSUFFICIENT_SAMPLES",
            }

        x = np.array([[e["ret_20"], e["vol_20"], e["atr_pct"]] for e in labeled_events], dtype=float)
        y = np.array([e["label"] for e in labeled_events], dtype=float)
        starts = np.array([e["bar_idx"] for e in labeled_events], dtype=int)
        ends = np.array([e["exit_idx"] for e in labeled_events], dtype=int)

        fold_size = max(1, len(y) // n_splits)
        oof_probs = np.full(len(y), 0.5, dtype=float)

        for k in range(n_splits):
            val_lo = k * fold_size
            val_hi = len(y) if k == n_splits - 1 else (k + 1) * fold_size
            if val_lo >= len(y):
                break
            val_start_bar = int(starts[val_lo])
            val_end_bar = int(np.max(ends[val_lo:val_hi])) + embargo_bars
            # Purge any training sample whose [bar_idx, exit_idx] overlaps validation + embargo
            train_mask = np.ones(len(y), dtype=bool)
            train_mask[val_lo:val_hi] = False
            overlap = (ends >= val_start_bar) & (starts <= val_end_bar)
            train_mask[overlap] = False

            if int(np.sum(train_mask)) < 6:
                continue
            self._fit_raw(x[train_mask], y[train_mask])
            oof_probs[val_lo:val_hi] = self.predict_proba(x[val_lo:val_hi])

        # Fit final model on all events
        self._fit_raw(x, y)
        passed = oof_probs >= self.threshold
        brier = float(np.mean((oof_probs - y) ** 2))
        filtered_wr = float(np.mean(y[passed])) if int(np.sum(passed)) > 0 else float(np.mean(y))

        return {
            "samples": len(y),
            "threshold": self.threshold,
            "base_win_rate": round(float(np.mean(y)), 3),
            "filtered_win_rate": round(filtered_wr, 3),
            "brier_score": round(brier, 4),
            "passed_ratio": round(float(np.mean(passed)), 3),
            "status": "READY",
        }

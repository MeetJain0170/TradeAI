"""PSI Feature Drift Detection & Calibration Reliability Analytics."""

from __future__ import annotations

from typing import Any

import numpy as np


def compute_baseline_histograms(
    X: np.ndarray,
    feature_names: tuple[str, ...],
    n_bins: int = 10,
) -> dict[str, dict[str, Any]]:
    """Capture quantile bin edges and expected proportions from training data for PSI drift checks."""
    stats: dict[str, dict[str, Any]] = {}
    for j, name in enumerate(feature_names):
        col = X[:, j]
        valid = col[np.isfinite(col)]
        if len(valid) < 20:
            continue
        quantiles = np.linspace(0.0, 1.0, n_bins + 1)
        edges = np.unique(np.quantile(valid, quantiles))
        if len(edges) < 3:
            continue
        edges[0] = -np.inf
        edges[-1] = np.inf
        counts, _ = np.histogram(valid, bins=edges)
        props = np.maximum(counts / max(len(valid), 1), 1e-4)
        stats[name] = {
            "edges": [float(e) if np.isfinite(e) else ("-inf" if e < 0 else "inf") for e in edges],
            "expected": [round(float(p), 6) for p in props],
            "mean": round(float(np.mean(valid)), 6),
            "std": round(float(np.std(valid)), 6),
        }
    return stats


def _decode_edges(raw_edges: list[Any]) -> np.ndarray:
    vals: list[float] = []
    for e in raw_edges:
        if e == "-inf":
            vals.append(-np.inf)
        elif e == "inf":
            vals.append(np.inf)
        else:
            vals.append(float(e))
    return np.asarray(vals, dtype=float)


def compute_psi_report(
    live_vectors: list[dict[str, float]],
    baseline_stats: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute Population Stability Index (PSI) per feature comparing live predictions vs training baseline."""
    if not live_vectors or not baseline_stats:
        return {
            "sample_size": len(live_vectors),
            "max_psi": 0.0,
            "mean_psi": 0.0,
            "status": "INSUFFICIENT_DATA" if len(live_vectors) < 5 else "HEALTHY",
            "features": [],
        }

    feature_rows: list[dict[str, Any]] = []
    for fname, bstat in baseline_stats.items():
        vals = np.asarray(
            [float(v[fname]) for v in live_vectors if fname in v and np.isfinite(float(v[fname]))],
            dtype=float,
        )
        if len(vals) < 5:
            continue
        edges = _decode_edges(bstat["edges"])
        expected = np.asarray(bstat["expected"], dtype=float)
        counts, _ = np.histogram(vals, bins=edges)
        # Jeffreys / Laplace smoothing prevents zero-count quantile bins on small live windows (n<50)
        # from inflating ln(actual/expected) while preserving sensitivity to genuine shift.
        k_bins = max(len(expected), 1)
        actual = (counts + 0.5) / (float(len(vals)) + 0.5 * float(k_bins))
        actual = actual / max(float(np.sum(actual)), 1e-9)
        psi = float(np.sum((actual - expected) * np.log(actual / expected)))
        psi = round(max(0.0, psi), 4)
        status = "DRIFTED" if psi >= 0.25 else "WATCH" if psi >= 0.10 else "HEALTHY"
        feature_rows.append(
            {
                "feature": fname,
                "psi": psi,
                "status": status,
                "train_mean": bstat.get("mean"),
                "live_mean": round(float(np.mean(vals)), 4),
            }
        )

    feature_rows.sort(key=lambda r: r["psi"], reverse=True)
    psi_vals = [r["psi"] for r in feature_rows]
    max_psi = max(psi_vals) if psi_vals else 0.0
    mean_psi = round(float(np.mean(psi_vals)), 4) if psi_vals else 0.0
    overall = (
        "INSUFFICIENT_DATA"
        if not feature_rows
        else "DRIFTED"
        if max_psi >= 0.25
        else "WATCH"
        if max_psi >= 0.10
        else "HEALTHY"
    )
    return {
        "sample_size": len(live_vectors),
        "max_psi": max_psi,
        "mean_psi": mean_psi,
        "status": overall,
        "features": feature_rows,
    }


def compute_calibration_curve(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    n_bins: int = 8,
) -> dict[str, Any]:
    """Compute Brier score, Expected Calibration Error (ECE), and binned reliability curve."""
    yt = np.asarray(y_true, dtype=float)
    yp = np.clip(np.asarray(y_prob, dtype=float), 0.0, 1.0)
    mask = np.isfinite(yt) & np.isfinite(yp)
    yt = yt[mask]
    yp = yp[mask]
    if len(yt) == 0:
        return {"brier_score": None, "ece": None, "bins": []}

    brier = round(float(np.mean((yp - yt) ** 2)), 4)
    # Use quantile edges when predicted probabilities cluster in a narrow band so calibration curve remains informative
    q_edges = np.unique(np.quantile(yp, np.linspace(0.0, 1.0, n_bins + 1)))
    edges = q_edges if len(q_edges) >= 4 else np.linspace(0.0, 1.0, n_bins + 1)
    n_eff = len(edges) - 1
    bins: list[dict[str, Any]] = []
    ece = 0.0
    total = len(yt)
    for i in range(n_eff):
        lo, hi = float(edges[i]), float(edges[i + 1])
        in_bin = (yp >= lo) & (yp <= hi if i == n_eff - 1 else yp < hi)
        cnt = int(np.sum(in_bin))
        if cnt == 0:
            continue
        mean_pred = float(np.mean(yp[in_bin]))
        actual_rate = float(np.mean(yt[in_bin]))
        ece += (cnt / total) * abs(actual_rate - mean_pred)
        bins.append(
            {
                "bin_low": round(float(lo), 2),
                "bin_high": round(float(hi), 2),
                "mean_predicted": round(mean_pred, 4),
                "actual_win_rate": round(actual_rate, 4),
                "count": cnt,
            }
        )
    return {
        "brier_score": brier,
        "ece": round(float(ece), 4),
        "sample_size": total,
        "bins": bins,
    }

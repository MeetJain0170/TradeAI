from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.drift import (
    compute_baseline_histograms,
    compute_calibration_curve,
    compute_psi_report,
)
from app.ml.features import (
    FEATURE_COLUMNS,
    build_feature_panel,
    compute_live_feature_vector,
)
from app.ml.labeling import attach_dual_ground_truth
from app.ml.registry import get_quant_registry
from app.services.mlops.metrics import render_prometheus_metrics


def _synthetic_ohlcv(n_days: int = 260) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2024-01-01", periods=n_days)
    rows: list[pd.DataFrame] = []
    for sym, drift in (("AAA", 0.0012), ("BBB", -0.0005), ("CCC", 0.0004)):
        rets = rng.normal(drift, 0.015, size=n_days)
        close = 100.0 * np.exp(np.cumsum(rets))
        high = close * (1.0 + rng.uniform(0.002, 0.018, size=n_days))
        low = close * (1.0 - rng.uniform(0.002, 0.018, size=n_days))
        vol = rng.uniform(1e5, 5e5, size=n_days)
        rows.append(
            pd.DataFrame(
                {
                    "date": dates,
                    "symbol": sym,
                    "market": "US",
                    "sector": "Tech",
                    "open": close,
                    "high": high,
                    "low": low,
                    "close": close,
                    "volume": vol,
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def test_feature_panel_and_dual_ground_truth_labels() -> None:
    ohlcv = _synthetic_ohlcv()
    panel = build_feature_panel(ohlcv)
    assert not panel.empty
    for col in FEATURE_COLUMNS:
        assert col in panel.columns

    labeled = attach_dual_ground_truth(panel, horizon_days=20)
    valid = labeled.dropna(subset=["alpha_rank_20d", "tb_win", "tb_outcome"])
    assert len(valid) > 100
    assert valid["alpha_rank_20d"].between(0.0, 1.0).all()
    assert set(valid["tb_outcome"].unique()).issubset({-1.0, 0.0, 1.0})
    assert set(valid["tb_win"].unique()).issubset({0.0, 1.0})


def test_live_feature_vector_matches_schema() -> None:
    closes = np.linspace(100.0, 130.0, 150)
    vec = compute_live_feature_vector(closes, bench_ret_60d=0.05, vix_level=15.5)
    assert vec is not None
    assert set(vec.keys()) == set(FEATURE_COLUMNS)
    assert all(np.isfinite(v) for v in vec.values())


def test_psi_drift_detects_shift_and_calibration_curve() -> None:
    rng = np.random.default_rng(7)
    X_train = rng.normal(0.0, 1.0, size=(500, 2))
    names = ("f1", "f2")
    hist = compute_baseline_histograms(X_train, names, n_bins=8)

    # Identical distribution -> HEALTHY
    live_same = [{"f1": float(rng.normal(0.0, 1.0)), "f2": float(rng.normal(0.0, 1.0))} for _ in range(120)]
    rep_same = compute_psi_report(live_same, hist)
    assert rep_same["status"] in ("HEALTHY", "WATCH")

    # Shifted distribution -> DRIFTED
    live_shift = [{"f1": float(rng.normal(3.5, 1.0)), "f2": float(rng.normal(0.0, 1.0))} for _ in range(120)]
    rep_shift = compute_psi_report(live_shift, hist)
    assert rep_shift["status"] == "DRIFTED"
    assert rep_shift["max_psi"] >= 0.25

    cal = compute_calibration_curve(np.array([0, 0, 1, 1, 1]), np.array([0.2, 0.3, 0.7, 0.8, 0.9]))
    assert cal["brier_score"] is not None and cal["brier_score"] < 0.1
    assert len(cal["bins"]) >= 2


def test_trained_quant_registry_and_prometheus_metrics() -> None:
    reg = get_quant_registry()
    if reg.is_ready():
        closes = np.linspace(100.0, 140.0, 160)
        vec = compute_live_feature_vector(closes, bench_ret_60d=0.04, vix_level=15.0)
        assert vec is not None
        alpha = reg.predict_alpha_rank(vec)
        meta = reg.predict_meta_win_prob(vec)
        assert alpha is not None and 0.0 <= alpha["alpha_score_0_100"] <= 100.0
        assert meta is not None and 0.05 <= meta["calibrated_win_prob"] <= 0.95

    body, ctype = render_prometheus_metrics()
    assert b"tradeai_ml_inference_latency_seconds" in body
    assert "text/plain" in ctype

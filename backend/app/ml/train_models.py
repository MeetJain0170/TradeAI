"""Purged Walk-Forward Training Pipeline for TradeAI's Proprietary Quant-ML Models.

Trains and evaluates two institutional LightGBM models on the Parquet/DuckDB lakehouse:
1. Cross-Sectional Alpha Ranker (`alpha_ranker`) -> predicts forward 20d excess alpha rank.
2. Isotonic-Calibrated Triple-Barrier Meta-Labeler (`meta_labeler`) -> predicts P(Target Hit before SL).

Strict anti-leakage safeguards:
- Temporal split by date (65% Train -> 20d Embargo -> 15% Calibration/Val -> 20d Embargo -> 20% Holdout Test).
- Isotonic calibration fitted strictly on the purged Validation split, never on Train or Test.
- Logs all parameters, OOS metrics (Rank IC, IC-IR, Decile Spread, Brier Score, ROC-AUC, ECE),
  reliability curves, feature importances, and baseline PSI histograms to MLflow + local Registry.
"""

from __future__ import annotations

import json
import logging
import os
import pickle
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score

from app.ml.drift import compute_baseline_histograms, compute_calibration_curve
from app.ml.features import FEATURE_COLUMNS, build_feature_panel
from app.ml.labeling import attach_dual_ground_truth
from app.ml.lakehouse import (
    DEFAULT_DATA_DIR,
    ingest_lakehouse,
    query_lakehouse_benchmarks,
    query_lakehouse_ohlcv,
)

logger = logging.getLogger(__name__)

MODELS_DIR = DEFAULT_DATA_DIR / "models"
MLRUNS_DIR = DEFAULT_DATA_DIR / "mlruns"


def _setup_mlflow() -> tuple[Any | None, str]:
    """Connect to MLflow server if configured, otherwise use local SQLite-backed MLflow store."""
    try:
        import mlflow

        uri = os.environ.get("MLFLOW_TRACKING_URI", "").strip()
        if not uri:
            MLRUNS_DIR.mkdir(parents=True, exist_ok=True)
            db_path = (MLRUNS_DIR / "mlflow.db").resolve().as_posix()
            uri = f"sqlite:///{db_path}"
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("TradeAI-Quant-ML")
        return mlflow, uri
    except Exception as exc:
        logger.warning("MLflow unavailable (%s); continuing with local artifact registry.", exc)
        return None, "local"


def _purged_temporal_splits(
    dates: pd.Series,
    *,
    embargo_days: int = 20,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, str]]:
    """Partition dates strictly chronologically with purged embargo gaps to eliminate overlapping-label leakage."""
    unique_dates = np.sort(dates.dropna().unique())
    n = len(unique_dates)
    if n < 120:
        raise ValueError(f"Need at least 120 unique trading dates for purged walk-forward split (got {n}).")

    tr_end_idx = int(n * 0.65)
    val_start_idx = min(n - 40, tr_end_idx + embargo_days)
    val_end_idx = min(n - 25, val_start_idx + max(25, int(n * 0.15)))
    test_start_idx = min(n - 15, val_end_idx + embargo_days)

    tr_end = unique_dates[tr_end_idx]
    val_start = unique_dates[val_start_idx]
    val_end = unique_dates[val_end_idx]
    test_start = unique_dates[test_start_idx]

    d_arr = dates.to_numpy()
    train_mask = d_arr <= tr_end
    val_mask = (d_arr >= val_start) & (d_arr <= val_end)
    test_mask = d_arr >= test_start

    meta = {
        "train_end": str(pd.Timestamp(tr_end).date()),
        "val_start": str(pd.Timestamp(val_start).date()),
        "val_end": str(pd.Timestamp(val_end).date()),
        "test_start": str(pd.Timestamp(test_start).date()),
        "test_end": str(pd.Timestamp(unique_dates[-1]).date()),
        "embargo_trading_days": str(embargo_days),
    }
    return train_mask, val_mask, test_mask, meta


def _daily_rank_ic(df_test: pd.DataFrame, pred_col: str, target_col: str) -> tuple[float, float, float]:
    """Compute mean daily cross-sectional Spearman Rank IC, IC-IR, and Top-vs-Bottom decile spread."""
    ics: list[float] = []
    spreads: list[float] = []
    for _dt, grp in df_test.groupby("date"):
        if len(grp) < 15:
            continue
        p = grp[pred_col].to_numpy(dtype=float)
        y = grp[target_col].to_numpy(dtype=float)
        if np.std(p) <= 1e-9 or np.std(y) <= 1e-9:
            continue
        corr = spearmanr(p, y).statistic
        if np.isfinite(corr):
            ics.append(float(corr))
        q_hi = np.quantile(p, 0.90)
        q_lo = np.quantile(p, 0.10)
        top_ret = float(np.mean(grp.loc[p >= q_hi, "excess_ret_20d"]))
        bot_ret = float(np.mean(grp.loc[p <= q_lo, "excess_ret_20d"]))
        if np.isfinite(top_ret) and np.isfinite(bot_ret):
            spreads.append(top_ret - bot_ret)

    mean_ic = round(float(np.mean(ics)), 4) if ics else 0.0
    std_ic = float(np.std(ics)) if len(ics) > 1 else 0.0
    ic_ir = round(mean_ic / std_ic, 3) if std_ic > 1e-9 else 0.0
    spread_pct = round(float(np.mean(spreads)) * 100.0, 2) if spreads else 0.0
    return mean_ic, ic_ir, spread_pct


def train_quant_models(
    *,
    role: str = "champion",
    ensure_lakehouse: bool = True,
    max_per_market: int = 200,
    period: str = "4y",
    num_leaves: int = 24,
    learning_rate: float = 0.04,
    n_estimators: int = 220,
) -> dict[str, Any]:
    """Train both Alpha Ranker & Calibrated Meta-Labeler with purged walk-forward validation."""
    t0 = time.perf_counter()
    ohlcv = query_lakehouse_ohlcv()
    if ohlcv.empty and ensure_lakehouse:
        ingest_lakehouse(max_per_market=max_per_market, period=period)
        ohlcv = query_lakehouse_ohlcv()
    if ohlcv.empty:
        raise RuntimeError("No lakehouse OHLCV data available for training.")

    benchmarks = query_lakehouse_benchmarks()
    panel = build_feature_panel(ohlcv, benchmarks)
    labeled = attach_dual_ground_truth(panel, benchmarks, horizon_days=20)

    # Keep rows with valid dual targets and core features
    valid_df = labeled.dropna(subset=["alpha_rank_20d", "tb_win", "excess_ret_20d", "ret_20d", "rsi_14"]).copy()
    X_all = valid_df[list(FEATURE_COLUMNS)].fillna(0.0).to_numpy(dtype=float)
    y_rank = valid_df["alpha_rank_20d"].to_numpy(dtype=float)
    y_win = valid_df["tb_win"].to_numpy(dtype=int)

    train_m, val_m, test_m, split_meta = _purged_temporal_splits(valid_df["date"], embargo_days=20)
    X_tr, X_va, X_te = X_all[train_m], X_all[val_m], X_all[test_m]
    yr_tr, yr_va, yr_te = y_rank[train_m], y_rank[val_m], y_rank[test_m]
    yw_tr, yw_va, yw_te = y_win[train_m], y_win[val_m], y_win[test_m]

    # 1. Cross-Sectional LightGBM Alpha Ranker
    alpha_model = lgb.LGBMRegressor(
        n_estimators=n_estimators,
        learning_rate=learning_rate,
        num_leaves=num_leaves,
        max_depth=5,
        min_child_samples=80,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.75,
        reg_alpha=1.0,
        reg_lambda=5.0,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    alpha_model.fit(
        X_tr,
        yr_tr,
        eval_set=[(X_va, yr_va)],
        callbacks=[lgb.early_stopping(25, verbose=False)],
    )
    test_eval_df = valid_df.loc[test_m, ["date", "symbol", "excess_ret_20d", "alpha_rank_20d"]].copy()
    va_alpha_pred = alpha_model.predict(X_va)
    alpha_pred_mean = float(np.mean(va_alpha_pred))
    alpha_pred_std = max(float(np.std(va_alpha_pred)), 1e-4)
    test_eval_df["pred_rank"] = alpha_model.predict(X_te)
    oos_rank_ic, oos_ic_ir, oos_decile_spread_pct = _daily_rank_ic(
        test_eval_df, "pred_rank", "excess_ret_20d"
    )

    # 2. Smooth Platt/Isotonic-Calibrated Triple-Barrier Meta-Labeler
    from sklearn.linear_model import LogisticRegression

    meta_base = lgb.LGBMClassifier(
        n_estimators=n_estimators,
        learning_rate=max(learning_rate, 0.045),
        num_leaves=num_leaves,
        max_depth=6,
        min_child_samples=40,
        subsample=0.8,
        subsample_freq=1,
        colsample_bytree=0.75,
        reg_alpha=0.5,
        reg_lambda=1.5,
        random_state=42,
        n_jobs=-1,
        verbose=-1,
    )
    meta_base.fit(
        X_tr,
        yw_tr,
        eval_set=[(X_va, yw_va)],
        callbacks=[lgb.early_stopping(35, verbose=False)],
    )
    raw_va_prob = np.clip(meta_base.predict_proba(X_va)[:, 1], 1e-4, 1.0 - 1e-4)
    raw_te_prob = np.clip(meta_base.predict_proba(X_te)[:, 1], 1e-4, 1.0 - 1e-4)

    # Smooth Platt calibration on log-odds avoids staircase flat plateaus while keeping strict calibration
    va_logits = np.log(raw_va_prob / (1.0 - raw_va_prob)).reshape(-1, 1)
    te_logits = np.log(raw_te_prob / (1.0 - raw_te_prob)).reshape(-1, 1)
    platt = LogisticRegression(C=1.0)
    platt.fit(va_logits, yw_va)
    cal_te_prob = np.clip(platt.predict_proba(te_logits)[:, 1], 0.05, 0.95)

    raw_cal = compute_calibration_curve(yw_te, raw_te_prob)
    cal_eval = compute_calibration_curve(yw_te, cal_te_prob)
    oos_roc_auc = round(float(roc_auc_score(yw_te, cal_te_prob)), 4) if len(np.unique(yw_te)) > 1 else 0.5
    top20_thr = float(np.quantile(cal_te_prob, 0.80))
    top20_mask = cal_te_prob >= top20_thr
    top20_hit_rate = round(float(np.mean(yw_te[top20_mask])) * 100.0, 2) if np.any(top20_mask) else 0.0
    base_hit_rate = round(float(np.mean(yw_te)) * 100.0, 2) if len(yw_te) else 0.0

    # Feature importances (normalized %)
    def _norm_imp(model: Any) -> list[dict[str, Any]]:
        imp = np.asarray(model.feature_importances_, dtype=float)
        tot = float(np.sum(imp)) or 1.0
        rows = [
            {"feature": FEATURE_COLUMNS[i], "importance_pct": round(float(imp[i] / tot) * 100.0, 2)}
            for i in range(len(FEATURE_COLUMNS))
        ]
        rows.sort(key=lambda r: r["importance_pct"], reverse=True)
        return rows

    alpha_imp = _norm_imp(alpha_model)
    meta_imp = _norm_imp(meta_base)
    baseline_hist = compute_baseline_histograms(X_tr, FEATURE_COLUMNS, n_bins=10)

    version_tag = f"v{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    version_dir = MODELS_DIR / version_tag
    version_dir.mkdir(parents=True, exist_ok=True)

    mlflow_mod, mlflow_uri = _setup_mlflow()
    mlflow_run_id: str | None = None
    elapsed = round(time.perf_counter() - t0, 2)

    metrics_payload: dict[str, Any] = {
        "version": version_tag,
        "role": role,
        "trained_at": datetime.now(UTC).isoformat(),
        "elapsed_sec": elapsed,
        "symbols_count": int(valid_df["symbol"].nunique()),
        "rows_train": int(len(X_tr)),
        "rows_val": int(len(X_va)),
        "rows_test": int(len(X_te)),
        "split": split_meta,
        "alpha_ranker": {
            "oos_rank_ic": oos_rank_ic,
            "oos_ic_ir": oos_ic_ir,
            "oos_top_bottom_decile_spread_pct": oos_decile_spread_pct,
            "feature_importance": alpha_imp[:12],
        },
        "meta_labeler": {
            "oos_brier_raw": raw_cal["brier_score"],
            "oos_brier_calibrated": cal_eval["brier_score"],
            "oos_ece": cal_eval["ece"],
            "oos_roc_auc": oos_roc_auc,
            "oos_base_hit_rate_pct": base_hit_rate,
            "oos_top20_hit_rate_pct": top20_hit_rate,
            "calibration_bins": cal_eval["bins"],
            "feature_importance": meta_imp[:12],
        },
        "hyperparameters": {
            "num_leaves": num_leaves,
            "learning_rate": learning_rate,
            "n_estimators": n_estimators,
        },
        "mlflow_uri": mlflow_uri,
        "mlflow_run_id": None,
    }

    if mlflow_mod is not None:
        try:
            with mlflow_mod.start_run(run_name=f"quant_{role}_{version_tag}") as run:
                mlflow_run_id = run.info.run_id
                metrics_payload["mlflow_run_id"] = mlflow_run_id
                mlflow_mod.log_params(
                    {
                        "role": role,
                        "version": version_tag,
                        "num_leaves": num_leaves,
                        "learning_rate": learning_rate,
                        "n_estimators": n_estimators,
                        "symbols": int(valid_df["symbol"].nunique()),
                        "rows_train": int(len(X_tr)),
                        "rows_test": int(len(X_te)),
                    }
                )
                mlflow_mod.log_metrics(
                    {
                        "oos_rank_ic": oos_rank_ic,
                        "oos_ic_ir": oos_ic_ir,
                        "oos_decile_spread_pct": oos_decile_spread_pct,
                        "oos_brier_raw": float(raw_cal["brier_score"] or 0.25),
                        "oos_brier_calibrated": float(cal_eval["brier_score"] or 0.25),
                        "oos_ece": float(cal_eval["ece"] or 0.0),
                        "oos_roc_auc": oos_roc_auc,
                        "oos_top20_hit_rate_pct": top20_hit_rate,
                    }
                )
        except Exception as exc:
            logger.warning("MLflow metric logging failed (non-fatal): %s", exc)

    bundle = {
        "version": version_tag,
        "feature_columns": FEATURE_COLUMNS,
        "alpha_model": alpha_model,
        "alpha_pred_mean": alpha_pred_mean,
        "alpha_pred_std": alpha_pred_std,
        "meta_model": meta_base,
        "meta_calibrator": platt,
        "meta_calibrator_kind": "platt",
        "metadata": metrics_payload,
        "baseline_histograms": baseline_hist,
    }
    with (version_dir / "bundle.pkl").open("wb") as fh:
        pickle.dump(bundle, fh)
    (version_dir / "metadata.json").write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")
    (version_dir / "feature_stats.json").write_text(json.dumps(baseline_hist, indent=2), encoding="utf-8")

    # Update registry pointer (champion or challenger)
    pointer_path = MODELS_DIR / "registry.json"
    registry_state: dict[str, Any] = {"champion": None, "challenger": None, "versions": []}
    if pointer_path.exists():
        try:
            registry_state = json.loads(pointer_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    if role == "champion" or not registry_state.get("champion"):
        registry_state["champion"] = version_tag
    else:
        registry_state["challenger"] = version_tag
    versions_list = [v for v in (registry_state.get("versions") or []) if v.get("version") != version_tag]
    versions_list.insert(0, metrics_payload)
    registry_state["versions"] = versions_list[:12]
    pointer_path.write_text(json.dumps(registry_state, indent=2), encoding="utf-8")

    return metrics_payload


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    res = train_quant_models(role="champion", ensure_lakehouse=True)
    print(json.dumps(res, indent=2))

"""Purged Walk-Forward Multi-Model Training Pipeline for TradeAI Quant-ML.

Trains, cross-examines, and calibrates 4 model families across the Parquet/DuckDB lakehouse:
- Families benchmarked on identical chronological purged splits:
  1. LightGBM
  2. XGBoost
  3. CatBoost
  4. HistGradientBoosting (scikit-learn)

Dual institutional targets:
1. Cross-Sectional Alpha Ranker -> predicts forward 20d market-neutral excess alpha rank.
   Uses Validation Rank IC to select the best model or Top-2 Z-score ensemble (never peeking at Test!).
2. Stacked Triple-Barrier Meta-Labeler -> takes the 34 base features PLUS leak-free
   expanding OOF Alpha Ranker predictions & regime interactions to predict calibrated
   P(Target Hit before SL net of 50 bps costs).
"""

from __future__ import annotations

import gc
import json
import logging
import os
import pickle
import time
from datetime import UTC, datetime
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from sklearn.linear_model import LogisticRegression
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


META_EXCLUDED_COLS: frozenset[str] = frozenset({"vix_level", "vix_vol_interact"})


def augment_meta_features(
    X_base: np.ndarray,
    alpha_z: np.ndarray,
    feature_columns: tuple[str, ...] = FEATURE_COLUMNS,
) -> np.ndarray:
    """Append stacked OOF Alpha signal and stationarized trend interactions, dropping calendar-prone levels."""
    keep_idx = [i for i, c in enumerate(feature_columns) if c not in META_EXCLUDED_COLS]
    X_clean = X_base[:, keep_idx]

    idx_sma = feature_columns.index("sma50_over_200") if "sma50_over_200" in feature_columns else -1
    idx_don = feature_columns.index("donchian_pos_60d") if "donchian_pos_60d" in feature_columns else -1

    trend_sign = (X_base[:, idx_sma] > 0.0).astype(float) if idx_sma >= 0 else np.ones(len(X_base))
    don_pos = X_base[:, idx_don] if idx_don >= 0 else np.full(len(X_base), 0.5)

    az = np.asarray(alpha_z, dtype=float).reshape(-1)
    extra = np.column_stack(
        [
            az,
            np.abs(az),
            az * trend_sign,
            az * np.clip(don_pos, 0.0, 1.0),
        ]
    )
    return np.hstack([X_clean, extra])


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
    val_end_idx = min(n - 25, val_start_idx + max(30, int(n * 0.15)))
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


def _daily_rank_ic(df_eval: pd.DataFrame, pred_col: str, target_col: str) -> tuple[float, float, float]:
    """Compute mean daily cross-sectional Spearman Rank IC, IC-IR, and Top-vs-Bottom decile spread."""
    ics: list[float] = []
    spreads: list[float] = []
    for _dt, grp in df_eval.groupby("date"):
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


def _fit_alpha_family(
    family: str,
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    X_va: np.ndarray,
    y_va: np.ndarray,
    *,
    num_leaves: int,
    learning_rate: float,
    n_estimators: int,
) -> Any | None:
    """Fit one regressor family cleanly; returns None if optional library is unavailable."""
    if family == "LightGBM":
        m = lgb.LGBMRegressor(
            n_estimators=max(n_estimators, 300),
            learning_rate=learning_rate,
            num_leaves=num_leaves,
            max_depth=6,
            min_child_samples=100,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.75,
            reg_alpha=1.5,
            reg_lambda=6.0,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        )
        m.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], callbacks=[lgb.early_stopping(30, verbose=False)])
        return m

    if family == "XGBoost":
        try:
            from xgboost import XGBRegressor

            m = XGBRegressor(
                n_estimators=max(n_estimators, 300),
                learning_rate=learning_rate,
                max_depth=5,
                min_child_weight=60,
                subsample=0.8,
                colsample_bytree=0.75,
                reg_alpha=1.5,
                reg_lambda=6.0,
                tree_method="hist",
                early_stopping_rounds=30,
                eval_metric="rmse",
                random_state=42,
                n_jobs=-1,
            )
            m.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], verbose=False)
            return m
        except Exception as exc:
            logger.warning("XGBoost Regressor skipped: %s", exc)
            return None

    if family == "CatBoost":
        try:
            from catboost import CatBoostRegressor

            m = CatBoostRegressor(
                iterations=max(n_estimators, 360),
                learning_rate=max(learning_rate, 0.045),
                depth=6,
                l2_leaf_reg=6.0,
                random_seed=42,
                thread_count=-1,
                verbose=0,
            )
            m.fit(X_tr, y_tr, eval_set=(X_va, y_va), early_stopping_rounds=35, verbose=False)
            return m
        except Exception as exc:
            logger.warning("CatBoost Regressor skipped: %s", exc)
            return None

    if family == "HistGradientBoosting":
        m = HistGradientBoostingRegressor(
            max_iter=240,
            learning_rate=0.05,
            max_depth=6,
            min_samples_leaf=80,
            l2_regularization=3.0,
            early_stopping=True,
            validation_fraction=None,
            n_iter_no_change=20,
            random_state=42,
        )
        # HistGBR with validation_fraction=None uses training loss early stopping
        m.fit(X_tr, y_tr)
        return m

    return None


def _fit_meta_family(
    family: str,
    X_tr: np.ndarray,
    y_tr: np.ndarray,
    X_va: np.ndarray,
    y_va: np.ndarray,
    *,
    num_leaves: int,
    learning_rate: float,
    n_estimators: int,
) -> Any | None:
    """Fit one strongly regularized binary classifier family for stacked Meta-Labeling."""
    if family == "LogisticLinear":
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import RobustScaler

        m = make_pipeline(
            RobustScaler(),
            LogisticRegression(C=0.05, max_iter=500, random_state=42),
        )
        m.fit(X_tr, y_tr)
        return m

    if family == "LightGBM":
        m = lgb.LGBMClassifier(
            n_estimators=max(n_estimators, 240),
            learning_rate=0.03,
            num_leaves=15,
            max_depth=4,
            min_child_samples=200,
            subsample=0.80,
            subsample_freq=1,
            colsample_bytree=0.70,
            reg_alpha=2.0,
            reg_lambda=8.0,
            metric="auc",
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        )
        m.fit(X_tr, y_tr)
        return m

    if family == "XGBoost":
        try:
            from xgboost import XGBClassifier

            m = XGBClassifier(
                n_estimators=140,
                learning_rate=0.035,
                max_depth=4,
                min_child_weight=120,
                subsample=0.80,
                colsample_bytree=0.70,
                reg_alpha=2.0,
                reg_lambda=8.0,
                tree_method="hist",
                eval_metric="auc",
                random_state=42,
                n_jobs=-1,
            )
            m.fit(X_tr, y_tr, verbose=False)
            return m
        except Exception as exc:
            logger.warning("XGBoost Classifier skipped: %s", exc)
            return None

    if family == "CatBoost":
        try:
            from catboost import CatBoostClassifier

            m = CatBoostClassifier(
                iterations=180,
                learning_rate=0.04,
                depth=5,
                l2_leaf_reg=10.0,
                eval_metric="AUC",
                random_seed=42,
                thread_count=-1,
                verbose=0,
            )
            m.fit(X_tr, y_tr, verbose=False)
            return m
        except Exception as exc:
            logger.warning("CatBoost Classifier skipped: %s", exc)
            return None

    if family == "HistGradientBoosting":
        m = HistGradientBoostingClassifier(
            max_iter=180,
            learning_rate=0.03,
            max_depth=3,
            min_samples_leaf=400,
            l2_regularization=20.0,
            early_stopping=True,
            n_iter_no_change=20,
            random_state=42,
        )
        m.fit(X_tr, y_tr)
        return m

    return None


def _compute_expanding_oof_alpha(
    train_dates: np.ndarray,
    X_tr: np.ndarray,
    yr_tr: np.ndarray,
    *,
    embargo_days: int = 20,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate strictly leak-free expanding-window OOF Alpha predictions inside the training partition."""
    u_dates = np.sort(np.unique(train_dates))
    n = len(u_dates)
    oof_pred = np.zeros(len(X_tr), dtype=float)
    valid_oof = np.zeros(len(X_tr), dtype=bool)
    if n < 80:
        return oof_pred, valid_oof

    # Two expanding chronological OOF blocks inside train (rows >= 45% of dates receive true OOF predictions)
    cut1 = int(n * 0.45)
    cut2 = int(n * 0.72)
    cuts = [(cut1, cut2), (cut2, n)]

    for tr_idx_end, pred_idx_end in cuts:
        pred_idx_start = tr_idx_end + embargo_days
        if pred_idx_start >= pred_idx_end:
            continue
        m_fit = train_dates <= u_dates[tr_idx_end]
        m_out = (train_dates >= u_dates[pred_idx_start]) & (train_dates <= u_dates[min(pred_idx_end - 1, n - 1)])
        if int(np.sum(m_fit)) < 200 or int(np.sum(m_out)) < 50:
            continue
        fold_model = lgb.LGBMRegressor(
            n_estimators=220,
            learning_rate=0.045,
            num_leaves=24,
            max_depth=5,
            min_child_samples=80,
            subsample=0.8,
            colsample_bytree=0.75,
            reg_alpha=1.5,
            reg_lambda=5.0,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        )
        fold_model.fit(X_tr[m_fit], yr_tr[m_fit])
        preds = fold_model.predict(X_tr[m_out])
        mu = float(np.mean(preds))
        sd = max(float(np.std(preds)), 1e-4)
        oof_pred[m_out] = (preds - mu) / sd
        valid_oof[m_out] = True

    return oof_pred, valid_oof


def _fit_platt_or_offset(raw_va: np.ndarray, yw_va: np.ndarray, raw_te: np.ndarray) -> tuple[Any, str, float, np.ndarray]:
    """Fit Platt calibration; if slope collapses (<0.12) due to noisy val window, preserve 1-param logit offset."""
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    va_logits = np.log(raw_va / (1.0 - raw_va))
    te_logits = np.log(raw_te / (1.0 - raw_te))
    cal_lr = make_pipeline(StandardScaler(), LogisticRegression(C=10.0, max_iter=500))
    cal_lr.fit(va_logits.reshape(-1, 1), yw_va)
    slope = float(cal_lr[-1].coef_[0, 0])
    if slope >= 0.12:
        cal_te = np.clip(cal_lr.predict_proba(te_logits.reshape(-1, 1))[:, 1], 0.05, 0.95)
        return cal_lr, "platt", 0.0, cal_te
    val_base = float(np.clip(np.mean(yw_va), 0.05, 0.95))
    offset = float(np.log(val_base / (1.0 - val_base)) - np.mean(va_logits))
    cal_te = np.clip(1.0 / (1.0 + np.exp(-(te_logits + offset))), 0.05, 0.95)
    return None, "logit_offset", offset, cal_te


def _norm_imp(model: Any, col_names: tuple[str, ...]) -> list[dict[str, Any]]:
    try:
        imp = np.asarray(model.feature_importances_, dtype=float)
    except Exception:
        return []
    if len(imp) != len(col_names):
        return []
    tot = float(np.sum(imp)) or 1.0
    rows = [
        {"feature": col_names[i], "importance_pct": round(float(imp[i] / tot) * 100.0, 2)}
        for i in range(len(col_names))
    ]
    rows.sort(key=lambda r: r["importance_pct"], reverse=True)
    return rows


def train_quant_models(
    *,
    role: str = "champion",
    ensure_lakehouse: bool = True,
    max_per_market: int = 500,
    period: str = "10y",
    num_leaves: int = 31,
    learning_rate: float = 0.04,
    n_estimators: int = 320,
) -> dict[str, Any]:
    """Train and cross-examine Multi-Family Quant-ML Models with purged walk-forward validation."""
    t0 = time.perf_counter()
    ohlcv = query_lakehouse_ohlcv()
    if ohlcv.empty and ensure_lakehouse:
        ingest_lakehouse(max_per_market=max_per_market, period=period)
        ohlcv = query_lakehouse_ohlcv()
    if ohlcv.empty:
        raise RuntimeError("No lakehouse OHLCV data available for training.")

    benchmarks = query_lakehouse_benchmarks()
    # Keep modern 6-year regime window to stay memory-safe inside 8GB containers while preserving 1.4M+ samples
    if not ohlcv.empty and "date" in ohlcv.columns:
        max_dt = pd.to_datetime(ohlcv["date"]).max()
        cutoff = max_dt - pd.DateOffset(years=6)
        ohlcv = ohlcv[pd.to_datetime(ohlcv["date"]) >= cutoff].copy()
    panel = build_feature_panel(ohlcv, benchmarks)
    del ohlcv
    gc.collect()
    labeled = attach_dual_ground_truth(panel, benchmarks, horizon_days=20)
    del panel
    gc.collect()

    valid_df = labeled.dropna(subset=["alpha_rank_20d", "tb_win", "excess_ret_20d", "ret_20d", "rsi_14"]).copy()
    del labeled
    gc.collect()
    X_all = valid_df[list(FEATURE_COLUMNS)].fillna(0.0).to_numpy(dtype=np.float32)
    y_rank = valid_df["alpha_rank_20d"].to_numpy(dtype=np.float32)
    y_win = valid_df["tb_win"].to_numpy(dtype=np.int32)

    train_m, val_m, test_m, split_meta = _purged_temporal_splits(valid_df["date"], embargo_days=20)
    X_tr, X_va, X_te = X_all[train_m], X_all[val_m], X_all[test_m]
    yr_tr, yr_va = y_rank[train_m], y_rank[val_m]
    yw_tr, yw_va, yw_te = y_win[train_m], y_win[val_m], y_win[test_m]
    del X_all
    gc.collect()

    val_eval_base = valid_df.loc[val_m, ["date", "symbol", "excess_ret_20d", "alpha_rank_20d"]].copy()
    test_eval_base = valid_df.loc[test_m, ["date", "symbol", "excess_ret_20d", "alpha_rank_20d"]].copy()

    # =========================================================================
    # 1. CROSS-EXAMINE 4 ALPHA RANKER FAMILIES (Selected Strictly on Val IC!)
    # =========================================================================
    families = ("LightGBM", "XGBoost", "CatBoost", "HistGradientBoosting")
    alpha_candidates: list[dict[str, Any]] = []
    alpha_benchmark: list[dict[str, Any]] = []

    for fam in families:
        t_fam = time.perf_counter()
        model = _fit_alpha_family(
            fam, X_tr, yr_tr, X_va, yr_va,
            num_leaves=num_leaves, learning_rate=learning_rate, n_estimators=n_estimators,
        )
        if model is None:
            continue
        va_p = model.predict(X_va)
        te_p = model.predict(X_te)

        v_df = val_eval_base.copy()
        v_df["pred"] = va_p
        val_ic, val_ir, val_sp = _daily_rank_ic(v_df, "pred", "excess_ret_20d")

        t_df = test_eval_base.copy()
        t_df["pred"] = te_p
        te_ic, te_ir, te_sp = _daily_rank_ic(t_df, "pred", "excess_ret_20d")

        mu = float(np.mean(va_p))
        sd = max(float(np.std(va_p)), 1e-4)
        alpha_candidates.append(
            {
                "family": fam,
                "model": model,
                "val_ic": val_ic,
                "val_spread": val_sp,
                "te_ic": te_ic,
                "te_ir": te_ir,
                "te_spread": te_sp,
                "va_z": (va_p - mu) / sd,
                "te_z": (te_p - mu) / sd,
                "mean": mu,
                "std": sd,
                "train_sec": round(time.perf_counter() - t_fam, 2),
            }
        )
        alpha_benchmark.append(
            {
                "family": fam,
                "val_rank_ic": val_ic,
                "oos_rank_ic": te_ic,
                "oos_ic_ir": te_ir,
                "oos_decile_spread_pct": te_sp,
                "train_sec": round(time.perf_counter() - t_fam, 2),
            }
        )

    if not alpha_candidates:
        raise RuntimeError("All Alpha Ranker families failed to train.")

    alpha_candidates.sort(key=lambda c: (c["val_ic"], c["val_spread"]), reverse=True)
    best_alpha = alpha_candidates[0]
    alpha_ensemble_items: list[dict[str, Any]] = [
        {"family": best_alpha["family"], "model": best_alpha["model"], "weight": 1.0, "mean": best_alpha["mean"], "std": best_alpha["std"]}
    ]
    alpha_family_used = best_alpha["family"]
    alpha_pred_mean = best_alpha["mean"]
    alpha_pred_std = best_alpha["std"]
    va_alpha_z = best_alpha["va_z"]
    te_alpha_z = best_alpha["te_z"]

    # Check if Top-2 Z-score ensemble beats single best strictly on Validation Rank IC
    if len(alpha_candidates) >= 2:
        c2 = alpha_candidates[1]
        ens_va_z = 0.55 * best_alpha["va_z"] + 0.45 * c2["va_z"]
        v_ens_df = val_eval_base.copy()
        v_ens_df["pred"] = ens_va_z
        ens_val_ic, _, _ = _daily_rank_ic(v_ens_df, "pred", "excess_ret_20d")

        ens_te_z = 0.55 * best_alpha["te_z"] + 0.45 * c2["te_z"]
        t_ens_df = test_eval_base.copy()
        t_ens_df["pred"] = ens_te_z
        ens_te_ic, ens_te_ir, ens_te_sp = _daily_rank_ic(t_ens_df, "pred", "excess_ret_20d")
        alpha_benchmark.append(
            {
                "family": f"Ensemble({best_alpha['family']}+{c2['family']})",
                "val_rank_ic": ens_val_ic,
                "oos_rank_ic": ens_te_ic,
                "oos_ic_ir": ens_te_ir,
                "oos_decile_spread_pct": ens_te_sp,
                "train_sec": 0.0,
            }
        )
        if ens_val_ic >= best_alpha["val_ic"]:
            alpha_family_used = f"Ensemble({best_alpha['family']}+{c2['family']})"
            alpha_ensemble_items = [
                {"family": best_alpha["family"], "model": best_alpha["model"], "weight": 0.55, "mean": best_alpha["mean"], "std": best_alpha["std"]},
                {"family": c2["family"], "model": c2["model"], "weight": 0.45, "mean": c2["mean"], "std": c2["std"]},
            ]
            alpha_pred_mean = 0.0
            alpha_pred_std = 1.0
            va_alpha_z = ens_va_z
            te_alpha_z = ens_te_z

    final_te_df = test_eval_base.copy()
    final_te_df["pred_rank"] = te_alpha_z
    oos_rank_ic, oos_ic_ir, oos_decile_spread_pct = _daily_rank_ic(final_te_df, "pred_rank", "excess_ret_20d")

    # =========================================================================
    # 2. TRUE STACKED META-LABELER (3-Fold Expanding Purged OOF Alpha -> 4 Families)
    # =========================================================================
    tr_dates = valid_df.loc[train_m, "date"].to_numpy()
    tr_oof_z, valid_oof_mask = _compute_expanding_oof_alpha(tr_dates, X_tr, yr_tr, embargo_days=20)
    if int(np.sum(valid_oof_mask)) >= 500:
        X_meta_tr = augment_meta_features(X_tr[valid_oof_mask], tr_oof_z[valid_oof_mask], FEATURE_COLUMNS)
        yw_meta_tr = yw_tr[valid_oof_mask]
    else:
        X_meta_tr = augment_meta_features(X_tr, np.zeros(len(X_tr)), FEATURE_COLUMNS)
        yw_meta_tr = yw_tr

    X_meta_va = augment_meta_features(X_va, va_alpha_z, FEATURE_COLUMNS)
    X_meta_te = augment_meta_features(X_te, te_alpha_z, FEATURE_COLUMNS)
    meta_feature_cols = tuple(c for c in FEATURE_COLUMNS if c not in META_EXCLUDED_COLS) + (
        "oof_alpha_z", "abs_alpha_z", "alpha_trend_align", "alpha_don_interact"
    )

    meta_candidates: list[dict[str, Any]] = []
    meta_benchmark: list[dict[str, Any]] = []

    for fam in ("LogisticLinear", *families):
        t_fam = time.perf_counter()
        m_clf = _fit_meta_family(
            fam, X_meta_tr, yw_meta_tr, X_meta_va, yw_va,
            num_leaves=num_leaves, learning_rate=learning_rate, n_estimators=n_estimators,
        )
        if m_clf is None:
            continue
        raw_va = np.clip(m_clf.predict_proba(X_meta_va)[:, 1], 1e-4, 1.0 - 1e-4)
        raw_te = np.clip(m_clf.predict_proba(X_meta_te)[:, 1], 1e-4, 1.0 - 1e-4)
        va_auc = round(float(roc_auc_score(yw_va, raw_va)), 4) if len(np.unique(yw_va)) > 1 else 0.5
        te_auc = round(float(roc_auc_score(yw_te, raw_te)), 4) if len(np.unique(yw_te)) > 1 else 0.5

        cal_lr, cal_kind, cal_offset, cal_te = _fit_platt_or_offset(raw_va, yw_va, raw_te)
        cal_info = compute_calibration_curve(yw_te, cal_te, n_bins=10)

        meta_candidates.append(
            {
                "family": fam,
                "model": m_clf,
                "calibrator": cal_lr,
                "cal_kind": cal_kind,
                "cal_offset": cal_offset,
                "va_auc": va_auc,
                "te_auc": te_auc,
                "raw_va": raw_va,
                "raw_te": raw_te,
                "cal_te": cal_te,
                "raw_cal": compute_calibration_curve(yw_te, raw_te),
                "cal_eval": cal_info,
                "train_sec": round(time.perf_counter() - t_fam, 2),
            }
        )
        meta_benchmark.append(
            {
                "family": fam,
                "val_roc_auc": va_auc,
                "oos_roc_auc": te_auc,
                "oos_brier": cal_info["brier_score"],
                "oos_ece": cal_info["ece"],
                "train_sec": round(time.perf_counter() - t_fam, 2),
            }
        )

    meta_candidates.sort(key=lambda c: c["va_auc"], reverse=True)
    best_meta = meta_candidates[0]
    meta_family_used = best_meta["family"]
    meta_base = best_meta["model"]
    platt = best_meta["calibrator"]
    platt_kind = best_meta["cal_kind"]
    platt_offset = best_meta["cal_offset"]
    cal_te_prob = best_meta["cal_te"]
    raw_cal = best_meta["raw_cal"]
    cal_eval = best_meta["cal_eval"]
    oos_roc_auc = best_meta["te_auc"]
    meta_ensemble_items: list[dict[str, Any]] = [
        {"family": best_meta["family"], "model": best_meta["model"], "weight": 1.0}
    ]

    if len(meta_candidates) >= 2:
        m2 = meta_candidates[1]
        ens_va = np.clip(0.55 * best_meta["raw_va"] + 0.45 * m2["raw_va"], 1e-4, 1.0 - 1e-4)
        ens_va_auc = round(float(roc_auc_score(yw_va, ens_va)), 4) if len(np.unique(yw_va)) > 1 else 0.5
        ens_te = np.clip(0.55 * best_meta["raw_te"] + 0.45 * m2["raw_te"], 1e-4, 1.0 - 1e-4)
        ens_cal, ens_kind, ens_offset, ens_cal_te = _fit_platt_or_offset(ens_va, yw_va, ens_te)
        ens_te_auc = round(float(roc_auc_score(yw_te, ens_cal_te)), 4) if len(np.unique(yw_te)) > 1 else 0.5
        ens_cal_eval = compute_calibration_curve(yw_te, ens_cal_te, n_bins=10)
        meta_benchmark.append(
            {
                "family": f"Ensemble({best_meta['family']}+{m2['family']})",
                "val_roc_auc": ens_va_auc,
                "oos_roc_auc": ens_te_auc,
                "oos_brier": ens_cal_eval["brier_score"],
                "oos_ece": ens_cal_eval["ece"],
                "train_sec": 0.0,
            }
        )
        if ens_va_auc >= best_meta["va_auc"]:
            meta_family_used = f"Ensemble({best_meta['family']}+{m2['family']})"
            meta_ensemble_items = [
                {"family": best_meta["family"], "model": best_meta["model"], "weight": 0.55},
                {"family": m2["family"], "model": m2["model"], "weight": 0.45},
            ]
            platt = ens_cal
            platt_kind = ens_kind
            platt_offset = ens_offset
            cal_te_prob = ens_cal_te
            raw_cal = compute_calibration_curve(yw_te, ens_te)
            cal_eval = ens_cal_eval
            oos_roc_auc = ens_te_auc

    top20_thr = float(np.quantile(cal_te_prob, 0.80))
    top20_mask = cal_te_prob >= top20_thr
    top20_hit_rate = round(float(np.mean(yw_te[top20_mask])) * 100.0, 2) if np.any(top20_mask) else 0.0
    base_hit_rate = round(float(np.mean(yw_te)) * 100.0, 2) if len(yw_te) else 0.0

    alpha_imp = _norm_imp(best_alpha["model"], FEATURE_COLUMNS)
    if not alpha_imp:
        for c_alt in alpha_candidates:
            alpha_imp = _norm_imp(c_alt["model"], FEATURE_COLUMNS)
            if alpha_imp:
                break
    meta_imp = _norm_imp(meta_base, meta_feature_cols)
    if not meta_imp:
        for m_alt in meta_candidates:
            meta_imp = _norm_imp(m_alt["model"], meta_feature_cols)
            if meta_imp:
                break
    baseline_hist = compute_baseline_histograms(X_tr, FEATURE_COLUMNS, n_bins=10)

    version_tag = f"v{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}"
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    version_dir = MODELS_DIR / version_tag
    version_dir.mkdir(parents=True, exist_ok=True)

    mlflow_mod, mlflow_uri = _setup_mlflow()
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
            "family": alpha_family_used,
            "oos_rank_ic": oos_rank_ic,
            "oos_ic_ir": oos_ic_ir,
            "oos_top_bottom_decile_spread_pct": oos_decile_spread_pct,
            "feature_importance": alpha_imp[:12],
        },
        "meta_labeler": {
            "family": meta_family_used,
            "stacked_oof_alpha": True,
            "oos_brier_raw": raw_cal["brier_score"],
            "oos_brier_calibrated": cal_eval["brier_score"],
            "oos_ece": cal_eval["ece"],
            "oos_roc_auc": oos_roc_auc,
            "oos_base_hit_rate_pct": base_hit_rate,
            "oos_top20_hit_rate_pct": top20_hit_rate,
            "calibration_bins": cal_eval["bins"],
            "feature_importance": meta_imp[:12],
        },
        "model_benchmark": {
            "alpha_models": alpha_benchmark,
            "meta_models": meta_benchmark,
        },
        "hyperparameters": {
            "num_leaves": num_leaves,
            "learning_rate": learning_rate,
            "n_estimators": n_estimators,
            "features_count": len(FEATURE_COLUMNS),
        },
        "mlflow_uri": mlflow_uri,
        "mlflow_run_id": None,
    }

    if mlflow_mod is not None:
        try:
            with mlflow_mod.start_run(run_name=f"quant_{role}_{version_tag}") as run:
                metrics_payload["mlflow_run_id"] = run.info.run_id
                mlflow_mod.log_params(
                    {
                        "role": role,
                        "version": version_tag,
                        "alpha_family": alpha_family_used,
                        "meta_family": meta_family_used,
                        "features_count": len(FEATURE_COLUMNS),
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
        "alpha_model": best_alpha["model"],
        "alpha_ensemble": alpha_ensemble_items,
        "alpha_pred_mean": alpha_pred_mean,
        "alpha_pred_std": alpha_pred_std,
        "meta_model": meta_base,
        "meta_ensemble": meta_ensemble_items,
        "meta_uses_stacked_alpha": True,
        "meta_calibrator": platt,
        "meta_calibrator_kind": platt_kind,
        "meta_logit_offset": platt_offset,
        "metadata": metrics_payload,
        "baseline_histograms": baseline_hist,
    }
    with (version_dir / "bundle.pkl").open("wb") as fh:
        pickle.dump(bundle, fh)
    (version_dir / "metadata.json").write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")
    (version_dir / "feature_stats.json").write_text(json.dumps(baseline_hist, indent=2), encoding="utf-8")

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

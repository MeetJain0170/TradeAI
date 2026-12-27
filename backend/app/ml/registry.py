"""Low-Latency Model Registry & Champion/Challenger Shadow Inference Service."""

from __future__ import annotations

import json
import pickle
import threading
from pathlib import Path
from typing import Any

import numpy as np

from app.ml.drift import compute_psi_report
from app.ml.features import FEATURE_COLUMNS
from app.ml.train_models import MODELS_DIR, augment_meta_features


class QuantModelRegistry:
    """Loads Champion & Challenger LightGBM bundles with <5ms inference and hot reload."""

    def __init__(self, models_dir: Path = MODELS_DIR) -> None:
        self.models_dir = models_dir
        self._lock = threading.Lock()
        self._loaded_mtime: float = 0.0
        self._champion: dict[str, Any] | None = None
        self._challenger: dict[str, Any] | None = None
        self._registry_state: dict[str, Any] = {}

    def _pointer_path(self) -> Path:
        return self.models_dir / "registry.json"

    def reload_if_needed(self, *, force: bool = False) -> None:
        ptr = self._pointer_path()
        if not ptr.exists():
            return
        mtime = ptr.stat().st_mtime
        if not force and mtime == self._loaded_mtime and self._champion is not None:
            return
        with self._lock:
            try:
                state = json.loads(ptr.read_text(encoding="utf-8"))
            except Exception:
                return
            self._registry_state = state
            self._champion = self._load_bundle(state.get("champion"))
            self._challenger = self._load_bundle(state.get("challenger"))
            self._loaded_mtime = mtime

    def _load_bundle(self, version: str | None) -> dict[str, Any] | None:
        if not version:
            return None
        import hashlib
        import re

        ver_str = str(version).strip()
        if not re.match(r"^[A-Za-z0-9._-]{1,80}$", ver_str):
            return None
        root = self.models_dir.resolve()
        path = (root / ver_str / "bundle.pkl").resolve()
        try:
            path.relative_to(root)
        except ValueError:
            return None
        if not path.exists():
            return None
        # Optional SHA-256 sidecar verification before unpickling (Strix hardening)
        sha_path = path.with_suffix(".pkl.sha256")
        if sha_path.exists():
            expected_hex = sha_path.read_text(encoding="utf-8").strip().split()[0].lower()
            actual_hex = hashlib.sha256(path.read_bytes()).hexdigest().lower()
            if actual_hex != expected_hex:
                return None
        try:
            with path.open("rb") as fh:
                obj = pickle.load(fh)
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    def is_ready(self) -> bool:
        self.reload_if_needed()
        return self._champion is not None

    def get_summary(self) -> dict[str, Any]:
        self.reload_if_needed()
        champ_ver = self._registry_state.get("champion")
        chall_ver = self._registry_state.get("challenger")
        versions = list(self._registry_state.get("versions") or [])
        champ_meta = next((v for v in versions if v.get("version") == champ_ver), None)
        chall_meta = next((v for v in versions if v.get("version") == chall_ver), None)
        return {
            "ready": self._champion is not None,
            "champion_version": champ_ver,
            "challenger_version": chall_ver,
            "champion": champ_meta,
            "challenger": chall_meta,
            "versions": versions,
        }

    def promote_challenger(self, target_version: str | None = None) -> dict[str, Any]:
        self.reload_if_needed(force=True)
        ptr = self._pointer_path()
        if not ptr.exists():
            raise FileNotFoundError("No trained model registry found.")
        state = json.loads(ptr.read_text(encoding="utf-8"))
        ver = target_version or state.get("challenger")
        if not ver:
            raise ValueError("No challenger model available to promote.")
        if not (self.models_dir / str(ver) / "bundle.pkl").exists():
            raise FileNotFoundError(f"Model bundle {ver} not found on disk.")
        prev_champ = state.get("champion")
        state["champion"] = ver
        if state.get("challenger") == ver:
            state["challenger"] = prev_champ if prev_champ != ver else None
        for v in state.get("versions") or []:
            if v.get("version") == ver:
                v["role"] = "champion"
            elif v.get("version") == state.get("challenger"):
                v["role"] = "challenger"
            else:
                v["role"] = "archived"
        ptr.write_text(json.dumps(state, indent=2), encoding="utf-8")
        self.reload_if_needed(force=True)
        return self.get_summary()

    @staticmethod
    def _to_matrix(feature_vec: dict[str, float], bundle: dict[str, Any] | None = None) -> np.ndarray:
        cols = tuple((bundle or {}).get("feature_columns") or FEATURE_COLUMNS)
        return np.asarray(
            [[float(feature_vec.get(col, 0.0)) for col in cols]],
            dtype=float,
        )

    @staticmethod
    def _top_feature_drivers(bundle: dict[str, Any], feature_vec: dict[str, float], key: str = "alpha_ranker") -> list[str]:
        meta = (bundle.get("metadata") or {}).get(key) or {}
        imp = list(meta.get("feature_importance") or [])[:4]
        out: list[str] = []
        for row in imp:
            fname = str(row.get("feature") or "")
            val = feature_vec.get(fname)
            if val is None:
                continue
            if "ret" in fname or "dist" in fname or "rel_str" in fname or "atr_pct" in fname:
                out.append(f"{fname}: {val * 100:+.1f}%")
            else:
                out.append(f"{fname}: {val:.2f}")
        return out

    @staticmethod
    def _predict_alpha_z(bundle: dict[str, Any], X: np.ndarray) -> float:
        ens = bundle.get("alpha_ensemble")
        if isinstance(ens, list) and ens:
            z_tot = 0.0
            for item in ens:
                raw = float(item["model"].predict(X)[0])
                mu = float(item.get("mean") or 0.5)
                sd = max(float(item.get("std") or 0.025), 1e-4)
                z_tot += float(item.get("weight") or 1.0) * ((raw - mu) / sd)
            return z_tot
        raw_rank = float(bundle["alpha_model"].predict(X)[0])
        pred_mean = float(bundle.get("alpha_pred_mean") or 0.5)
        pred_std = float(bundle.get("alpha_pred_std") or 0.025)
        return (raw_rank - pred_mean) / max(pred_std, 1e-4)

    @staticmethod
    def _predict_meta_raw(bundle: dict[str, Any], X: np.ndarray, feature_vec: dict[str, float]) -> float:
        cols = tuple(bundle.get("feature_columns") or FEATURE_COLUMNS)
        if bundle.get("meta_uses_stacked_alpha"):
            az = QuantModelRegistry._predict_alpha_z(bundle, X)
            X_meta = augment_meta_features(X, np.asarray([az], dtype=float), cols)
        else:
            X_meta = X
        ens = bundle.get("meta_ensemble")
        if isinstance(ens, list) and ens:
            p_tot = 0.0
            for item in ens:
                p_i = float(item["model"].predict_proba(X_meta)[0, 1])
                p_tot += float(item.get("weight") or 1.0) * p_i
            return p_tot
        return float(bundle["meta_model"].predict_proba(X_meta)[0, 1])

    def predict_alpha_rank(self, feature_vec: dict[str, float]) -> dict[str, Any] | None:
        """Predict cross-sectional 20d excess alpha rank percentile [0..100] using Champion Alpha Ranker."""
        self.reload_if_needed()
        if self._champion is None:
            return None
        X = self._to_matrix(feature_vec, self._champion)
        z = self._predict_alpha_z(self._champion, X)
        score_100 = round(float(max(5.0, min(98.0, 50.0 + 18.0 * z))), 1)
        rank_clipped = round(score_100 / 100.0, 4)
        return {
            "model_version": str(self._champion.get("version")),
            "alpha_percentile": rank_clipped,
            "alpha_score_0_100": score_100,
            "top_drivers": self._top_feature_drivers(self._champion, feature_vec, "alpha_ranker"),
        }

    @staticmethod
    def _apply_calibrator(bundle: dict[str, Any], raw_p: float) -> float:
        p = float(np.clip(raw_p, 1e-4, 1.0 - 1e-4))
        kind = bundle.get("meta_calibrator_kind")
        if kind == "logit_offset":
            offset = float(bundle.get("meta_logit_offset") or 0.0)
            logit = np.log(p / (1.0 - p)) + offset
            return float(np.clip(1.0 / (1.0 + np.exp(-logit)), 0.05, 0.95))
        cal = bundle["meta_calibrator"]
        if kind == "platt":
            logit = np.asarray([[np.log(p / (1.0 - p))]], dtype=float)
            return float(np.clip(cal.predict_proba(logit)[0, 1], 0.05, 0.95))
        return float(np.clip(cal.transform([p])[0], 0.05, 0.95))

    def predict_meta_win_prob(self, feature_vec: dict[str, float]) -> dict[str, Any] | None:
        """Predict smooth calibrated Triple-Barrier P(Target Hit before SL) + shadow Challenger score."""
        self.reload_if_needed()
        if self._champion is None:
            return None
        X = self._to_matrix(feature_vec, self._champion)
        raw_p = self._predict_meta_raw(self._champion, X, feature_vec)
        cal_p = round(self._apply_calibrator(self._champion, raw_p), 4)

        chall_p: float | None = None
        chall_ver: str | None = None
        if self._challenger is not None:
            try:
                Xc = self._to_matrix(feature_vec, self._challenger)
                c_raw = self._predict_meta_raw(self._challenger, Xc, feature_vec)
                chall_p = round(self._apply_calibrator(self._challenger, c_raw), 4)
                chall_ver = str(self._challenger.get("version"))
            except Exception:
                chall_p = None

        meta_info = (self._champion.get("metadata") or {}).get("meta_labeler") or {}
        return {
            "model_version": str(self._champion.get("version")),
            "calibrated_win_prob": cal_p,
            "raw_win_prob": round(raw_p, 4),
            "challenger_version": chall_ver,
            "challenger_win_prob": chall_p,
            "oos_brier_score": meta_info.get("oos_brier_calibrated"),
            "oos_roc_auc": meta_info.get("oos_roc_auc"),
            "top_drivers": self._top_feature_drivers(self._champion, feature_vec, "meta_labeler"),
        }

    def compute_drift(self, live_vectors: list[dict[str, float]]) -> dict[str, Any]:
        self.reload_if_needed()
        if self._champion is None:
            return {"sample_size": len(live_vectors), "max_psi": 0.0, "mean_psi": 0.0, "status": "NO_MODEL", "features": []}
        hist = self._champion.get("baseline_histograms") or {}
        return compute_psi_report(live_vectors, hist)


_REGISTRY_SINGLETON = QuantModelRegistry()


def get_quant_registry() -> QuantModelRegistry:
    return _REGISTRY_SINGLETON

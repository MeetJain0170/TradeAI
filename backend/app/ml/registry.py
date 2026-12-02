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
from app.ml.train_models import MODELS_DIR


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
        path = self.models_dir / str(version) / "bundle.pkl"
        if not path.exists():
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
    def _to_matrix(feature_vec: dict[str, float]) -> np.ndarray:
        return np.asarray(
            [[float(feature_vec.get(col, 0.0)) for col in FEATURE_COLUMNS]],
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

    def predict_alpha_rank(self, feature_vec: dict[str, float]) -> dict[str, Any] | None:
        """Predict cross-sectional 20d excess alpha rank percentile [0..100] using Champion Alpha Ranker."""
        self.reload_if_needed()
        if self._champion is None:
            return None
        X = self._to_matrix(feature_vec)
        raw_rank = float(self._champion["alpha_model"].predict(X)[0])
        # Z-score calibrate raw L2-shrunk predictions onto full 0-100 cross-sectional percentile scale
        pred_mean = float(self._champion.get("alpha_pred_mean") or 0.5)
        pred_std = float(self._champion.get("alpha_pred_std") or 0.025)
        z = (raw_rank - pred_mean) / max(pred_std, 1e-4)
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
        cal = bundle["meta_calibrator"]
        if bundle.get("meta_calibrator_kind") == "platt":
            logit = np.asarray([[np.log(p / (1.0 - p))]], dtype=float)
            return float(np.clip(cal.predict_proba(logit)[0, 1], 0.05, 0.95))
        return float(np.clip(cal.transform([p])[0], 0.05, 0.95))

    def predict_meta_win_prob(self, feature_vec: dict[str, float]) -> dict[str, Any] | None:
        """Predict smooth calibrated Triple-Barrier P(Target Hit before SL) + shadow Challenger score."""
        self.reload_if_needed()
        if self._champion is None:
            return None
        X = self._to_matrix(feature_vec)
        raw_p = float(self._champion["meta_model"].predict_proba(X)[0, 1])
        cal_p = round(self._apply_calibrator(self._champion, raw_p), 4)

        chall_p: float | None = None
        chall_ver: str | None = None
        if self._challenger is not None:
            try:
                c_raw = float(self._challenger["meta_model"].predict_proba(X)[0, 1])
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

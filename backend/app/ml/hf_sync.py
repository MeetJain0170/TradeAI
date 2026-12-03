"""Hugging Face Hub sync for TradeAI Lakehouse, LightGBM models, and LoRA adapter.

Keeps large binary data, Parquet lakehouse files, and trained model weights out of
GitHub while allowing any backend instance (local Docker, cloud VPS, or HF Space)
to hydrate ``backend/data/`` automatically from Hugging Face Hub on startup.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.infrastructure.logging.logger import get_logger

logger = get_logger(__name__)

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_DATA_ROOT = _BACKEND_ROOT / "data"


def _artifacts_present_locally() -> bool:
    lake_ok = (_DATA_ROOT / "lakehouse" / "ohlcv.parquet").exists()
    reg_path = _DATA_ROOT / "models" / "registry.json"
    if not (lake_ok and reg_path.exists()):
        return False
    try:
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        champ = reg.get("champion")
        return bool(champ and (_DATA_ROOT / "models" / str(champ) / "bundle.pkl").exists())
    except Exception:
        return False


def ensure_artifacts_from_hf(*, force: bool = False) -> dict[str, Any]:
    """Download TradeAI Lakehouse & trained models from Hugging Face Hub if missing."""
    if not force and _artifacts_present_locally():
        return {"status": "local_present", "downloaded": False}

    try:
        from config.settings import get_settings

        settings = get_settings()
        repo_id = (settings.HF_ARTIFACTS_REPO or "").strip()
        token_sec = settings.HF_TOKEN
        token = token_sec.get_secret_value().strip() if token_sec else None
    except Exception:
        repo_id = os.getenv("HF_ARTIFACTS_REPO", "").strip()
        token = os.getenv("HF_TOKEN") or None

    if not repo_id:
        return {"status": "skipped_no_repo", "downloaded": False}

    try:
        from huggingface_hub import snapshot_download

        _DATA_ROOT.mkdir(parents=True, exist_ok=True)
        local_dir = snapshot_download(
            repo_id=repo_id,
            repo_type="model",
            local_dir=str(_DATA_ROOT),
            token=token,
            allow_patterns=[
                "lakehouse/*.parquet",
                "models/registry.json",
                "models/*/bundle.pkl",
                "models/*/metadata.json",
                "models/*/feature_stats.json",
                "lora/eval_report.json",
                "lora/adapter/*",
            ],
        )
        logger.info("Synced TradeAI artifacts from Hugging Face Hub", extra={"repo_id": repo_id})
        return {"status": "synced", "downloaded": True, "repo_id": repo_id, "local_dir": local_dir}
    except Exception as exc:
        logger.warning(f"Hugging Face artifact sync skipped/failed: {exc}")
        return {"status": "error", "downloaded": False, "error": str(exc)}

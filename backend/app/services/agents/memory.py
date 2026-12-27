"""Cross-Session Persistent Research Memory (Pillar 5)."""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_MEM_PATH = (
    Path(
        os.environ.get(
            "TRADEAI_DATA_DIR",
            str(Path(__file__).resolve().parents[3] / "data"),
        )
    )
    / "memory"
    / "research_memory.json"
)
_LOCK = threading.Lock()


def _load_all() -> dict[str, dict[str, Any]]:
    if not _MEM_PATH.exists():
        return {}
    try:
        raw = json.loads(_MEM_PATH.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def _save_all(data: dict[str, dict[str, Any]]) -> None:
    _MEM_PATH.parent.mkdir(parents=True, exist_ok=True)
    _MEM_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def compare_and_update_memory(
    *,
    symbol: str,
    horizon: str,
    action: str,
    price: float | None,
    ml_alpha: float | None,
    summary: str | None = None,
) -> dict[str, Any]:
    """Compare current analysis against prior saved thesis for `symbol`, then update memory."""
    sym = symbol.strip().upper()
    now_iso = datetime.now(UTC).isoformat()

    with _LOCK:
        store = _load_all()
        prev = store.get(sym)

        if prev:
            prev_px = prev.get("price")
            px_delta = (
                round(((float(price) / float(prev_px)) - 1.0) * 100.0, 2)
                if isinstance(price, (int, float)) and isinstance(prev_px, (int, float)) and prev_px > 0
                else None
            )
            prev_alpha = prev.get("ml_alpha")
            alpha_delta = (
                round(float(ml_alpha) - float(prev_alpha), 1)
                if isinstance(ml_alpha, (int, float)) and isinstance(prev_alpha, (int, float))
                else None
            )
            prev_act = str(prev.get("action") or "HOLD")
            act_changed = prev_act != action
            bits = [f"Previously reviewed {str(prev.get('reviewed_at', ''))[:10]} ({prev_act})"]
            if px_delta is not None:
                bits.append(f"price {px_delta:+.1f}% since last run")
            if act_changed:
                bits.append(f"verdict shifted {prev_act} → {action}")
            if alpha_delta is not None:
                bits.append(f"ML Alpha {alpha_delta:+.1f}")
            out: dict[str, Any] = {
                "has_prior": True,
                "prior_action": prev_act,
                "current_action": action,
                "action_changed": act_changed,
                "prior_price": prev_px,
                "price_delta_pct": px_delta,
                "prior_ml_alpha": prev_alpha,
                "alpha_delta": alpha_delta,
                "prior_reviewed_at": prev.get("reviewed_at"),
                "delta_summary": " · ".join(bits),
            }
        else:
            out = {
                "has_prior": False,
                "current_action": action,
                "delta_summary": f"First recorded research snapshot for {sym}; future runs will track price & thesis changes automatically.",
            }

        store[sym] = {
            "symbol": sym,
            "horizon": horizon,
            "action": action,
            "price": round(float(price), 2) if isinstance(price, (int, float)) else None,
            "ml_alpha": round(float(ml_alpha), 1) if isinstance(ml_alpha, (int, float)) else None,
            "summary": (summary or "")[:300],
            "reviewed_at": now_iso,
        }
        _save_all(store)
        return out

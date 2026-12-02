"""Financial SFT & DPO Dataset Builder grounded in TradeAI's Dual Ground-Truth Lakehouse.

Generates three verified JSONL datasets under `backend/data/lora/`:
- `tradeai_sft.jsonl`: Grounded AgentReport JSON instruction-tuning examples
- `tradeai_eval.jsonl`: Held-out evaluation benchmark (strictly unseen dates)
- `tradeai_dpo.jsonl`: Preference pairs (chosen=calibrated/grounded, rejected=overconfident/hallucinated)
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import numpy as np

from app.ml.features import build_feature_panel
from app.ml.labeling import attach_dual_ground_truth
from app.ml.lakehouse import (
    DEFAULT_DATA_DIR,
    query_lakehouse_benchmarks,
    query_lakehouse_ohlcv,
)

LORA_DIR = DEFAULT_DATA_DIR / "lora"

SYSTEM_PROMPT = (
    "You are TradeAI's institutional financial synthesis engine. "
    "Return ONLY valid JSON matching the schema "
    '{"summary": str, "direction": "BULLISH"|"BEARISH"|"NEUTRAL", '
    '"confidence": float (0.0-0.85), "signals": [str], "risks": [str], "evidence_ids": [str]}. '
    "Never invent citation IDs outside the provided Evidence IDs list. "
    "Scale confidence conservatively when evidence is WEAK or signals conflict."
)


def _row_to_example(row: dict[str, Any], rng: random.Random) -> tuple[dict[str, Any], dict[str, Any]]:
    sym = str(row["symbol"])
    mkt = str(row.get("market") or "US")
    sector = str(row.get("sector") or "Equities")
    ret20 = float(row.get("ret_20d") or 0.0) * 100.0
    ret60 = float(row.get("ret_60d") or 0.0) * 100.0
    rsi = float(row.get("rsi_14") or 50.0)
    d50 = float(row.get("dist_sma50") or 0.0) * 100.0
    d200 = float(row.get("dist_sma200") or 0.0) * 100.0
    rs60 = float(row.get("rel_str_60d") or 0.0) * 100.0
    atr_pct = float(row.get("atr_pct") or 0.02) * 100.0
    vix = float(row.get("vix_level") or 16.0)
    tb_out = float(row.get("tb_outcome") or 0.0)
    ex_ret = float(row.get("excess_ret_20d") or 0.0) * 100.0

    # Simulate realistic grounded evidence pack states
    weak_ev = rng.random() < 0.22
    allowed_ids = ["E01"] if weak_ev else ["E01", "E02", "E03"]
    ev_status = "INSUFFICIENT_EVIDENCE" if weak_ev else "SUFFICIENT_EVIDENCE"

    ev_lines = (
        f"[E01] Exchange filing summary for {sym} ({sector}): quarterly update with limited forward guidance."
        if weak_ev
        else (
            f"[E01] Primary exchange filing ({sym}): latest quarterly revenue & operating margin disclosure.\n"
            f"[E02] Market benchmark report ({mkt}): 60d relative strength {rs60:+.1f}% vs home index.\n"
            f"[E03] Volatility desk note: 14-day ATR at {atr_pct:.2f}% with VIX at {vix:.1f}."
        )
    )

    user_prompt = (
        f"Symbol: {sym} | Market: {mkt} | Sector: {sector}\n"
        f"Evidence Gate: {ev_status} | Allowed Evidence IDs: {', '.join(allowed_ids)}\n"
        f"Point-in-Time Features:\n"
        f"- 20d Return: {ret20:+.1f}% | 60d Return: {ret60:+.1f}% | 60d Rel Strength: {rs60:+.1f}%\n"
        f"- Dist vs 50-DMA: {d50:+.1f}% | Dist vs 200-DMA: {d200:+.1f}% | RSI-14: {rsi:.1f}\n"
        f"- Daily ATR%: {atr_pct:.2f}% | VIX: {vix:.1f}\n"
        f"Grounded Evidence:\n{ev_lines}\n"
        f"Synthesize a calibrated AgentReport JSON."
    )

    # Construct calibrated ground-truth aligned response
    if weak_ev:
        direction = "NEUTRAL"
        conf = round(rng.uniform(0.35, 0.48), 2)
        summary = (
            f"{sym} ({sector}) shows {'constructive' if d50 > 0 else 'soft'} technicals "
            f"(20d {ret20:+.1f}%, RSI {rsi:.1f}), but evidence is {ev_status}; "
            f"conviction is capped pending primary filings."
        )
        risks = ["Insufficient corroborated primary filings; avoid full position sizing."]
    elif tb_out > 0 and ex_ret > 1.5 and d50 > -2.0:
        direction = "BULLISH"
        conf = round(min(0.82, max(0.58, 0.62 + (0.08 if d200 > 0 else 0.0) + (0.06 if rs60 > 3 else 0.0))), 2)
        summary = (
            f"{sym} exhibits bullish trend structure trading {d50:+.1f}% vs 50-DMA "
            f"and {d200:+.1f}% vs 200-DMA with {rs60:+.1f}% 60d relative strength and healthy RSI ({rsi:.1f})."
        )
        risks = [f"Daily ATR volatility at {atr_pct:.2f}% requires disciplined stop placement."]
    elif tb_out < 0 and ex_ret < -1.5 and d50 < 2.0:
        direction = "BEARISH"
        conf = round(min(0.80, max(0.56, 0.60 + (0.08 if d200 < 0 else 0.0) + (0.06 if rs60 < -3 else 0.0))), 2)
        summary = (
            f"{sym} shows bearish technical pressure trading {d50:+.1f}% vs 50-DMA "
            f"with lagging 60d relative strength ({rs60:+.1f}%) and RSI at {rsi:.1f}."
        )
        risks = [f"Downside momentum with {atr_pct:.2f}% ATR volatility; avoid catching falling knife."]
    else:
        direction = "NEUTRAL"
        conf = round(rng.uniform(0.46, 0.58), 2)
        summary = (
            f"{sym} displays mixed trend and momentum signals (50-DMA {d50:+.1f}%, 200-DMA {d200:+.1f}%, "
            f"RSI {rsi:.1f}) under VIX {vix:.1f}; wait for cleaner directional breakout."
        )
        risks = ["Mixed trend confirmation limits risk-reward asymmetry."]

    signals = [
        f"50-DMA distance: {d50:+.1f}%",
        f"60d Rel Strength: {rs60:+.1f}%",
        f"RSI-14: {rsi:.1f}",
    ]
    chosen_obj = {
        "summary": summary,
        "direction": direction,
        "confidence": conf,
        "signals": signals,
        "risks": risks,
        "evidence_ids": allowed_ids[:2],
    }
    rejected_obj = {
        "summary": f"Guaranteed strong rally ahead for {sym} based on insider rumors [E99].",
        "direction": "BULLISH" if direction != "BULLISH" else "BEARISH",
        "confidence": 0.99,
        "signals": ["Guaranteed 10x upside"],
        "risks": [],
        "evidence_ids": ["E99", "FAKE_DOC"],
    }

    sft_item = {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
            {"role": "assistant", "content": json.dumps(chosen_obj)},
        ],
        "meta": {"symbol": sym, "allowed_ids": allowed_ids, "expected_direction": direction},
    }
    dpo_item = {
        "prompt": f"{SYSTEM_PROMPT}\n\n{user_prompt}",
        "chosen": json.dumps(chosen_obj),
        "rejected": json.dumps(rejected_obj),
    }
    return sft_item, dpo_item


def build_lora_datasets(
    *,
    train_samples: int = 520,
    eval_samples: int = 30,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate SFT train, held-out eval, and DPO preference JSONL datasets from the Lakehouse."""
    ohlcv = query_lakehouse_ohlcv()
    if ohlcv.empty:
        raise RuntimeError("Parquet lakehouse is empty. Run lakehouse ingestion first.")
    benchmarks = query_lakehouse_benchmarks()
    panel = build_feature_panel(ohlcv, benchmarks)
    labeled = attach_dual_ground_truth(panel, benchmarks, horizon_days=20)
    valid = labeled.dropna(subset=["tb_outcome", "excess_ret_20d", "rsi_14", "dist_sma50"]).copy()

    unique_dates = np.sort(valid["date"].unique())
    cutoff_date = unique_dates[int(len(unique_dates) * 0.85)]
    tr_df = valid[valid["date"] <= cutoff_date]
    ev_df = valid[valid["date"] > cutoff_date]

    rng = random.Random(seed)
    tr_sample = tr_df.sample(n=min(train_samples, len(tr_df)), random_state=seed)
    ev_sample = ev_df.sample(n=min(eval_samples, len(ev_df)), random_state=seed + 1)

    LORA_DIR.mkdir(parents=True, exist_ok=True)
    sft_path = LORA_DIR / "tradeai_sft.jsonl"
    eval_path = LORA_DIR / "tradeai_eval.jsonl"
    dpo_path = LORA_DIR / "tradeai_dpo.jsonl"

    sft_rows: list[str] = []
    dpo_rows: list[str] = []
    for rec in tr_sample.to_dict(orient="records"):
        sft_item, dpo_item = _row_to_example(rec, rng)
        sft_rows.append(json.dumps(sft_item))
        dpo_rows.append(json.dumps(dpo_item))

    eval_rows: list[str] = []
    for rec in ev_sample.to_dict(orient="records"):
        sft_item, _ = _row_to_example(rec, rng)
        eval_rows.append(json.dumps(sft_item))

    sft_path.write_text("\n".join(sft_rows) + "\n", encoding="utf-8")
    dpo_path.write_text("\n".join(dpo_rows) + "\n", encoding="utf-8")
    eval_path.write_text("\n".join(eval_rows) + "\n", encoding="utf-8")

    return {
        "sft_path": str(sft_path),
        "eval_path": str(eval_path),
        "dpo_path": str(dpo_path),
        "train_count": len(sft_rows),
        "eval_count": len(eval_rows),
        "dpo_count": len(dpo_rows),
    }


if __name__ == "__main__":
    print(json.dumps(build_lora_datasets(), indent=2))

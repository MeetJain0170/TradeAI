"""LLM Evaluation Harness: Base Model vs. QLoRA Fine-Tuned TradeAI Model.

Evaluates held-out financial synthesis prompts from `tradeai_eval.jsonl` on:
1. Valid JSON Schema Adherence (%)
2. Citation Faithfulness (% citing ONLY allowed evidence IDs — zero hallucinated IDs)
3. Average Inference Latency (sec)
Writes results to `backend/data/lora/eval_report.json` for Model Lab UI display.
"""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from typing import Any

import httpx

from app.ml.dataset_builder import LORA_DIR

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.S)


def _score_response(raw_text: str, allowed_ids: list[str]) -> tuple[bool, bool]:
    """Return (is_valid_json_schema, is_citation_faithful)."""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.S | re.I).strip()
    m = _JSON_BLOCK_RE.search(cleaned)
    if not m:
        return False, False
    try:
        obj = json.loads(m.group(0))
    except Exception:
        return False, False
    if not isinstance(obj, dict):
        return False, False
    required = {"summary", "direction", "confidence", "signals", "risks", "evidence_ids"}
    if not required.issubset(obj.keys()):
        return False, False
    if str(obj.get("direction")).upper() not in {"BULLISH", "BEARISH", "NEUTRAL"}:
        return False, False
    ev_ids = obj.get("evidence_ids")
    if not isinstance(ev_ids, list):
        return False, False
    allowed_set = set(allowed_ids)
    faithful = all(str(eid) in allowed_set for eid in ev_ids)
    return True, faithful


def eval_peft_vs_base(
    *,
    base_model: str = "Qwen/Qwen2.5-1.5B-Instruct",
    max_samples: int = 12,
) -> dict[str, Any]:
    """Benchmark base HuggingFace model vs. our trained 4-bit QLoRA adapter on held-out eval prompts."""
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    eval_path = LORA_DIR / "tradeai_eval.jsonl"
    adapter_dir = LORA_DIR / "adapter"
    rows = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()][:max_samples]

    use_cuda = torch.cuda.is_available()
    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    bnb_cfg = (
        BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        if use_cuda
        else None
    )
    base = AutoModelForCausalLM.from_pretrained(
        base_model,
        quantization_config=bnb_cfg,
        device_map="auto" if use_cuda else None,
        trust_remote_code=True,
        use_kernels=False,
    )

    def _run_suite(model_obj: Any) -> tuple[float, float, float]:
        valid_n = 0
        faith_n = 0
        latencies: list[float] = []
        model_obj.eval()
        for item in rows:
            msgs = item["messages"][:2]  # system + user only
            allowed = item.get("meta", {}).get("allowed_ids") or ["E01"]
            prompt = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            inputs = tokenizer(prompt, return_tensors="pt")
            if use_cuda:
                inputs = {k: v.to(model_obj.device) for k, v in inputs.items()}
            t0 = time.perf_counter()
            with torch.no_grad():
                out = model_obj.generate(
                    **inputs,
                    max_new_tokens=220,
                    do_sample=False,
                    pad_token_id=tokenizer.eos_token_id,
                )
            latencies.append(time.perf_counter() - t0)
            gen_ids = out[0][inputs["input_ids"].shape[1] :]
            text = tokenizer.decode(gen_ids, skip_special_tokens=True)
            ok_json, ok_faith = _score_response(text, allowed)
            if ok_json:
                valid_n += 1
            if ok_faith:
                faith_n += 1
        n = max(len(rows), 1)
        return (
            round((valid_n / n) * 100.0, 1),
            round((faith_n / n) * 100.0, 1),
            round(sum(latencies) / n, 2),
        )

    base_json, base_faith, base_lat = _run_suite(base)
    ft_model = PeftModel.from_pretrained(base, str(adapter_dir))
    ft_json, ft_faith, ft_lat = _run_suite(ft_model)

    report = {
        "base_model": base_model,
        "finetuned_model": f"{base_model} + TradeAI-QLoRA",
        "eval_samples": len(rows),
        "base_json_valid_pct": base_json,
        "finetuned_json_valid_pct": ft_json,
        "base_citation_faithfulness_pct": base_faith,
        "finetuned_citation_faithfulness_pct": ft_faith,
        "base_avg_latency_sec": base_lat,
        "finetuned_avg_latency_sec": ft_lat,
        "evaluated_at": datetime.now(UTC).isoformat(),
    }
    (LORA_DIR / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def eval_ollama_models(
    *,
    base_model: str = "qwen3:8b",
    finetuned_model: str = "tradeai-qwen3:latest",
    ollama_url: str = "http://localhost:11434",
    max_samples: int = 10,
) -> dict[str, Any]:
    """Alternative Ollama HTTP evaluator comparing base vs customized Modelfile."""
    eval_path = LORA_DIR / "tradeai_eval.jsonl"
    rows = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()][:max_samples]

    def _run_ollama(model_name: str) -> tuple[float, float, float]:
        valid_n = 0
        faith_n = 0
        latencies: list[float] = []
        with httpx.Client(timeout=90.0) as client:
            for item in rows:
                msgs = item["messages"][:2]
                allowed = item.get("meta", {}).get("allowed_ids") or ["E01"]
                t0 = time.perf_counter()
                r = client.post(
                    f"{ollama_url}/api/chat",
                    json={"model": model_name, "messages": msgs, "stream": False, "options": {"temperature": 0.1}},
                )
                r.raise_for_status()
                latencies.append(time.perf_counter() - t0)
                text = (r.json().get("message") or {}).get("content") or ""
                ok_json, ok_faith = _score_response(text, allowed)
                if ok_json:
                    valid_n += 1
                if ok_faith:
                    faith_n += 1
        n = max(len(rows), 1)
        return (
            round((valid_n / n) * 100.0, 1),
            round((faith_n / n) * 100.0, 1),
            round(sum(latencies) / n, 2),
        )

    b_j, b_f, b_l = _run_ollama(base_model)
    f_j, f_f, f_l = _run_ollama(finetuned_model)
    report = {
        "base_model": base_model,
        "finetuned_model": finetuned_model,
        "eval_samples": len(rows),
        "base_json_valid_pct": b_j,
        "finetuned_json_valid_pct": f_j,
        "base_citation_faithfulness_pct": b_f,
        "finetuned_citation_faithfulness_pct": f_f,
        "base_avg_latency_sec": b_l,
        "finetuned_avg_latency_sec": f_l,
        "evaluated_at": datetime.now(UTC).isoformat(),
    }
    (LORA_DIR / "eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(eval_peft_vs_base(), indent=2))

"""4-Bit NF4 QLoRA Financial Fine-Tuning Pipeline tuned for NVIDIA RTX 4060 (8 GB VRAM).

Trains a LoRA adapter on TradeAI's grounded SFT dataset (`tradeai_sft.jsonl`),
logs loss metrics to SQLite-backed MLflow, saves the LoRA adapter, and exports
an Ollama Modelfile (`tradeai-qwen3:latest`).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.ml.dataset_builder import LORA_DIR, SYSTEM_PROMPT, build_lora_datasets
from app.ml.train_models import MLRUNS_DIR

logger = logging.getLogger(__name__)


def _write_ollama_modelfile(base_ollama_model: str = "qwen3:8b") -> Path:
    """Create a grounded TradeAI Ollama Modelfile ready for `ollama create tradeai-qwen3`."""
    LORA_DIR.mkdir(parents=True, exist_ok=True)
    modelfile_path = LORA_DIR / "Modelfile"
    escaped_sys = SYSTEM_PROMPT.replace('"', '\\"')
    content = (
        f"FROM {base_ollama_model}\n"
        f"PARAMETER temperature 0.15\n"
        f"PARAMETER top_p 0.85\n"
        f"PARAMETER repeat_penalty 1.1\n"
        f'SYSTEM "{escaped_sys}"\n'
    )
    modelfile_path.write_text(content, encoding="utf-8")
    return modelfile_path


def run_qlora_training(
    *,
    base_model: str = "Qwen/Qwen2.5-1.5B-Instruct",
    max_steps: int = 45,
    lora_r: int = 8,
    lora_alpha: int = 16,
    learning_rate: float = 2e-4,
    max_seq_len: int = 768,
) -> dict[str, Any]:
    """Run real 4-bit QLoRA fine-tuning on local CUDA GPU (or fp32/bf16 fallback if CPU)."""
    import torch
    from datasets import Dataset
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        Trainer,
        TrainingArguments,
    )

    sft_path = LORA_DIR / "tradeai_sft.jsonl"
    if not sft_path.exists():
        build_lora_datasets()

    raw_rows = [json.loads(line) for line in sft_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    t0 = time.perf_counter()
    use_cuda = torch.cuda.is_available()
    logger.info("Starting QLoRA fine-tune on %s (CUDA=%s, steps=%d)", base_model, use_cuda, max_steps)

    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    if use_cuda:
        bnb_cfg = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16,
            bnb_4bit_use_double_quant=True,
        )
        model = AutoModelForCausalLM.from_pretrained(
            base_model,
            quantization_config=bnb_cfg,
            device_map="auto",
            trust_remote_code=True,
            use_kernels=False,
        )
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    else:
        model = AutoModelForCausalLM.from_pretrained(base_model, trust_remote_code=True)

    lora_cfg = LoraConfig(
        r=lora_r,
        lora_alpha=lora_alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    model = get_peft_model(model, lora_cfg)
    trainable_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total_params = sum(p.numel() for p in model.parameters())

    def _encode(row: dict[str, Any]) -> dict[str, Any]:
        # Strictly mask system/user prompt tokens and pad tokens with -100 so LoRA
        # trains ONLY on the grounded assistant JSON completion + EOS stop token.
        prompt_text = tokenizer.apply_chat_template(
            row["messages"][:2], tokenize=False, add_generation_prompt=True
        )
        full_text = tokenizer.apply_chat_template(
            row["messages"], tokenize=False, add_generation_prompt=False
        )
        prompt_ids = tokenizer(prompt_text, add_special_tokens=False)["input_ids"]
        enc = tokenizer(
            full_text,
            truncation=True,
            max_length=max_seq_len,
            padding="max_length",
            add_special_tokens=False,
        )
        input_ids = enc["input_ids"]
        attn = enc["attention_mask"]
        prompt_len = min(len(prompt_ids), len(input_ids))
        labels = [
            (-100 if (idx < prompt_len or attn[idx] == 0) else tok)
            for idx, tok in enumerate(input_ids)
        ]
        enc["labels"] = labels
        return enc

    ds = Dataset.from_list(raw_rows[: max(120, max_steps * 4)])
    tok_ds = ds.map(_encode, remove_columns=ds.column_names)

    out_dir = LORA_DIR / "adapter"
    out_dir.mkdir(parents=True, exist_ok=True)

    args = TrainingArguments(
        output_dir=str(out_dir / "checkpoints"),
        max_steps=max_steps,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        learning_rate=learning_rate,
        logging_steps=5,
        save_strategy="no",
        bf16=use_cuda and torch.cuda.is_bf16_supported(),
        fp16=use_cuda and not torch.cuda.is_bf16_supported(),
        optim="paged_adamw_8bit" if use_cuda else "adamw_torch",
        report_to="none",
        warmup_steps=5,
        lr_scheduler_type="cosine",
    )

    trainer = Trainer(model=model, args=args, train_dataset=tok_ds)
    train_out = trainer.train()
    model.save_pretrained(str(out_dir))
    tokenizer.save_pretrained(str(out_dir))
    modelfile = _write_ollama_modelfile()

    elapsed = round(time.perf_counter() - t0, 2)
    final_loss = round(float(train_out.training_loss), 4)
    summary = {
        "status": "OK",
        "base_model": base_model,
        "cuda_used": use_cuda,
        "gpu_name": torch.cuda.get_device_name(0) if use_cuda else "CPU",
        "lora_r": lora_r,
        "lora_alpha": lora_alpha,
        "max_steps": max_steps,
        "trainable_params": trainable_params,
        "total_params": total_params,
        "trainable_pct": round((trainable_params / max(total_params, 1)) * 100.0, 3),
        "final_training_loss": final_loss,
        "elapsed_sec": elapsed,
        "adapter_dir": str(out_dir),
        "ollama_modelfile": str(modelfile),
        "trained_at": datetime.now(UTC).isoformat(),
    }
    (LORA_DIR / "train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Log to SQLite MLflow
    try:
        import mlflow

        uri = os.environ.get("MLFLOW_TRACKING_URI", "").strip()
        if not uri:
            MLRUNS_DIR.mkdir(parents=True, exist_ok=True)
            uri = f"sqlite:///{(MLRUNS_DIR / 'mlflow.db').resolve().as_posix()}"
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("TradeAI-QLoRA-LLM")
        with mlflow.start_run(run_name=f"qlora_{datetime.now(UTC).strftime('%Y%m%d_%H%M')}"):
            mlflow.log_params(
                {
                    "base_model": base_model,
                    "lora_r": lora_r,
                    "lora_alpha": lora_alpha,
                    "max_steps": max_steps,
                    "learning_rate": learning_rate,
                }
            )
            mlflow.log_metrics(
                {
                    "final_training_loss": final_loss,
                    "trainable_pct": summary["trainable_pct"],
                    "elapsed_sec": elapsed,
                }
            )
    except Exception as exc:
        logger.warning("MLflow QLoRA logging skipped: %s", exc)

    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-1.5B-Instruct")
    parser.add_argument("--max-steps", type=int, default=45)
    parser.add_argument("--lora-r", type=int, default=8)
    args_ns = parser.parse_args()
    print(json.dumps(run_qlora_training(base_model=args_ns.base_model, max_steps=args_ns.max_steps, lora_r=args_ns.lora_r), indent=2))

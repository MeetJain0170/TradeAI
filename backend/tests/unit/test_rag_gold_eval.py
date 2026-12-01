"""Regression evaluation suite against the 32-query TradeAI gold RAG dataset."""

from __future__ import annotations

from scripts.benchmark_research import evaluate_gold_dataset


def test_gold_rag_dataset_precision_and_zero_contamination() -> None:
    metrics = evaluate_gold_dataset()
    assert metrics["queries_evaluated"] >= 30
    assert metrics["precision_at_1"] >= 0.90
    assert metrics["precision_at_5"] >= 0.95
    assert metrics["mrr"] >= 0.95
    assert metrics["contamination_fp_rate"] <= 0.05

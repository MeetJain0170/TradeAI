"""Prometheus Telemetry Metrics for TradeAI Quant-ML, LLM Agents, and Drift Observability."""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

ML_INFERENCE_LATENCY = Histogram(
    "tradeai_ml_inference_latency_seconds",
    "Latency of proprietary LightGBM Alpha Ranker and Meta-Labeler inference.",
    labelnames=("model_type",),
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)

PREDICTIONS_TOTAL = Counter(
    "tradeai_predictions_total",
    "Total live predictions recorded by TradeAI.",
    labelnames=("action", "model_version"),
)

LLM_CALLS_TOTAL = Counter(
    "tradeai_llm_calls_total",
    "Total local LLM synthesis attempts by outcome.",
    labelnames=("agent", "status"),
)

FEATURE_PSI_MAX = Gauge(
    "tradeai_feature_psi_max",
    "Maximum Population Stability Index (PSI) across monitored live features.",
)

LIVE_BRIER_SCORE = Gauge(
    "tradeai_live_brier_score",
    "Rolling Brier Score computed on graded live Triple-Barrier predictions.",
)

LIVE_HIT_RATE_PCT = Gauge(
    "tradeai_live_hit_rate_pct",
    "Rolling realized hit rate (%) on graded live predictions.",
)

CHAMPION_OOS_RANK_IC = Gauge(
    "tradeai_champion_oos_rank_ic",
    "Champion Alpha Ranker out-of-sample Spearman Rank IC.",
)

CHAMPION_OOS_BRIER = Gauge(
    "tradeai_champion_oos_brier",
    "Champion Meta-Labeler out-of-sample calibrated Brier Score.",
)


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Refresh static registry gauges and serialize Prometheus exposition payload."""
    try:
        from app.ml.registry import get_quant_registry

        summary = get_quant_registry().get_summary()
        champ = summary.get("champion") or {}
        alpha = champ.get("alpha_ranker") or {}
        meta = champ.get("meta_labeler") or {}
        if isinstance(alpha.get("oos_rank_ic"), (int, float)):
            CHAMPION_OOS_RANK_IC.set(float(alpha["oos_rank_ic"]))
        if isinstance(meta.get("oos_brier_calibrated"), (int, float)):
            CHAMPION_OOS_BRIER.set(float(meta["oos_brier_calibrated"]))
    except Exception:
        pass
    return generate_latest(), CONTENT_TYPE_LATEST

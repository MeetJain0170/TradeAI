"""Cold / Warm / Concurrent Stage-Decomposed Architecture Benchmark for TradeAI.

Enforces three strict benchmark distinctions:
1. Cold start          - First uncached execution (imports + cold state)
2. Warm execution      - Steady-state repeated execution (p50 / p95)
3. Concurrent execution - Parallel fan-out contention (N workers, p50 / p95 + degradation ratio)

Measures every deterministic quant/NLP stage independently so LLM inference latency
never hides bottlenecks in analytics, research collection, embeddings, Qdrant, or reranking.
"""

from __future__ import annotations

import concurrent.futures
import importlib.util
import math
import statistics
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, rel_path: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _p95(samples: list[float]) -> float:
    if not samples:
        return 0.0
    s = sorted(samples)
    idx = min(len(s) - 1, int(math.ceil(0.95 * len(s))) - 1)
    return s[idx]


def benchmark_stage(
    name: str,
    fn: Callable[[], Any],
    *,
    warm_runs: int = 25,
    concurrency: int = 8,
) -> dict[str, Any]:
    # 1. Cold start (single uncached run)
    t0 = time.perf_counter()
    fn()
    cold_ms = (time.perf_counter() - t0) * 1000.0

    # 2. Warm execution (sequential steady state)
    warm_samples: list[float] = []
    for _ in range(warm_runs):
        ts = time.perf_counter()
        fn()
        warm_samples.append((time.perf_counter() - ts) * 1000.0)

    # 3. Concurrent execution (N parallel requests arriving together)
    def _timed_call() -> float:
        tc = time.perf_counter()
        fn()
        return (time.perf_counter() - tc) * 1000.0

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futs = [pool.submit(_timed_call) for _ in range(concurrency * 2)]
        conc_samples = [f.result() for f in futs]

    warm_p50 = statistics.median(warm_samples)
    warm_p95 = _p95(warm_samples)
    conc_p50 = statistics.median(conc_samples)
    conc_p95 = _p95(conc_samples)
    degradation = round(conc_p95 / max(warm_p50, 1e-6), 2)

    return {
        "stage": name,
        "cold_ms": round(cold_ms, 2),
        "warm_p50_ms": round(warm_p50, 2),
        "warm_p95_ms": round(warm_p95, 2),
        "conc_p50_ms": round(conc_p50, 2),
        "conc_p95_ms": round(conc_p95, 2),
        "conc_degradation_x": degradation,
    }


def main() -> None:
    # Load pure-Python institutional engines (zero network/LLM dependency)
    ff_mod = _load_module("ff", "app/services/quant/fundamental_forensics.py")
    qi_mod = _load_module("qi", "app/services/research/qualitative_intelligence.py")
    ms_mod = _load_module("ms", "app/services/quant/macro_sector_engine.py")
    pb_mod = _load_module("pb", "app/services/quant/peer_benchmark_engine.py")
    st_mod = _load_module("st", "app/services/quant/self_tuning_execution.py")

    closes = [100.0 * math.exp(0.0008 * i + 0.015 * math.sin(i / 5.0)) for i in range(200)]
    volumes = [1_500_000.0] * 200
    now = datetime.now(UTC)
    sample_news = [
        {
            "title": f"Reliance Industries announces expansion phase {i} and new plant capex",
            "content": "Reliance Industries commissions new capacity expansion and strong order book.",
            "source": f"Source{i % 4}",
            "published_at": now - timedelta(days=i * 90),
        }
        for i in range(24)
    ]
    sample_fund = {
        "sector": "Energy",
        "revenue_growth": 0.16,
        "earnings_growth": 0.19,
        "roce": 0.22,
        "roe": 0.20,
        "operating_margin": 0.19,
        "net_margin": 0.12,
        "debt_to_equity": 0.42,
        "current_ratio": 1.6,
        "interest_coverage": 11.0,
        "pe": 24.0,
        "ev_ebitda": 13.5,
        "free_cash_flow": 4.5e9,
        "operating_cash_flow": 5.8e9,
        "net_income": 4.8e9,
        "market_cap": 110e9,
        "trends": {"revenue": {"status": "improving"}, "net_profit": {"status": "improving"}},
    }
    sample_macro = {
        "regime": "RISK_ON",
        "india_vix": 14.2,
        "us_10y_yield": 4.15,
        "fx_rates": {"USD/INR": 84.1},
        "regional_indices": {
            "IN": {"available": True, "trend": "BULLISH", "ret_20_pct": 2.1, "ret_60_pct": 5.8}
        },
    }
    sample_peers = {
        "alpha_vs_peers_60d_pct": 7.5,
        "peers": [
            {"operating_margin": 0.14, "roce": 0.15, "pe": 22.0, "revenue_growth": 0.10},
            {"operating_margin": 0.16, "roce": 0.17, "pe": 25.0, "revenue_growth": 0.12},
        ],
    }

    stages: list[tuple[str, Callable[[], Any]]] = [
        ("Fundamentals Forensics (6-Pillar)", lambda: ff_mod.analyze_fundamental_forensics(sample_fund, region="IN")),
        ("10Y Qualitative NLP + SimHash (24 docs)", lambda: qi_mod.analyze_qualitative_intelligence(sample_news, symbol="RELIANCE.NS", canonical_name="Reliance Industries Ltd", now_utc=now)),
        ("Macro + Dalio + Stovall + RRG", lambda: ms_mod.analyze_macro_and_sector(region="IN", sector="Energy", industry="Integrated Oil", macro_regime=sample_macro, closes=closes, alpha_vs_peers_20d_pct=3.5)),
        ("Competitor Standing (5-Dim Peer)", lambda: pb_mod.analyze_peer_standing(target_fundamentals=sample_fund, peer_data=sample_peers)),
        ("Self-Tuning Quant (Almgren-Chriss + Hurst)", lambda: st_mod.select_optimal_quant_parameters(closes=closes, volumes=volumes, markov_consensus="CONSENSUS_BULL", carver_forecast=11.0)),
    ]

    results = [benchmark_stage(name, fn) for name, fn in stages]

    print("| Stage | Cold (ms) | Warm p50 (ms) | Warm p95 (ms) | Conc-8 p50 (ms) | Conc-8 p95 (ms) | Contention |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    total_warm = 0.0
    for r in results:
        total_warm += r["warm_p50_ms"]
        print(
            f"| {r['stage']} | {r['cold_ms']:.2f} | {r['warm_p50_ms']:.2f} | {r['warm_p95_ms']:.2f} | "
            f"{r['conc_p50_ms']:.2f} | {r['conc_p95_ms']:.2f} | {r['conc_degradation_x']:.2f}x |"
        )
    print(f"\nTotal Deterministic Core Warm p50 (excluding LLM/Network): {total_warm:.2f} ms")


if __name__ == "__main__":
    main()

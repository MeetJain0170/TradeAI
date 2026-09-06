"""Benchmark the Phase 5 feature pipeline on synthetic OHLCV data."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.services.feature_engineering.calculator import calculate_features


def make_bars(count: int) -> list[SimpleNamespace]:
    start = datetime(2020, 1, 1, tzinfo=UTC)
    return [
        SimpleNamespace(
            timestamp=start + timedelta(days=i),
            open=Decimal(str(100 + i * 0.02)),
            high=Decimal(str(101 + i * 0.02)),
            low=Decimal(str(99 + i * 0.02)),
            close=Decimal(str(100 + i * 0.02 + (i % 5) * 0.1)),
            volume=100_000 + i,
        )
        for i in range(count)
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bars", type=int, default=2000)
    args = parser.parse_args()

    bars = make_bars(args.bars)
    start = time.perf_counter()
    result = calculate_features(bars)
    elapsed = time.perf_counter() - start

    print(f"bars={len(bars)} features={len(result)}")
    print(f"elapsed_seconds={elapsed:.4f}")
    print(f"bars_per_second={len(bars) / elapsed:.2f}")


if __name__ == "__main__":
    main()

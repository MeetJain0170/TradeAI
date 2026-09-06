"""Small end-to-end research latency benchmark.

Requires a running TradeAI API and an authenticated token. The script deliberately
does not invent results; it reports the timing returned by the research endpoint.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import time
from typing import Any

import httpx


async def run(args: argparse.Namespace) -> None:
    headers = {"Authorization": f"Bearer {args.token}"}
    async with httpx.AsyncClient(
        base_url=args.base_url, timeout=args.timeout, headers=headers
    ) as client:
        for symbol in args.symbols:
            totals: list[float] = []
            print(f"\n=== {symbol} ===")
            for run_number in range(args.runs):
                started = time.perf_counter()
                response = await client.post(
                    "/api/v1/research/analyze",
                    json={
                        "symbol": symbol,
                        "question": args.question,
                        "top_k": args.top_k,
                        "top_n": args.top_n,
                        "refresh_news": args.refresh_news,
                        "news_limit": args.news_limit,
                        "horizon": args.horizon,
                    },
                )
                elapsed = (time.perf_counter() - started) * 1000
                response.raise_for_status()
                payload: dict[str, Any] = response.json()
                data = payload.get("data") or payload.get("result") or {}
                timing = data.get("research_timing") or {}
                total = float(timing.get("total_ms", elapsed))
                totals.append(total)
                print(
                    f"run={run_number + 1} total={total:.0f}ms "
                    f"rag={timing.get('rag_search_ms', 0):.0f}ms "
                    f"news={timing.get('news_ms', 0):.0f}ms "
                    f"llm={timing.get('llm_ms', 0):.0f}ms"
                )
            print(
                f"mean={statistics.mean(totals):.0f}ms "
                f"min={min(totals):.0f}ms max={max(totals):.0f}ms"
            )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--token", required=True)
    parser.add_argument("--symbols", nargs="+", default=["HDFCBANK.NS", "RELIANCE.NS"])
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument(
        "--question", default="Assess the current investment research picture."
    )
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument("--top-n", type=int, default=8)
    parser.add_argument("--news-limit", type=int, default=24)
    parser.add_argument(
        "--horizon", choices=["short", "medium", "long"], default="medium"
    )
    parser.add_argument(
        "--refresh-news", action=argparse.BooleanOptionalAction, default=True
    )
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()

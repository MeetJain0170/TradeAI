"""TradeAI V6 Phase 1: Institutional Streaming Data Structures & Algorithms (DSA Core).

Pure-Python, zero-LLM, bounded-memory primitives designed for the deterministic live
algo execution kernel (Plane D):
- RingBuffer[T]            : O(1) push / O(1) indexed circular bar window
- WelfordOnlineStats       : O(1) numerically stable online mean/variance/z-score
- FenwickTree              : O(log N) prefix & range sums for streaming VWAP / liquidity
- UtilityMaxHeap           : O(log K) max-heap prioritizing highest expected-utility intents
- OrderBookIndex           : O(1) hash-indexed FIFO resting order tracker (price-time priority)
- RollingCorrelationGraph  : periodic correlation clustering with zero-variance std guards
"""

from __future__ import annotations

import heapq
import math
from collections import deque
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class RingBuffer(Generic[T]):
    """Fixed-capacity circular buffer with O(1) append and O(1) recent-index access."""

    __slots__ = ("_buf", "_cap", "_head", "_size")

    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("RingBuffer capacity must be positive.")
        self._cap = int(capacity)
        self._buf: list[T | None] = [None] * self._cap
        self._head = 0
        self._size = 0

    def push(self, item: T) -> T | None:
        """Append item in O(1); returns evicted oldest item if buffer was full."""
        evicted = self._buf[self._head] if self._size == self._cap else None
        self._buf[self._head] = item
        self._head = (self._head + 1) % self._cap
        if self._size < self._cap:
            self._size += 1
        return evicted

    def __len__(self) -> int:
        return self._size

    def latest(self, offset: int = 0) -> T | None:
        """Return item at ``offset`` steps back from newest (0 = newest) in O(1)."""
        if offset < 0 or offset >= self._size:
            return None
        idx = (self._head - 1 - offset) % self._cap
        return self._buf[idx]

    def to_list(self) -> list[T]:
        """Return contents ordered oldest -> newest in O(size)."""
        if self._size == 0:
            return []
        start = (self._head - self._size) % self._cap
        return [self._buf[(start + i) % self._cap] for i in range(self._size)]  # type: ignore[misc]


class WelfordOnlineStats:
    """Welford's O(1) online algorithm for numerically stable mean, variance, and z-score."""

    __slots__ = ("_count", "_m2", "_mean")

    def __init__(self) -> None:
        self._count = 0
        self._mean = 0.0
        self._m2 = 0.0

    def update(self, x: float) -> None:
        val = float(x)
        if not math.isfinite(val):
            return
        self._count += 1
        delta = val - self._mean
        self._mean += delta / self._count
        delta2 = val - self._mean
        self._m2 += delta * delta2

    @property
    def count(self) -> int:
        return self._count

    @property
    def mean(self) -> float:
        return self._mean

    @property
    def variance(self) -> float:
        if self._count < 2:
            return 0.0
        return max(0.0, self._m2 / (self._count - 1))

    @property
    def std(self) -> float:
        return math.sqrt(self.variance)

    def z_score(self, x: float) -> float:
        """Safe z-score returning 0.0 on flat (zero-variance) series."""
        sd = self.std
        if sd <= 1e-12 or not math.isfinite(float(x)):
            return 0.0
        return (float(x) - self._mean) / sd


class FenwickTree:
    """Binary Indexed Tree for O(log N) updates and O(log N) rolling range sums (VWAP/ADV)."""

    __slots__ = ("_n", "_tree")

    def __init__(self, size: int) -> None:
        if size <= 0:
            raise ValueError("FenwickTree size must be positive.")
        self._n = int(size)
        self._tree = [0.0] * (self._n + 1)

    def add(self, index_0: int, delta: float) -> None:
        """Add ``delta`` at 0-based ``index_0`` in O(log N)."""
        i = index_0 + 1
        val = float(delta)
        while i <= self._n:
            self._tree[i] += val
            i += i & -i

    def prefix_sum(self, index_0: int) -> float:
        """Return sum over [0..index_0] inclusive in O(log N)."""
        if index_0 < 0:
            return 0.0
        i = min(index_0 + 1, self._n)
        total = 0.0
        while i > 0:
            total += self._tree[i]
            i -= i & -i
        return total

    def range_sum(self, left_0: int, right_0: int) -> float:
        """Return sum over [left_0..right_0] inclusive in O(log N)."""
        if right_0 < left_0:
            return 0.0
        return self.prefix_sum(right_0) - self.prefix_sum(left_0 - 1)


@dataclass(slots=True)
class RankedIntent:
    """Prioritized trade intent keyed by cost-adjusted expected utility."""

    utility_score: float
    symbol: str
    payload: dict[str, Any]


class UtilityMaxHeap:
    """Max-heap priority queue (O(log K)) allocating scarce capital to highest-utility intents."""

    __slots__ = ("_heap", "_seq")

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, RankedIntent]] = []
        self._seq = 0

    def push(self, utility_score: float, symbol: str, payload: dict[str, Any]) -> None:
        self._seq += 1
        item = RankedIntent(float(utility_score), str(symbol).upper(), dict(payload))
        heapq.heappush(self._heap, (-item.utility_score, self._seq, item))

    def pop_best(self) -> RankedIntent | None:
        if not self._heap:
            return None
        return heapq.heappop(self._heap)[2]

    def __len__(self) -> int:
        return len(self._heap)


class OrderBookIndex:
    """O(1) hash-indexed resting order tracker preserving FIFO price-time queues per symbol."""

    def __init__(self) -> None:
        self._by_id: dict[str, dict[str, Any]] = {}
        self._queues: dict[str, deque[str]] = {}

    def add_order(self, order_id: str, symbol: str, side: str, price: float, qty: float) -> None:
        oid = str(order_id)
        sym = str(symbol).upper()
        self._by_id[oid] = {
            "order_id": oid,
            "symbol": sym,
            "side": side.upper(),
            "price": float(price),
            "qty": float(qty),
            "status": "RESTING",
        }
        self._queues.setdefault(sym, deque()).append(oid)

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        return self._by_id.get(str(order_id))

    def cancel_order(self, order_id: str) -> bool:
        rec = self._by_id.pop(str(order_id), None)
        if rec is None:
            return False
        rec["status"] = "CANCELLED"
        return True

    def pop_oldest_active(self, symbol: str) -> dict[str, Any] | None:
        q = self._queues.get(str(symbol).upper())
        if not q:
            return None
        while q:
            oid = q.popleft()
            rec = self._by_id.get(oid)
            if rec is not None and rec["status"] == "RESTING":
                return rec
        return None


def safe_pearson_corr(xs: list[float], ys: list[float]) -> float:
    """Zero-variance-safe Pearson correlation (never divides by zero or emits RuntimeWarning)."""
    n = min(len(xs), len(ys))
    if n < 3:
        return 0.0
    mx = sum(xs[:n]) / n
    my = sum(ys[:n]) / n
    vx = sum((xs[i] - mx) ** 2 for i in range(n))
    vy = sum((ys[i] - my) ** 2 for i in range(n))
    if vx <= 1e-18 or vy <= 1e-18:
        return 0.0
    cov = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    return max(-1.0, min(1.0, cov / math.sqrt(vx * vy)))


class RollingCorrelationGraph:
    """Periodic correlation-cluster recomputation with Disjoint-Set Union (O(alpha(N)))."""

    def __init__(self, threshold: float = 0.72) -> None:
        self.threshold = float(threshold)
        self._clusters: dict[str, str] = {}

    def recompute(self, returns_by_symbol: dict[str, list[float]]) -> dict[str, list[str]]:
        """Rebuild risk clusters from rolling returns using zero-variance-safe correlations."""
        symbols = sorted(returns_by_symbol.keys())
        parent = {s: s for s in symbols}

        def find(x: str) -> str:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: str, b: str) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                if ra < rb:
                    parent[rb] = ra
                else:
                    parent[ra] = rb

        for i in range(len(symbols)):
            for j in range(i + 1, len(symbols)):
                s1, s2 = symbols[i], symbols[j]
                if abs(safe_pearson_corr(returns_by_symbol[s1], returns_by_symbol[s2])) >= self.threshold:
                    union(s1, s2)

        groups: dict[str, list[str]] = {}
        self._clusters = {}
        for s in symbols:
            root = find(s)
            self._clusters[s] = root
            groups.setdefault(root, []).append(s)
        return groups

    def cluster_of(self, symbol: str) -> str:
        s = str(symbol).upper()
        return self._clusters.get(s, s)

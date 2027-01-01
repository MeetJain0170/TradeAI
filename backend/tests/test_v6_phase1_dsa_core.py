"""TradeAI V6 Phase 1 Unit Tests: Institutional DSA Core Primitives."""

from __future__ import annotations

import math

from app.services.algo.dsa_core import (
    FenwickTree,
    OrderBookIndex,
    RingBuffer,
    RollingCorrelationGraph,
    UtilityMaxHeap,
    WelfordOnlineStats,
    safe_pearson_corr,
)


def test_ring_buffer_o1_wrap_and_order() -> None:
    rb: RingBuffer[int] = RingBuffer(3)
    assert rb.push(10) is None
    assert rb.push(20) is None
    assert rb.push(30) is None
    assert rb.push(40) == 10
    assert len(rb) == 3
    assert rb.latest(0) == 40
    assert rb.latest(1) == 30
    assert rb.latest(2) == 20
    assert rb.to_list() == [20, 30, 40]


def test_welford_online_stats_and_zero_variance_guard() -> None:
    w = WelfordOnlineStats()
    for x in [10.0, 10.0, 10.0, 10.0]:
        w.update(x)
    assert w.std == 0.0
    assert w.z_score(10.0) == 0.0
    assert w.z_score(12.0) == 0.0

    w2 = WelfordOnlineStats()
    for x in [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]:
        w2.update(x)
    assert math.isclose(w2.mean, 5.0, abs_tol=1e-9)
    assert math.isclose(w2.std, math.sqrt(32.0 / 7.0), abs_tol=1e-9)


def test_fenwick_tree_range_sums() -> None:
    ft = FenwickTree(8)
    vals = [100.0, 200.0, 300.0, 400.0, 500.0, 600.0, 700.0, 800.0]
    for i, v in enumerate(vals):
        ft.add(i, v)
    assert math.isclose(ft.range_sum(0, 3), 1000.0)
    assert math.isclose(ft.range_sum(2, 5), 1800.0)
    ft.add(3, 100.0)
    assert math.isclose(ft.range_sum(0, 3), 1100.0)


def test_utility_max_heap_priority_order() -> None:
    hq = UtilityMaxHeap()
    hq.push(0.42, "INFY.NS", {"qty": 10})
    hq.push(1.85, "TCS.NS", {"qty": 5})
    hq.push(0.95, "LTTS.NS", {"qty": 8})
    best = hq.pop_best()
    assert best is not None and best.symbol == "TCS.NS"
    second = hq.pop_best()
    assert second is not None and second.symbol == "LTTS.NS"


def test_order_book_index_fifo_and_cancel() -> None:
    ob = OrderBookIndex()
    ob.add_order("O1", "RELIANCE.NS", "BUY", 1250.0, 10)
    ob.add_order("O2", "RELIANCE.NS", "BUY", 1251.0, 20)
    assert ob.cancel_order("O1") is True
    assert ob.get_order("O1") is None
    nxt = ob.pop_oldest_active("RELIANCE.NS")
    assert nxt is not None and nxt["order_id"] == "O2"


def test_rolling_correlation_graph_with_flat_zero_variance_series() -> None:
    assert safe_pearson_corr([1.0, 1.0, 1.0, 1.0], [1.0, 2.0, 3.0, 4.0]) == 0.0
    g = RollingCorrelationGraph(threshold=0.75)
    clusters = g.recompute(
        {
            "TCS.NS": [0.01, -0.02, 0.03, 0.01, -0.01],
            "INFY.NS": [0.012, -0.019, 0.028, 0.011, -0.009],
            "FLAT.NS": [0.0, 0.0, 0.0, 0.0, 0.0],
        }
    )
    assert g.cluster_of("TCS.NS") == g.cluster_of("INFY.NS")
    assert g.cluster_of("FLAT.NS") != g.cluster_of("TCS.NS")
    assert len(clusters) == 2

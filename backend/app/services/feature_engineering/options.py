"""Options-derived features for Phase 5."""

from __future__ import annotations

from typing import Any


def _sum_metric(options: list[Any], option_type: str, field: str) -> int:
    total = 0
    for option in options:
        if str(option.option_type).lower() != option_type:
            continue
        value = getattr(option, field, None)
        if value is not None:
            try:
                total += max(0, int(value))
            except (TypeError, ValueError):
                continue
    return total


def calculate_pcr(options: list[Any]) -> dict[str, Any]:
    """Calculate put/call ratios from the available option chain."""
    call_oi = _sum_metric(options, "call", "open_interest")
    put_oi = _sum_metric(options, "put", "open_interest")
    call_volume = _sum_metric(options, "call", "volume")
    put_volume = _sum_metric(options, "put", "volume")

    return {
        "put_call_ratio_oi": (put_oi / call_oi) if call_oi else None,
        "put_call_ratio_volume": (put_volume / call_volume) if call_volume else None,
        "put_open_interest": put_oi,
        "call_open_interest": call_oi,
        "put_volume": put_volume,
        "call_volume": call_volume,
        "contracts": len(options),
    }

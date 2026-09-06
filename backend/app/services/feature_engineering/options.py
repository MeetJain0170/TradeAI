"""Options-derived features for Phase 5."""

from __future__ import annotations

from typing import Any


def _sum_metric(
    options: list[Any], option_type: str, field: str
) -> tuple[int | None, bool]:
    total = 0
    observed = False
    for option in options:
        if str(option.option_type).lower() != option_type:
            continue
        value = getattr(option, field, None)
        if value is None:
            continue
        try:
            total += max(0, int(value))
            observed = True
        except (TypeError, ValueError):
            continue
    return (total if observed else None), observed


def calculate_pcr(
    options: list[Any],
    provider_note: str | None = None,
) -> dict[str, Any]:
    """Calculate PCRs without treating unavailable OI/volume as zero."""
    call_oi, call_oi_available = _sum_metric(options, "call", "open_interest")
    put_oi, put_oi_available = _sum_metric(options, "put", "open_interest")
    call_volume, call_volume_available = _sum_metric(options, "call", "volume")
    put_volume, put_volume_available = _sum_metric(options, "put", "volume")

    oi_ratio = (
        put_oi / call_oi
        if call_oi_available
        and put_oi_available
        and call_oi is not None
        and call_oi != 0
        and put_oi is not None
        else None
    )
    volume_ratio = (
        put_volume / call_volume
        if call_volume_available
        and put_volume_available
        and call_volume is not None
        and call_volume != 0
        and put_volume is not None
        else None
    )
    providers = {
        str(getattr(o, "provider", "")) for o in options if getattr(o, "provider", None)
    }
    source = (
        next(iter(providers))
        if len(providers) == 1
        else ("mixed" if providers else None)
    )

    return {
        "put_call_ratio_oi": oi_ratio,
        "put_call_ratio_volume": volume_ratio,
        "put_open_interest": put_oi,
        "call_open_interest": call_oi,
        "put_volume": put_volume,
        "call_volume": call_volume,
        "contracts": len(options),
        "source": source,
        "provider_note": provider_note,
        "available": bool(options),
    }


def calculate_max_pain(options: list[Any]) -> float | None:
    """Return the strike with the minimum aggregate option payout at expiry."""
    strikes = sorted(
        {
            float(getattr(o, "strike", 0))
            for o in options
            if getattr(o, "strike", None) is not None
        }
    )
    if not strikes:
        return None
    calls = [
        (float(o.strike), int(o.open_interest))
        for o in options
        if str(o.option_type).lower() == "call"
        and getattr(o, "open_interest", None) is not None
        and int(o.open_interest) > 0
    ]
    puts = [
        (float(o.strike), int(o.open_interest))
        for o in options
        if str(o.option_type).lower() == "put"
        and getattr(o, "open_interest", None) is not None
        and int(o.open_interest) > 0
    ]
    if not calls or not puts:
        return None
    losses = {}
    for settlement in strikes:
        call_loss = sum(max(0.0, settlement - strike) * oi for strike, oi in calls)
        put_loss = sum(max(0.0, strike - settlement) * oi for strike, oi in puts)
        losses[settlement] = call_loss + put_loss
    return min(losses, key=lambda strike: losses[strike])

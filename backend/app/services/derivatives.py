from __future__ import annotations

from statistics import median
from typing import cast

from app.domain.schemas.market_data import (
    DerivativeActivity,
    DerivativeAnalyticsResponse,
    DerivativeDataQuality,
    DerivativeLevel,
    FutureItem,
    OptionItem,
)
from app.services.feature_engineering.options import calculate_max_pain, calculate_pcr

PRICE_CHANGE_THRESHOLD_PCT = 0.10


def _level(
    options: list[OptionItem],
    side: str,
    field: str,
    change: bool = False,
) -> DerivativeLevel | None:
    candidates = [
        o
        for o in options
        if o.option_type == side and getattr(o, field) is not None
    ]
    oi_change: int | None

    if change:
        candidates = [
            option
            for option in candidates
            if option.open_interest is not None
            and option.previous_open_interest is not None
        ]

        if not candidates:
            return None

        option = max(
            candidates,
            key=lambda o: getattr(o, field) or 0,
        )

        oi_change = (
            cast(int, option.open_interest)
            - cast(int, option.previous_open_interest)
        )
    else:
        if not candidates:
            return None

        option = max(
            candidates,
            key=lambda o: getattr(o, field) or 0,
        )

        oi_change = (
            option.open_interest - option.previous_open_interest
            if option.open_interest is not None
            and option.previous_open_interest is not None
            else None
        )

    oi_change_pct = None
    if (
        option.previous_open_interest not in (None, 0)
        and option.open_interest is not None
    ):
        oi_change_pct = (
            (option.open_interest - option.previous_open_interest)
            / abs(option.previous_open_interest)
            * 100
        )

    return DerivativeLevel(
        strike=float(option.strike),
        open_interest=option.open_interest,
        open_interest_change=oi_change,
        open_interest_change_pct=oi_change_pct,
        volume=option.volume,
        iv=option.iv,
    )


def _positioning(options: list[OptionItem], side: str) -> str | None:
    rows = [
        o
        for o in options
        if o.option_type == side
        and o.open_interest is not None
        and o.previous_open_interest is not None
        and o.last_price is not None
        and o.previous_close is not None
        and o.open_interest > 0
        and o.previous_close > 0
    ]
    if not rows:
        return None

    oi_change = 0
    total_oi = 0
    weighted_change_numerator = 0.0
    for option in rows:
        if (
            option.open_interest is None
            or option.previous_open_interest is None
            or option.last_price is None
            or option.previous_close is None
        ):
            continue
        oi_change += option.open_interest - option.previous_open_interest
        total_oi += option.open_interest
        previous_close = float(option.previous_close)
        weighted_change_numerator += (
            (float(option.last_price) - previous_close) / previous_close
        ) * option.open_interest

    weighted_price_change = weighted_change_numerator / total_oi if total_oi else 0.0

    if abs(weighted_price_change) <= PRICE_CHANGE_THRESHOLD_PCT / 100:
        return (
            "OI buildup — Premium direction unclear"
            if oi_change > 0
            else "OI unwinding — Premium direction unclear"
            if oi_change < 0
            else "No material change"
        )
    price_up = weighted_price_change > 0
    oi_up = oi_change > 0
    if price_up and oi_up:
        return "Long buildup"
    if not price_up and oi_up:
        return "Writing"
    if price_up and not oi_up:
        return "Short covering"
    return "Long unwinding"


def _future_positioning(futures: list[FutureItem]) -> str | None:
    rows = [
        f
        for f in futures
        if f.last_price is not None
        and f.previous_close is not None
        and f.open_interest is not None
        and f.previous_open_interest is not None
        and f.previous_close != 0
    ]
    if not rows:
        return None
    f = min(rows, key=lambda item: item.expiry)
    if f.last_price is None or f.previous_close is None:
        return None
    previous_close = float(f.previous_close)
    price_change_pct = (
        (float(f.last_price) - previous_close) / abs(previous_close) * 100.0
    )
    oi_change = cast(int, f.open_interest) - cast(int, f.previous_open_interest)
    if abs(price_change_pct) <= PRICE_CHANGE_THRESHOLD_PCT:
        if oi_change > 0:
            return "OI buildup — Direction unclear"
        if oi_change < 0:
            return "OI unwinding — Direction unclear"
        return "No material change"
    if price_change_pct > 0 and oi_change > 0:
        return "Long buildup"
    if price_change_pct < 0 and oi_change > 0:
        return "Short buildup"
    if price_change_pct > 0 and oi_change < 0:
        return "Short covering"
    if price_change_pct < 0 and oi_change < 0:
        return "Long unwinding"
    return "No material change"


def _activity(options: list[OptionItem]) -> list[DerivativeActivity]:
    rows: list[DerivativeActivity] = []
    for o in options:
        if o.volume is None or o.open_interest is None or o.open_interest <= 0:
            continue
        volume = o.volume
        open_interest = o.open_interest
        ratio = volume / open_interest
        oi_change = (
            open_interest - o.previous_open_interest
            if o.previous_open_interest is not None
            else None
        )
        oi_change_pct: float | None = None
        if o.previous_open_interest not in (None, 0):
            oi_change_pct = (
                (open_interest - o.previous_open_interest)
                / abs(o.previous_open_interest)
                * 100.0
            )
        high_volume = ratio >= 0.75
        high_oi_change = oi_change_pct is not None and abs(oi_change_pct) >= 25
        if high_volume or high_oi_change:
            reasons = []
            if high_volume:
                reasons.append(f"volume/OI {ratio:.2f}x")
            if high_oi_change:
                reasons.append(f"OI change {oi_change_pct:+.1f}%")
            rows.append(
                DerivativeActivity(
                    strike=float(o.strike),
                    option_type=o.option_type,
                    volume=o.volume,
                    open_interest=o.open_interest,
                    volume_oi_ratio=round(ratio, 2),
                    open_interest_change=oi_change,
                    open_interest_change_pct=oi_change_pct,
                    reason="; ".join(reasons),
                )
            )
    rows.sort(
        key=lambda x: (x.volume_oi_ratio, abs(x.open_interest_change_pct or 0)),
        reverse=True,
    )
    return rows[:8]


def _iv_regime(options: list[OptionItem]) -> str | None:
    ivs = [o.iv for o in options if o.iv is not None and o.iv > 0]
    if len(ivs) < 3:
        return None
    m = median(ivs)
    if m >= 30:
        return "Elevated"
    if m <= 12:
        return "Low"
    return "Normal"


def _data_quality(
    options: list[OptionItem], futures: list[FutureItem]
) -> DerivativeDataQuality:
    missing: list[str] = []
    if not options:
        missing.append("options")
    else:
        if not any(o.open_interest is not None for o in options):
            missing.append("option open interest")
        if not any(o.volume is not None for o in options):
            missing.append("option volume")
    if not futures:
        missing.append("futures")
    elif not any(f.open_interest is not None for f in futures):
        missing.append("futures open interest")
    status = (
        "complete"
        if not missing
        else "partial"
        if options or futures
        else "unavailable"
    )
    return DerivativeDataQuality(
        status=status,
        options_count=len(options),
        futures_count=len(futures),
        missing_fields=missing,
    )


def build_derivatives_analytics(
    symbol: str,
    options: list[OptionItem],
    futures: list[FutureItem],
    expiries: list[str],
    selected_expiry: str | None,
    spot_price: float | None,
    provider_note: str | None = None,
) -> DerivativeAnalyticsResponse:
    pcr = calculate_pcr(options)
    call_level = _level(options, "call", "open_interest")
    put_level = _level(options, "put", "open_interest")
    call_change = _level(options, "call", "open_interest", change=True)
    put_change = _level(options, "put", "open_interest", change=True)
    call_volume_level = _level(options, "call", "volume")
    put_volume_level = _level(options, "put", "volume")
    future_position = _future_positioning(futures)
    call_positioning = _positioning(options, "call")
    put_positioning = _positioning(options, "put")

    score = 0
    signals = 0
    pcr_oi = pcr["put_call_ratio_oi"]

    if pcr_oi is not None:
        signals += 1
        score += 1 if pcr_oi > 1.05 else -1 if pcr_oi < 0.95 else 0

    for value, bullish, bearish in (
        (call_positioning, "Writing", "Long buildup"),
        (put_positioning, "Writing", "Long buildup"),
    ):
        if value in {"Writing", "Long buildup", "Short covering", "Long unwinding"}:
            signals += 1
            score += (
                1
                if value == bullish or value == "Short covering"
                else -1
                if value == bearish or value == "Long unwinding"
                else 0
            )

    if future_position in {
        "Long buildup",
        "Short buildup",
        "Short covering",
        "Long unwinding",
    }:
        signals += 1
        score += 1 if future_position in {"Long buildup", "Short covering"} else -1

    if spot_price is not None and call_level and put_level:
        signals += 1
        if spot_price > call_level.strike:
            score += 1
        elif spot_price < put_level.strike:
            score -= 1

    market_bias = (
        "Bullish"
        if score >= 2
        else "Bearish"
        if score <= -2
        else "Neutral"
        if signals
        else None
    )
    confidence = (
        min(90, 55 + min(4, abs(score)) * 7 + max(0, signals - abs(score)) * 2)
        if signals
        else None
    )

    return DerivativeAnalyticsResponse(
        symbol=symbol.upper(),
        spot_price=spot_price,
        selected_expiry=selected_expiry,
        expiries=expiries,
        call_open_interest=pcr["call_open_interest"],
        put_open_interest=pcr["put_open_interest"],
        call_volume=pcr["call_volume"],
        put_volume=pcr["put_volume"],
        pcr_oi=pcr["put_call_ratio_oi"],
        pcr_volume=pcr["put_call_ratio_volume"],
        max_pain=calculate_max_pain(options),
        highest_call_oi=call_level,
        highest_put_oi=put_level,
        highest_call_oi_change=call_change,
        highest_put_oi_change=put_change,
        highest_call_volume=call_volume_level,
        highest_put_volume=put_volume_level,
        support_strike=float(put_level.strike) if put_level else None,
        resistance_strike=float(call_level.strike) if call_level else None,
        unusual_activity=_activity(options),
        iv_regime=_iv_regime(options),
        futures=futures,
        options=options,
        positioning=future_position,
        call_positioning=call_positioning,
        put_positioning=put_positioning,
        market_bias=market_bias,
        confidence=confidence,
        provider_note=provider_note,
        data_quality=_data_quality(options, futures),
    )

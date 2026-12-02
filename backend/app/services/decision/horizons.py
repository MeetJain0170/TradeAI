"""Deterministic multi-horizon Trade Plan generator (Phase B).

All BUY / SELL / HOLD / AVOID actions, entry zones, ATR-based stop-losses,
targets, risk/reward checks, validity windows, and calibrated confidence bands
are computed here by deterministic rules—never by the LLM.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.schemas.trade_plan import (
    ConfidenceBand,
    ConfidenceExplanation,
    EvidenceQualityBand,
    HorizonRecommendation,
    TradeAction,
    TradeHorizon,
    TradePlan,
)
from app.services.research.evidence_gate import EvidenceGateResult

MIN_PLAN_RISK_REWARD = 1.50
MAX_SINGLE_POSITION_PCT = 0.10


@dataclass(frozen=True, slots=True)
class HorizonProfile:
    horizon: TradeHorizon
    label: str
    holding_period: str
    valid_days: int
    entry_band_pct: float
    stop_atr_mult: float
    target1_atr_mult: float
    target2_atr_mult: float
    w_technical: float
    w_fundamental: float
    w_forecast: float
    w_news: float


HORIZON_PROFILES: dict[TradeHorizon, HorizonProfile] = {
    "intraday": HorizonProfile(
        horizon="intraday",
        label="Intraday",
        holding_period="Same trading day",
        valid_days=0,
        entry_band_pct=0.0025,
        stop_atr_mult=0.40,
        target1_atr_mult=0.75,
        target2_atr_mult=1.20,
        w_technical=0.75,
        w_fundamental=0.0,
        w_forecast=0.10,
        w_news=0.15,
    ),
    "swing": HorizonProfile(
        horizon="swing",
        label="Short term (1–4 weeks)",
        holding_period="1–4 weeks",
        valid_days=14,
        entry_band_pct=0.0075,
        stop_atr_mult=1.35,
        target1_atr_mult=2.40,
        target2_atr_mult=3.80,
        w_technical=0.50,
        w_fundamental=0.10,
        w_forecast=0.20,
        w_news=0.20,
    ),
    "positional": HorizonProfile(
        horizon="positional",
        label="Medium term (1–6 months)",
        holding_period="1–6 months",
        valid_days=30,
        entry_band_pct=0.0150,
        stop_atr_mult=2.40,
        target1_atr_mult=4.40,
        target2_atr_mult=6.80,
        w_technical=0.35,
        w_fundamental=0.35,
        w_forecast=0.20,
        w_news=0.10,
    ),
    "long_term": HorizonProfile(
        horizon="long_term",
        label="Long term (6–12+ months)",
        holding_period="6–12+ months",
        valid_days=90,
        entry_band_pct=0.0280,
        stop_atr_mult=4.20,
        target1_atr_mult=8.20,
        target2_atr_mult=13.50,
        w_technical=0.20,
        w_fundamental=0.60,
        w_forecast=0.10,
        w_news=0.10,
    ),
}


@dataclass(frozen=True, slots=True)
class CalibrationLookup:
    """Historical hit-rate lookup result from walk-forward backtest calibration."""

    hit_rate_pct: float | None
    sample_size: int
    scope: str = "uncalibrated"


_CURRENCY_CODE_MAP: dict[str, str] = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "JPY": "¥",
    "CAD": "C$",
    "GBP": "£",
    "GBp": "£",
    "HKD": "HK$",
    "CHF": "CHF ",
    "AUD": "A$",
    "SGD": "S$",
    "KRW": "₩",
}


def currency_symbol_for(symbol: str, reported_currency: str | None = None) -> str:
    """Resolve the native currency symbol for any global equity ticker."""
    if reported_currency:
        code = reported_currency.strip()
        if code in _CURRENCY_CODE_MAP:
            return _CURRENCY_CODE_MAP[code]
        if code.upper() in _CURRENCY_CODE_MAP:
            return _CURRENCY_CODE_MAP[code.upper()]
    upper = symbol.strip().upper()
    if upper.endswith((".NS", ".BO")):
        return "₹"
    if upper.endswith((".AS", ".DE", ".PA", ".MI", ".MC", ".BR", ".HE", ".VI", ".LS")):
        return "€"
    if upper.endswith((".T", ".JP")):
        return "¥"
    if upper.endswith((".TO", ".V")):
        return "C$"
    if upper.endswith((".L", ".LON")):
        return "£"
    if upper.endswith(".HK"):
        return "HK$"
    if upper.endswith(".SW"):
        return "CHF "
    if upper.endswith(".AX"):
        return "A$"
    if upper.endswith(".SI"):
        return "S$"
    if upper.endswith((".KS", ".KQ")):
        return "₩"
    return "$"


def _currency_for(symbol: str, reported_currency: str | None = None) -> str:
    return currency_symbol_for(symbol, reported_currency)


def _fmt_price(value: float | None, currency: str) -> str:
    if value is None:
        return "N/A"
    return f"{currency}{value:,.2f}"


def _evidence_band(gate: EvidenceGateResult | None) -> tuple[EvidenceQualityBand, str]:
    if gate is None:
        return "WEAK", "No verified news or filing evidence was available."
    if gate.status == "STRONG_EVIDENCE":
        return (
            "STRONG",
            f"Strong evidence ({gate.company_evidence_count} verified items across {gate.unique_sources} sources).",
        )
    if gate.status == "SUFFICIENT_EVIDENCE":
        return (
            "ADEQUATE",
            f"Adequate evidence ({gate.company_evidence_count} verified items across {gate.unique_sources} sources).",
        )
    return (
        "WEAK",
        f"Weak evidence ({gate.status.replace('_', ' ').lower()}); confidence is capped until stronger primary sources arrive.",
    )


def _confidence_band(
    calibrated_pct: float | None,
    sample_size: int,
    evidence_quality: EvidenceQualityBand,
) -> tuple[ConfidenceBand, str | None]:
    if calibrated_pct is None or sample_size < 15:
        return "UNMEASURED", "insufficient_historical_samples"
    cap_applied: str | None = None
    effective = calibrated_pct
    if evidence_quality == "WEAK" and effective >= 55.0:
        effective = 52.0
        cap_applied = "weak_evidence_cap"
    if effective >= 65.0:
        return "HIGH", cap_applied
    if effective >= 55.0:
        return "MEDIUM", cap_applied
    return "LOW", cap_applied


def _valid_until_text(profile: HorizonProfile, now: datetime) -> str:
    if profile.horizon == "intraday":
        ist_hour = (now.hour + 5) % 24
        if 9 <= ist_hour < 16:
            return f"{now.strftime('%d %b %Y')} (until market close)"
        next_day = now + timedelta(days=1)
        return f"Next trading session ({next_day.strftime('%d %b %Y')})"
    expiry = now + timedelta(days=profile.valid_days)
    return expiry.strftime("%d %b %Y")


def _as_float(val: Any) -> float | None:
    if isinstance(val, (int, float)):
        return float(val)
    return None


def _estimate_atr(price: float, market_snapshot: Mapping[str, Any]) -> float:
    atr = _as_float(
        market_snapshot.get("atr14")
        or market_snapshot.get("ATR14")
        or (market_snapshot.get("indicators") or {}).get("atr_14")
        or (market_snapshot.get("indicators") or {}).get("ATR14")
    )
    if atr is not None and atr > 0:
        return max(price * 0.008, min(price * 0.06, atr))
    return price * 0.018


def build_trade_plan(
    *,
    symbol: str,
    canonical_name: str,
    current_price: float | None,
    technical_score: float,
    fundamental_score: float,
    forecast_score: float,
    news_score: float,
    market_snapshot: Mapping[str, Any] | None = None,
    fundamentals: Mapping[str, Any] | None = None,
    evidence_gate: EvidenceGateResult | None = None,
    calibrations: Mapping[TradeHorizon, CalibrationLookup] | None = None,
    horizons: list[TradeHorizon] | None = None,
    risk_approved_action: str | None = None,
) -> TradePlan:
    """Build deterministic, plain-English recommendations for each requested horizon."""
    now = datetime.now(UTC)
    snap = dict(market_snapshot or {})
    fund = dict(fundamentals or {})
    currency = _currency_for(
        symbol,
        str(fund.get("currency")) if fund.get("currency") else None,
    )
    ev_quality, ev_summary = _evidence_band(evidence_gate)
    requested: list[TradeHorizon] = horizons or [
        "intraday",
        "swing",
        "positional",
        "long_term",
    ]

    ma50 = _as_float(snap.get("ma50") or (snap.get("indicators") or {}).get("sma_50"))
    rsi = _as_float(snap.get("rsi") or (snap.get("indicators") or {}).get("rsi_14"))
    rev_growth = _as_float(fund.get("revenue_growth"))

    result_horizons: dict[TradeHorizon, HorizonRecommendation] = {}

    for hz in requested:
        profile = HORIZON_PROFILES[hz]
        raw_score = (
            profile.w_technical * technical_score
            + profile.w_fundamental * fundamental_score
            + profile.w_forecast * forecast_score
            + profile.w_news * news_score
        )
        score = round(max(-1.0, min(1.0, raw_score)), 4)

        cal = (calibrations or {}).get(hz)
        cal_pct = cal.hit_rate_pct if cal is not None else None
        cal_n = cal.sample_size if cal is not None else 0
        cal_scope = cal.scope if cal is not None else "uncalibrated"

        band, cap_applied = _confidence_band(cal_pct, cal_n, ev_quality)
        effective_pct = (
            min(cal_pct, 52.0)
            if (cal_pct is not None and cap_applied == "weak_evidence_cap")
            else cal_pct
        )

        if band == "UNMEASURED" or effective_pct is None:
            conf_text = (
                "Not enough past history to measure hit rate reliably. "
                "Treat this as a low-confidence opinion."
            )
        else:
            band_label = band.title()
            conf_text = (
                f"{band_label} confidence ({effective_pct:.0f}%). "
                f"In past situations that looked like this one, {canonical_name} moved "
                f"in the expected direction over {profile.holding_period.lower()} "
                f"about {effective_pct:.0f} out of 100 times (based on {cal_n} past cases)."
            )
            if cap_applied == "weak_evidence_cap":
                conf_text += " Capped because recent verified news/filing evidence is weak."

        confidence = ConfidenceExplanation(
            calibrated_pct=round(effective_pct, 1) if effective_pct is not None else None,
            band=band,
            sample_size=cal_n,
            calibration_scope=cal_scope,
            evidence_quality=ev_quality,
            evidence_cap_applied=cap_applied,
            plain_english=conf_text,
        )

        # Price levels scaled by horizon volatility + structural anchors
        entry_zone: list[float] = []
        stop_loss: float | None = None
        target_1: float | None = None
        target_2: float | None = None
        rr_ratio: float | None = None
        pricing_basis = ""

        if current_price is not None and current_price > 0:
            atr = _estimate_atr(current_price, snap)
            support_list = [float(x) for x in (snap.get("support") or []) if isinstance(x, (int, float)) and float(x) > 0]
            resist_list = [float(x) for x in (snap.get("resistance") or []) if isinstance(x, (int, float)) and float(x) > 0]
            ma200 = _as_float(snap.get("ma200") or (snap.get("indicators") or {}).get("sma_200"))
            vwap_val = _as_float(snap.get("vwap") or (snap.get("indicators") or {}).get("vwap"))

            is_bearish = score <= -0.22
            band_pct = profile.entry_band_pct
            anchor_px = current_price
            if hz == "intraday" and vwap_val is not None and abs(vwap_val - current_price) / current_price <= 0.015:
                anchor_px = (current_price + vwap_val) / 2.0

            entry_zone = [
                round(anchor_px * (1.0 - band_pct), 2),
                round(anchor_px * (1.0 + band_pct), 2),
            ]

            growth_boost = 1.0
            if hz == "long_term" and rev_growth is not None and rev_growth > 0.08:
                growth_boost = min(1.35, 1.0 + rev_growth * 0.6)

            if is_bearish:
                stop_loss = round(current_price + atr * profile.stop_atr_mult, 2)
                target_1 = round(max(0.01, current_price - atr * profile.target1_atr_mult * growth_boost), 2)
                target_2 = round(max(0.01, current_price - atr * profile.target2_atr_mult * growth_boost), 2)
                risk = max(0.001, stop_loss - current_price)
                reward = max(0.0, current_price - target_1)
            else:
                raw_sl = max(0.01, current_price - atr * profile.stop_atr_mult)
                # Snap swing/positional stop-loss near structural support if within reasonable band
                if hz in ("swing", "positional") and support_list:
                    near_sup = max((s for s in support_list if s < current_price * 0.99), default=None)
                    if near_sup is not None and 0.85 * raw_sl <= near_sup <= current_price * 0.985:
                        raw_sl = min(raw_sl, near_sup * 0.992)
                elif hz == "long_term" and ma200 is not None and 0.78 * current_price <= ma200 <= current_price * 0.96:
                    raw_sl = min(raw_sl, ma200 * 0.97)

                raw_t1 = current_price + atr * profile.target1_atr_mult * growth_boost
                if hz in ("swing", "positional") and resist_list:
                    near_res = min((r for r in resist_list if r > current_price * 1.02), default=None)
                    if near_res is not None and near_res >= current_price + (current_price - raw_sl) * 1.55:
                        raw_t1 = max(raw_t1, near_res)

                stop_loss = round(max(0.01, raw_sl), 2)
                risk = max(0.001, current_price - stop_loss)
                # Ensure snapping SL to structural support never collapses R:R below the safety floor
                raw_t1 = max(raw_t1, current_price + risk * (MIN_PLAN_RISK_REWARD + 0.05))
                target_1 = round(raw_t1, 2)
                target_2 = round(
                    max(
                        current_price + atr * profile.target2_atr_mult * growth_boost,
                        target_1 + risk * 0.75,
                    ),
                    2,
                )
                reward = max(0.0, target_1 - current_price)
            rr_ratio = round(reward / risk, 2)

            if hz == "intraday":
                pricing_basis = f"Sized to intraday volatility (0.40x–1.20x daily ATR {_fmt_price(atr, currency)}) & tight ±0.25% entry."
            elif hz == "swing":
                pricing_basis = f"Sized to 1–4 week swing ATR ({_fmt_price(atr, currency)}) and nearby support/resistance."
            elif hz == "positional":
                pricing_basis = f"Sized to 1–6 month trend ATR ({_fmt_price(atr, currency)}) and 50-DMA structure."
            else:
                pricing_basis = f"Sized to 6–12+ month structural volatility, 200-DMA floor, and fundamental growth ({(rev_growth or 0) * 100:+.1f}%)."

        # Determine raw directional action before safety downgrades
        raw_action: TradeAction
        if current_price is None or current_price <= 0:
            raw_action = "AVOID"
        elif score >= 0.22:
            raw_action = "BUY"
        elif score <= -0.18:
            raw_action = "SELL"
        else:
            raw_action = "HOLD"

        downgrade_reason: str | None = None
        final_action: TradeAction = raw_action
        short_sell_only = False
        size_scale = 1.0

        # Keep Trade Command Plan aligned with the canonical RiskEngine decision when RiskEngine
        # has explicitly approved a directional trade, scaling size rather than contradicting it.
        risk_synced = risk_approved_action in ("BUY", "SELL") and risk_approved_action == raw_action

        if raw_action in ("BUY", "SELL"):
            if rr_ratio is None or rr_ratio < MIN_PLAN_RISK_REWARD:
                final_action = "HOLD"
                downgrade_reason = (
                    f"Potential reward vs risk ({rr_ratio or 0:.2f}x) is below our "
                    f"{MIN_PLAN_RISK_REWARD:.1f}x safety floor, so we prefer waiting."
                )
            elif band in ("LOW", "UNMEASURED"):
                if risk_synced:
                    size_scale *= 0.65
                else:
                    final_action = "HOLD" if raw_action == "BUY" else "AVOID"
                    downgrade_reason = (
                        "Historical confidence is too low or unmeasured to approve a fresh trade."
                    )
            elif ev_quality == "WEAK" and profile.horizon != "intraday":
                if risk_synced:
                    size_scale *= 0.50
                else:
                    final_action = "HOLD" if raw_action == "BUY" else "AVOID"
                    downgrade_reason = (
                        "Verified company news and filings are currently weak, so we wait rather than chase."
                    )

        if final_action == "SELL" and profile.horizon == "intraday":
            short_sell_only = True

        # Position size: 0% for HOLD/AVOID, scaled up to 8% for approved BUY/Intraday SELL
        max_pos = 0.0
        if final_action == "BUY" or (final_action == "SELL" and short_sell_only):
            conf_factor = (effective_pct or 55.0) / 100.0
            base = 0.04 if profile.horizon == "intraday" else 0.07
            max_pos = round(min(MAX_SINGLE_POSITION_PCT, max(0.015, base * conf_factor * size_scale)), 3)

        # Separate plain-English guidance for owners vs non-owners
        stop_s = _fmt_price(stop_loss, currency)
        t1_s = _fmt_price(target_1, currency)
        ez_low = _fmt_price(entry_zone[0], currency) if len(entry_zone) >= 1 else "N/A"
        ez_high = _fmt_price(entry_zone[1], currency) if len(entry_zone) >= 2 else ez_low

        if final_action == "BUY":
            if_you_own = f"Keep holding toward {t1_s}. Protect gains with a stop-loss near {stop_s}."
            if_you_dont = f"Consider buying in the {ez_low}–{ez_high} zone with a strict stop-loss at {stop_s}."
        elif final_action == "SELL":
            if short_sell_only:
                if_you_own = "Consider trimming or exiting; short-term momentum is weak."
                if_you_dont = (
                    f"Intraday short-sell idea only (high risk): near {ez_low}–{ez_high}, "
                    f"stop-loss {stop_s}, target {t1_s}."
                )
            else:
                if_you_own = "SELL / EXIT: Trend is bearish across momentum & structure — exit or tighten stop to protect capital."
                if_you_dont = "NOT BUY: Downtrend is active — do not buy until price reclaims key moving averages."
        elif final_action == "AVOID":
            if_you_own = f"SELL / REDUCE RISK: Weak setup — consider exiting or tightening your stop near {stop_s}."
            if_you_dont = "NOT BUY: Stay away for now until price action and verified evidence improve."
        else:  # HOLD
            if_you_own = (
                f"Keep holding for now. Exit if the price closes below {stop_s}."
                if stop_loss is not None
                else "Keep holding and monitor upcoming results."
            )
            if_you_dont = (
                f"Wait before buying. Look for a cleaner setup above {ez_high} or a pullback toward {stop_s}."
                if current_price is not None
                else "Wait until live market data is available."
            )

        # Plain-English reasons (no jargon codes)
        reasons: list[str] = []
        if current_price is not None and ma50 is not None:
            if current_price > ma50:
                reasons.append(
                    f"The share price ({_fmt_price(current_price, currency)}) is trading above its 50-day average ({_fmt_price(ma50, currency)}), showing an upward trend."
                )
            else:
                reasons.append(
                    f"The share price ({_fmt_price(current_price, currency)}) is below its 50-day average ({_fmt_price(ma50, currency)}), showing short-term weakness."
                )
        if rsi is not None:
            if rsi >= 68:
                reasons.append(
                    f"Buying momentum is stretched (RSI {rsi:.0f}), so chasing right now carries pullback risk."
                )
            elif rsi <= 35:
                reasons.append(
                    f"The stock has fallen sharply recently (RSI {rsi:.0f}) and may be nearing oversold levels."
                )
        if rev_growth is not None and profile.horizon in ("positional", "long_term"):
            direction_word = "growing" if rev_growth > 0 else "shrinking"
            reasons.append(
                f"Company sales are {direction_word} ({rev_growth * 100:+.1f}%), which matters most for {profile.holding_period.lower()}."
            )
        if not reasons:
            reasons.append(
                f"Combined signals for {profile.label.lower()} are {'positive' if score > 0.1 else 'negative' if score < -0.1 else 'mixed'} (score {score:+.2f})."
            )
        reasons.append(ev_summary)

        changes: list[str] = []
        if stop_loss is not None:
            changes.append(f"A close below {stop_s} breaks the setup and turns the view cautious.")
        if target_1 is not None:
            changes.append(f"Reaching {t1_s} achieves the first profit target—review or trail your stop-loss.")
        if ev_quality == "WEAK":
            changes.append("Fresh quarterly results or exchange filings would upgrade evidence quality.")

        result_horizons[hz] = HorizonRecommendation(
            horizon=hz,
            label=profile.label,
            holding_period=profile.holding_period,
            action=final_action,
            short_sell_only=short_sell_only,
            if_you_own=if_you_own,
            if_you_dont_own=if_you_dont,
            entry_zone=entry_zone,
            stop_loss=stop_loss,
            target_1=target_1,
            target_2=target_2,
            risk_reward_ratio=rr_ratio,
            max_position_pct=max_pos,
            valid_until=_valid_until_text(profile, now),
            pricing_basis=pricing_basis,
            downgrade_reason=downgrade_reason,
            score=score,
            confidence=confidence,
            simple_reasons=reasons[:4],
            what_changes_our_mind=changes[:3],
        )

    return TradePlan(
        symbol=symbol.strip().upper(),
        canonical_name=canonical_name,
        current_price=round(current_price, 2) if current_price is not None else None,
        currency_symbol=currency,
        evidence_quality=ev_quality,
        evidence_summary=ev_summary,
        horizons=result_horizons,
        generated_at=now,
    )

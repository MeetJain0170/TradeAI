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
        stop_atr_mult=0.9,
        target1_atr_mult=1.6,
        target2_atr_mult=2.5,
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
        stop_atr_mult=1.5,
        target1_atr_mult=2.6,
        target2_atr_mult=4.0,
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
        stop_atr_mult=2.0,
        target1_atr_mult=3.5,
        target2_atr_mult=5.5,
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
        stop_atr_mult=2.8,
        target1_atr_mult=5.0,
        target2_atr_mult=8.0,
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


def _currency_for(symbol: str) -> str:
    upper = symbol.strip().upper()
    if upper.endswith((".NS", ".BO")):
        return "₹"
    return "$"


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
) -> TradePlan:
    """Build deterministic, plain-English recommendations for each requested horizon."""
    now = datetime.now(UTC)
    snap = dict(market_snapshot or {})
    fund = dict(fundamentals or {})
    currency = _currency_for(symbol)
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

        # Price levels from ATR multiples (single canonical risk sizing approach)
        entry_zone: list[float] = []
        stop_loss: float | None = None
        target_1: float | None = None
        target_2: float | None = None
        rr_ratio: float | None = None

        if current_price is not None and current_price > 0:
            atr = _estimate_atr(current_price, snap)
            is_bearish = score <= -0.22
            if is_bearish:
                entry_zone = [
                    round(current_price * 0.995, 2),
                    round(current_price * 1.005, 2),
                ]
                stop_loss = round(current_price + atr * profile.stop_atr_mult, 2)
                target_1 = round(max(0.01, current_price - atr * profile.target1_atr_mult), 2)
                target_2 = round(max(0.01, current_price - atr * profile.target2_atr_mult), 2)
                risk = max(0.001, stop_loss - current_price)
                reward = max(0.0, current_price - target_1)
            else:
                entry_zone = [
                    round(current_price * 0.992, 2),
                    round(current_price * 1.008, 2),
                ]
                stop_loss = round(max(0.01, current_price - atr * profile.stop_atr_mult), 2)
                target_1 = round(current_price + atr * profile.target1_atr_mult, 2)
                target_2 = round(current_price + atr * profile.target2_atr_mult, 2)
                risk = max(0.001, current_price - stop_loss)
                reward = max(0.0, target_1 - current_price)
            rr_ratio = round(reward / risk, 2)

        # Determine raw directional action before safety downgrades
        raw_action: TradeAction
        if current_price is None or current_price <= 0:
            raw_action = "AVOID"
        elif score >= 0.25:
            raw_action = "BUY"
        elif score <= -0.25:
            raw_action = "SELL"
        else:
            raw_action = "HOLD"

        downgrade_reason: str | None = None
        final_action: TradeAction = raw_action
        short_sell_only = False

        if raw_action in ("BUY", "SELL"):
            if rr_ratio is None or rr_ratio < MIN_PLAN_RISK_REWARD:
                final_action = "HOLD"
                downgrade_reason = (
                    f"Potential reward vs risk ({rr_ratio or 0:.2f}x) is below our "
                    f"{MIN_PLAN_RISK_REWARD:.1f}x safety floor, so we prefer waiting."
                )
            elif band in ("LOW", "UNMEASURED"):
                final_action = "HOLD" if raw_action == "BUY" else "AVOID"
                downgrade_reason = (
                    "Historical confidence is too low or unmeasured to approve a fresh trade."
                )
            elif ev_quality == "WEAK" and profile.horizon != "intraday":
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
            max_pos = round(min(MAX_SINGLE_POSITION_PCT, max(0.02, base * conf_factor)), 3)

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
                if_you_own = "Consider exiting or reducing your position to protect capital."
                if_you_dont = "Avoid buying right now; wait for the downtrend to stabilize."
        elif final_action == "AVOID":
            if_you_own = f"Review your risk closely; consider tightening your stop near {stop_s}."
            if_you_dont = "Stay away for now until price action and verified evidence improve."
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

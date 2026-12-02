"""Deterministic Phase 11 Risk Engine.

Sole authority for approving or vetoing trade recommendations. Neither LLM agents
nor external automation (n8n) may override RiskEngine or EvidenceGate rules.
"""

from __future__ import annotations

from typing import Any, Literal

from app.domain.schemas.agents import (
    AgentReport,
    DecisionEngineOutput,
    RiskEngineOutput,
)
from app.services.research.evidence_gate import EvidenceGateResult

MIN_RISK_PCT = 0.002  # Prevent zero-width stop-loss division / illiquid micro-stops
MIN_RISK_REWARD = 1.20
MAX_SINGLE_POSITION_PCT = 0.10
MIN_DIRECTIONAL_CONFIDENCE = 0.45


def _as_float(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    return None


class RiskEngine:
    """Enforces position limits, evidence requirements, stop-loss distance, and R:R ratios."""

    def validate(
        self,
        *,
        decision: DecisionEngineOutput,
        market_snapshot: dict[str, Any] | None = None,
        evidence_gate: EvidenceGateResult | None = None,
        advisory_risk_report: AgentReport | None = None,
        existing_position_pct: float = 0.0,
        portfolio_equity: float = 100_000.0,
    ) -> RiskEngineOutput:
        del portfolio_equity  # Reserved for notional sizing caps in future broker link.
        snap = market_snapshot or {}
        price = _as_float(snap.get("price"))
        atr = _as_float(snap.get("atr14") or snap.get("ATR14"))
        raw_support = snap.get("support")
        raw_resistance = snap.get("resistance")
        support_list: list[Any] = raw_support if isinstance(raw_support, list) else []
        resistance_list: list[Any] = raw_resistance if isinstance(raw_resistance, list) else []

        violated_rules: list[str] = []
        warnings: list[str] = []

        if advisory_risk_report is not None:
            warnings.extend(advisory_risk_report.risks[:4])

        # Compute baseline deterministic risk score in [0, 1]
        risk_score = 0.25
        if evidence_gate is None or not evidence_gate.passed:
            risk_score += 0.25
        if decision.conflicts:
            risk_score += min(0.20, 0.10 * len(decision.conflicts))
        if decision.confidence < MIN_DIRECTIONAL_CONFIDENCE:
            risk_score += 0.15
        if price is not None and price > 0 and atr is not None and atr > 0:
            vol_pct = atr / price
            if vol_pct > 0.05:
                risk_score += 0.20
                warnings.append(f"High ATR volatility ({vol_pct:.1%})")
            elif vol_pct > 0.03:
                risk_score += 0.10
        # Upcoming earnings gap-risk check
        cal = snap.get("calendar") if isinstance(snap.get("calendar"), dict) else {}
        days_to_earnings = cal.get("days_until_earnings")
        if isinstance(days_to_earnings, int) and 0 <= days_to_earnings <= 10:
            risk_score += 0.10
            warnings.append(
                f"UPCOMING_EARNINGS_EVENT: Earnings scheduled in {days_to_earnings} day(s) — elevated gap risk."
            )

        risk_score = round(max(0.0, min(1.0, risk_score)), 4)

        if price is None or price <= 0:
            violated_rules.append("MISSING_MARKET_PRICE")
            return RiskEngineOutput(
                approved=False,
                decision_after_risk="NO-TRADE",
                risk_score=1.0,
                recommended_position_pct=0.0,
                violated_rules=violated_rules,
                warnings=warnings,
            )

        # Compute deterministic stop-loss / take-profit levels around current price
        default_risk = max(price * 0.025, atr * 1.5 if atr and atr > 0 else 0.0)
        entry_price = round(price, 4)
        stop_loss: float | None = None
        take_profit: float | None = None
        risk_reward: float | None = None

        if decision.action == "BUY":
            nearest_support = max(
                (float(x) for x in support_list if isinstance(x, (int, float)) and float(x) < price),
                default=None,
            )
            if (
                nearest_support is not None
                and 0.002 <= ((price - nearest_support) / price) <= 0.08
            ):
                stop_loss = round(nearest_support, 4)
            else:
                stop_loss = round(price - default_risk, 4)
            risk_per_share = max(0.0, price - stop_loss)
            nearest_res = min(
                (float(x) for x in resistance_list if isinstance(x, (int, float)) and float(x) > price),
                default=None,
            )
            target_reward = max(
                default_risk * 1.8,
                (nearest_res - price) if nearest_res is not None else 0.0,
            )
            take_profit = round(price + target_reward, 4)
            risk_reward = (
                round((take_profit - price) / risk_per_share, 3)
                if risk_per_share > 0
                else 0.0
            )
        elif decision.action == "SELL":
            nearest_res = min(
                (float(x) for x in resistance_list if isinstance(x, (int, float)) and float(x) > price),
                default=None,
            )
            if (
                nearest_res is not None
                and 0.002 <= ((nearest_res - price) / price) <= 0.08
            ):
                stop_loss = round(nearest_res, 4)
            else:
                stop_loss = round(price + default_risk, 4)
            risk_per_share = max(0.0, stop_loss - price)
            nearest_support = max(
                (float(x) for x in support_list if isinstance(x, (int, float)) and float(x) < price),
                default=None,
            )
            target_reward = max(
                default_risk * 1.8,
                (price - nearest_support) if nearest_support is not None else 0.0,
            )
            take_profit = round(max(0.01, price - target_reward), 4)
            risk_reward = (
                round((price - take_profit) / risk_per_share, 3)
                if risk_per_share > 0
                else 0.0
            )
        else:
            return RiskEngineOutput(
                approved=decision.action == "HOLD",
                decision_after_risk=decision.action,
                risk_score=risk_score,
                recommended_position_pct=0.0,
                entry_price=entry_price,
                violated_rules=violated_rules,
                warnings=warnings,
            )

        # Hard vetoes on directional trades
        partial_evidence_scale = 1.0
        if evidence_gate is None or not evidence_gate.passed:
            # Allow size-capped (50%) directional approval on PARTIAL_EVIDENCE when
            # quantitative conviction is strong and >= 4 company docs (or a primary filing) exist;
            # keep hard NO-TRADE veto for NO_EVIDENCE / INSUFFICIENT_EVIDENCE.
            can_half_size = (
                evidence_gate is not None
                and evidence_gate.status == "PARTIAL_EVIDENCE"
                and decision.confidence >= 0.50
                and (
                    evidence_gate.company_evidence_count >= 4
                    or evidence_gate.primary_sources >= 1
                )
            )
            if can_half_size:
                partial_evidence_scale = 0.5
                warnings.append(
                    "PARTIAL_EVIDENCE_HALF_SIZE: Position halved pending additional primary filings."
                )
            else:
                violated_rules.append("EVIDENCE_GATE_FAILED")
        if decision.confidence < MIN_DIRECTIONAL_CONFIDENCE:
            violated_rules.append("LOW_CONFIDENCE_THRESHOLD")
        if stop_loss is not None:
            stop_distance_pct = abs(entry_price - stop_loss) / entry_price
            if stop_distance_pct < MIN_RISK_PCT:
                violated_rules.append("INVALID_STOP_DISTANCE")
        if risk_reward is None or risk_reward < MIN_RISK_REWARD:
            violated_rules.append("INSUFFICIENT_RISK_REWARD")

        remaining_headroom = max(0.0, MAX_SINGLE_POSITION_PCT - max(0.0, existing_position_pct))
        if decision.action == "BUY" and remaining_headroom < 0.005:
            violated_rules.append("POSITION_LIMIT_EXCEEDED")

        if violated_rules:
            veto_action: Literal["HOLD", "NO-TRADE"] = (
                "NO-TRADE" if "EVIDENCE_GATE_FAILED" in violated_rules else "HOLD"
            )
            return RiskEngineOutput(
                approved=False,
                decision_after_risk=veto_action,
                risk_score=max(risk_score, 0.70),
                recommended_position_pct=0.0,
                entry_price=entry_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                risk_reward_ratio=risk_reward,
                violated_rules=violated_rules,
                warnings=warnings,
            )

        raw_size = 0.08 * decision.confidence * (1.0 - 0.5 * risk_score) * partial_evidence_scale
        recommended_pct = round(
            min(
                remaining_headroom if decision.action == "BUY" else MAX_SINGLE_POSITION_PCT,
                max(0.005 if partial_evidence_scale < 1.0 else 0.01, raw_size),
            ),
            4,
        )
        return RiskEngineOutput(
            approved=True,
            decision_after_risk=decision.action,
            risk_score=risk_score,
            recommended_position_pct=recommended_pct,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=take_profit,
            risk_reward_ratio=risk_reward,
            violated_rules=[],
            warnings=warnings,
        )

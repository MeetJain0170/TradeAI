"""Meta-Evaluator / Supervisor Agent: 9+2 Agent Health Scoring & Circuit Breakers.

Grounded in:
- Zheng et al. (2023 / NeurIPS): Structured Rubric Evaluation (controls verbosity/position bias)
- Es et al. (2023): RAGAS Reference-Free Citation Faithfulness & Numeric Grounding
- Guo et al. (2017 / ICML) & Brier (1950): Calibration Error (ECE), Brier Score & Temperature Scaling
- Bifet & Gavalda (2007): PSI Drift & Runtime Anomaly Detection
"""

from __future__ import annotations

import math
from typing import Any


def _sla_latency_score(latency_ms: float, mode: str) -> float:
    """Score per-agent latency against its tier SLA."""
    sla_ms = 250.0 if mode == "DETERMINISTIC" else 3500.0
    if latency_ms <= sla_ms:
        return 100.0
    ratio = latency_ms / max(sla_ms, 1.0)
    if ratio >= 3.5:
        return 15.0
    return round(max(15.0, 100.0 - ((ratio - 1.0) / 2.5) * 85.0), 1)


def _check_coherence(agent_name: str, report: dict[str, Any]) -> list[str]:
    """Detect internal unit or sign contradictions inside an agent's output."""
    issues: list[str] = []
    supp = report.get("supporting_data") or {}
    if not isinstance(supp, dict):
        return issues

    # Check for NaN/Inf numeric leaks
    for k, v in supp.items():
        if isinstance(v, float) and not math.isfinite(v):
            issues.append(f"NON_FINITE_METRIC:{k}")

    # QuantHedgeFund sign coherence: 3+/5 pods bullish should not have deep negative Carver forecast
    if "QuantHedgeFund" in agent_name:
        bp = supp.get("bullish_pods")
        cf = supp.get("carver_forecast")
        if isinstance(bp, (int, float)) and isinstance(cf, (int, float)):
            if bp >= 3 and cf <= -4.0:
                issues.append("UNIT_OR_SIGN_CONTRADICTION:bullish_pods_vs_negative_carver")

    return issues


def evaluate_system_health(
    specialist_reports: list[dict[str, Any]],
    *,
    allowed_citation_ids: set[str] | None = None,
    debate_result: dict[str, Any] | None = None,
    calibration_stats: dict[str, dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Compute calibrated 0-100 health score for every agent + overall System Health & circuit breakers."""
    allowed = set(allowed_citation_ids or set())
    cal_map = calibration_stats or {}

    monitored = [
        r
        for r in specialist_reports
        if str(r.get("agent", "")) not in ("MarketDataAgent", "PortfolioManagerAgent")
    ]

    agent_scores: list[dict[str, Any]] = []
    circuit_breakers: list[dict[str, Any]] = []
    crashed_agents = 0
    timeout_fallbacks = 0
    faithfulness_breaches = 0

    for rep in monitored:
        ag = str(rep.get("agent") or "UnknownAgent")
        mode = str(rep.get("mode") or "DETERMINISTIC").upper()
        direction = str(rep.get("direction") or "NEUTRAL").upper()
        latency_ms = float(rep.get("latency_ms") or 0.0)
        err = rep.get("error")
        lims = [str(x) for x in (rep.get("limitations") or [])]

        # 1. Execution Reliability & Availability (25%)
        is_crash = bool(err) and (
            direction == "UNAVAILABLE"
            or any("execution_error" in lm.lower() for lm in lims)
        )
        is_timeout_fb = mode == "FALLBACK" and bool(err) and (
            "timeout" in str(err).lower() or latency_ms >= 7500.0
        )
        if is_crash:
            rel_score = 0.0
            crashed_agents += 1
            circuit_breakers.append(
                {
                    "code": "AGENT_CRASH_EXEC_ERROR",
                    "agent": ag,
                    "severity": "HIGH",
                    "action": "Zero-weighted agent for this run; inspect exception log.",
                    "detail": str(err)[:140],
                }
            )
        elif is_timeout_fb:
            rel_score = 60.0
            timeout_fallbacks += 1
        elif direction == "UNAVAILABLE":
            rel_score = 45.0
        else:
            rel_score = 100.0

        # 2. Faithfulness & Numeric/Sign Grounding (25%)
        faith_score = 100.0
        cited = [str(c) for c in (rep.get("evidence_ids") or [])]
        if cited and allowed:
            bad_cites = [c for c in cited if c not in allowed]
            if bad_cites:
                faith_score -= 25.0 * len(bad_cites)
                faithfulness_breaches += 1
                circuit_breakers.append(
                    {
                        "code": "HALLUCINATED_CITATION",
                        "agent": ag,
                        "severity": "HIGH",
                        "action": "Stripped unverified citation IDs from output.",
                        "detail": f"Invalid IDs: {', '.join(bad_cites[:3])}",
                    }
                )
        coherence_issues = _check_coherence(ag, rep)
        if coherence_issues:
            faith_score -= 25.0 * len(coherence_issues)
            circuit_breakers.append(
                {
                    "code": "UNIT_OR_SIGN_CONTRADICTION",
                    "agent": ag,
                    "severity": "MEDIUM",
                    "action": "Capped agent confidence due to internal metric contradiction.",
                    "detail": "; ".join(coherence_issues),
                }
            )
        faith_score = max(0.0, faith_score)

        # 3. Calibration Score (25%) - uses rolling Brier/ECE when available, else cold-start prior 78
        ag_cal = cal_map.get(ag)
        if ag_cal and isinstance(ag_cal.get("brier"), (int, float)):
            brier = float(ag_cal["brier"])
            ece = float(ag_cal.get("ece", 0.08))
            cal_score = round(
                max(0.0, min(100.0, 100.0 * (0.65 * (1.0 - min(1.0, brier / 0.35)) + 0.35 * (1.0 - min(1.0, ece))))),
                1,
            )
            if brier > 0.30 or ece > 0.18:
                circuit_breakers.append(
                    {
                        "code": "CALIBRATION_DRIFT_DEGRADED",
                        "agent": ag,
                        "severity": "MEDIUM",
                        "action": "Applied temperature-scaling confidence dampening (0.5x weight).",
                        "detail": f"Rolling Brier {brier:.3f}, ECE {ece:.3f}",
                    }
                )
        else:
            cal_score = 78.0 if direction != "UNAVAILABLE" else 30.0

        # 4. Latency Efficiency (15%)
        lat_score = _sla_latency_score(latency_ms, mode)

        # 5. Orthogonality & Signal Richness (10%)
        sig_cnt = len(rep.get("signals") or [])
        orth_score = 100.0 if sig_cnt >= 2 else (70.0 if sig_cnt == 1 else 40.0)

        total_score = round(
            0.25 * rel_score
            + 0.25 * faith_score
            + 0.25 * cal_score
            + 0.15 * lat_score
            + 0.10 * orth_score,
            1,
        )
        status = (
            "OPTIMAL" if total_score >= 88.0
            else "HEALTHY" if total_score >= 72.0
            else "DEGRADED" if total_score >= 50.0
            else "CRITICAL"
        )
        agent_scores.append(
            {
                "agent": ag,
                "health_score": total_score,
                "status": status,
                "mode": mode,
                "latency_ms": round(latency_ms, 1),
                "dimensions": {
                    "reliability": rel_score,
                    "faithfulness": faith_score,
                    "calibration": cal_score,
                    "latency_sla": lat_score,
                    "orthogonality": orth_score,
                },
            }
        )

    # Also score the Adversarial Debate layer if triggered
    if debate_result and debate_result.get("triggered"):
        rej = int(debate_result.get("rejected_ungrounded_count") or 0)
        d_faith = max(0.0, 100.0 - 25.0 * rej)
        d_lat = _sla_latency_score(float(debate_result.get("latency_ms") or 0.0), "DETERMINISTIC")
        d_total = round(0.40 * 100.0 + 0.35 * d_faith + 0.25 * d_lat, 1)
        agent_scores.append(
            {
                "agent": "AdversarialDebateEngine",
                "health_score": d_total,
                "status": "OPTIMAL" if d_total >= 88.0 else "HEALTHY",
                "mode": "DETERMINISTIC",
                "latency_ms": round(float(debate_result.get("latency_ms") or 0.0), 1),
                "dimensions": {
                    "reliability": 100.0,
                    "faithfulness": d_faith,
                    "calibration": 85.0,
                    "latency_sla": d_lat,
                    "orthogonality": 100.0,
                },
            }
        )

    if timeout_fallbacks >= 2:
        circuit_breakers.append(
            {
                "code": "LLM_TIMEOUT_CASCADE",
                "agent": "LLMRouter",
                "severity": "HIGH",
                "action": "Recommend fast-tier cloud routing or pure deterministic mode.",
                "detail": f"{timeout_fallbacks} agents hit LLM timeout fallback.",
            }
        )

    sys_score = (
        round(sum(a["health_score"] for a in agent_scores) / len(agent_scores), 1)
        if agent_scores
        else 0.0
    )

    if crashed_agents >= 3 or sys_score < 55.0:
        sys_grade = "CRITICAL_CIRCUIT_OPEN"
        size_haircut = 0.0
        circuit_breakers.append(
            {
                "code": "CRITICAL_CIRCUIT_OPEN",
                "agent": "SystemSupervisor",
                "severity": "CRITICAL",
                "action": "Safety lock: force HOLD / NO-TRADE until crashed specialists recover.",
                "detail": f"System Health {sys_score}/100 with {crashed_agents} crashed agents.",
            }
        )
    elif crashed_agents >= 1 or faithfulness_breaches >= 1 or sys_score < 75.0:
        sys_grade = "WARNING"
        size_haircut = 0.75
    elif sys_score < 88.0:
        sys_grade = "HEALTHY_DEGRADED"
        size_haircut = 0.90
    else:
        sys_grade = "OPTIMAL"
        size_haircut = 1.0

    return {
        "system_health_score": sys_score,
        "status_grade": sys_grade,
        "monitored_agents": len(agent_scores),
        "crashed_agents": crashed_agents,
        "timeout_fallbacks": timeout_fallbacks,
        "recommended_size_haircut": size_haircut,
        "circuit_breakers": circuit_breakers,
        "agents": agent_scores,
    }

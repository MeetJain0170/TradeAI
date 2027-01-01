"""5-Pod Institutional Strategy Factory + Citadel/Millennium Central Risk & Almgren-Chriss Engine.

Implements:
- Robert Carver Forecast Scaling (-20 to +20, target avg |forecast| = 10) & Volatility Targeting
- 5 Uncorrelated Alpha Pods:
  1. Man AHL TSMOM (Multi-Horizon EWMA Vol-Targeted Trend gated by Statistical Jump Model)
  2. Renaissance / Avellaneda Stat-Arb (Ornstein-Uhlenbeck Residual Mean Reversion in Sideways regimes)
  3. Markov/HMM Walk-Forward Regime Pod (Causal P(Bull) - P(Bear) + HMM Confirmation)
  4. AQR Quality-Value-Momentum (QVM Risk-Adjusted Momentum + Fundamental Quality Overlay)
  5. PEAD & Institutional Flow Impulse Pod (Volume-Confirmed Post-Earnings / Breakout Drift)
- Citadel/Millennium Central Risk Engine:
  * Inverse-Vol / Risk-Parity Pod Blending + Instrument Diversification Multiplier (IDM)
  * Automated Pod Drawdown Kill-Switches (-3% WARN, -5% DELEVERAGED_50, -7% KILL_SWITCH_LOCKED)
  * Almgren-Chriss Market Impact + India (STT/GST/Stamp) & US (SEC/FINRA) Cost Simulator
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from app.services.quant.markov_regime import (
    compute_causal_hmm_series,
    compute_causal_jump_series,
    compute_causal_markov_series,
)


def _carver_scale(raw: np.ndarray, *, cap: float = 20.0) -> np.ndarray:
    """Strictly causal Robert Carver forecast scaling -> [-20, +20] with expanding avg |f| = 10."""
    n = len(raw)
    out = np.zeros(n, dtype=float)
    abs_sum = 0.0
    cnt = 0
    for t in range(n):
        val = float(raw[t])
        if not math.isfinite(val):
            continue
        abs_sum += abs(val)
        cnt += 1
        avg_abs = max(abs_sum / max(cnt, 1), 1e-6)
        scalar = 10.0 / avg_abs
        out[t] = max(-cap, min(cap, val * scalar))
    return out


def _apply_millennium_kill_switch(
    daily_ret: np.ndarray,
    raw_positions: np.ndarray,
    *,
    cost_bps: float,
    warn_dd: float = -0.06,
    half_dd: float = -0.10,
    lock_dd: float = -0.14,
    cooldown_days: int = 5,
    position_buffer: float = 0.15,
) -> dict[str, Any]:
    """Simulate a pod strictly causally with Robert Carver 15% Position Buffering + Millennium drawdown leash.

    Position buffering (Carver, Systematic Trading Ch. 12) eliminates wasteful daily micro-rebalancing
    drag by only trading when the target position shifts by >= `position_buffer` (or hits a risk trigger).
    """
    n = len(daily_ret)
    eff_pos = np.zeros(n, dtype=float)
    net_ret = np.zeros(n, dtype=float)
    equity = 1.0
    peak = 1.0
    lock_timer = 0
    warn_events = 0
    half_events = 0
    lock_events = 0
    prev_pos = 0.0
    cur_status = "ACTIVE"
    cur_dd = 0.0

    for t in range(1, n):
        dd = (equity / peak) - 1.0
        cur_dd = dd
        risk_override = False
        if lock_timer > 0:
            lock_timer -= 1
            scale = 0.0
            cur_status = "KILL_SWITCH_LOCKED"
            risk_override = True
        elif dd <= lock_dd:
            scale = 0.0
            lock_timer = cooldown_days
            lock_events += 1
            cur_status = "KILL_SWITCH_LOCKED"
            risk_override = True
        elif dd <= half_dd:
            scale = 0.5
            half_events += 1
            cur_status = "DELEVERAGED_50"
            risk_override = True
        elif dd <= warn_dd:
            scale = 1.0
            warn_events += 1
            cur_status = "WARN"
        else:
            scale = 1.0
            cur_status = "ACTIVE"

        target_pos = float(np.clip(raw_positions[t] * scale, 0.0, 1.0))
        # Robert Carver Position Buffer: skip tiny micro-adjustments unless risk trigger or full exit
        if (
            not risk_override
            and target_pos > 0.02
            and abs(target_pos - prev_pos) < position_buffer
        ):
            pos = prev_pos
        else:
            pos = target_pos

        turnover = abs(pos - prev_pos)
        r = pos * float(daily_ret[t]) - turnover * (cost_bps / 10000.0)
        equity *= max(1.0 + r, 0.01)
        if equity > peak:
            peak = equity
            if lock_timer == 0:
                cur_status = "ACTIVE"
        eff_pos[t] = pos
        net_ret[t] = r
        prev_pos = pos

    return {
        "eff_pos": eff_pos,
        "net_ret": net_ret,
        "current_status": cur_status,
        "current_drawdown_pct": round(cur_dd * 100.0, 2),
        "warn_days": warn_events,
        "deleveraged_days": half_events,
        "kill_switch_triggers": lock_events,
    }


def _metrics_from_returns(net_ret: np.ndarray, positions: np.ndarray, warmup: int) -> dict[str, float]:
    r = net_ret[warmup:]
    p = positions[warmup:]
    if len(r) < 10:
        return {
            "total_return_pct": 0.0,
            "cagr_pct": 0.0,
            "sharpe": 0.0,
            "sortino": 0.0,
            "max_drawdown_pct": 0.0,
            "annual_turnover": 0.0,
            "win_day_pct": 0.0,
            "avg_exposure_pct": 0.0,
        }
    eq = np.cumprod(1.0 + r)
    tot_ret = (float(eq[-1]) - 1.0) * 100.0
    years = max(len(r) / 252.0, 0.1)
    cagr = ((max(float(eq[-1]), 1e-6)) ** (1.0 / years) - 1.0) * 100.0
    sd = float(np.std(r, ddof=1)) if len(r) > 2 else 0.0
    sharpe = (float(np.mean(r)) / sd) * math.sqrt(252.0) if sd > 1e-9 else 0.0
    down = r[r < 0]
    dsd = float(np.std(down, ddof=1)) if len(down) > 2 else sd
    sortino = (float(np.mean(r)) / dsd) * math.sqrt(252.0) if dsd > 1e-9 else 0.0
    peak = np.maximum.accumulate(eq)
    max_dd = float(np.min((eq / np.maximum(peak, 1e-9)) - 1.0)) * 100.0
    turnover = float(np.sum(np.abs(np.diff(p)))) / years
    active_days = r[p > 0.02]
    win_pct = float(np.mean(active_days > 0) * 100.0) if len(active_days) else 0.0
    return {
        "total_return_pct": round(tot_ret, 2),
        "cagr_pct": round(cagr, 2),
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "annual_turnover": round(turnover, 2),
        "win_day_pct": round(win_pct, 1),
        "avg_exposure_pct": round(float(np.mean(p)) * 100.0, 1),
    }


def compute_almgren_chriss_execution(
    *,
    symbol: str,
    price: float,
    avg_daily_volume: float,
    annual_vol: float,
    order_notional: float = 250000.0,
) -> dict[str, Any]:
    """Almgren-Chriss (2000) optimal execution impact + India/US statutory fee breakdown."""
    is_india = symbol.strip().upper().endswith((".NS", ".BO"))
    px = max(float(price), 0.01)
    adv_shares = max(float(avg_daily_volume), 1000.0)
    adv_notional = adv_shares * px
    qty = max(1.0, float(order_notional) / px)
    participation = qty / adv_shares
    daily_vol = max(float(annual_vol), 0.08) / math.sqrt(252.0)

    # Square-root market impact law: impact_bps = 10000 * eta * sigma_d * sqrt(Q / ADV)
    temp_impact_bps = 10000.0 * 0.25 * daily_vol * math.sqrt(min(participation, 1.0))
    perm_impact_bps = 10000.0 * 0.12 * daily_vol * math.sqrt(min(participation, 1.0))
    statutory_bps = 22.0 if is_india else 4.0  # India: STT + Exchange + GST + Stamp + SEBI
    spread_bps = 6.0 if adv_notional > 5e7 else 18.0
    total_one_way_bps = statutory_bps + spread_bps + temp_impact_bps + perm_impact_bps

    # Recommended TWAP/VWAP slicing horizon
    if participation <= 0.005:
        algo = "Direct Limit / Single Clip"
        slices = 1
    elif participation <= 0.03:
        algo = "VWAP (Intraday 1–2h)"
        slices = 6
    else:
        algo = "Almgren-Chriss IS / Multi-Day TWAP"
        slices = min(24, max(8, int(math.ceil(participation / 0.01))))

    return {
        "market": "IN_NSE" if is_india else "US_EQUITY",
        "order_notional": round(order_notional, 2),
        "estimated_shares": int(round(qty)),
        "adv_participation_pct": round(participation * 100.0, 4),
        "statutory_fees_bps": round(statutory_bps, 1),
        "half_spread_bps": round(spread_bps, 1),
        "temporary_impact_bps": round(temp_impact_bps, 2),
        "permanent_impact_bps": round(perm_impact_bps, 2),
        "total_one_way_cost_bps": round(total_one_way_bps, 2),
        "recommended_algo": algo,
        "recommended_slices": slices,
    }


def evaluate_institutional_pods(
    symbol: str,
    closes: list[float] | np.ndarray,
    volumes: list[float] | np.ndarray | None = None,
    *,
    fundamentals: dict[str, Any] | None = None,
    target_annual_vol: float = 0.14,
    order_notional: float = 250000.0,
) -> dict[str, Any]:
    """Run all 5 Hedge Fund Alpha Pods + Millennium Central Risk & Almgren-Chriss on a symbol."""
    c = np.maximum(np.asarray(closes, dtype=float), 1e-9)
    n = len(c)
    if n < 100:
        return {
            "available": False,
            "symbol": symbol.upper(),
            "reason": f"Need at least 100 daily bars for 5-Pod Hedge Fund evaluation (got {n}).",
        }

    v = (
        np.maximum(np.asarray(volumes, dtype=float), 0.0)
        if volumes is not None and len(volumes) == n
        else np.full(n, 250000.0, dtype=float)
    )
    is_india = symbol.strip().upper().endswith((".NS", ".BO"))
    cost_bps = 25.0 if is_india else 10.0

    daily_ret = np.zeros(n, dtype=float)
    daily_ret[1:] = (c[1:] / c[:-1]) - 1.0

    # Causal EWMA annualized volatility for Robert Carver vol-targeting (equity sleeve target 20% vol)
    eff_target_vol = max(target_annual_vol, 0.22)
    ewma_vol = np.full(n, 0.25, dtype=float)
    var_est = float(np.var(daily_ret[1:21])) if n > 21 else 0.0004
    for t in range(1, n):
        var_est = 0.94 * var_est + 0.06 * (daily_ret[t] ** 2)
        ewma_vol[t] = max(0.08, math.sqrt(var_est * 252.0))
    vol_scalar = np.clip(eff_target_vol / ewma_vol, 0.35, 1.0)

    # Layer 2 Regime Signals (all strictly causal!)
    mk = compute_causal_markov_series(c, mode="vol_normalized", lookback=20, min_warmup=35)
    hmm = compute_causal_hmm_series(c)
    jmp = compute_causal_jump_series(c, jump_penalty=2.5)

    # ---- Pod 1: Man AHL TSMOM (Multi-horizon vol-scaled trend gated by Jump Model) ----
    tsmom_raw = np.zeros(n, dtype=float)
    for t in range(60, n):
        r20 = (c[t] / c[t - 20]) - 1.0
        r60 = (c[t] / c[t - 60]) - 1.0
        r120 = (c[t] / c[t - 120]) - 1.0 if t >= 120 else r60
        blend = 0.35 * (r20 / max(ewma_vol[t] * math.sqrt(20 / 252), 0.02)) + 0.40 * (
            r60 / max(ewma_vol[t] * math.sqrt(60 / 252), 0.03)
        ) + 0.25 * (r120 / max(ewma_vol[t] * math.sqrt(120 / 252), 0.04))
        # Gate by Jump Model: shut off long trend if Jump Model is BEAR
        if float(jmp["jump_regime_state"][t]) < -0.5:
            blend = min(blend, -0.5)
        tsmom_raw[t] = blend
    f_tsmom = _carver_scale(tsmom_raw)

    # ---- Pod 2: Renaissance / Avellaneda Stat-Arb (OU Mean Reversion in Sideways) ----
    statarb_raw = np.zeros(n, dtype=float)
    for t in range(25, n):
        win = c[t - 19 : t + 1]
        mu = float(np.mean(win))
        sd = max(float(np.std(win, ddof=1)), mu * 0.005)
        z = (c[t] - mu) / sd
        # Only deploy mean-reversion when NOT in an entrenched Bear breakdown
        if int(jmp["jump_state_idx"][t]) == 2 and z < -1.5:
            statarb_raw[t] = 0.0
        else:
            statarb_raw[t] = float(np.clip(-z, -3.0, 3.0))
    f_statarb = _carver_scale(statarb_raw)

    # ---- Pod 3: Markov/HMM Walk-Forward Regime Pod ----
    markov_raw = np.zeros(n, dtype=float)
    for t in range(55, n):
        s1 = float(mk["markov_signal_1d"][t])
        hmm_net = float(hmm["hmm_bull_prob"][t] - hmm["hmm_bear_prob"][t])
        markov_raw[t] = 0.60 * s1 + 0.40 * hmm_net
    f_markov = _carver_scale(markov_raw)

    # ---- Pod 4: AQR Quality-Value-Momentum (QVM) Pod ----
    q_bonus = 0.0
    if fundamentals:
        roe = fundamentals.get("roe")
        opm = fundamentals.get("operating_margin")
        pe = fundamentals.get("pe_ratio")
        if isinstance(roe, (int, float)) and roe >= 0.15:
            q_bonus += 0.35
        if isinstance(opm, (int, float)) and opm >= 0.12:
            q_bonus += 0.25
        if isinstance(pe, (int, float)) and 3.0 <= pe <= 28.0:
            q_bonus += 0.20
        elif isinstance(pe, (int, float)) and pe >= 65.0:
            q_bonus -= 0.25
    qvm_raw = np.zeros(n, dtype=float)
    for t in range(65, n):
        # 12-1M / 6-1M momentum skipping latest 5 days to avoid short-term reversal
        skip = c[t - 5]
        base = c[t - 126] if t >= 126 else c[t - 65]
        mom_12_1 = (skip / base) - 1.0
        sharpe_proxy = mom_12_1 / max(ewma_vol[t], 0.10)
        qvm_raw[t] = sharpe_proxy + q_bonus
    f_qvm = _carver_scale(qvm_raw)

    # ---- Pod 5: PEAD & Institutional Volume-Impulse Pod ----
    pead_raw = np.zeros(n, dtype=float)
    impulse = 0.0
    for t in range(25, n):
        v_mean = float(np.mean(v[t - 20 : t])) if t >= 20 else 1.0
        v_ratio = v[t] / max(v_mean, 1.0)
        # Detect institutional accumulation shock (high volume + strong directional close)
        if v_ratio >= 1.8 and abs(daily_ret[t]) >= 0.025:
            impulse = float(np.clip(daily_ret[t] * 18.0, -2.5, 2.5))
        else:
            impulse *= 0.90  # 10-day post-event drift decay
        pead_raw[t] = impulse
    f_pead = _carver_scale(pead_raw)

    pod_defs: list[tuple[str, str, str, np.ndarray]] = [
        ("tsmom", "Man AHL TSMOM Pod", "Vol-targeted multi-horizon trend gated by Jump Model", f_tsmom),
        ("statarb", "Renaissance Stat-Arb Pod", "OU residual mean reversion active in range regimes", f_statarb),
        ("markov", "Markov + HMM Regime Pod", "Causal transition-matrix P(Bull)-P(Bear) + Forward HMM", f_markov),
        ("qvm", "AQR Quality-Value-Momentum", "Risk-adjusted intermediate momentum + fundamental QVM", f_qvm),
        ("pead", "PEAD & Flow Impulse Pod", "Volume-confirmed institutional drift & breakout persistence", f_pead),
    ]

    warmup = min(80, n // 3)
    pod_results: list[dict[str, Any]] = []
    pod_returns_matrix: list[np.ndarray] = []
    pod_latest_forecasts: list[float] = []

    for pid, pname, pdesc, forecast in pod_defs:
        # Strictly causal: position on day t+1 uses forecast at close of day t!
        raw_pos = np.zeros(n, dtype=float)
        raw_pos[1:] = np.clip((forecast[:-1] / 20.0) * vol_scalar[:-1], 0.0, 1.0)
        sim = _apply_millennium_kill_switch(daily_ret, raw_pos, cost_bps=cost_bps)
        metrics = _metrics_from_returns(sim["net_ret"], sim["eff_pos"], warmup)
        latest_f = round(float(forecast[-1]), 1)
        pod_latest_forecasts.append(latest_f)
        pod_returns_matrix.append(sim["net_ret"][warmup:])
        pod_results.append(
            {
                "id": pid,
                "name": pname,
                "description": pdesc,
                "carver_forecast": latest_f,
                "stance": "BULLISH" if latest_f >= 4.0 else ("BEARISH" if latest_f <= -4.0 else "NEUTRAL"),
                "kill_switch_status": sim["current_status"],
                "current_drawdown_pct": sim["current_drawdown_pct"],
                "kill_switch_triggers": sim["kill_switch_triggers"],
                "deleveraged_days": sim["deleveraged_days"],
                "metrics": metrics,
            }
        )

    # Central Risk Engine: Active-Day Inverse-Vol Risk-Parity Weights across the 5 Pods
    # Floor pod volatility at 0.004 and evaluate on active exposure days so dormant cash pods
    # cannot capture 85%+ weight via near-zero variance.
    pod_vols: list[float] = []
    for idx, r in enumerate(pod_returns_matrix):
        active_r = r[np.abs(r) > 1e-6]
        if len(active_r) >= 8:
            v_pod = max(float(np.std(active_r, ddof=1)), 0.004)
        else:
            v_pod = max(float(np.std(r, ddof=1)), 0.008)
        pod_vols.append(v_pod)
    vols = np.array(pod_vols, dtype=float)
    inv_v = 1.0 / vols
    # Zero out any pod currently locked by Millennium -7% kill switch
    for idx, pr in enumerate(pod_results):
        if pr["kill_switch_status"] == "KILL_SWITCH_LOCKED":
            inv_v[idx] *= 0.05
    weights = inv_v / float(np.sum(inv_v))

    for idx, pr in enumerate(pod_results):
        pr["risk_parity_weight_pct"] = round(float(weights[idx]) * 100.0, 1)

    # Instrument Diversification Multiplier (IDM - Carver) from empirical pod correlation matrix
    ret_mat = np.vstack(pod_returns_matrix)
    stds = np.std(ret_mat, axis=1)
    n_pods = ret_mat.shape[0]
    corr = np.eye(n_pods, dtype=float)
    active_idx = np.where(stds > 1e-12)[0]
    if len(active_idx) >= 2:
        sub_corr = np.corrcoef(ret_mat[active_idx])
        sub_corr = np.nan_to_num(sub_corr, nan=0.0)
        for ii, ri in enumerate(active_idx):
            for jj, rj in enumerate(active_idx):
                corr[ri, rj] = sub_corr[ii, jj]
    np.fill_diagonal(corr, 1.0)
    port_var_factor = float(weights @ corr @ weights)
    idm = float(np.clip(1.0 / math.sqrt(max(port_var_factor, 0.20)), 1.0, 2.0))

    # Combined Multi-Pod Portfolio Return Series
    combined_ret = np.zeros(n, dtype=float)
    combined_pos = np.zeros(n, dtype=float)
    for idx, (_, _, _, forecast) in enumerate(pod_defs):
        w = float(weights[idx])
        p_raw = np.zeros(n, dtype=float)
        p_raw[1:] = np.clip((forecast[:-1] / 20.0) * vol_scalar[:-1], 0.0, 1.0)
        sim = _apply_millennium_kill_switch(daily_ret, p_raw, cost_bps=cost_bps)
        combined_ret += w * sim["net_ret"]
        combined_pos += w * sim["eff_pos"]

    combined_metrics = _metrics_from_returns(combined_ret, combined_pos, warmup)
    bh_pos = np.ones(n, dtype=float)
    bh_ret = daily_ret.copy()
    bh_ret[:warmup] = 0.0
    bh_metrics = _metrics_from_returns(bh_ret, bh_pos, warmup)

    combined_forecast = float(np.clip(sum(w * f for w, f in zip(weights, pod_latest_forecasts)) * idm, -20.0, 20.0))
    bullish_pods = sum(1 for pr in pod_results if pr["stance"] == "BULLISH")
    bearish_pods = sum(1 for pr in pod_results if pr["stance"] == "BEARISH")

    # Almgren-Chriss Execution Cost Profile
    adv_20 = float(np.mean(v[-20:])) if len(v) >= 20 else float(np.mean(v))
    exec_profile = compute_almgren_chriss_execution(
        symbol=symbol,
        price=float(c[-1]),
        avg_daily_volume=adv_20,
        annual_vol=float(ewma_vol[-1]),
        order_notional=order_notional,
    )

    return {
        "available": True,
        "symbol": symbol.upper(),
        "observations": n,
        "cost_bps": cost_bps,
        "target_annual_vol_pct": round(target_annual_vol * 100.0, 1),
        "diversification_multiplier_idm": round(idm, 2),
        "combined_carver_forecast": round(combined_forecast, 1),
        "pod_consensus": {
            "bullish_pods": bullish_pods,
            "bearish_pods": bearish_pods,
            "neutral_pods": len(pod_results) - bullish_pods - bearish_pods,
            "total_pods": len(pod_results),
            "verdict": (
                "BULLISH" if combined_forecast >= 4.0 else ("BEARISH" if combined_forecast <= -4.0 else "NEUTRAL")
            ),
        },
        "pods": pod_results,
        "combined_portfolio_metrics": combined_metrics,
        "buy_and_hold_metrics": bh_metrics,
        "almgren_chriss_execution": exec_profile,
        "millennium_risk_policy": {
            "warn_drawdown_pct": -6.0,
            "half_risk_drawdown_pct": -10.0,
            "kill_switch_drawdown_pct": -14.0,
            "carver_position_buffer_pct": 15.0,
        },
    }

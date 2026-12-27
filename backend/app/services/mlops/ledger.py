"""MLOps Ground-Truth Ledger, Automated Triple-Barrier Outcome Grader & PSI Drift Service."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.database.models.mlops import (
    MLDriftSnapshot,
    MLPredictionLedger,
)
from app.ml.drift import compute_calibration_curve
from app.ml.labeling import ROUND_TRIP_COST_FRAC
from app.ml.registry import get_quant_registry
from app.services.mlops.metrics import (
    FEATURE_PSI_MAX,
    LIVE_BRIER_SCORE,
    LIVE_HIT_RATE_PCT,
    PREDICTIONS_TOTAL,
)

logger = logging.getLogger(__name__)


async def record_prediction_entry(
    session: AsyncSession,
    *,
    symbol: str,
    horizon: str,
    model_version: str,
    challenger_version: str | None,
    predicted_action: str,
    predicted_win_prob: float | None,
    challenger_win_prob: float | None,
    alpha_score: float | None,
    entry_price: float,
    stop_loss: float | None,
    target_1: float | None,
    horizon_days: int = 20,
    feature_snapshot: dict[str, Any] | None = None,
) -> MLPredictionLedger:
    """Persist a live prediction and its feature vector into PostgreSQL for ground-truth grading."""
    row = MLPredictionLedger(
        symbol=symbol.strip().upper(),
        horizon=horizon,
        model_version=model_version,
        challenger_version=challenger_version,
        predicted_action=predicted_action,
        predicted_win_prob=predicted_win_prob,
        challenger_win_prob=challenger_win_prob,
        alpha_score=alpha_score,
        entry_price=entry_price,
        stop_loss=stop_loss,
        target_1=target_1,
        horizon_days=horizon_days,
        feature_snapshot=feature_snapshot or {},
        actual_outcome="PENDING",
    )
    session.add(row)
    await session.flush()
    PREDICTIONS_TOTAL.labels(action=predicted_action, model_version=model_version).inc()
    return row


def _evaluate_barrier_from_yahoo(
    symbol: str,
    created_at: datetime,
    entry_price: float,
    stop_loss: float | None,
    target_1: float | None,
    horizon_days: int,
    predicted_action: str,
) -> tuple[str, float | None]:
    """Check subsequent OHLCV candles against Triple-Barrier stop/target/time window."""
    import yfinance as yf

    start_date = (created_at - timedelta(days=1)).strftime("%Y-%m-%d")
    hist = yf.Ticker(symbol).history(start=start_date, interval="1d", auto_adjust=True)
    if hist is None or hist.empty:
        return "PENDING", None

    # Filter strictly to trading days AFTER prediction timestamp
    idx_tz = hist.index.tz_localize(None) if hist.index.tz is not None else hist.index
    pred_day = created_at.replace(tzinfo=None).date()
    sub = hist.loc[idx_tz.date > pred_day]
    if sub.empty:
        return "PENDING", None

    is_short = predicted_action == "SELL"
    sl = stop_loss if (stop_loss and stop_loss > 0) else (entry_price * (1.05 if is_short else 0.95))
    tp = target_1 if (target_1 and target_1 > 0) else (entry_price * (0.91 if is_short else 1.09))

    for step, (_ts, bar) in enumerate(sub.iterrows(), start=1):
        hi = float(bar["High"])
        lo = float(bar["Low"])
        if is_short:
            if hi >= sl:
                ret = ((entry_price - sl) / entry_price - ROUND_TRIP_COST_FRAC) * 100.0
                return "STOP_HIT", round(ret, 2)
            if lo <= tp:
                ret = ((entry_price - tp) / entry_price - ROUND_TRIP_COST_FRAC) * 100.0
                return "TARGET_HIT", round(ret, 2)
        else:
            if lo <= sl:
                ret = ((sl - entry_price) / entry_price - ROUND_TRIP_COST_FRAC) * 100.0
                return "STOP_HIT", round(ret, 2)
            if hi >= tp:
                ret = ((tp - entry_price) / entry_price - ROUND_TRIP_COST_FRAC) * 100.0
                return "TARGET_HIT", round(ret, 2)
        if step >= horizon_days:
            exit_px = float(bar["Close"])
            gross = (entry_price - exit_px) / entry_price if is_short else (exit_px - entry_price) / entry_price
            return "EXPIRED", round((gross - ROUND_TRIP_COST_FRAC) * 100.0, 2)

    return "PENDING", None


async def grade_matured_predictions(session: AsyncSession, *, limit: int = 50) -> dict[str, Any]:
    """Grade all PENDING ledger predictions against realized market OHLCV outcomes."""
    stmt = (
        select(MLPredictionLedger)
        .where(MLPredictionLedger.deleted_at.is_(None), MLPredictionLedger.actual_outcome == "PENDING")
        .order_by(MLPredictionLedger.created_at.asc())
        .limit(limit)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    graded_now = 0
    still_pending = 0

    for row in rows:
        try:
            outcome, ret_pct = await asyncio.to_thread(
                _evaluate_barrier_from_yahoo,
                row.symbol,
                row.created_at,
                float(row.entry_price),
                row.stop_loss,
                row.target_1,
                int(row.horizon_days or 20),
                row.predicted_action,
            )
            if outcome != "PENDING":
                row.actual_outcome = outcome
                row.realized_return_pct = ret_pct
                row.graded_at = datetime.now(UTC)
                graded_now += 1
            else:
                still_pending += 1
        except Exception as exc:
            logger.warning("Failed grading ledger row %s (%s): %s", row.id, row.symbol, exc)
            still_pending += 1

    await session.flush()
    return {
        "checked": len(rows),
        "graded_now": graded_now,
        "still_pending": still_pending,
    }


async def compute_and_store_drift(session: AsyncSession) -> dict[str, Any]:
    """Compute PSI feature drift across recent live ledger predictions vs Champion training baseline."""
    stmt = (
        select(MLPredictionLedger)
        .where(MLPredictionLedger.deleted_at.is_(None))
        .order_by(desc(MLPredictionLedger.created_at))
        .limit(200)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    live_vecs = [
        {k: float(v) for k, v in (r.feature_snapshot or {}).items() if isinstance(v, (int, float))}
        for r in rows
        if r.feature_snapshot
    ]

    reg = get_quant_registry()
    summary = reg.get_summary()
    model_ver = str(summary.get("champion_version") or "untrained")
    psi_report = reg.compute_drift(live_vecs)

    # Also compute live Brier score & hit rate on graded rows
    graded = [r for r in rows if r.actual_outcome != "PENDING" and r.predicted_win_prob is not None]
    live_brier: float | None = None
    live_hit_rate: float | None = None
    if graded:
        y_true = np.asarray(
            [1.0 if (r.actual_outcome == "TARGET_HIT" or ((r.realized_return_pct or 0.0) >= 1.0)) else 0.0 for r in graded],
            dtype=float,
        )
        y_prob = np.asarray([float(r.predicted_win_prob or 0.5) for r in graded], dtype=float)
        cal = compute_calibration_curve(y_true, y_prob)
        live_brier = cal.get("brier_score")
        live_hit_rate = round(float(np.mean(y_true)) * 100.0, 2)
        if live_brier is not None:
            LIVE_BRIER_SCORE.set(float(live_brier))
        LIVE_HIT_RATE_PCT.set(float(live_hit_rate))

    FEATURE_PSI_MAX.set(float(psi_report.get("max_psi") or 0.0))

    snap = MLDriftSnapshot(
        model_version=model_ver,
        sample_size=int(psi_report.get("sample_size") or 0),
        max_psi=float(psi_report.get("max_psi") or 0.0),
        mean_psi=float(psi_report.get("mean_psi") or 0.0),
        status=str(psi_report.get("status") or "HEALTHY"),
        live_brier_score=live_brier,
        live_hit_rate_pct=live_hit_rate,
        feature_psi_json={"features": psi_report.get("features") or []},
    )
    session.add(snap)
    await session.flush()

    return {
        **psi_report,
        "model_version": model_ver,
        "live_brier_score": live_brier,
        "live_hit_rate_pct": live_hit_rate,
    }


async def get_ledger_dashboard(session: AsyncSession, *, limit: int = 30) -> dict[str, Any]:
    """Return live prediction ledger audit rows, realized metrics, and latest drift report."""
    stmt = (
        select(MLPredictionLedger)
        .where(MLPredictionLedger.deleted_at.is_(None))
        .order_by(desc(MLPredictionLedger.created_at))
        .limit(limit)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    graded = [r for r in rows if r.actual_outcome != "PENDING"]
    wins = [r for r in graded if r.actual_outcome == "TARGET_HIT" or (r.realized_return_pct or 0.0) >= 1.0]

    live_cal = {"brier_score": None, "ece": None, "bins": []}
    if graded:
        y_true = np.asarray(
            [1.0 if (r.actual_outcome == "TARGET_HIT" or (r.realized_return_pct or 0.0) >= 1.0) else 0.0 for r in graded],
            dtype=float,
        )
        y_prob = np.asarray([float(r.predicted_win_prob or 0.5) for r in graded], dtype=float)
        live_cal = compute_calibration_curve(y_true, y_prob)

    live_vecs = [
        {k: float(v) for k, v in (r.feature_snapshot or {}).items() if isinstance(v, (int, float))}
        for r in rows
        if r.feature_snapshot
    ]
    drift = get_quant_registry().compute_drift(live_vecs)

    # Pillar 2: Three-Book Live A/B Shadow Arena (Quant-ML vs Rules vs Full Committee+RiskGate)
    def _book_stats(selected: list[MLPredictionLedger]) -> dict[str, Any]:
        g_rows = [x for x in selected if x.actual_outcome != "PENDING"]
        w_rows = [x for x in g_rows if x.actual_outcome == "TARGET_HIT" or (x.realized_return_pct or 0.0) >= 1.0]
        rets = [float(x.realized_return_pct) for x in g_rows if x.realized_return_pct is not None]
        return {
            "signals_count": len(selected),
            "graded_count": len(g_rows),
            "win_rate_pct": round((len(w_rows) / len(g_rows)) * 100.0, 1) if g_rows else None,
            "avg_return_pct": round(sum(rets) / len(rets), 2) if rets else None,
        }

    book_a_rows = [r for r in rows if (r.alpha_score or 0.0) >= 55.0]
    book_b_rows = [
        r for r in rows
        if (r.alpha_score or 0.0) >= 50.0
        and r.entry_price
        and r.stop_loss
        and r.target_1
        and ((r.target_1 - r.entry_price) / max(r.entry_price - r.stop_loss, 1e-6)) >= 1.5
    ]
    book_c_rows = [r for r in rows if str(r.predicted_action).upper() == "BUY"]
    vetoed_rows = [r for r in rows if str(r.predicted_action).upper() in {"HOLD", "NO-TRADE", "NO_TRADE"}]
    vetoed_graded = [r for r in vetoed_rows if r.actual_outcome != "PENDING"]
    losses_avoided = sum(
        1 for r in vetoed_graded
        if r.actual_outcome == "STOP_HIT" or (r.realized_return_pct or 0.0) < 0.0
    )
    shadow_arena = {
        "book_a_ml_only": _book_stats(book_a_rows),
        "book_b_rules_rr": _book_stats(book_b_rows),
        "book_c_full_committee": _book_stats(book_c_rows),
        "vetoes_count": len(vetoed_rows),
        "losses_avoided_by_veto": losses_avoided,
    }

    return {
        "total_logged": len(rows),
        "graded_count": len(graded),
        "pending_count": len(rows) - len(graded),
        "live_hit_rate_pct": round((len(wins) / len(graded)) * 100.0, 2) if graded else None,
        "live_brier_score": live_cal.get("brier_score"),
        "live_calibration_bins": live_cal.get("bins") or [],
        "drift": drift,
        "shadow_arena": shadow_arena,
        "recent_predictions": [
            {
                "id": str(r.id),
                "symbol": r.symbol,
                "horizon": r.horizon,
                "model_version": r.model_version,
                "challenger_version": r.challenger_version,
                "predicted_action": r.predicted_action,
                "predicted_win_prob": r.predicted_win_prob,
                "challenger_win_prob": r.challenger_win_prob,
                "alpha_score": r.alpha_score,
                "entry_price": r.entry_price,
                "stop_loss": r.stop_loss,
                "target_1": r.target_1,
                "actual_outcome": r.actual_outcome,
                "realized_return_pct": r.realized_return_pct,
                "created_at": r.created_at.isoformat(),
                "graded_at": r.graded_at.isoformat() if r.graded_at else None,
            }
            for r in rows
        ],
    }

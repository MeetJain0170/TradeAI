"""Thematic Research Baskets & Target-State Portfolio Rebalancer (Pillar 3)."""

from __future__ import annotations

import asyncio
import math
import uuid
from typing import Any

from app.services.trading.market_guards import check_market_session, record_audit_event

BASKET_PRESETS: dict[str, dict[str, Any]] = {
    "india_energy_infra": {
        "id": "india_energy_infra",
        "name": "India Energy & Infra",
        "description": "Core Indian energy, power & industrial leaders (NSE).",
        "symbols": ["RELIANCE.NS", "NTPC.NS", "LT.NS", "ONGC.NS"],
        "weights": [0.25, 0.25, 0.25, 0.25],
    },
    "india_banking_leaders": {
        "id": "india_banking_leaders",
        "name": "India Banking Leaders",
        "description": "Top liquid Indian private & PSU banks (NSE).",
        "symbols": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "AXISBANK.NS"],
        "weights": [0.25, 0.25, 0.25, 0.25],
    },
    "us_ai_semis": {
        "id": "us_ai_semis",
        "name": "US AI & Semiconductors",
        "description": "High-liquidity US compute, foundry & hyperscaler leaders.",
        "symbols": ["NVDA", "MSFT", "AVGO", "AMD"],
        "weights": [0.25, 0.25, 0.25, 0.25],
    },
    "global_defensives": {
        "id": "global_defensives",
        "name": "Global Cash-Flow Compounders",
        "description": "Balanced consumer, healthcare & IT defensive leaders.",
        "symbols": ["TCS.NS", "ITC.NS", "AAPL", "COST"],
        "weights": [0.25, 0.25, 0.25, 0.25],
    },
}


async def preview_basket_rebalance(
    *,
    paper_service: Any,
    user_id: uuid.UUID,
    market_data: Any,
    symbols: list[str],
    weights: list[float] | None,
    capital_budget: float,
    strict_hours: bool = False,
) -> dict[str, Any]:
    """Compute exact target-state order diffs (target_shares - current_shares)."""
    clean_syms = [s.strip().upper() for s in symbols if s and s.strip()][:12]
    if not clean_syms:
        raise ValueError("Provide at least 1 valid symbol for basket rebalancing.")

    if weights and len(weights) == len(clean_syms) and sum(weights) > 0:
        w_sum = float(sum(max(0.0, w) for w in weights))
        norm_w = [max(0.0, float(w)) / w_sum for w in weights]
    else:
        norm_w = [1.0 / len(clean_syms)] * len(clean_syms)

    snapshot = await paper_service.get_portfolio_snapshot(user_id=user_id, market_data=market_data)
    pos_map = {str(p["symbol"]).upper(): float(p["quantity"]) for p in (snapshot.get("positions") or [])}

    async def _fetch_q(sym: str) -> tuple[str, float | None]:
        try:
            q = await market_data.get_quote(sym)
            px = float(q.price) if q and getattr(q, "price", None) else None
            return sym, px
        except Exception:
            return sym, None

    quotes = dict(await asyncio.gather(*(_fetch_q(s) for s in clean_syms)))
    diffs: list[dict[str, Any]] = []

    for sym, w in zip(clean_syms, norm_w, strict=False):
        px = quotes.get(sym)
        if px is None or px <= 0:
            continue
        target_alloc = float(capital_budget) * w
        target_shares = float(math.floor(target_alloc / px))
        current_shares = float(pos_map.get(sym, 0.0))
        delta = round(target_shares - current_shares, 2)
        side = "BUY" if delta > 0 else "SELL" if delta < 0 else "HOLD"
        guard = check_market_session(sym, strict_hours=strict_hours)
        diffs.append(
            {
                "symbol": sym,
                "weight_pct": round(w * 100.0, 1),
                "price": round(px, 2),
                "current_shares": current_shares,
                "target_shares": target_shares,
                "delta_shares": abs(delta),
                "side": side,
                "estimated_value": round(abs(delta) * px, 2),
                "stop_loss": round(px * 0.94, 2),
                "target_price": round(px * 1.12, 2),
                "session_status": guard["session_status"],
                "blocked": guard["blocked"],
            }
        )

    return {
        "capital_budget": round(float(capital_budget), 2),
        "cash_available": float((snapshot.get("account") or {}).get("cash_balance") or 0.0),
        "diffs": diffs,
    }


async def execute_basket_rebalance(
    *,
    paper_service: Any,
    session: Any,
    user_id: uuid.UUID,
    orders: list[dict[str, Any]],
    basket_name: str,
    strict_hours: bool = False,
) -> dict[str, Any]:
    """Execute confirmed target-state diff orders through PaperTradingService + AuditLog."""
    executed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for item in orders:
        sym = str(item.get("symbol") or "").upper()
        side = str(item.get("side") or "").upper()
        qty = float(item.get("delta_shares") or item.get("quantity") or 0.0)
        px = float(item.get("price") or 0.0)
        if side not in {"BUY", "SELL"} or qty <= 0 or px <= 0:
            continue

        guard = check_market_session(sym, strict_hours=strict_hours)
        if guard["blocked"]:
            skipped.append({"symbol": sym, "reason": guard["warning"]})
            continue

        try:
            prop = await paper_service.create_proposal(
                user_id=user_id,
                symbol=sym,
                side=side,
                proposed_price=px,
                proposed_qty=qty,
                stop_loss=item.get("stop_loss"),
                target_price=item.get("target_price"),
                conviction_grade="BASKET",
                rationale=f"Basket Rebalance: {basket_name} ({guard['session_status']})",
            )
            _, order = await paper_service.approve_proposal(
                user_id=user_id,
                proposal_id=prop.id,
                approved_price=px,
                approved_qty=qty,
                stop_loss=item.get("stop_loss"),
                target_price=item.get("target_price"),
            )
            executed.append(
                {
                    "symbol": sym,
                    "side": side,
                    "quantity": order.quantity,
                    "filled_price": order.filled_price,
                    "session_status": guard["session_status"],
                }
            )
        except Exception as exc:
            skipped.append({"symbol": sym, "reason": str(exc)})

    await record_audit_event(
        session,
        user_id=user_id,
        action="BASKET_REBALANCE",
        resource_type="portfolio",
        resource_id=basket_name,
        details={"executed": executed, "skipped": skipped},
    )
    return {"basket_name": basket_name, "executed": executed, "skipped": skipped}

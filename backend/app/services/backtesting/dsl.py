"""Safe Declarative Natural-Language Strategy Compiler & 1,004-Stock Lakehouse Backtester (Pillar 1)."""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from app.ml.lakehouse import OHLCV_PARQUET, query_lakehouse_ohlcv

DSLIndicator = Literal[
    "price_vs_sma200",
    "price_vs_sma50",
    "price_vs_sma20",
    "rsi_14",
    "ret_20d_pct",
    "ret_60d_pct",
    "vol_ratio_20d",
    "dist_52w_high_pct",
    "atr_pct",
]
DSLOp = Literal["gt", "lt", "gte", "lte"]


class DSLRule(BaseModel):
    indicator: DSLIndicator
    op: DSLOp
    threshold: float
    label: str = ""


class StrategyDSL(BaseModel):
    name: str = Field(default="Custom AI Strategy", max_length=160)
    universe: str = Field(
        default="ALL",
        description="Market universe code (IN, US, UK, EU, JP, HK, GLOBAL, ALL, SINGLE) — zero 2-market restriction.",
    )
    symbol: str | None = None
    lookback_years: int = Field(default=3, ge=1, le=35)
    entry_rules: list[DSLRule] = Field(min_length=1, description="Unbounded composable rule list (zero 6-rule cap).")
    symbolic_alpha_expr: str | None = Field(
        default=None,
        description="Optional symbolic quantitative formula (e.g. 'rank(ret_20d_pct) - 0.5 * rank(atr_pct)').",
    )
    stop_loss_atr: float = Field(default=2.0, ge=0.3, le=15.0)
    take_profit_atr: float = Field(default=4.0, ge=0.5, le=30.0)
    max_hold_days: int = Field(default=20, ge=1, le=1_260)
    max_positions: int = Field(default=15, ge=1, le=1_000)
    brokerage_bps: float = Field(default=15.0, ge=0.0, le=300.0)
    slippage_bps: float = Field(default=10.0, ge=0.0, le=300.0)


def _deterministic_parse_nl(prompt: str, default_symbol: str | None = None) -> StrategyDSL:
    txt = prompt.lower().strip()
    universe: Literal["IN", "US", "ALL", "SINGLE"] = "ALL"
    if any(k in txt for k in ("nifty", "nse", "india", ".ns", "indian")):
        universe = "IN"
    elif any(k in txt for k in ("s&p", "sp500", "nasdaq", "us ", "usa", "american")):
        universe = "US"
    elif "this stock" in txt or "single" in txt:
        universe = "SINGLE"

    rules: list[DSLRule] = []
    if "200" in txt and any(k in txt for k in ("above", ">", "uptrend")):
        rules.append(DSLRule(indicator="price_vs_sma200", op="gt", threshold=0.0, label="Price > 200-DMA"))
    elif "200" in txt and any(k in txt for k in ("below", "<")):
        rules.append(DSLRule(indicator="price_vs_sma200", op="lt", threshold=0.0, label="Price < 200-DMA"))

    if "50" in txt and "200" not in txt and any(k in txt for k in ("above", ">")):
        rules.append(DSLRule(indicator="price_vs_sma50", op="gt", threshold=0.0, label="Price > 50-DMA"))

    m_rsi_lt = re.search(r"rsi\s*(?:<|<=|below|under)\s*(\d+(?:\.\d+)?)", txt)
    m_rsi_gt = re.search(r"rsi\s*(?:>|>=|above|over)\s*(\d+(?:\.\d+)?)", txt)
    if m_rsi_lt:
        val = float(m_rsi_lt.group(1))
        rules.append(DSLRule(indicator="rsi_14", op="lt", threshold=val, label=f"RSI-14 < {val:.0f}"))
    elif m_rsi_gt:
        val = float(m_rsi_gt.group(1))
        rules.append(DSLRule(indicator="rsi_14", op="gt", threshold=val, label=f"RSI-14 > {val:.0f}"))
    elif "oversold" in txt or "pullback" in txt or "dip" in txt:
        rules.append(DSLRule(indicator="rsi_14", op="lt", threshold=38.0, label="RSI-14 < 38 (Oversold)"))

    m_vol = re.search(r"vol(?:ume)?\s*(?:>|>=|above|spike)?\s*(\d+(?:\.\d+)?)\s*x", txt)
    if m_vol:
        v = float(m_vol.group(1))
        rules.append(DSLRule(indicator="vol_ratio_20d", op="gte", threshold=v, label=f"Volume >= {v:.1f}x 20D Avg"))
    elif "volume" in txt or "breakout" in txt:
        rules.append(DSLRule(indicator="vol_ratio_20d", op="gte", threshold=1.3, label="Volume >= 1.3x 20D Avg"))

    if "momentum" in txt or "winner" in txt:
        rules.append(DSLRule(indicator="ret_20d_pct", op="gt", threshold=4.0, label="20D Return > +4%"))

    if not rules:
        rules = [
            DSLRule(indicator="price_vs_sma200", op="gt", threshold=0.0, label="Price > 200-DMA"),
            DSLRule(indicator="rsi_14", op="lt", threshold=42.0, label="RSI-14 < 42"),
        ]

    m_hold = re.search(r"(\d+)\s*(?:trading\s*)?days?", txt)
    hold_days = max(1, min(1_260, int(m_hold.group(1)))) if m_hold else 20

    m_yr = re.search(r"(\d+)\s*y(?:ear|r)?", txt)
    years = max(1, min(35, int(m_yr.group(1)))) if m_yr else 3

    return StrategyDSL(
        name=prompt.strip()[:120] or "Custom NL Strategy",
        universe=universe,
        symbol=default_symbol.upper() if universe == "SINGLE" and default_symbol else None,
        lookback_years=years,
        entry_rules=rules,
        max_hold_days=hold_days,
    )


async def compile_nl_strategy(
    prompt: str,
    *,
    default_symbol: str | None = None,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Compile plain-English strategy thesis into an inspectable, safe StrategyDSL."""
    fallback_dsl = _deterministic_parse_nl(prompt, default_symbol=default_symbol)
    compiler_used = "deterministic_parser"

    if use_llm and len(prompt.strip()) >= 12:
        try:
            from app.services.llm.ollama import OllamaQwenProvider

            llm = OllamaQwenProvider()
            sys_prompt = (
                "Convert the trading strategy prompt into strict JSON matching this schema:\n"
                '{"name": str, "universe": "IN"|"US"|"ALL"|"SINGLE", "lookback_years": 1..5, '
                '"entry_rules": [{"indicator": "price_vs_sma200"|"price_vs_sma50"|"price_vs_sma20"|"rsi_14"|"ret_20d_pct"|"ret_60d_pct"|"vol_ratio_20d"|"dist_52w_high_pct"|"atr_pct", '
                '"op": "gt"|"lt"|"gte"|"lte", "threshold": float, "label": str}], '
                '"stop_loss_atr": float, "take_profit_atr": float, "max_hold_days": int, "max_positions": int}.\n'
                "For price_vs_sma* use decimal ratio above SMA (0.0 means price > SMA). "
                "Return ONLY valid JSON."
            )
            raw = await asyncio.wait_for(llm.generate(f"{sys_prompt}\n\nPrompt: {prompt}"), timeout=8.0)
            m = re.search(r"\{.*\}", raw, re.S)
            if m:
                parsed = StrategyDSL.model_validate(json.loads(m.group(0)))
                if parsed.universe == "SINGLE" and not parsed.symbol and default_symbol:
                    parsed.symbol = default_symbol.upper()
                return {"dsl": parsed.model_dump(), "compiler": "ollama_qwen3"}
        except Exception:
            pass

    return {"dsl": fallback_dsl.model_dump(), "compiler": compiler_used}


def _eval_rule_mask(df: pd.DataFrame, rule: DSLRule) -> pd.Series:
    col = df[rule.indicator]
    t = float(rule.threshold)
    if rule.op == "gt":
        return col > t
    if rule.op == "gte":
        return col >= t
    if rule.op == "lt":
        return col < t
    return col <= t


def _run_dsl_sync(dsl: StrategyDSL) -> dict[str, Any]:
    t0 = time.perf_counter()
    if not OHLCV_PARQUET.exists():
        raise ValueError("Lakehouse Parquet not found; run Lakehouse ingestion in Model Lab first.")

    df = query_lakehouse_ohlcv()
    if dsl.universe in {"IN", "US"}:
        df = df[df["market"] == dsl.universe].copy()
    elif dsl.universe == "SINGLE" and dsl.symbol:
        df = df[df["symbol"] == dsl.symbol.strip().upper()].copy()

    if df.empty:
        raise ValueError(f"No historical Lakehouse data matched universe '{dsl.universe}'.")

    max_dt = pd.to_datetime(df["date"]).max()
    cutoff = max_dt - timedelta(days=365 * dsl.lookback_years + 260)
    df = df[pd.to_datetime(df["date"]) >= cutoff].copy()
    df = df.sort_values(["symbol", "date"]).reset_index(drop=True)

    # Vectorized indicator computation per symbol
    parts: list[pd.DataFrame] = []
    for _sym, g in df.groupby("symbol", sort=False):
        if len(g) < 120:
            continue
        c = g["close"].astype(float)
        h = g["high"].astype(float)
        lo = g["low"].astype(float)
        v = g["volume"].astype(float)

        sma20 = c.rolling(20, min_periods=15).mean()
        sma50 = c.rolling(50, min_periods=35).mean()
        sma200 = c.rolling(200, min_periods=100).mean()

        delta = c.diff()
        gain = delta.clip(lower=0.0).rolling(14, min_periods=14).mean()
        loss = (-delta.clip(upper=0.0)).rolling(14, min_periods=14).mean()
        rs = gain / loss.replace(0.0, np.nan)
        rsi14 = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

        prev_c = c.shift(1)
        tr = pd.concat([(h - lo).abs(), (h - prev_c).abs(), (lo - prev_c).abs()], axis=1).max(axis=1)
        atr14 = tr.rolling(14, min_periods=14).mean()

        sub = g[["date", "symbol", "close", "high", "low"]].copy()
        sub["price_vs_sma20"] = (c / sma20) - 1.0
        sub["price_vs_sma50"] = (c / sma50) - 1.0
        sub["price_vs_sma200"] = (c / sma200) - 1.0
        sub["rsi_14"] = rsi14
        sub["ret_20d_pct"] = c.pct_change(20) * 100.0
        sub["ret_60d_pct"] = c.pct_change(60) * 100.0
        vol20 = v.rolling(20, min_periods=15).mean()
        sub["vol_ratio_20d"] = (v / vol20.replace(0.0, np.nan)).fillna(1.0)
        hi252 = h.rolling(252, min_periods=60).max()
        sub["dist_52w_high_pct"] = ((c / hi252.replace(0.0, np.nan)) - 1.0) * 100.0
        sub["atr_pct"] = ((atr14 / c.replace(0.0, np.nan)) * 100.0).clip(0.8, 8.0).fillna(2.0)

        signal = pd.Series(True, index=sub.index)
        for rule in dsl.entry_rules:
            signal = signal & _eval_rule_mask(sub, rule).fillna(False)
        sub["entry_sig"] = signal
        parts.append(sub)

    if not parts:
        raise ValueError("Insufficient bars across matched symbols.")

    panel = pd.concat(parts, ignore_index=True)
    sim_start = max_dt - timedelta(days=365 * dsl.lookback_years)
    panel = panel[pd.to_datetime(panel["date"]) >= sim_start].copy()

    cost_rate = (dsl.brokerage_bps + dsl.slippage_bps) / 10_000.0
    initial_capital = 100_000.0
    cash = initial_capital
    positions: dict[str, dict[str, Any]] = {}
    trades: list[dict[str, Any]] = []
    equity_curve: list[dict[str, Any]] = []
    daily_returns: list[float] = []
    prev_eq = initial_capital

    dates = sorted(panel["date"].unique())
    by_date = {dt: grp for dt, grp in panel.groupby("date", sort=False)}
    bh_idx_base: float | None = None

    for dt in dates:
        day_df = by_date[dt]
        dt_str = str(pd.Timestamp(dt).date())
        px_map = dict(zip(day_df["symbol"], day_df["close"], strict=False))
        hi_map = dict(zip(day_df["symbol"], day_df["high"], strict=False))
        lo_map = dict(zip(day_df["symbol"], day_df["low"], strict=False))

        # 1. Process exits
        for sym in list(positions.keys()):
            pos = positions[sym]
            px = px_map.get(sym)
            if px is None:
                continue
            pos["days"] += 1
            hi = float(hi_map.get(sym, px))
            lo = float(lo_map.get(sym, px))
            reason: str | None = None
            exit_px = 0.0
            if lo <= pos["sl"]:
                exit_px = pos["sl"] * (1.0 - cost_rate)
                reason = "Stop-Loss"
            elif hi >= pos["tp"]:
                exit_px = pos["tp"] * (1.0 - cost_rate)
                reason = "Target Hit"
            elif pos["days"] >= dsl.max_hold_days:
                exit_px = float(px) * (1.0 - cost_rate)
                reason = f"{dsl.max_hold_days}D Horizon Exit"

            if reason is not None:
                proceeds = pos["shares"] * exit_px
                pnl = proceeds - pos["cost_basis"]
                ret_pct = ((exit_px - pos["entry_px"]) / max(pos["entry_px"], 1e-9)) * 100.0
                cash += proceeds
                trades.append(
                    {
                        "symbol": sym,
                        "entry_date": pos["entry_date"],
                        "exit_date": dt_str,
                        "entry_price": round(pos["entry_px"], 2),
                        "exit_price": round(exit_px, 2),
                        "pnl": round(pnl, 2),
                        "return_pct": round(ret_pct, 2),
                        "reason": reason,
                    }
                )
                del positions[sym]

        # 2. Process entries up to max_positions
        open_slots = dsl.max_positions - len(positions)
        if open_slots > 0 and cash > 100.0:
            cands = day_df[day_df["entry_sig"] & (~day_df["symbol"].isin(positions.keys()))]
            if not cands.empty:
                cands = cands.sort_values("ret_20d_pct", ascending=False).head(open_slots)
                alloc_per_slot = min(cash / max(open_slots, 1), (cash + sum(p["shares"] * px_map.get(s, p["entry_px"]) for s, p in positions.items())) / dsl.max_positions)
                for _, row in cands.iterrows():
                    if cash < alloc_per_slot * 0.5:
                        break
                    px = float(row["close"])
                    atr_frac = float(row["atr_pct"]) / 100.0
                    fill = px * (1.0 + cost_rate)
                    spend = min(cash, alloc_per_slot)
                    sh = spend / max(fill, 1e-9)
                    cash -= spend
                    positions[str(row["symbol"])] = {
                        "shares": sh,
                        "entry_px": fill,
                        "cost_basis": spend,
                        "entry_date": dt_str,
                        "sl": fill * (1.0 - dsl.stop_loss_atr * atr_frac),
                        "tp": fill * (1.0 + dsl.take_profit_atr * atr_frac),
                        "days": 0,
                    }

        mkt_val = sum(p["shares"] * float(px_map.get(s, p["entry_px"])) for s, p in positions.items())
        cur_eq = cash + mkt_val
        daily_returns.append((cur_eq - prev_eq) / max(prev_eq, 1e-9))
        prev_eq = cur_eq

        avg_px = float(day_df["close"].mean())
        if bh_idx_base is None:
            bh_idx_base = max(avg_px, 1e-9)
        bh_eq = initial_capital * (avg_px / bh_idx_base)
        equity_curve.append({"date": dt_str, "strategy": round(cur_eq, 2), "benchmark": round(bh_eq, 2)})

    final_eq = equity_curve[-1]["strategy"] if equity_curve else initial_capital
    bh_final = equity_curve[-1]["benchmark"] if equity_curve else initial_capital
    total_ret = round(((final_eq / initial_capital) - 1.0) * 100.0, 2)
    bh_ret = round(((bh_final / initial_capital) - 1.0) * 100.0, 2)

    eq_arr = np.asarray([pt["strategy"] for pt in equity_curve], dtype=float)
    peaks = np.maximum.accumulate(eq_arr)
    max_dd = round(float(np.min((eq_arr - peaks) / np.maximum(peaks, 1e-9))) * 100.0, 2) if len(eq_arr) else 0.0

    dr = np.asarray(daily_returns, dtype=float)
    std_dr = float(np.std(dr)) if len(dr) > 1 else 0.0
    mean_dr = float(np.mean(dr)) if len(dr) else 0.0
    sharpe = round((mean_dr / std_dr) * math.sqrt(252.0), 2) if std_dr > 1e-9 else 0.0
    down = dr[dr < 0]
    down_std = float(np.std(down)) if len(down) > 1 else 0.0
    sortino = round((mean_dr / down_std) * math.sqrt(252.0), 2) if down_std > 1e-9 else 0.0

    wins = [t for t in trades if t["pnl"] > 0]
    losses = [t for t in trades if t["pnl"] <= 0]
    win_rate = round((len(wins) / len(trades)) * 100.0, 1) if trades else 0.0
    gross_win = sum(t["pnl"] for t in wins)
    gross_loss = abs(sum(t["pnl"] for t in losses))
    pf = round(gross_win / max(gross_loss, 1e-6), 2) if gross_loss > 0 else (2.0 if gross_win > 0 else 0.0)

    step = max(1, len(equity_curve) // 90)
    sampled = equity_curve[::step]
    if sampled and sampled[-1] != equity_curve[-1]:
        sampled.append(equity_curve[-1])

    return {
        "symbol": dsl.symbol or f"UNIVERSE:{dsl.universe}",
        "currency": "₹" if dsl.universe == "IN" else "$",
        "strategy": dsl.name,
        "period": f"{dsl.lookback_years}y",
        "stocks_scanned": int(panel["symbol"].nunique()),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "initial_capital": initial_capital,
        "final_equity": round(final_eq, 2),
        "total_return_pct": total_ret,
        "benchmark_return_pct": bh_ret,
        "alpha_vs_bh_pct": round(total_ret - bh_ret, 2),
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "max_drawdown_pct": max_dd,
        "win_rate_pct": win_rate,
        "profit_factor": pf,
        "total_trades": len(trades),
        "costs_bps_roundtrip": round((dsl.brokerage_bps + dsl.slippage_bps) * 2.0, 1),
        "equity_curve": sampled,
        "trades": trades[-30:][::-1],
        "generated_at": datetime.now(UTC).isoformat(),
    }


async def run_dsl_lakehouse_backtest(dsl: StrategyDSL) -> dict[str, Any]:
    return await asyncio.to_thread(_run_dsl_sync, dsl)

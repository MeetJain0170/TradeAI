"""Phase 4: Zero-Key Indian (NSE) & US Market Depth & Institutional Flow Signals."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def compute_market_depth_signals(df: pd.DataFrame, symbol: str) -> dict[str, Any]:
    """Compute volume surge, accumulation/distribution proxy, and 52W positioning."""
    if df is None or df.empty or len(df) < 25:
        return {"symbol": symbol.upper(), "available": False}

    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    vol = df["Volume"].astype(float)

    adv20 = float(vol.tail(20).mean())
    latest_vol = float(vol.iloc[-1])
    vol_surge = round(latest_vol / max(adv20, 1.0), 2)

    # Close Location Value (CLV) weighted by volume over last 10 sessions -> institutional accumulation proxy
    hl = (high - low).replace(0.0, np.nan)
    clv = (((close - low) - (high - close)) / hl).fillna(0.0)
    cmf10 = float((clv.tail(10) * vol.tail(10)).sum() / max(float(vol.tail(10).sum()), 1.0))

    hi_52w = float(high.tail(252).max())
    lo_52w = float(low.tail(252).min())
    last_px = float(close.iloc[-1])
    pct_from_high = round(((last_px / max(hi_52w, 1e-9)) - 1.0) * 100.0, 2)
    range_pos = round(((last_px - lo_52w) / max(hi_52w - lo_52w, 1e-9)) * 100.0, 1)

    if cmf10 >= 0.12 and vol_surge >= 1.15:
        flow_bias = "ACCUMULATION"
    elif cmf10 <= -0.12 and vol_surge >= 1.15:
        flow_bias = "DISTRIBUTION"
    else:
        flow_bias = "NEUTRAL"

    return {
        "symbol": symbol.upper(),
        "available": True,
        "market": "IN" if symbol.upper().endswith((".NS", ".BO")) else "US",
        "adv20_shares": int(adv20),
        "volume_surge_x": vol_surge,
        "chaikin_money_flow_10d": round(cmf10, 3),
        "flow_bias": flow_bias,
        "pct_from_52w_high": pct_from_high,
        "range_52w_position_pct": range_pos,
    }

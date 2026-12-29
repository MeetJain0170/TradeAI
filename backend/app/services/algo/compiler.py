"""Plain-English Prompt to Visual Strategy Block Tree (AlgoStrategyAST) Compiler."""

from __future__ import annotations

import re
from typing import Any

from app.services.algo.schema import (
    AlgoStrategyAST,
    AllocationBlock,
    ConditionBlock,
    ExecutionPolicyBlock,
    ExitRiskBlock,
    RegimeGateBlock,
    TimeframeBlock,
    UniverseBlock,
)

_NSE_SECTOR_PRESETS: dict[str, list[str]] = {
    "defense": ["BEL.NS", "HAL.NS", "MAZDOCK.NS", "BDL.NS"],
    "defence": ["BEL.NS", "HAL.NS", "MAZDOCK.NS", "BDL.NS"],
    "bank": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS"],
    "it": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS"],
    "tech": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "PERSISTENT.NS"],
    "pharma": ["SUNPHARMA.NS", "CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS"],
    "auto": ["TATAMOTORS.NS", "M&M.NS", "MARUTI.NS", "BAJAJ-AUTO.NS"],
    "energy": ["RELIANCE.NS", "ONGC.NS", "NTPC.NS", "POWERGRID.NS"],
    "metal": ["TATASTEEL.NS", "HINDALCO.NS", "JSWSTEEL.NS", "VEDL.NS"],
}

_US_SECTOR_PRESETS: dict[str, list[str]] = {
    "chip": ["NVDA", "AMD", "AVGO", "MU"],
    "semiconductor": ["NVDA", "AMD", "AVGO", "QCOM"],
    "ai": ["NVDA", "MSFT", "GOOGL", "META", "AMZN"],
    "tech": ["AAPL", "MSFT", "NVDA", "META", "AMZN"],
    "bank": ["JPM", "BAC", "GS", "MS"],
    "pharma": ["LLY", "JNJ", "UNH", "ABBV"],
}

_KNOWN_US = {"NVDA", "AAPL", "MSFT", "AMZN", "META", "GOOGL", "GOOG", "TSLA", "AVGO", "AMD", "JPM", "LLY", "NFLX", "PLTR"}
_STOP_WORDS = {
    "BUY", "SELL", "STOP", "LOSS", "TAKE", "PROFIT", "TARGET", "VWAP", "TWAP", "LIMIT",
    "SMART", "INSTANT", "NSE", "BSE", "INDIA", "INDIAN", "US", "USA", "RSI", "EMA", "SMA",
    "MACD", "ADX", "ATR", "VIX", "MIN", "HRS", "HR", "DAY", "DAYS", "BAR", "BARS", "ALL",
    "ANY", "AND", "OR", "IF", "THEN", "WITH", "FROM", "INTO", "OVER", "BELOW", "ABOVE",
    "UNDER", "HIGH", "LOW", "DIP", "DIPS", "HOLD", "EVERY", "SLICE", "SLICES", "BOT",
    "USE", "USING", "WHEN", "ONLY", "BULL", "BULLISH", "BEAR", "BEARISH", "RANGE", "TREND",
    "TRENDING", "VOL", "VOLUME", "PCT", "PERCENT", "DAILY", "INTRADAY", "WEEK", "MONTH",
}


def compile_prompt_to_ast(
    prompt: str,
    *,
    default_symbols: list[str] | None = None,
    default_market: str = "IN",
) -> dict[str, Any]:
    """Deterministically compile plain English into a validated visual AlgoStrategyAST (<5ms)."""
    raw = (prompt or "").strip()
    low = raw.lower()

    # 1. Detect market scope
    has_us_hint = bool(re.search(r"\b(us|usa|nasdaq|nyse|s&p|sp500|america|wall street)\b", low))
    has_in_hint = bool(re.search(r"\b(nse|bse|india|indian|nifty|sensex|inr|rupee)\b", low))
    market: str = "US" if (has_us_hint and not has_in_hint) else ("IN" if has_in_hint else default_market.upper())
    if market not in ("IN", "US", "MIXED"):
        market = "IN"

    # 2. Extract explicit ticker symbols (.NS/.BO or uppercase tickers)
    explicit_syms: list[str] = []
    for m in re.findall(r"\b([A-Z][A-Z0-9&\-]{1,14}\.(?:NS|BO))\b", raw.upper()):
        if m not in explicit_syms:
            explicit_syms.append(m)
    for tok in re.findall(r"\b([A-Z]{2,6})\b", raw):
        if tok in _STOP_WORDS:
            continue
        if tok in _KNOWN_US and tok not in explicit_syms:
            explicit_syms.append(tok)

    if explicit_syms:
        symbols = explicit_syms[:12]
        uni_label = "Selected Tickers"
        if any(s.endswith((".NS", ".BO")) for s in symbols) and any(not s.endswith((".NS", ".BO")) for s in symbols):
            market = "MIXED"
        elif all(not s.endswith((".NS", ".BO")) for s in symbols):
            market = "US"
        else:
            market = "IN"
    else:
        preset_map = _US_SECTOR_PRESETS if market == "US" else _NSE_SECTOR_PRESETS
        matched_syms: list[str] | None = None
        matched_label = "Custom Basket"
        for key, syms in preset_map.items():
            if re.search(rf"\b{key}", low):
                matched_syms = syms
                matched_label = f"{market} {key.title()} Leaders"
                break
        if matched_syms:
            symbols = matched_syms
            uni_label = matched_label
        elif default_symbols:
            symbols = [s.strip().upper() for s in default_symbols if s.strip()][:8]
            uni_label = "Watchlist Basket"
        elif market == "US":
            symbols = ["NVDA", "MSFT", "AAPL", "AVGO", "META"]
            uni_label = "US Tech Leaders"
        else:
            symbols = ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "BEL.NS"]
            uni_label = "NSE Blue-Chip Leaders"

    # 3. Detect timeframe
    interval = "1d"
    if re.search(r"\b1\s*(m|min|minute)\b", low):
        interval = "1m"
    elif re.search(r"\b5\s*(m|min|minute)\b", low):
        interval = "5m"
    elif re.search(r"\b15\s*(m|min|minute)\b", low):
        interval = "15m"
    elif re.search(r"\b(1\s*h|60\s*m|hour|hourly)\b", low):
        interval = "1h"
    elif re.search(r"\bintraday\b", low):
        interval = "15m"

    # 4. Extract conditions
    conditions: list[ConditionBlock] = []
    cid = 1

    rsi_m = re.search(r"rsi\s*(?:is|dips|drops|below|under|less than|<|<=)?\s*(\d{1,2})", low)
    if rsi_m:
        val = max(10.0, min(85.0, float(rsi_m.group(1))))
        op = ">" if re.search(r"rsi\s*(?:is|above|over|greater than|>|>=)", low) else "<"
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="RSI_14", operator=op, value=val))
        cid += 1
    elif re.search(r"\b(dip|dips|oversold|pullback)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="RSI_14", operator="<", value=40.0))
        cid += 1

    if re.search(r"\b(breakout|20[-\s]?day high|new high|donchian|turtle)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="BREAKOUT_20", operator="BULLISH", value=None, lookback=20))
        cid += 1

    if re.search(r"\b(mean\s*reversion|bollinger|rebound|snap\s*back|range)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="MEAN_REVERSION", operator="BULLISH", value=None))
        cid += 1

    if re.search(r"\b(supertrend|super\s*trend)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="SUPERTREND", operator="BULLISH", value=None))
        cid += 1

    if re.search(r"\b(macd)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="MACD_CROSS", operator="BULLISH", value=None))
        cid += 1

    if re.search(r"\b(ema|golden\s*cross|crossover|moving average cross)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="EMA_CROSS", operator="BULLISH", value=None))
        cid += 1
    elif re.search(r"\b(uptrend|bullish trend|above\s*200|above\s*50|strong\s*trend|trend)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="SMA_TREND", operator="BULLISH", value=None))
        cid += 1

    vol_m = re.search(r"volume\s*(?:>|above|over|greater than)?\s*(\d+(?:\.\d+)?)\s*x", low)
    if vol_m:
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="VOLUME_RATIO", operator=">", value=max(0.8, min(5.0, float(vol_m.group(1))))))
        cid += 1
    elif re.search(r"\b(heavy volume|high volume|volume surge)\b", low):
        conditions.append(ConditionBlock(id=f"c{cid}", indicator="VOLUME_RATIO", operator=">", value=1.3))
        cid += 1

    if not conditions:
        conditions = [
            ConditionBlock(id="c1", indicator="EMA_CROSS", operator="BULLISH", value=None),
            ConditionBlock(id="c2", indicator="RSI_14", operator="<", value=55.0),
        ]

    # 5. Extract exits & risk (support both "stop loss 3%" and "3% stop loss")
    sl_m = re.search(
        r"(?:stop[\s-]*loss|stop|sl)\s*(?:at|of|is)?\s*(\d+(?:\.\d+)?)\s*%|(\d+(?:\.\d+)?)\s*%\s*(?:stop[\s-]*loss|stop|sl)\b",
        low,
    )
    tp_m = re.search(
        r"(?:take[\s-]*profit|target|profit|tp)\s*(?:at|of|is)?\s*(\d+(?:\.\d+)?)\s*%|(\d+(?:\.\d+)?)\s*%\s*(?:take[\s-]*profit|target|profit|tp)\b",
        low,
    )
    tr_m = re.search(
        r"trail(?:ing)?(?:\s*stop)?\s*(?:at|of|is)?\s*(\d+(?:\.\d+)?)\s*%|(\d+(?:\.\d+)?)\s*%\s*trail(?:ing)?(?:\s*stop)?\b",
        low,
    )
    dl_m = re.search(
        r"daily\s*(?:max\s*)?loss\s*(?:limit|cap|at|of)?\s*(\d+(?:\.\d+)?)\s*%|(\d+(?:\.\d+)?)\s*%\s*daily\s*(?:max\s*)?loss\b",
        low,
    )
    hold_m = re.search(r"hold\s*(?:for\s*)?(\d{1,3})\s*(?:day|days|bar|bars)", low)

    def _pick_num(m: re.Match[str] | None) -> float | None:
        if not m:
            return None
        val = m.group(1) or m.group(2)
        return float(val) if val is not None else None

    stop_loss_pct = _pick_num(sl_m) or (1.5 if interval in ("1m", "5m", "15m") else 3.5)
    take_profit_pct = _pick_num(tp_m) or round(stop_loss_pct * 2.2, 1)
    trailing_stop_pct = _pick_num(tr_m) or round(max(1.0, stop_loss_pct * 0.7), 1)
    daily_max_loss_pct = _pick_num(dl_m) or 3.0
    max_hold_bars = int(hold_m.group(1)) if hold_m else (20 if interval in ("1m", "5m", "15m") else 35)

    # 6. Extract execution algorithm & slices
    exec_algo = "VWAP"
    if re.search(r"\btwap\b", low):
        exec_algo = "TWAP"
    elif re.search(r"\b(smart\s*limit|limit\s*order|passive)\b", low):
        exec_algo = "SMART_LIMIT"
    elif re.search(r"\b(instant|market\s*order|single\s*order)\b", low):
        exec_algo = "INSTANT"
    elif re.search(r"\bvwap\b", low):
        exec_algo = "VWAP"

    slice_m = re.search(r"(\d{1,2})[-\s]*(?:child\s*)?slice", low)
    slices = 1 if exec_algo == "INSTANT" else (max(2, min(16, int(slice_m.group(1)))) if slice_m else 4)

    # 7. Regime gate & allocation
    allowed_regimes: list[str] = []
    if re.search(r"\b(range|sideways|mean\s*reversion|oversold|dip)\b", low):
        allowed_regimes.append("RANGE")
    if re.search(r"\b(trend|uptrend|bull|momentum|ema|supertrend)\b", low):
        allowed_regimes.append("TRENDING_UP")
    if re.search(r"\b(breakout|squeeze|coil)\b", low):
        allowed_regimes.append("BREAKOUT_COIL")
    if not allowed_regimes:
        allowed_regimes = ["TRENDING_UP", "RANGE", "BREAKOUT_COIL"]

    alloc_method = "EQUAL_WEIGHT"
    if re.search(r"\b(risk\s*parity|hrp)\b", low):
        alloc_method = "RISK_PARITY"
    elif re.search(r"\b(vol|volatility|carver|balanced)\b", low):
        alloc_method = "INVERSE_VOLATILITY"

    short_title = raw[:52].strip(" .,:;")
    bot_name = short_title.title() if len(short_title) >= 4 else f"{uni_label} ({exec_algo})"

    ast = AlgoStrategyAST(
        name=bot_name,
        description=raw[:300] or "Compiled from natural language prompt.",
        universe=UniverseBlock(label=uni_label, market=market, symbols=symbols),  # type: ignore[arg-type]
        timeframe=TimeframeBlock(interval=interval, respect_market_hours=True),  # type: ignore[arg-type]
        logic="ANY" if re.search(r"\b(either|any of)\b", low) else "ALL",
        conditions=conditions[:6],
        regime_gate=RegimeGateBlock(enabled=True, allowed_regimes=allowed_regimes, max_vix=25.0),  # type: ignore[arg-type]
        allocation=AllocationBlock(method=alloc_method, max_positions=min(5, len(symbols)), max_single_stock_pct=35.0, rebalance_bars=2),  # type: ignore[arg-type]
        exit_risk=ExitRiskBlock(
            stop_loss_pct=max(0.5, min(25.0, stop_loss_pct)),
            take_profit_pct=max(0.8, min(60.0, take_profit_pct)),
            trailing_stop_pct=max(0.4, min(20.0, trailing_stop_pct)),
            max_hold_bars=max(4, min(300, max_hold_bars)),
            daily_max_loss_pct=max(0.5, min(12.0, daily_max_loss_pct)),
        ),
        execution=ExecutionPolicyBlock(
            algo=exec_algo,  # type: ignore[arg-type]
            slices=slices,
            slice_interval_bars=1,
            limit_offset_bps=4.0 if exec_algo == "SMART_LIMIT" else 2.5,
        ),
    )
    return {
        "ast": ast.model_dump(),
        "compiler": "deterministic_block_compiler",
        "white_box_rules": ast.white_box_rules(),
    }

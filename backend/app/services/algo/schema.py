"""Unified Strategy Block Tree AST, Validation & Prebuilt Institutional Templates."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Timeframe = Literal["1m", "5m", "15m", "1h", "1d"]
IndicatorKind = Literal[
    "RSI_14",
    "EMA_CROSS",
    "SMA_TREND",
    "BREAKOUT_20",
    "MEAN_REVERSION",
    "SUPERTREND",
    "MACD_CROSS",
    "VOLUME_RATIO",
    "PRICE_VS_SMA",
]
ConditionOperator = Literal["<", "<=", ">", ">=", "BULLISH", "BEARISH"]
ExecutionAlgo = Literal["INSTANT", "TWAP", "VWAP", "SMART_LIMIT"]
AllocationMethod = Literal["EQUAL_WEIGHT", "INVERSE_VOLATILITY", "RISK_PARITY"]
MarketScope = Literal["IN", "US", "MIXED"]


class UniverseBlock(BaseModel):
    label: str = Field(default="Custom Basket", max_length=64)
    market: MarketScope = "IN"
    symbols: list[str] = Field(min_length=1, max_length=40)


class TimeframeBlock(BaseModel):
    interval: Timeframe = "15m"
    respect_market_hours: bool = True


class ConditionBlock(BaseModel):
    id: str = Field(default="cond_1", max_length=32)
    indicator: IndicatorKind = "RSI_14"
    operator: ConditionOperator = "<"
    value: float | None = Field(default=38.0)
    lookback: int = Field(default=20, ge=2, le=250)


class RegimeGateBlock(BaseModel):
    enabled: bool = True
    allowed_regimes: list[Literal["TRENDING_UP", "RANGE", "BREAKOUT_COIL"]] = Field(
        default_factory=lambda: ["TRENDING_UP", "RANGE", "BREAKOUT_COIL"]
    )
    max_vix: float = Field(default=26.0, ge=8.0, le=80.0)


class AllocationBlock(BaseModel):
    method: AllocationMethod = "INVERSE_VOLATILITY"
    max_positions: int = Field(default=5, ge=1, le=20)
    max_single_stock_pct: float = Field(default=30.0, ge=5.0, le=100.0)
    rebalance_bars: int = Field(default=4, ge=1, le=120)


class ExitRiskBlock(BaseModel):
    stop_loss_pct: float = Field(default=2.5, ge=0.3, le=30.0)
    take_profit_pct: float = Field(default=6.0, ge=0.5, le=80.0)
    trailing_stop_pct: float | None = Field(default=2.0, ge=0.3, le=25.0)
    max_hold_bars: int = Field(default=40, ge=2, le=500)
    daily_max_loss_pct: float = Field(default=3.0, ge=0.5, le=15.0)


class ExecutionPolicyBlock(BaseModel):
    algo: ExecutionAlgo = "VWAP"
    slices: int = Field(default=4, ge=1, le=20)
    slice_interval_bars: int = Field(default=1, ge=1, le=10)
    limit_offset_bps: float = Field(default=4.0, ge=0.0, le=40.0)


class AlgoStrategyAST(BaseModel):
    """Composable zero-exec Strategy Block Tree shared identically by Backtest and Live Loop."""

    name: str = Field(default="Custom Algo Bot", min_length=2, max_length=80)
    description: str = Field(default="", max_length=320)
    universe: UniverseBlock
    timeframe: TimeframeBlock = Field(default_factory=TimeframeBlock)
    logic: Literal["ALL", "ANY"] = "ALL"
    conditions: list[ConditionBlock] = Field(min_length=1, max_length=6)
    regime_gate: RegimeGateBlock = Field(default_factory=RegimeGateBlock)
    allocation: AllocationBlock = Field(default_factory=AllocationBlock)
    exit_risk: ExitRiskBlock = Field(default_factory=ExitRiskBlock)
    execution: ExecutionPolicyBlock = Field(default_factory=ExecutionPolicyBlock)

    def white_box_rules(self) -> list[str]:
        """Return plain-English SEBI White-Box auditable rule explanation."""
        rules: list[str] = [
            f"Universe ({self.universe.market}): {', '.join(self.universe.symbols[:8])}"
            + (f" (+{len(self.universe.symbols) - 8} more)" if len(self.universe.symbols) > 8 else ""),
            f"Cadence: Evaluates every {self.timeframe.interval} bar"
            + (" during exchange hours only." if self.timeframe.respect_market_hours else "."),
        ]
        join_word = "AND" if self.logic == "ALL" else "OR"
        cond_texts = [describe_condition(c) for c in self.conditions]
        rules.append(f"Entry ({join_word}): " + f" {join_word} ".join(cond_texts))
        if self.regime_gate.enabled:
            reg_str = ", ".join(r.replace("_", " ").title() for r in self.regime_gate.allowed_regimes)
            rules.append(f"Regime Gate: Trades only in {reg_str} (max VIX {self.regime_gate.max_vix:.0f}).")
        rules.append(
            f"Sizing: {self.allocation.method.replace('_', ' ').title()}, "
            f"max {self.allocation.max_positions} positions, cap {self.allocation.max_single_stock_pct:.0f}% per stock."
        )
        trail_txt = f", trailing {self.exit_risk.trailing_stop_pct:.1f}%" if self.exit_risk.trailing_stop_pct else ""
        rules.append(
            f"Exits & Safety: Stop -{self.exit_risk.stop_loss_pct:.1f}%, Target +{self.exit_risk.take_profit_pct:.1f}%"
            f"{trail_txt}, Max Hold {self.exit_risk.max_hold_bars} bars, Daily Pause -{self.exit_risk.daily_max_loss_pct:.1f}%."
        )
        if self.execution.algo == "INSTANT":
            rules.append("Execution: Single instant order.")
        elif self.execution.algo == "SMART_LIMIT":
            rules.append(
                f"Execution: Smart Limit ({self.execution.slices} slices, {self.execution.limit_offset_bps:.1f} bps passive offset)."
            )
        else:
            rules.append(
                f"Execution: {self.execution.algo} split into {self.execution.slices} child slices "
                f"spaced every {self.execution.slice_interval_bars} bar(s)."
            )
        return rules


def describe_condition(c: ConditionBlock) -> str:
    ind_labels: dict[str, str] = {
        "RSI_14": "RSI (14)",
        "EMA_CROSS": "EMA 20 vs EMA 50",
        "SMA_TREND": "Price vs SMA 50 & SMA 200",
        "BREAKOUT_20": f"{c.lookback}-Bar High Breakout",
        "MEAN_REVERSION": "Bollinger Lower Band Reversion",
        "SUPERTREND": "SuperTrend (10,3)",
        "MACD_CROSS": "MACD Line vs Signal",
        "VOLUME_RATIO": "Volume vs 20-Bar Average",
        "PRICE_VS_SMA": f"Price vs SMA {c.lookback}",
    }
    label = ind_labels.get(c.indicator, c.indicator)
    if c.operator in ("BULLISH", "BEARISH"):
        return f"{label} is {c.operator.title()}"
    val = "" if c.value is None else f"{c.value:g}"
    return f"{label} {c.operator} {val}".strip()


PREBUILT_BOT_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "nse_dip_vwap",
        "tag": "India · Intraday",
        "badge": "Recommended",
        "ast": AlgoStrategyAST(
            name="NSE Quality Dip Buyer (VWAP)",
            description="Buys oversold pullbacks inside healthy uptrends across liquid NSE leaders using 4-slice VWAP execution.",
            universe=UniverseBlock(
                label="NSE Large Caps",
                market="IN",
                symbols=["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "BEL.NS"],
            ),
            timeframe=TimeframeBlock(interval="1d", respect_market_hours=True),
            logic="ALL",
            conditions=[
                ConditionBlock(id="c1", indicator="RSI_14", operator="<", value=42.0),
                ConditionBlock(id="c2", indicator="SMA_TREND", operator="BULLISH", value=None),
            ],
            regime_gate=RegimeGateBlock(enabled=True, allowed_regimes=["TRENDING_UP", "RANGE"], max_vix=24.0),
            allocation=AllocationBlock(method="INVERSE_VOLATILITY", max_positions=4, max_single_stock_pct=30.0, rebalance_bars=2),
            exit_risk=ExitRiskBlock(stop_loss_pct=3.5, take_profit_pct=8.0, trailing_stop_pct=2.5, max_hold_bars=30, daily_max_loss_pct=3.0),
            execution=ExecutionPolicyBlock(algo="VWAP", slices=4, slice_interval_bars=1, limit_offset_bps=3.0),
        ).model_dump(),
    },
    {
        "id": "nse_momentum_twap",
        "tag": "India · Swing",
        "badge": "Trend Rider",
        "ast": AlgoStrategyAST(
            name="NSE Momentum Breakout (TWAP)",
            description="Rides clean 20-bar breakouts with volume confirmation and slices entries evenly via TWAP to trim impact.",
            universe=UniverseBlock(
                label="NSE Momentum Basket",
                market="IN",
                symbols=["BEL.NS", "HAL.NS", "SBIN.NS", "LT.NS", "SUNPHARMA.NS", "TRENT.NS"],
            ),
            timeframe=TimeframeBlock(interval="1d", respect_market_hours=True),
            logic="ALL",
            conditions=[
                ConditionBlock(id="c1", indicator="EMA_CROSS", operator="BULLISH", value=None),
                ConditionBlock(id="c2", indicator="SUPERTREND", operator="BULLISH", value=None),
                ConditionBlock(id="c3", indicator="VOLUME_RATIO", operator=">", value=1.15),
            ],
            regime_gate=RegimeGateBlock(enabled=True, allowed_regimes=["TRENDING_UP", "BREAKOUT_COIL"], max_vix=22.0),
            allocation=AllocationBlock(method="EQUAL_WEIGHT", max_positions=4, max_single_stock_pct=30.0, rebalance_bars=3),
            exit_risk=ExitRiskBlock(stop_loss_pct=4.0, take_profit_pct=11.0, trailing_stop_pct=3.0, max_hold_bars=35, daily_max_loss_pct=3.5),
            execution=ExecutionPolicyBlock(algo="TWAP", slices=5, slice_interval_bars=1, limit_offset_bps=3.0),
        ).model_dump(),
    },
    {
        "id": "us_ai_smart_limit",
        "tag": "US · Multi-Horizon",
        "badge": "Low Slippage",
        "ast": AlgoStrategyAST(
            name="US AI Tech Trend (Smart Limit)",
            description="Tracks momentum leaders in US tech and semiconductors using passive mid-quote Smart Limit slicing.",
            universe=UniverseBlock(
                label="US AI Leaders",
                market="US",
                symbols=["NVDA", "MSFT", "AAPL", "AVGO", "META", "AMZN"],
            ),
            timeframe=TimeframeBlock(interval="1d", respect_market_hours=True),
            logic="ALL",
            conditions=[
                ConditionBlock(id="c1", indicator="EMA_CROSS", operator="BULLISH", value=None),
                ConditionBlock(id="c2", indicator="RSI_14", operator="<", value=68.0),
            ],
            regime_gate=RegimeGateBlock(enabled=True, allowed_regimes=["TRENDING_UP", "BREAKOUT_COIL"], max_vix=26.0),
            allocation=AllocationBlock(method="INVERSE_VOLATILITY", max_positions=4, max_single_stock_pct=30.0, rebalance_bars=3),
            exit_risk=ExitRiskBlock(stop_loss_pct=4.5, take_profit_pct=12.0, trailing_stop_pct=3.5, max_hold_bars=40, daily_max_loss_pct=3.5),
            execution=ExecutionPolicyBlock(algo="SMART_LIMIT", slices=4, slice_interval_bars=1, limit_offset_bps=5.0),
        ).model_dump(),
    },
    {
        "id": "intraday_range_harvester",
        "tag": "Intraday · 15m",
        "badge": "Fast Loop",
        "ast": AlgoStrategyAST(
            name="15m Mean-Reversion Harvester (VWAP)",
            description="Trades intraday Bollinger mean-reversion swings on 15-minute bars with tight risk stops and VWAP slicing.",
            universe=UniverseBlock(
                label="Liquid Intraday Pair",
                market="IN",
                symbols=["RELIANCE.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS"],
            ),
            timeframe=TimeframeBlock(interval="15m", respect_market_hours=True),
            logic="ALL",
            conditions=[
                ConditionBlock(id="c1", indicator="MEAN_REVERSION", operator="BULLISH", value=None),
                ConditionBlock(id="c2", indicator="RSI_14", operator="<", value=40.0),
            ],
            regime_gate=RegimeGateBlock(enabled=True, allowed_regimes=["RANGE"], max_vix=24.0),
            allocation=AllocationBlock(method="RISK_PARITY", max_positions=3, max_single_stock_pct=35.0, rebalance_bars=2),
            exit_risk=ExitRiskBlock(stop_loss_pct=1.5, take_profit_pct=3.0, trailing_stop_pct=1.0, max_hold_bars=16, daily_max_loss_pct=2.0),
            execution=ExecutionPolicyBlock(algo="VWAP", slices=3, slice_interval_bars=1, limit_offset_bps=3.0),
        ).model_dump(),
    },
]

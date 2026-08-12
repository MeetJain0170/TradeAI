"""Technical indicator calculations for TraderAI.

All calculations operate on real OHLCV data supplied by the market-data
pipeline. No prices or market values are fabricated here.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from ta.momentum import (
    ROCIndicator,
    RSIIndicator,
    StochasticOscillator,
    WilliamsRIndicator,
)
from ta.trend import (
    ADXIndicator,
    CCIIndicator,
    EMAIndicator,
    MACD,
    SMAIndicator,
)
from ta.volatility import AverageTrueRange, BollingerBands
from ta.volume import (
    MFIIndicator,
    OnBalanceVolumeIndicator,
)


def build_dataframe(
    bars: list[Any],
) -> pd.DataFrame:
    """Convert OHLCV schema objects into a pandas DataFrame."""

    if not bars:
        return pd.DataFrame(
            columns=[
                "timestamp",
                "open",
                "high",
                "low",
                "close",
                "volume",
            ]
        )

    rows = []

    for bar in bars:
        rows.append(
            {
                "timestamp": bar.timestamp,
                "open": float(bar.open),
                "high": float(bar.high),
                "low": float(bar.low),
                "close": float(bar.close),
                "volume": int(bar.volume),
            }
        )

    df = pd.DataFrame(rows)

    df = df.sort_values("timestamp").reset_index(drop=True)

    return df

def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate technical indicators safely for available history.

    Indicators that require more historical observations than are available
    are left as NaN instead of causing the API request to fail.
    """

    if df.empty:
        return df

    n = len(df)

    # ---------------------------------------------------------
    # TREND
    # ---------------------------------------------------------

    if n >= 20:
        df["SMA20"] = SMAIndicator(
            close=df["close"],
            window=20,
        ).sma_indicator()

        df["EMA20"] = EMAIndicator(
            close=df["close"],
            window=20,
        ).ema_indicator()

    else:
        df["SMA20"] = float("nan")
        df["EMA20"] = float("nan")

    if n >= 50:
        df["SMA50"] = SMAIndicator(
            close=df["close"],
            window=50,
        ).sma_indicator()

        df["EMA50"] = EMAIndicator(
            close=df["close"],
            window=50,
        ).ema_indicator()

    else:
        df["SMA50"] = float("nan")
        df["EMA50"] = float("nan")

    if n >= 200:
        df["SMA200"] = SMAIndicator(
            close=df["close"],
            window=200,
        ).sma_indicator()

        df["EMA200"] = EMAIndicator(
            close=df["close"],
            window=200,
        ).ema_indicator()

    else:
        df["SMA200"] = float("nan")
        df["EMA200"] = float("nan")

    # EMA9 only needs a short amount of history.
    if n >= 9:
        df["EMA9"] = EMAIndicator(
            close=df["close"],
            window=9,
        ).ema_indicator()
    else:
        df["EMA9"] = float("nan")

    # ---------------------------------------------------------
    # MOMENTUM
    # ---------------------------------------------------------

    if n >= 14:
        df["RSI14"] = RSIIndicator(
            close=df["close"],
            window=14,
        ).rsi()

        stochastic = StochasticOscillator(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            window=14,
            smooth_window=3,
        )

        df["STOCH_K"] = stochastic.stoch()
        df["STOCH_D"] = stochastic.stoch_signal()

        df["WILLIAMS_R"] = WilliamsRIndicator(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            lbp=14,
        ).williams_r()

    else:
        df["RSI14"] = float("nan")
        df["STOCH_K"] = float("nan")
        df["STOCH_D"] = float("nan")
        df["WILLIAMS_R"] = float("nan")

    if n >= 13:
        df["ROC"] = ROCIndicator(
            close=df["close"],
            window=12,
        ).roc()
    else:
        df["ROC"] = float("nan")

    # ---------------------------------------------------------
    # CCI
    # ---------------------------------------------------------

    # CCI is optional for now. Keep the column available so the
    # frontend can consume it when implemented.
    if n >= 20:
        from ta.trend import CCIIndicator

        df["CCI20"] = CCIIndicator(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            window=20,
        ).cci()
    else:
        df["CCI20"] = float("nan")

    # ---------------------------------------------------------
    # MACD
    # ---------------------------------------------------------

    # MACD uses 26-period slow EMA + 9-period signal.
    # Give it enough history before calculating.
    if n >= 35:
        macd = MACD(
            close=df["close"],
            window_fast=12,
            window_slow=26,
            window_sign=9,
        )

        df["MACD"] = macd.macd()
        df["MACD_SIGNAL"] = macd.macd_signal()
        df["MACD_HISTOGRAM"] = macd.macd_diff()

    else:
        df["MACD"] = float("nan")
        df["MACD_SIGNAL"] = float("nan")
        df["MACD_HISTOGRAM"] = float("nan")

    # ---------------------------------------------------------
    # VOLATILITY
    # ---------------------------------------------------------

    if n >= 14:
        atr = AverageTrueRange(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            window=14,
        )

        df["ATR14"] = atr.average_true_range()

    else:
        df["ATR14"] = float("nan")

    if n >= 20:
        bollinger = BollingerBands(
            close=df["close"],
            window=20,
            window_dev=2,
        )

        df["BB_MIDDLE"] = bollinger.bollinger_mavg()
        df["BB_UPPER"] = bollinger.bollinger_hband()
        df["BB_LOWER"] = bollinger.bollinger_lband()
        df["BB_WIDTH"] = bollinger.bollinger_wband()
        df["BB_PERCENT"] = bollinger.bollinger_pband()

    else:
        df["BB_MIDDLE"] = float("nan")
        df["BB_UPPER"] = float("nan")
        df["BB_LOWER"] = float("nan")
        df["BB_WIDTH"] = float("nan")
        df["BB_PERCENT"] = float("nan")

    # ---------------------------------------------------------
    # ADX / TREND STRENGTH
    # ---------------------------------------------------------

    # ADX is more demanding than RSI/ATR.
    # 30 observations gives the ta implementation enough room.
    if n >= 30:
        adx = ADXIndicator(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            window=14,
        )

        df["ADX14"] = adx.adx()
        df["ADX_POSITIVE"] = adx.adx_pos()
        df["ADX_NEGATIVE"] = adx.adx_neg()

    else:
        df["ADX14"] = float("nan")
        df["ADX_POSITIVE"] = float("nan")
        df["ADX_NEGATIVE"] = float("nan")

    # ---------------------------------------------------------
    # VOLUME
    # ---------------------------------------------------------

    # OBV works with the available data.
    df["OBV"] = OnBalanceVolumeIndicator(
        close=df["close"],
        volume=df["volume"],
    ).on_balance_volume()

    if n >= 14:
        df["MFI14"] = MFIIndicator(
            high=df["high"],
            low=df["low"],
            close=df["close"],
            volume=df["volume"],
            window=14,
        ).money_flow_index()
    else:
        df["MFI14"] = float("nan")

    if n >= 20:
        df["VOLUME_SMA20"] = SMAIndicator(
            close=df["volume"],
            window=20,
        ).sma_indicator()
    else:
        df["VOLUME_SMA20"] = float("nan")

    # ---------------------------------------------------------
    # VWAP
    # ---------------------------------------------------------

    # Cumulative VWAP can be calculated from the available history.
    typical_price = (
        df["high"] +
        df["low"] +
        df["close"]
    ) / 3.0

    cumulative_volume = df["volume"].cumsum()

    cumulative_value = (
        typical_price * df["volume"]
    ).cumsum()

    df["VWAP"] = (
        cumulative_value /
        cumulative_volume.replace(0, float("nan"))
    )

    # ---------------------------------------------------------
    # RETURNS / PRICE FEATURES
    # ---------------------------------------------------------

    df["RETURN_1"] = df["close"].pct_change()

    if n >= 6:
        df["RETURN_5"] = df["close"].pct_change(5)
    else:
        df["RETURN_5"] = float("nan")

    if n >= 21:
        df["RETURN_20"] = df["close"].pct_change(20)
    else:
        df["RETURN_20"] = float("nan")

    df["HIGH_LOW_RANGE"] = (
        df["high"] - df["low"]
    )

    df["ATR_PERCENT"] = (
        df["ATR14"] / df["close"]
    ) * 100

    return df
    """Calculate the core TraderAI technical indicator feature set.

    Indicators are calculated only when enough historical data exists.
    Missing values remain NaN and are converted to null by the API layer.
    """

    if df.empty:
        return df

    # ---------------------------------------------------------
    # TREND
    # ---------------------------------------------------------

    df["SMA20"] = SMAIndicator(
        close=df["close"],
        window=20,
    ).sma_indicator()

    df["SMA50"] = SMAIndicator(
        close=df["close"],
        window=50,
    ).sma_indicator()

    df["SMA200"] = SMAIndicator(
        close=df["close"],
        window=200,
    ).sma_indicator()

    df["EMA9"] = EMAIndicator(
        close=df["close"],
        window=9,
    ).ema_indicator()

    df["EMA20"] = EMAIndicator(
        close=df["close"],
        window=20,
    ).ema_indicator()

    df["EMA50"] = EMAIndicator(
        close=df["close"],
        window=50,
    ).ema_indicator()

    df["EMA200"] = EMAIndicator(
        close=df["close"],
        window=200,
    ).ema_indicator()

    # ---------------------------------------------------------
    # MOMENTUM
    # ---------------------------------------------------------

    df["RSI14"] = RSIIndicator(
        close=df["close"],
        window=14,
    ).rsi()

    stochastic = StochasticOscillator(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        window=14,
        smooth_window=3,
    )

    df["STOCH_K"] = stochastic.stoch()
    df["STOCH_D"] = stochastic.stoch_signal()

    df["WILLIAMS_R"] = WilliamsRIndicator(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        lbp=14,
    ).williams_r()

    df["ROC"] = ROCIndicator(
        close=df["close"],
        window=12,
    ).roc()

    # ---------------------------------------------------------
    # CCI
    # ---------------------------------------------------------

    df["CCI20"] = CCIIndicator(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        window=20,
    ).cci()

    # ---------------------------------------------------------
    # MACD
    # ---------------------------------------------------------

    macd = MACD(
        close=df["close"],
        window_fast=12,
        window_slow=26,
        window_sign=9,
    )

    df["MACD"] = macd.macd()
    df["MACD_SIGNAL"] = macd.macd_signal()
    df["MACD_HISTOGRAM"] = macd.macd_diff()

    # ---------------------------------------------------------
    # VOLATILITY
    # ---------------------------------------------------------

    atr = AverageTrueRange(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        window=14,
    )

    df["ATR14"] = atr.average_true_range()

    # ATR is not meaningful during its warm-up period.
    df.loc[:13, "ATR14"] = float("nan")

    bollinger = BollingerBands(
        close=df["close"],
        window=20,
        window_dev=2,
    )

    df["BB_MIDDLE"] = bollinger.bollinger_mavg()
    df["BB_UPPER"] = bollinger.bollinger_hband()
    df["BB_LOWER"] = bollinger.bollinger_lband()
    df["BB_WIDTH"] = bollinger.bollinger_wband()
    df["BB_PERCENT"] = bollinger.bollinger_pband()

    # ---------------------------------------------------------
    # ADX / TREND STRENGTH
    # ---------------------------------------------------------

    # ADX requires sufficient historical candles.
    # For short periods such as 1mo/1d, the returned dataset may
    # be too small for the ta implementation to calculate ADX.
    adx = ADXIndicator(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        window=14,
    )

    df["ADX14"] = adx.adx()
    df["ADX_POSITIVE"] = adx.adx_pos()
    df["ADX_NEGATIVE"] = adx.adx_neg()

    # ADX requires a warm-up period before values are meaningful.
    df.loc[:26, "ADX14"] = float("nan")
    df.loc[:26, "ADX_POSITIVE"] = float("nan")
    df.loc[:26, "ADX_NEGATIVE"] = float("nan")

    # ---------------------------------------------------------
    # VOLUME
    # ---------------------------------------------------------

    df["OBV"] = OnBalanceVolumeIndicator(
        close=df["close"],
        volume=df["volume"],
    ).on_balance_volume()

    df["MFI14"] = MFIIndicator(
        high=df["high"],
        low=df["low"],
        close=df["close"],
        volume=df["volume"],
        window=14,
    ).money_flow_index()

    # ---------------------------------------------------------
    # VWAP
    # ---------------------------------------------------------

    typical_price = (
        df["high"] +
        df["low"] +
        df["close"]
    ) / 3

    cumulative_volume = (
        df["volume"].cumsum()
    )

    cumulative_price_volume = (
        typical_price *
        df["volume"]
    ).cumsum()

    df["VWAP"] = (
        cumulative_price_volume /
        cumulative_volume
    )

    df["VOLUME_SMA20"] = SMAIndicator(
        close=df["volume"],
        window=20,
    ).sma_indicator()

    # ---------------------------------------------------------
    # RETURNS / PRICE FEATURES
    # ---------------------------------------------------------

    df["RETURN_1"] = df["close"].pct_change()

    df["RETURN_5"] = df["close"].pct_change(5)

    df["RETURN_20"] = df["close"].pct_change(20)

    df["HIGH_LOW_RANGE"] = (
        df["high"] - df["low"]
    )

    df["ATR_PERCENT"] = (
        df["ATR14"] / df["close"]
    ) * 100

    return df
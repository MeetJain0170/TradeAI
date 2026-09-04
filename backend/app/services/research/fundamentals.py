from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from app.domain.schemas.research import FundamentalsSnapshot


def _float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class YahooFundamentalsProvider:
    name = "yahoo_finance"

    async def get(self, symbol: str) -> FundamentalsSnapshot:
        return await asyncio.to_thread(self._get_sync, symbol)

    @staticmethod
    def _get_sync(symbol: str) -> FundamentalsSnapshot:
        try:
            from external.yahoo_finance.client import YahooFinanceClient
        except ImportError:
            raise RuntimeError("yfinance is required for fundamentals") from None
        info = YahooFinanceClient().fetch_fundamentals(symbol)
        return FundamentalsSnapshot(
            symbol=symbol, company=info.get("longName") or info.get("shortName"),
            market_cap=_float(info.get("marketCap")), revenue=_float(info.get("totalRevenue")),
            revenue_growth=_float(info.get("revenueGrowth")), ebitda=_float(info.get("ebitda")),
            ebitda_margin=_float(info.get("ebitdaMargins")), net_profit=_float(info.get("netIncomeToCommon")),
            eps=_float(info.get("trailingEps")), pe=_float(info.get("trailingPE")), pb=_float(info.get("priceToBook")),
            roe=_float(info.get("returnOnEquity")), roce=None, debt=_float(info.get("totalDebt")),
            debt_to_equity=_float(info.get("debtToEquity")), cash_flow=_float(info.get("freeCashflow")),
            dividend=_float(info.get("dividendRate")), week_52_high=_float(info.get("fiftyTwoWeekHigh")),
            week_52_low=_float(info.get("fiftyTwoWeekLow")), source="Yahoo Finance", retrieved_at=datetime.now(timezone.utc),
        )


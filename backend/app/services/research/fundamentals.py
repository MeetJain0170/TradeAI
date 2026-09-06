"""Sector-aware fundamental research provider.

The provider deliberately keeps Yahoo/yfinance access isolated here.  It returns
structured facts and deterministic observations; narrative synthesis happens in
the research orchestrator/LLM layer.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from app.domain.schemas.research import FundamentalsSnapshot


def _float(value: object) -> float | None:
    if value is None:
        return None

    if isinstance(value, (int, float)):
        return float(value)

    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None

    return None

def _ratio(value: Any) -> float | None:
    """Normalize a Yahoo ratio that may be represented as percent or decimal."""
    parsed: float | None = _float(value)
    if parsed is None:
        return None
    return parsed / 100.0 if abs(parsed) > 3 else parsed


def _pct_change(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous)


def _first(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def _statement_value(statement: Any, labels: tuple[str, ...]) -> float | None:
    """Read a line item from a yfinance DataFrame without depending on casing."""
    if statement is None:
        return None
    try:
        index_map = {str(index).strip().lower(): index for index in statement.index}
        for label in labels:
            key = index_map.get(label.lower())
            if key is not None:
                row = statement.loc[key]
                for value in row.tolist():
                    parsed = _float(value)
                    if parsed is not None:
                        return parsed
    except Exception:
        return None
    return None


def _statement_series(
    statement: Any, labels: tuple[str, ...], limit: int = 5
) -> list[float]:
    if statement is None:
        return []
    try:
        index_map = {str(index).strip().lower(): index for index in statement.index}
        key = next(
            (
                index_map.get(label.lower())
                for label in labels
                if label.lower() in index_map
            ),
            None,
        )
        if key is None:
            return []
        values: list[float] = []
        for value in statement.loc[key].tolist()[:limit]:
            parsed = _float(value)
            if parsed is not None:
                values.append(parsed)
        return values
    except Exception:
        return []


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

        raw = YahooFinanceClient().fetch_fundamentals_bundle(symbol)
        info = raw.get("info") or {}
        quarterly_income = raw.get("quarterly_income")
        quarterly_balance = raw.get("quarterly_balance")
        quarterly_cashflow = raw.get("quarterly_cashflow")

        company = _first(info, "longName", "shortName") or symbol.replace(
            ".NS", ""
        ).replace(".BO", "")
        sector = str(info.get("sector") or "").strip()
        industry = str(info.get("industry") or "").strip()
        sector_text = f"{sector} {industry} {info.get('quoteType', '')}".lower()
        is_financial = any(
            token in sector_text
            for token in ("financial", "bank", "credit", "insurance", "capital market")
        ) or any(token in symbol.upper() for token in ("BANK", "FIN", "NBFC"))

        revenue = _float(_first(info, "totalRevenue"))
        revenue_growth = _ratio(_first(info, "revenueGrowth"))
        ebitda = _float(_first(info, "ebitda"))
        ebitda_margin = _ratio(_first(info, "ebitdaMargins"))
        operating_profit = _float(_first(info, "operatingIncome", "operatingCashflow"))
        net_profit = _float(_first(info, "netIncomeToCommon", "netIncome"))
        eps = _float(_first(info, "trailingEps", "forwardEps"))
        pe = _float(_first(info, "trailingPE", "forwardPE"))
        pb = _float(_first(info, "priceToBook"))
        roe = _ratio(_first(info, "returnOnEquity"))
        roa = _ratio(_first(info, "returnOnAssets"))
        roce = _ratio(_first(info, "returnOnCapitalEmployed"))
        debt = _float(_first(info, "totalDebt"))
        debt_to_equity = _ratio(_first(info, "debtToEquity"))
        cash_flow = _float(_first(info, "freeCashflow", "operatingCashflow"))
        operating_cash_flow = _float(_first(info, "operatingCashflow"))
        free_cash_flow = _float(_first(info, "freeCashflow"))
        dividend = _float(_first(info, "dividendRate"))
        dividend_yield = _ratio(_first(info, "dividendYield"))
        market_cap = _float(_first(info, "marketCap"))
        high_52 = _float(_first(info, "fiftyTwoWeekHigh"))
        low_52 = _float(_first(info, "fiftyTwoWeekLow"))

        # Prefer statement-derived values where Yahoo's summary field is absent.
        revenue = (
            revenue
            if revenue is not None
            else _statement_value(
                quarterly_income, ("Total Revenue", "Operating Revenue")
            )
        )
        net_profit = (
            net_profit
            if net_profit is not None
            else _statement_value(
                quarterly_income, ("Net Income", "Net Income Common Stockholders")
            )
        )
        ebitda = (
            ebitda
            if ebitda is not None
            else _statement_value(quarterly_income, ("EBITDA",))
        )
        operating_profit = (
            operating_profit
            if operating_profit is not None
            else _statement_value(quarterly_income, ("Operating Income",))
        )
        operating_cash_flow = (
            operating_cash_flow
            if operating_cash_flow is not None
            else _statement_value(
                quarterly_cashflow,
                ("Operating Cash Flow", "Total Cash From Operating Activities"),
            )
        )
        free_cash_flow = (
            free_cash_flow
            if free_cash_flow is not None
            else _statement_value(quarterly_cashflow, ("Free Cash Flow",))
        )
        cash_flow = (
            cash_flow
            if cash_flow is not None
            else free_cash_flow or operating_cash_flow
        )
        debt = (
            debt
            if debt is not None
            else _statement_value(
                quarterly_balance, ("Total Debt", "Long Term Debt", "Current Debt")
            )
        )

        # Financial-institution metrics. Yahoo does not expose all banking KPIs
        # consistently; aliases are intentionally broad and missing values stay None.
        nii = _float(
            _first(info, "netInterestIncome", "netInterestIncomeTTM", "interestIncome")
        )
        nim = _ratio(_first(info, "netInterestMargin", "netInterestMarginTTM"))
        gnpa = _ratio(_first(info, "grossNPA", "grossNonPerformingAssets", "grossNpa"))
        nnpa = _ratio(_first(info, "netNPA", "netNonPerformingAssets", "netNpa"))
        provision_coverage = _ratio(
            _first(info, "provisionCoverageRatio", "provisionCoverage")
        )
        capital_adequacy = _ratio(
            _first(info, "capitalAdequacyRatio", "capitalAdequacy")
        )
        cet1 = _ratio(_first(info, "cet1Ratio", "commonEquityTier1"))
        credit_growth = _ratio(_first(info, "creditGrowth", "loanGrowth"))
        deposit_growth = _ratio(_first(info, "depositGrowth"))
        casa = _ratio(_first(info, "casaRatio", "casa"))
        cost_to_income = _ratio(_first(info, "costToIncome", "costIncomeRatio"))
        slippages = _ratio(_first(info, "slippageRatio", "slippages"))
        provisions = _float(_first(info, "provisionExpense", "provisions"))

        # Statement aliases for NII/PAT where provider metadata exposes them.
        nii = (
            nii
            if nii is not None
            else _statement_value(
                quarterly_income, ("Net Interest Income", "Interest Income")
            )
        )
        provisions = (
            provisions
            if provisions is not None
            else _statement_value(
                quarterly_income,
                ("Provision Expense", "Provision For Doubtful Accounts"),
            )
        )

        # Deterministic comparable-period trends. Values are ordered newest-first
        # by yfinance in normal operation.
        revenue_series = _statement_series(
            quarterly_income, ("Total Revenue", "Operating Revenue")
        )
        profit_series = _statement_series(
            quarterly_income, ("Net Income", "Net Income Common Stockholders")
        )
        ebitda_series = _statement_series(quarterly_income, ("EBITDA",))
        ocf_series = _statement_series(
            quarterly_cashflow,
            ("Operating Cash Flow", "Total Cash From Operating Activities"),
        )

        trends: dict[str, dict[str, Any]] = {}

        def add_trend(
            name: str, values: list[float], *, higher_is_better: bool = True
        ) -> None:
            if len(values) < 2:
                trends[name] = {
                    "status": "insufficient_data",
                    "latest": values[0] if values else None,
                }
                return
            latest, previous = values[0], values[1]
            change = _pct_change(latest, previous)
            if change is None:
                status = "insufficient_data"
            elif abs(change) < 0.02:
                status = "stable"
            elif (change > 0) == higher_is_better:
                status = "improving"
            else:
                status = "deteriorating"
            trends[name] = {
                "status": status,
                "latest": latest,
                "previous": previous,
                "change": change,
                "observations": len(values),
            }

        add_trend("revenue", revenue_series)
        add_trend("net_profit", profit_series)
        add_trend("ebitda", ebitda_series)
        add_trend("operating_cash_flow", ocf_series)

        observations: list[str] = []
        if revenue_growth is not None:
            observations.append(
                f"Revenue growth is {revenue_growth:.1%} on the latest "
                "reported/available basis."
            )
        if roe is not None:
            observations.append(f"ROE is {roe:.1%}.")
        if roa is not None:
            observations.append(f"ROA is {roa:.1%}.")
        if debt_to_equity is not None and not is_financial:
            observations.append(f"Debt-to-equity is {debt_to_equity:.2f}.")
        if is_financial:
            if nim is not None:
                observations.append(f"NIM is {nim:.2%}.")
            if gnpa is not None:
                observations.append(f"GNPA is {gnpa:.2%}.")
            if nnpa is not None:
                observations.append(f"NNPA is {nnpa:.2%}.")
            if credit_growth is not None:
                observations.append(f"Credit growth is {credit_growth:.1%}.")
            if deposit_growth is not None:
                observations.append(f"Deposit growth is {deposit_growth:.1%}.")
            if casa is not None:
                observations.append(f"CASA ratio is {casa:.1%}.")
            if capital_adequacy is not None:
                observations.append(f"Capital adequacy is {capital_adequacy:.1%}.")

        return FundamentalsSnapshot(
            symbol=symbol,
            company=str(company),
            market_cap=market_cap,
            revenue=revenue,
            revenue_growth=revenue_growth,
            ebitda=ebitda,
            ebitda_margin=ebitda_margin,
            operating_profit=operating_profit,
            operating_margin=_ratio(_first(info, "operatingMargins")),
            net_profit=net_profit,
            net_margin=_ratio(_first(info, "profitMargins")),
            eps=eps,
            eps_growth=_ratio(_first(info, "earningsGrowth")),
            pe=pe,
            pb=pb,
            ev_ebitda=_float(_first(info, "enterpriseToEbitda")),
            roe=roe,
            roa=roa,
            roce=roce,
            debt=debt,
            net_debt=_float(_first(info, "netDebt")),
            debt_to_equity=debt_to_equity,
            interest_coverage=_float(_first(info, "interestCoverage")),
            cash_flow=cash_flow,
            operating_cash_flow=operating_cash_flow,
            free_cash_flow=free_cash_flow,
            dividend=dividend,
            dividend_yield=dividend_yield,
            week_52_high=high_52,
            week_52_low=low_52,
            sector=sector or None,
            industry=industry or None,
            is_financial_institution=is_financial,
            nii=nii,
            nim=nim,
            gnpa=gnpa,
            nnpa=nnpa,
            provision_coverage=provision_coverage,
            capital_adequacy=capital_adequacy,
            cet1=cet1,
            credit_growth=credit_growth,
            deposit_growth=deposit_growth,
            casa=casa,
            slippages=slippages,
            cost_to_income=cost_to_income,
            provisions=provisions,
            trends=trends,
            observations=observations,
            source="Yahoo Finance",
            retrieved_at=datetime.now(UTC),
        )

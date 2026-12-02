"""Sector-aware fundamental research provider.

The provider deliberately keeps Yahoo/yfinance access isolated here.  It returns
structured facts and deterministic observations; narrative synthesis happens in
the research orchestrator/LLM layer.
"""

from __future__ import annotations

import asyncio
import html as html_module
import re
from datetime import UTC, datetime
from typing import Any

import httpx

from app.domain.schemas.research import FundamentalsSnapshot

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SCREENER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
}


def _strip_html(raw: str) -> str:
    return " ".join(html_module.unescape(_HTML_TAG_RE.sub(" ", raw)).split()).strip()


def _parse_indian_number(text: str) -> float | None:
    cleaned = re.sub(r"[^0-9.\-]", "", text.replace(",", ""))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _fetch_screener_india_fallback(symbol: str) -> dict[str, Any]:
    """Best-effort public Screener.in fallback for NSE/BSE equities when Yahoo info is sparse."""
    upper = symbol.strip().upper()
    if not upper.endswith((".NS", ".BO")):
        return {}
    base = upper.replace(".NS", "").replace(".BO", "")
    html_text = ""
    for suffix in ("consolidated/", ""):
        url = f"https://www.screener.in/company/{base}/{suffix}"
        try:
            resp = httpx.get(url, headers=_SCREENER_HEADERS, timeout=2.5, follow_redirects=True)
            if resp.status_code == 200 and "<title>" in resp.text and "Page not found" not in resp.text:
                html_text = resp.text
                break
        except Exception:
            continue
    if not html_text:
        return {}

    out: dict[str, Any] = {}
    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.I | re.S)
    if h1_m:
        name = _strip_html(h1_m.group(1))
        if name and len(name) >= 3:
            out["company"] = name

    about_m = re.search(
        r'<div[^>]*class="[^"]*about[^"]*"[^>]*>(.*?)</div>', html_text, re.I | re.S
    )
    if about_m:
        summary = _strip_html(about_m.group(1))
        summary = re.sub(r"^About\s+", "", summary, flags=re.I).strip()
        if len(summary) >= 30:
            out["business_summary"] = summary

    # Extract top ratio tiles: <li class="flex flex-space-between" ...>
    for li_m in re.finditer(r"<li[^>]*>(.*?)</li>", html_text, re.I | re.S):
        block = li_m.group(1)
        label_m = re.search(r'<span[^>]*class="[^"]*name[^"]*"[^>]*>(.*?)</span>', block, re.I | re.S)
        val_m = re.search(r'<span[^>]*class="[^"]*number[^"]*"[^>]*>(.*?)</span>', block, re.I | re.S)
        if not label_m or not val_m:
            continue
        label = _strip_html(label_m.group(1)).lower()
        val = _parse_indian_number(_strip_html(val_m.group(1)))
        if val is None:
            continue
        if "market cap" in label:
            # Screener reports Market Cap in INR Crores (1 Cr = 1e7 INR)
            out["market_cap"] = val * 1e7
        elif "stock p/e" in label or label == "p/e":
            out["pe"] = val
        elif label == "roe":
            out["roe"] = val / 100.0 if abs(val) > 1.5 else val
        elif label == "roce":
            out["roce"] = val / 100.0 if abs(val) > 1.5 else val
        elif "dividend yield" in label:
            out["dividend_yield"] = val / 100.0 if abs(val) > 1.5 else val

    return out


def _fetch_fmp_fallback(symbol: str) -> dict[str, Any]:
    """Optional Financial Modeling Prep fallback if FMP_API_KEY is configured."""
    try:
        from config.settings import get_settings

        key_sec = get_settings().FMP_API_KEY
        api_key = key_sec.get_secret_value().strip() if key_sec else ""
    except Exception:
        return {}
    if not api_key:
        return {}

    out: dict[str, Any] = {}
    try:
        resp = httpx.get(
            f"https://financialmodelingprep.com/api/v3/profile/{symbol.upper()}",
            params={"apikey": api_key},
            timeout=6.0,
        )
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list) and rows and isinstance(rows[0], dict):
                row = rows[0]
                if row.get("companyName"):
                    out["company"] = str(row["companyName"]).strip()
                if row.get("description"):
                    out["business_summary"] = " ".join(str(row["description"]).split()).strip()
                if row.get("sector"):
                    out["sector"] = str(row["sector"]).strip()
                if row.get("industry"):
                    out["industry"] = str(row["industry"]).strip()
                if row.get("currency"):
                    out["currency"] = str(row["currency"]).strip().upper()
                if row.get("mktCap"):
                    out["market_cap"] = _float(row["mktCap"])
    except Exception:
        pass
    return out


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


_FUNDAMENTALS_CACHE_TTL = 900.0  # 15-minute session cache per symbol
_FUNDAMENTALS_CACHE: dict[str, tuple[float, FundamentalsSnapshot]] = {}


class YahooFundamentalsProvider:
    name = "yahoo_finance"

    async def get(self, symbol: str) -> FundamentalsSnapshot:
        import time as _time

        key = symbol.strip().upper()
        cached = _FUNDAMENTALS_CACHE.get(key)
        now = _time.monotonic()
        if cached is not None and (now - cached[0]) < _FUNDAMENTALS_CACHE_TTL:
            return cached[1]
        snap = await asyncio.to_thread(self._get_sync, key)
        if len(_FUNDAMENTALS_CACHE) > 250:
            _FUNDAMENTALS_CACHE.pop(next(iter(_FUNDAMENTALS_CACHE)), None)
        _FUNDAMENTALS_CACHE[key] = (_time.monotonic(), snap)
        return snap

    @staticmethod
    def _get_sync(symbol: str) -> FundamentalsSnapshot:
        try:
            from external.yahoo_finance.client import YahooFinanceClient
        except ImportError:
            raise RuntimeError("yfinance is required for fundamentals") from None

        raw = YahooFinanceClient().fetch_fundamentals_bundle(symbol)
        info = raw.get("info") or {}
        fast_info = raw.get("fast_info") or {}
        quarterly_income = raw.get("quarterly_income")
        annual_income = raw.get("annual_income")
        quarterly_balance = raw.get("quarterly_balance")
        annual_balance = raw.get("annual_balance")
        quarterly_cashflow = raw.get("quarterly_cashflow")

        company = _first(info, "longName", "shortName") or symbol.replace(
            ".NS", ""
        ).replace(".BO", "")
        currency = str(
            _first(info, "currency")
            or fast_info.get("currency")
            or ("INR" if symbol.upper().endswith((".NS", ".BO")) else "")
        ).strip().upper() or None
        sector = str(info.get("sector") or "").strip()
        industry = str(info.get("industry") or "").strip()
        business_summary = " ".join(str(info.get("longBusinessSummary") or "").split()).strip() or None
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
        market_cap = _float(_first(info, "marketCap") or fast_info.get("marketCap"))
        high_52 = _float(_first(info, "fiftyTwoWeekHigh") or fast_info.get("yearHigh"))
        low_52 = _float(_first(info, "fiftyTwoWeekLow") or fast_info.get("yearLow"))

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

        # Statement-derived fallbacks when Yahoo's summary `.info` is throttled/empty
        if revenue_growth is None:
            ann_rev = _statement_series(
                annual_income, ("Total Revenue", "Operating Revenue"), limit=2
            )
            if len(ann_rev) >= 2:
                revenue_growth = _pct_change(ann_rev[0], ann_rev[1])
            elif len(revenue_series) >= 2:
                revenue_growth = _pct_change(revenue_series[0], revenue_series[1])

        operating_margin = _ratio(_first(info, "operatingMargins"))
        if operating_margin is None and operating_profit is not None and revenue and revenue > 0:
            operating_margin = round(operating_profit / revenue, 4)

        net_margin = _ratio(_first(info, "profitMargins"))
        if net_margin is None and net_profit is not None and revenue and revenue > 0:
            net_margin = round(net_profit / revenue, 4)

        equity_val = _statement_value(
            quarterly_balance,
            ("Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"),
        ) or _statement_value(
            annual_balance,
            ("Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"),
        )
        if debt_to_equity is None and debt is not None and equity_val and equity_val > 0:
            debt_to_equity = round(debt / equity_val, 4)
        if roe is None and equity_val and equity_val > 0:
            ann_net = _statement_value(
                annual_income, ("Net Income", "Net Income Common Stockholders")
            )
            if ann_net is not None:
                roe = round(ann_net / equity_val, 4)

        # Multi-provider fallback (Screener.in for India, optional FMP globally) when Yahoo info is sparse
        missing_core = sum(
            1 for v in (revenue_growth, pe, roe, market_cap, business_summary) if v is None
        )
        source_label = "Yahoo Finance"
        if missing_core >= 2 or not business_summary:
            fb: dict[str, Any] = {}
            if symbol.upper().endswith((".NS", ".BO")):
                fb = _fetch_screener_india_fallback(symbol)
                if fb:
                    source_label = "Yahoo Finance + Screener.in"
            if not fb or not fb.get("business_summary"):
                fmp_fb = _fetch_fmp_fallback(symbol)
                if fmp_fb:
                    fb = {**fmp_fb, **fb}
                    source_label = f"{source_label} + FMP"

            if fb:
                if fb.get("company") and (
                    not info.get("longName") or str(company).upper() == symbol.replace(".NS", "").replace(".BO", "").upper()
                ):
                    company = fb["company"]
                if not business_summary and fb.get("business_summary"):
                    business_summary = fb["business_summary"]
                if not sector and fb.get("sector"):
                    sector = fb["sector"]
                if not industry and fb.get("industry"):
                    industry = fb["industry"]
                if not currency and fb.get("currency"):
                    currency = fb["currency"]
                if market_cap is None and fb.get("market_cap") is not None:
                    market_cap = fb["market_cap"]
                if pe is None and fb.get("pe") is not None:
                    pe = fb["pe"]
                if roe is None and fb.get("roe") is not None:
                    roe = fb["roe"]
                if roce is None and fb.get("roce") is not None:
                    roce = fb["roce"]
                if dividend_yield is None and fb.get("dividend_yield") is not None:
                    dividend_yield = fb["dividend_yield"]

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
            currency=currency,
            market_cap=market_cap,
            revenue=revenue,
            revenue_growth=revenue_growth,
            ebitda=ebitda,
            ebitda_margin=ebitda_margin,
            operating_profit=operating_profit,
            operating_margin=operating_margin,
            net_profit=net_profit,
            net_margin=net_margin,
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
            business_summary=business_summary,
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
            source=source_label,
            retrieved_at=datetime.now(UTC),
        )

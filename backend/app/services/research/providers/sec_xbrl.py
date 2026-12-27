"""SEC EDGAR XBRL CompanyFacts & Financial Statement Sheet Provider.

Fetches structured multi-quarter/annual financial statements (Revenue, Net Income,
Operating Income, Operating Cash Flow, Total Assets, Long-Term Debt) directly from
SEC EDGAR `api/xbrl/companyfacts` for US tickers (or yfinance financials fallback)
and exposes them as Tier-1 `FILING` evidence + structured records for Fundamental/News agents.
"""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from typing import Any

import httpx
import yfinance as yf

from app.domain.schemas.research import NewsArticle
from app.services.research.providers.base import NewsProvider
from app.services.research.providers.primary_filings import (
    _SEC_HEADERS,
    PrimaryFilingsProvider,
)
from app.services.research.source_registry import region_for_symbol

_FACTS_CACHE: dict[str, dict[str, Any]] = {}


def _latest_xbrl_series(facts: dict[str, Any], concepts: tuple[str, ...]) -> list[dict[str, Any]]:
    us_gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    for concept in concepts:
        node = us_gaap.get(concept)
        if not isinstance(node, dict):
            continue
        units = node.get("units") or {}
        entries = units.get("USD") or next(iter(units.values()), None)
        if not isinstance(entries, list) or not entries:
            continue
        # Prefer 10-K / 10-Q annual/quarterly records
        cleaned = [
            e for e in entries
            if isinstance(e, dict)
            and e.get("val") is not None
            and e.get("end")
            and str(e.get("form") or "") in {"10-K", "10-Q", "20-F"}
        ]
        if not cleaned:
            cleaned = [e for e in entries if isinstance(e, dict) and e.get("val") is not None and e.get("end")]
        if cleaned:
            by_end: dict[str, dict[str, Any]] = {}
            for e in cleaned:
                end_d = str(e["end"])
                prev = by_end.get(end_d)
                if prev is None or str(e.get("filed", "")) > str(prev.get("filed", "")):
                    by_end[end_d] = e
            ordered = sorted(by_end.values(), key=lambda x: str(x["end"]), reverse=True)
            return ordered[:4]
    return []


def _fmt_usd(val: float | int) -> str:
    v = float(val)
    if abs(v) >= 1e9:
        return f"${v / 1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v / 1e6:.1f}M"
    return f"${v:,.0f}"


def _yf_financial_sheet_sync(symbol: str, company_name: str) -> NewsArticle | None:
    try:
        tk = yf.Ticker(symbol)
        inc = tk.quarterly_financials
        if inc is None or inc.empty:
            inc = tk.financials
        if inc is None or inc.empty:
            return None
        cols = list(inc.columns)[:3]
        lines: list[str] = []
        for row_name in ("Total Revenue", "Operating Income", "Net Income", "EBITDA"):
            if row_name in inc.index:
                vals = [inc.loc[row_name, c] for c in cols]
                formatted = [
                    f"{str(c)[:10]}: {float(v):,.0f}" if v == v else f"{str(c)[:10]}: N/A"
                    for c, v in zip(cols, vals, strict=False)
                ]
                lines.append(f"{row_name} -> " + " | ".join(formatted))
        if not lines:
            return None
        text = (
            f"Official Structured Income Statement Sheet for {company_name} ({symbol}). "
            + " ; ".join(lines)
        )
        aid = hashlib.sha1(f"yf_sheet:{symbol}:{datetime.now(UTC).strftime('%Y-%m')}".encode()).hexdigest()[:16]
        now = datetime.now(UTC)
        return NewsArticle(
            id=f"sheet_{aid}",
            title=f"{company_name} ({symbol}) Structured Financial Statement Summary",
            content=text,
            source="Company Financial Statements",
            source_url=f"https://finance.yahoo.com/quote/{symbol}/financials/",
            canonical_url=f"https://finance.yahoo.com/quote/{symbol}/financials/",
            symbol=symbol,
            company=company_name,
            published_at=now,
            retrieved_at=now,
            metadata={
                "document_type": "FILING",
                "source_tier": 1,
                "source_primary": True,
                "source_quality": 0.92,
                "symbol_tagged": True,
                "financial_sheet": True,
            },
        )
    except Exception:
        return None


class SECFinancialSheetProvider(NewsProvider):
    """Fetches SEC EDGAR XBRL CompanyFacts or Yahoo structured financial sheets as Tier-1 evidence."""

    name = "Financial Statements"

    async def search(
        self,
        symbol: str,
        company_name: str,
        limit: int = 3,
    ) -> list[NewsArticle]:
        sym = symbol.strip().upper()
        region = region_for_symbol(sym)
        articles: list[NewsArticle] = []

        if region == "US":
            try:
                filings_helper = PrimaryFilingsProvider()
                async with httpx.AsyncClient(
                    timeout=5.5, headers=_SEC_HEADERS, follow_redirects=True
                ) as client:
                    cik = await filings_helper._resolve_sec_cik(client, sym, company_name)
                    if cik:
                        facts = _FACTS_CACHE.get(cik)
                        if facts is None:
                            resp = await client.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
                            if resp.status_code == 200:
                                facts = resp.json()
                                _FACTS_CACHE[cik] = facts
                        if isinstance(facts, dict):
                            rev = _latest_xbrl_series(facts, ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"))
                            ni = _latest_xbrl_series(facts, ("NetIncomeLoss", "ProfitLoss"))
                            ocf = _latest_xbrl_series(facts, ("NetCashProvidedByUsedInOperatingActivities",))
                            assets = _latest_xbrl_series(facts, ("Assets",))
                            debt = _latest_xbrl_series(facts, ("LongTermDebtNoncurrent", "LongTermDebt"))
                            summary_bits: list[str] = []
                            if rev:
                                summary_bits.append(f"Revenue ({rev[0]['end']}, {rev[0].get('form')}): {_fmt_usd(rev[0]['val'])}")
                            if ni:
                                summary_bits.append(f"Net Income ({ni[0]['end']}): {_fmt_usd(ni[0]['val'])}")
                            if ocf:
                                summary_bits.append(f"Operating Cash Flow ({ocf[0]['end']}): {_fmt_usd(ocf[0]['val'])}")
                            if assets:
                                summary_bits.append(f"Total Assets ({assets[0]['end']}): {_fmt_usd(assets[0]['val'])}")
                            if debt:
                                summary_bits.append(f"Long-Term Debt ({debt[0]['end']}): {_fmt_usd(debt[0]['val'])}")
                            if summary_bits:
                                aid = hashlib.sha1(f"xbrl:{cik}:{rev[0]['end'] if rev else sym}".encode()).hexdigest()[:16]
                                sec_url = f"https://www.sec.gov/edgar/browse/?CIK={cik}"
                                now = datetime.now(UTC)
                                articles.append(
                                    NewsArticle(
                                        id=f"xbrl_{aid}",
                                        title=f"{company_name} ({sym}) SEC EDGAR XBRL Financial Sheet (CIK {cik})",
                                        content=(
                                            f"Official SEC XBRL CompanyFacts financial statement filing for {company_name} ({sym}). "
                                            + " | ".join(summary_bits)
                                        ),
                                        source="SEC EDGAR XBRL",
                                        source_url=sec_url,
                                        canonical_url=sec_url,
                                        symbol=sym,
                                        company=company_name,
                                        published_at=now,
                                        retrieved_at=now,
                                        metadata={
                                            "document_type": "FILING",
                                            "source_tier": 1,
                                            "source_primary": True,
                                            "source_quality": 0.96,
                                            "symbol_tagged": True,
                                            "financial_sheet": True,
                                        },
                                    )
                                )
            except Exception:
                pass

        if not articles:
            yf_art = await asyncio.to_thread(_yf_financial_sheet_sync, sym, company_name)
            if yf_art is not None:
                articles.append(yf_art)

        return articles[:limit]

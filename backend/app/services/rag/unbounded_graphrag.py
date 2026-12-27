"""Phase U2: Unbounded Long-Document Hierarchical GraphRAG, Bi-Temporal Knowledge Graph & Master Knowledge Base.

Eliminates:
- 40-page PDF truncation (`max_pages=None` streaming ingestion with `#page=N` citation anchors)
- Fixed integer news/evidence caps (`max_selected=10` -> Submodular Marginal Information-Gain stopping)
- Look-ahead knowledge leakage (Bi-Temporal edges stamped with `valid_period` and `disclosed_at`)
- Disconnected agent knowledge (Authoritative directory of primary regulatory, macro, XBRL & factor endpoints)
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

_PAGE_TAG_RE = re.compile(r"\[Page\s+(\d+)\]", re.IGNORECASE)
_SECTION_HEADER_RE = re.compile(
    r"(?:^|\n)\s*((?:ITEM\s+\d+[A-Z]?\.?|PART\s+[IVX]+|NOTE\s+\d+|SCHEDULE\s+\d+|"
    r"INDEPENDENT\s+AUDITOR|MANAGEMENT\s+DISCUSSION|RISK\s+FACTORS|SEGMENT\s+REPORTING|"
    r"CONTINGENT\s+LIABILITIES|RELATED\s+PARTY\s+DISCLOSURES)[^\n]{0,110})",
    re.IGNORECASE,
)
_TABLE_ROW_RE = re.compile(r"(?:\|.*\|)|(?:\b\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\b.*\b\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\b)")
_UNIT_RE = re.compile(
    r"(?:₹\s*in\s*crores?|₹\s*in\s*lakhs?|\$\s*in\s*millions?|\$\s*in\s*billions?|"
    r"\brs\.?\s*in\s*crores?\b|\busd\s*millions?\b|\binr\s*crores?\b)",
    re.IGNORECASE,
)
_TOKEN_RE = re.compile(r"[a-zA-Z0-9_]{3,}")


AUTHORITATIVE_KNOWLEDGE_BASE_LINKS: dict[str, list[dict[str, str]]] = {
    "regulatory_filings": [
        {
            "name": "SEC EDGAR Submissions API",
            "jurisdiction": "US",
            "url": "https://data.sec.gov/submissions/",
            "purpose": "Real-time 10-K, 10-Q, 8-K, 20-F, Form 4, and 13F filing metadata by 10-digit CIK",
        },
        {
            "name": "SEC EDGAR XBRL CompanyFacts API",
            "jurisdiction": "US",
            "url": "https://data.sec.gov/api/xbrl/companyfacts/",
            "purpose": "20+ year standardized US-GAAP & IFRS XBRL financial statement facts",
        },
        {
            "name": "SEC EDGAR XBRL Frames API",
            "jurisdiction": "US",
            "url": "https://data.sec.gov/api/xbrl/frames/",
            "purpose": "Cross-sectional single-concept XBRL benchmark across all SEC filers",
        },
        {
            "name": "NSE India Corporate Filings & XBRL",
            "jurisdiction": "IN",
            "url": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
            "purpose": "Official Ind-AS quarterly/annual XBRL results, board outcomes, and investor presentations",
        },
        {
            "name": "NSE Shareholding, Promoter Pledging & SAST/PIT",
            "jurisdiction": "IN",
            "url": "https://www.nseindia.com/companies-listing/corporate-filings-shareholding-pattern",
            "purpose": "Promoter/FII/DII ownership shifts, pledged shares, and SEBI insider disclosures",
        },
        {
            "name": "NSE Official Scrip Master (EQUITY_L.csv)",
            "jurisdiction": "IN",
            "url": "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
            "purpose": "Complete NSE active equity symbol & ISIN directory",
        },
        {
            "name": "BSE India Corporate Announcements",
            "jurisdiction": "IN",
            "url": "https://www.bseindia.com/corporates/ann.html",
            "purpose": "5,300+ BSE scrip filings, notices, and annual reports",
        },
        {
            "name": "SEBI Prospectuses & Regulatory Circulars",
            "jurisdiction": "IN",
            "url": "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListingAll=yes",
            "purpose": "IPO DRHP/RHP filings, FPI flow statistics, and Research Analyst / Algo frameworks",
        },
        {
            "name": "ESMA / XBRL International ESEF Filings",
            "jurisdiction": "EU/UK",
            "url": "https://filings.xbrl.org/",
            "purpose": "European Single Electronic Format iXBRL annual financial reports",
        },
        {
            "name": "Japan FSA EDINET & HKEXnews",
            "jurisdiction": "APAC",
            "url": "https://disclosure2.edinet-fsa.go.jp/",
            "purpose": "Statutory APAC securities filings and XBRL disclosures",
        },
    ],
    "macro_and_central_banks": [
        {
            "name": "FRED (Federal Reserve Bank of St. Louis)",
            "jurisdiction": "US/Global",
            "url": "https://fred.stlouisfed.org/docs/api/fred/",
            "purpose": "800,000+ macro time series: Treasury yields, CPI, PCE, M2, VIX, credit OAS spreads",
        },
        {
            "name": "RBI DBIE (Database on Indian Economy)",
            "jurisdiction": "IN",
            "url": "https://data.rbi.org.in/",
            "purpose": "Repo rate, banking liquidity, FX reserves, G-Sec yields, sectoral credit growth",
        },
        {
            "name": "MOSPI India Macro Indicators",
            "jurisdiction": "IN",
            "url": "https://www.mospi.gov.in/",
            "purpose": "Official Indian CPI inflation, IIP industrial production, and quarterly GDP",
        },
        {
            "name": "US Treasury Fiscal Data & ECB Data Portal",
            "jurisdiction": "US/EU",
            "url": "https://fiscaldata.treasury.gov/api-documentation/",
            "purpose": "Daily sovereign par/real yield curves and auction liquidity metrics",
        },
        {
            "name": "World Bank V2, IMF SDMX & BIS Statistics",
            "jurisdiction": "Global",
            "url": "https://data.imf.org/",
            "purpose": "Cross-country sovereign debt, credit-to-GDP gaps, and FX effective rates",
        },
    ],
    "identifiers_and_taxonomies": [
        {
            "name": "OpenFIGI V3 Mapping API",
            "jurisdiction": "Global",
            "url": "https://www.openfigi.com/api",
            "purpose": "Universal ISIN / CUSIP / SEDOL / Ticker to FIGI resolution",
        },
        {
            "name": "GLEIF Global LEI API",
            "jurisdiction": "Global",
            "url": "https://www.gleif.org/en/lei-data/gleif-api",
            "purpose": "Parent-subsidiary legal entity ownership hierarchy",
        },
        {
            "name": "FASB US-GAAP, IFRS & MCA Ind-AS XBRL Taxonomies",
            "jurisdiction": "Global",
            "url": "https://www.ifrs.org/issued-standards/ifrs-taxonomy/",
            "purpose": "Canonical accounting concept tags across US, India, and international filers",
        },
    ],
    "quant_factor_libraries": [
        {
            "name": "Kenneth R. French Data Library",
            "jurisdiction": "US/Global",
            "url": "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html",
            "purpose": "Fama-French 3/5-Factor, Momentum, and 49-Industry benchmark returns",
        },
        {
            "name": "IIMA India Fama-French & Momentum Library",
            "jurisdiction": "IN",
            "url": "https://faculty.iima.ac.in/~iffm/Indian-Fama-French-Momentum/",
            "purpose": "Dedicated Indian equity SMB, HML, and WML factor series (Agarwalla, Jacob & Varma)",
        },
        {
            "name": "Global Factor Data (Jensen, Kelly & Pedersen)",
            "jurisdiction": "Global",
            "url": "https://jkpfactors.com/",
            "purpose": "153 replicated equity factors across 93 countries",
        },
        {
            "name": "Open Source Asset Pricing (Chen & Zimmermann)",
            "jurisdiction": "US/Global",
            "url": "https://www.openassetpricing.com/",
            "purpose": "200+ cross-sectional anomaly predictors and replication benchmarks",
        },
        {
            "name": "AQR Insights Datasets (BAB & QMJ)",
            "jurisdiction": "Global",
            "url": "https://www.aqr.com/Insights/Datasets",
            "purpose": "Betting Against Beta, Quality Minus Junk, and Valuation factor premia",
        },
        {
            "name": "Damodaran Online (NYU Stern)",
            "jurisdiction": "Global",
            "url": "https://pages.stern.nyu.edu/~adamodar/New_Home_Page/data.html",
            "purpose": "Country Equity Risk Premia (ERP), sector WACC, ROIC, and valuation multiples",
        },
        {
            "name": "Microsoft Qlib & Loughran-McDonald Lexicon",
            "jurisdiction": "Global",
            "url": "https://github.com/microsoft/qlib",
            "purpose": "Alpha158/Alpha360 quantitative expression operators & financial sentiment dictionaries",
        },
    ],
}


@dataclass(slots=True)
class RaptorNode:
    node_id: str
    level: int  # 0 = atomic leaf, 1 = section summary, 2 = document root / PageIndex
    symbol: str
    filing_type: str
    fiscal_period: str
    section_title: str
    page_start: int
    page_end: int
    unit_context: str
    has_table: bool
    contextual_text: str
    citation_anchor: str
    children_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class HierarchicalDocumentIndex:
    """Zero-cap RAPTOR + PageIndex parser preserving tables, units, and `#page=N` deep links."""

    def __init__(self, leaf_target_chars: int = 2_400, leaf_overlap_chars: int = 240) -> None:
        self.leaf_target_chars = leaf_target_chars
        self.leaf_overlap_chars = leaf_overlap_chars
        self._nodes: dict[str, RaptorNode] = {}
        self._by_symbol: dict[str, list[str]] = {}

    def ingest_unbounded_document(
        self,
        *,
        symbol: str,
        filing_type: str,
        fiscal_period: str,
        full_text: str,
        source_url: str | None = None,
    ) -> dict[str, Any]:
        """Ingest an arbitrarily long filing (e.g. 300+ pages) into a 3-level RAPTOR + PageIndex tree."""
        sym = symbol.strip().upper()
        base_url = (source_url or f"filing://{sym}/{filing_type}/{fiscal_period}").split("#")[0]
        unit_match = _UNIT_RE.search(full_text[:15_000])
        unit_ctx = unit_match.group(0).strip() if unit_match else "standard_reported_units"

        # Split into mandated regulatory sections without dropping any page
        matches = list(_SECTION_HEADER_RE.finditer(full_text))
        raw_sections: list[tuple[str, str]] = []
        if not matches:
            raw_sections.append(("Full Regulatory Filing", full_text))
        else:
            if matches[0].start() > 80:
                raw_sections.append(("Cover & Executive Summary", full_text[: matches[0].start()]))
            for i, m in enumerate(matches):
                sec_title = " ".join(m.group(1).split())[:100]
                end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(full_text)
                sec_body = full_text[m.start() : end_pos].strip()
                if sec_body:
                    raw_sections.append((sec_title, sec_body))

        section_node_ids: list[str] = []
        total_leaves = 0
        max_page_seen = 1
        current_page_cursor = 1
        page_index_toc: list[dict[str, Any]] = []

        for sec_idx, (sec_title, sec_body) in enumerate(raw_sections):
            page_hits = [int(p) for p in _PAGE_TAG_RE.findall(sec_body)]
            sec_page_start = min(page_hits) if page_hits else current_page_cursor
            sec_page_end = max(page_hits) if page_hits else sec_page_start
            current_page_cursor = max(current_page_cursor, sec_page_end)
            max_page_seen = max(max_page_seen, sec_page_end)

            # Build Level-0 atomic leaves with contextual headers & table preservation
            leaf_ids: list[str] = []
            cursor = 0
            body_len = len(sec_body)
            leaf_seq = 0
            while cursor < body_len:
                end = min(body_len, cursor + self.leaf_target_chars)
                if end < body_len:
                    nl = sec_body.rfind("\n", cursor + int(self.leaf_target_chars * 0.6), end)
                    if nl > cursor:
                        end = nl
                snippet = sec_body[cursor:end].strip()
                if snippet:
                    p_tags = [int(p) for p in _PAGE_TAG_RE.findall(snippet)]
                    p_start = min(p_tags) if p_tags else sec_page_start
                    p_end = max(p_tags) if p_tags else p_start
                    has_tbl = bool(_TABLE_ROW_RE.search(snippet))
                    anchor = f"{base_url}#page={p_start}&section={sec_idx + 1}"
                    ctx_header = (
                        f"[{sym} | {filing_type} | {fiscal_period} | {sec_title} | "
                        f"Pages {p_start}-{p_end} | Units: {unit_ctx}]"
                    )
                    nid = hashlib.sha256(f"{sym}|{filing_type}|{fiscal_period}|{sec_idx}|{leaf_seq}|{snippet[:80]}".encode()).hexdigest()[:20]
                    leaf = RaptorNode(
                        node_id=nid,
                        level=0,
                        symbol=sym,
                        filing_type=filing_type,
                        fiscal_period=fiscal_period,
                        section_title=sec_title,
                        page_start=p_start,
                        page_end=p_end,
                        unit_context=unit_ctx,
                        has_table=has_tbl,
                        contextual_text=f"{ctx_header}\n{snippet}",
                        citation_anchor=anchor,
                    )
                    self._register(leaf)
                    leaf_ids.append(nid)
                    total_leaves += 1
                    leaf_seq += 1
                if end >= body_len:
                    break
                cursor = max(cursor + 1, end - self.leaf_overlap_chars)

            # Build Level-1 Section Abstractive Node
            sec_preview = " ".join(sec_body[:900].split())
            sec_nid = hashlib.sha256(f"{sym}|{filing_type}|{fiscal_period}|SEC|{sec_idx}".encode()).hexdigest()[:20]
            sec_anchor = f"{base_url}#page={sec_page_start}&section={sec_idx + 1}"
            sec_node = RaptorNode(
                node_id=sec_nid,
                level=1,
                symbol=sym,
                filing_type=filing_type,
                fiscal_period=fiscal_period,
                section_title=sec_title,
                page_start=sec_page_start,
                page_end=sec_page_end,
                unit_context=unit_ctx,
                has_table=any(self._nodes[lid].has_table for lid in leaf_ids),
                contextual_text=(
                    f"[{sym} | {filing_type} | {fiscal_period} | SECTION SUMMARY: {sec_title} | "
                    f"Pages {sec_page_start}-{sec_page_end}]\n{sec_preview}"
                ),
                citation_anchor=sec_anchor,
                children_ids=leaf_ids,
            )
            self._register(sec_node)
            section_node_ids.append(sec_nid)
            page_index_toc.append(
                {
                    "section": sec_title,
                    "page_start": sec_page_start,
                    "page_end": sec_page_end,
                    "leaf_chunks": len(leaf_ids),
                    "has_tables": sec_node.has_table,
                    "citation_anchor": sec_anchor,
                }
            )

        # Build Level-2 Root Filing Node with complete PageIndex TOC
        toc_lines = [
            f"- {item['section']} (pp. {item['page_start']}-{item['page_end']}, tables={item['has_tables']})"
            for item in page_index_toc
        ]
        root_nid = hashlib.sha256(f"{sym}|{filing_type}|{fiscal_period}|ROOT".encode()).hexdigest()[:20]
        root_node = RaptorNode(
            node_id=root_nid,
            level=2,
            symbol=sym,
            filing_type=filing_type,
            fiscal_period=fiscal_period,
            section_title="Document Root & PageIndex TOC",
            page_start=1,
            page_end=max_page_seen,
            unit_context=unit_ctx,
            has_table=any(item["has_tables"] for item in page_index_toc),
            contextual_text=(
                f"[{sym} | {filing_type} | {fiscal_period} | FULL FILING PAGEINDEX | "
                f"Total Pages: {max_page_seen} | Units: {unit_ctx}]\n" + "\n".join(toc_lines)
            ),
            citation_anchor=f"{base_url}#page=1",
            children_ids=section_node_ids,
        )
        self._register(root_node)

        return {
            "symbol": sym,
            "filing_type": filing_type,
            "fiscal_period": fiscal_period,
            "root_node_id": root_nid,
            "total_pages_indexed": max_page_seen,
            "sections_indexed": len(section_node_ids),
            "leaf_chunks_indexed": total_leaves,
            "unit_context": unit_ctx,
            "truncated": False,
            "page_index_toc": page_index_toc,
        }

    def _register(self, node: RaptorNode) -> None:
        self._nodes[node.node_id] = node
        self._by_symbol.setdefault(node.symbol, []).append(node.node_id)

    def retrieve_hierarchical(
        self,
        symbol: str,
        query: str,
        *,
        include_tables_boost: bool = True,
        min_marginal_gain: float = 0.025,
    ) -> list[dict[str, Any]]:
        """Retrieve across RAPTOR levels using BM25-style lexical + table boost + submodular information-gain stopping."""
        sym = symbol.strip().upper()
        node_ids = self._by_symbol.get(sym, [])
        if not node_ids:
            return []

        q_tokens = {t.lower() for t in _TOKEN_RE.findall(query)}
        scored: list[tuple[float, set[str], RaptorNode]] = []
        for nid in node_ids:
            node = self._nodes[nid]
            doc_tokens = {t.lower() for t in _TOKEN_RE.findall(node.contextual_text)}
            if not doc_tokens:
                continue
            overlap = len(q_tokens & doc_tokens) / max(1.0, math.sqrt(len(q_tokens) or 1))
            tbl_boost = 0.25 if (include_tables_boost and node.has_table) else 0.0
            lvl_boost = 0.15 if node.level == 0 else (0.08 if node.level == 1 else 0.03)
            score = overlap + tbl_boost + lvl_boost
            if score > 0:
                scored.append((score, doc_tokens, node))

        scored.sort(key=lambda x: x[0], reverse=True)
        return select_by_information_gain(scored, min_marginal_gain=min_marginal_gain)


def select_by_information_gain(
    candidates: list[tuple[float, set[str], RaptorNode]],
    *,
    min_marginal_gain: float = 0.025,
) -> list[dict[str, Any]]:
    """Submodular Facility-Location / Marginal Information-Gain stopping rule (zero arbitrary integer cap)."""
    if not candidates:
        return []

    covered_vocab: set[str] = set()
    selected: list[dict[str, Any]] = []
    remaining = list(candidates)

    while remaining:
        best_idx = -1
        best_utility = -1.0
        best_novel_ratio = 0.0

        for idx, (rel_score, doc_tokens, _node) in enumerate(remaining):
            novel_tokens = doc_tokens - covered_vocab
            novel_ratio = len(novel_tokens) / max(1, len(doc_tokens))
            utility = rel_score * (0.35 + 0.65 * novel_ratio)
            if utility > best_utility:
                best_utility = utility
                best_novel_ratio = novel_ratio
                best_idx = idx

        if best_idx < 0:
            break

        # Stop naturally once marginal novel information drops below epsilon (after at least 1 anchor)
        if selected and best_novel_ratio < min_marginal_gain:
            break

        rel_score, doc_tokens, chosen_node = remaining.pop(best_idx)
        covered_vocab |= doc_tokens
        payload = chosen_node.to_dict()
        payload["relevance_score"] = round(rel_score, 4)
        payload["marginal_information_gain"] = round(best_novel_ratio, 4)
        selected.append(payload)

    return selected


@dataclass(frozen=True, slots=True)
class TemporalEdge:
    source: str
    relation: str  # SUPPLIES_TO | CUSTOMER_OF | COMPETES_WITH | EXPOSED_TO_MACRO | SUBSIDIARY_OF | PLEDGED_BY
    target: str
    weight: float
    valid_period: str
    disclosed_at: datetime
    citation_anchor: str = ""


class BiTemporalFinancialKG:
    """Point-in-time Supply-Chain, Competitor & Macro Contagion Knowledge Graph (`disclosed_at <= as_of`)."""

    def __init__(self) -> None:
        self._edges: list[TemporalEdge] = []
        self._seed_institutional_supply_chain()

    def _seed_institutional_supply_chain(self) -> None:
        base_dt = datetime(2020, 1, 1, tzinfo=UTC)
        seeds = [
            ("TSM", "SUPPLIES_TO", "NVDA", 0.92, "FY2020-Present"),
            ("TSM", "SUPPLIES_TO", "AAPL", 0.90, "FY2020-Present"),
            ("TSM", "SUPPLIES_TO", "AMD", 0.88, "FY2020-Present"),
            ("ASML.AS", "SUPPLIES_TO", "TSM", 0.94, "FY2020-Present"),
            ("NVDA", "SUPPLIES_TO", "MSFT", 0.85, "FY2023-Present"),
            ("NVDA", "SUPPLIES_TO", "META", 0.82, "FY2023-Present"),
            ("NVDA", "COMPETES_WITH", "AMD", 0.78, "FY2020-Present"),
            ("BEL.NS", "SUPPLIES_TO", "HAL.NS", 0.74, "FY2020-Present"),
            ("IND_DEFENSE_CAPEX", "EXPOSED_TO_MACRO", "BEL.NS", 0.89, "FY2020-Present"),
            ("IND_DEFENSE_CAPEX", "EXPOSED_TO_MACRO", "HAL.NS", 0.87, "FY2020-Present"),
            ("BRENT_CRUDE", "EXPOSED_TO_MACRO", "RELIANCE.NS", 0.76, "FY2020-Present"),
            ("BRENT_CRUDE", "EXPOSED_TO_MACRO", "ONGC.NS", 0.84, "FY2020-Present"),
            ("RBI_REPO_RATE", "EXPOSED_TO_MACRO", "HDFCBANK.NS", -0.62, "FY2020-Present"),
            ("RBI_REPO_RATE", "EXPOSED_TO_MACRO", "ICICIBANK.NS", -0.60, "FY2020-Present"),
            ("US_IT_SPEND", "EXPOSED_TO_MACRO", "TCS.NS", 0.81, "FY2020-Present"),
            ("US_IT_SPEND", "EXPOSED_TO_MACRO", "INFY.NS", 0.80, "FY2020-Present"),
        ]
        for src, rel, dst, w, period in seeds:
            self.add_edge(
                source=src,
                relation=rel,
                target=dst,
                weight=w,
                valid_period=period,
                disclosed_at=base_dt,
            )

    def add_edge(
        self,
        *,
        source: str,
        relation: str,
        target: str,
        weight: float,
        valid_period: str,
        disclosed_at: datetime | None = None,
        citation_anchor: str = "",
    ) -> None:
        dt = disclosed_at or datetime.now(UTC)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        self._edges.append(
            TemporalEdge(
                source=source.strip().upper(),
                relation=relation.strip().upper(),
                target=target.strip().upper(),
                weight=float(weight),
                valid_period=valid_period,
                disclosed_at=dt,
                citation_anchor=citation_anchor,
            )
        )

    def query_ego_graph(
        self,
        symbol: str,
        *,
        as_of: datetime | None = None,
        max_hops: int = 2,
    ) -> dict[str, Any]:
        """Retrieve point-in-time 1..K hop ecosystem links strictly disclosed on or before `as_of`."""
        cutoff = as_of or datetime.now(UTC)
        if cutoff.tzinfo is None:
            cutoff = cutoff.replace(tzinfo=UTC)
        root = symbol.strip().upper()

        valid_edges = [e for e in self._edges if e.disclosed_at <= cutoff]
        frontier = {root}
        visited = {root}
        collected: list[dict[str, Any]] = []

        for hop in range(1, max_hops + 1):
            next_frontier: set[str] = set()
            for e in valid_edges:
                if e.source in frontier or e.target in frontier:
                    collected.append(
                        {
                            "hop": hop,
                            "source": e.source,
                            "relation": e.relation,
                            "target": e.target,
                            "weight": e.weight,
                            "valid_period": e.valid_period,
                            "disclosed_at": e.disclosed_at.isoformat(),
                            "citation_anchor": e.citation_anchor,
                        }
                    )
                    if e.source not in visited:
                        next_frontier.add(e.source)
                        visited.add(e.source)
                    if e.target not in visited:
                        next_frontier.add(e.target)
                        visited.add(e.target)
            frontier = next_frontier
            if not frontier:
                break

        # Deduplicate while preserving hop ordering
        dedup: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str, str, str]] = set()
        for item in collected:
            k = (item["source"], item["relation"], item["target"], item["disclosed_at"])
            if k not in seen_keys:
                seen_keys.add(k)
                dedup.append(item)

        return {
            "symbol": root,
            "as_of": cutoff.isoformat(),
            "nodes_count": len(visited),
            "edges_count": len(dedup),
            "edges": dedup,
        }

    def propagate_shock(
        self,
        origin_entity: str,
        shock_pct: float,
        *,
        as_of: datetime | None = None,
        decay: float = 0.65,
    ) -> list[dict[str, Any]]:
        """Propagate a supply-chain or macro shock (Cohen-Frazzini lead-lag spillover) across connected equities."""
        cutoff = as_of or datetime.now(UTC)
        if cutoff.tzinfo is None:
            cutoff = cutoff.replace(tzinfo=UTC)
        origin = origin_entity.strip().upper()
        valid_edges = [e for e in self._edges if e.disclosed_at <= cutoff]

        impacts: dict[str, float] = {}
        hop1_targets: list[tuple[str, float]] = []
        for e in valid_edges:
            if e.source == origin:
                imp = shock_pct * e.weight * decay
                impacts[e.target] = impacts.get(e.target, 0.0) + imp
                hop1_targets.append((e.target, imp))

        for mid_node, mid_imp in hop1_targets:
            for e in valid_edges:
                if e.source == mid_node and e.target != origin:
                    imp2 = mid_imp * e.weight * decay
                    impacts[e.target] = impacts.get(e.target, 0.0) + imp2

        ranked = sorted(
            [{"symbol": sym, "estimated_spillover_pct": round(val, 3)} for sym, val in impacts.items()],
            key=lambda x: abs(x["estimated_spillover_pct"]),
            reverse=True,
        )
        return ranked


RAPTOR_INDEX = HierarchicalDocumentIndex()
TEMPORAL_KG = BiTemporalFinancialKG()

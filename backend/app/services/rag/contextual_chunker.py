"""Wave 1: Corpus-Aligned SEC/NSE Filing Chunker, Contextual Retrieval & Claim Groundedness."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

SECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Item 1A: Risk Factors", re.compile(r"\b(item\s*1a\.?|risk\s+factors)\b", re.IGNORECASE)),
    ("Item 7: MD&A", re.compile(r"\b(item\s*7\.?|management['’]s\s+discussion|md&a)\b", re.IGNORECASE)),
    ("Item 8: Financial Statements", re.compile(r"\b(item\s*8\.?|consolidated\s+statements?|balance\s+sheet|income\s+statement)\b", re.IGNORECASE)),
    ("Ind-AS / Notes", re.compile(r"\b(ind-?as|notes\s+to\s+(the\s+)?financial\s+statements|segment\s+reporting)\b", re.IGNORECASE)),
    ("Guidance & Outlook", re.compile(r"\b(guidance|outlook|forward-looking|capex\s+plan)\b", re.IGNORECASE)),
)


@dataclass(frozen=True)
class ContextualChunk:
    chunk_id: str
    section: str
    header: str
    content: str
    contextualized_text: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "section": self.section,
            "header": self.header,
            "content": self.content,
            "contextualized_text": self.contextualized_text,
        }


def detect_filing_section(text: str) -> str:
    head = text[:300]
    for label, pattern in SECTION_PATTERNS:
        if pattern.search(head):
            return label
    return "General Disclosure"


def build_contextual_chunks(
    text: str,
    *,
    company: str,
    symbol: str,
    filing_type: str = "Filing",
    period: str = "Latest",
    chunk_chars: int = 900,
    overlap: int = 120,
) -> list[ContextualChunk]:
    """Split SEC/NSE filings preserving section context and prepending Contextual Retrieval headers."""
    cleaned = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[ContextualChunk] = []
    cur_section = "General Disclosure"
    buf = ""
    idx = 0

    for para in paragraphs:
        detected = detect_filing_section(para)
        section_changed = detected != "General Disclosure" and detected != cur_section

        if buf and (section_changed or len(buf) + len(para) + 2 > chunk_chars):
            header = f"[{company} ({symbol.upper()}) | {filing_type} | {period} | {cur_section}]"
            chunks.append(
                ContextualChunk(
                    chunk_id=f"{symbol.upper()}-C{idx:03d}",
                    section=cur_section,
                    header=header,
                    content=buf,
                    contextualized_text=f"{header}\n{buf}",
                )
            )
            idx += 1
            tail = "" if section_changed else (buf[-overlap:] if overlap > 0 and len(buf) > overlap else "")
            if section_changed:
                cur_section = detected
            buf = f"{tail}\n{para}".strip() if tail else para
        else:
            if section_changed:
                cur_section = detected
            buf = f"{buf}\n\n{para}".strip() if buf else para

    if buf:
        header = f"[{company} ({symbol.upper()}) | {filing_type} | {period} | {cur_section}]"
        chunks.append(
            ContextualChunk(
                chunk_id=f"{symbol.upper()}-C{idx:03d}",
                section=cur_section,
                header=header,
                content=buf,
                contextualized_text=f"{header}\n{buf}",
            )
        )
    return chunks


def verify_claim_groundedness(claim: str, evidence_texts: list[str]) -> dict[str, Any]:
    """Deterministic lexical + numeric groundedness check against retrieved evidence."""
    claim_clean = claim.strip()
    if not claim_clean or not evidence_texts:
        return {"grounded": False, "overlap_score": 0.0, "numeric_match": False}

    corpus = " ".join(evidence_texts).lower()
    tokens = [t for t in re.findall(r"[a-z0-9.%]+", claim_clean.lower()) if len(t) >= 3]
    if not tokens:
        return {"grounded": False, "overlap_score": 0.0, "numeric_match": False}

    matched = sum(1 for t in tokens if t in corpus)
    overlap_score = matched / len(tokens)

    nums_in_claim = re.findall(r"\d+(?:\.\d+)?%?", claim_clean)
    numeric_match = all(n in corpus for n in nums_in_claim) if nums_in_claim else True
    grounded = overlap_score >= 0.45 and numeric_match
    return {
        "grounded": grounded,
        "overlap_score": round(overlap_score, 3),
        "numeric_match": numeric_match,
    }

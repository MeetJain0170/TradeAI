"""10-Year Qualitative News & Filings Intelligence Engine.

Grounded in:
- Tetlock (2011, Review of Financial Studies): Stale News & Jaccard Novelty Scoring
- 64-bit SimHash (Charikar): Fast near-duplicate wire reprint collapsing
- Entity Salience Filtering: PRIMARY_SUBJECT vs SECONDARY_RELEVANT vs PASSING_MENTION
- Loughran & McDonald (2011, Journal of Finance): 5-Dimension Financial NLP
  (Positive/Strategic, Negative, Uncertainty, Litigious, Constraining)
- Cohen, Malloy & Nguyen (2020, Lazy Prices) & Philip Fisher (Scuttlebutt):
  10-Year Multi-Horizon Corporate Arc (0-3M, 3-12M, 1-3Y, 3-10Y) & Governance Red-Flag Gate
"""

from __future__ import annotations

import contextlib
import hashlib
import re
from datetime import UTC, datetime
from typing import Any


# ---------------------------------------------------------------------------
# 1. Passing-Mention / Market-Wrap / Listicle Patterns (Excluded from Decision)
# ---------------------------------------------------------------------------
_PASSING_MENTION_PATTERNS = (
    r"\bsensex\b.*(falls|rises|jumps|slips|gains|tumbles|ends|opens|closes)",
    r"\bnifty\b.*(falls|rises|jumps|slips|gains|tumbles|ends|opens|closes)",
    r"\bstocks to watch\b",
    r"\bstocks in focus\b",
    r"\btop \d+ stocks\b",
    r"\b\d+ stocks to buy\b",
    r"\bmarket wrap\b",
    r"\bmarket live\b",
    r"\bclosing bell\b",
    r"\bopening bell\b",
    r"\bwall street (falls|rises|ends|opens)\b",
    r"\bdow,? s&p\b",
    r"\btrading window closure\b",
    r"\bclosure of trading window\b",
    r"\bloss of share certificate\b",
    r"\bscrutinizer.?s report\b",
)

# ---------------------------------------------------------------------------
# 2. Loughran & McDonald (2011) 5-Dimension Financial Lexicons
# ---------------------------------------------------------------------------
_LM_STRATEGIC_POSITIVE = (
    "order win",
    "contract award",
    "bagging",
    "new plant",
    "commissioning",
    "capacity expansion",
    "capex",
    "acquisition",
    "controlling stake",
    "joint venture",
    "strategic partnership",
    "record profit",
    "record revenue",
    "margin expansion",
    "beats estimates",
    "raises guidance",
    "guidance raised",
    "debt reduction",
    "debt free",
    "upgrade",
    "export order",
    "new product launch",
    "turnaround",
    "buyback",
    "fda approval",
    "patent granted",
)

_LM_NEGATIVE = (
    "misses estimates",
    "cuts guidance",
    "guidance cut",
    "profit falls",
    "profit drops",
    "revenue falls",
    "margin contraction",
    "downgrade",
    "plant shutdown",
    "recall",
    "layoffs",
    "impairment",
    "write-off",
    "loss widens",
    "net loss",
    "order cancellation",
    "strike",
    "supply disruption",
)

_LM_UNCERTAINTY = (
    "uncertain",
    "uncertainty",
    "headwinds",
    "cautious outlook",
    "volatile",
    "delayed",
    "postponed",
    "pending approval",
    "unclear",
    "visibility remains low",
)

_LM_LITIGIOUS_GOVERNANCE = (
    "sebi notice",
    "sebi probe",
    "sebi order",
    "sebi penalty",
    "sec investigation",
    "sec probe",
    "fraud",
    "accounting irregularity",
    "auditor resigns",
    "auditor resignation",
    "tax raid",
    "ed raid",
    "antitrust",
    "class action",
    "whistleblower",
    "insider trading",
    "promoter dispute",
    "governance lapse",
    "enforcement action",
    "show cause notice",
    "criminal complaint",
)

_LM_CONSTRAINING = (
    "default",
    "debt default",
    "covenant breach",
    "liquidity crunch",
    "insolvency",
    "bankruptcy",
    "nclt",
    "chapter 11",
    "pledge invoked",
    "credit rating downgrade",
    "going concern",
)


# ---------------------------------------------------------------------------
# 3. Fast 64-bit SimHash & 3-Gram Jaccard Novelty (Tetlock 2011)
# ---------------------------------------------------------------------------
def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]{2,}", text.lower())


def simhash64(text: str) -> int:
    """Compute a 64-bit SimHash fingerprint for fast near-duplicate detection."""
    tokens = _tokenize(text)
    if not tokens:
        return 0
    v = [0] * 64
    for tok in tokens:
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "big")
        for bit in range(64):
            if (h >> bit) & 1:
                v[bit] += 1
            else:
                v[bit] -= 1
    out = 0
    for bit in range(64):
        if v[bit] >= 0:
            out |= 1 << bit
    return out


def hamming_distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def jaccard_3gram(text_a: str, text_b: str) -> float:
    ta, tb = _tokenize(text_a), _tokenize(text_b)
    if len(ta) < 3 or len(tb) < 3:
        sa, sb = set(ta), set(tb)
    else:
        sa = {" ".join(ta[i : i + 3]) for i in range(len(ta) - 2)}
        sb = {" ".join(tb[i : i + 3]) for i in range(len(tb) - 2)}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


# ---------------------------------------------------------------------------
# 4. Entity Salience Classifier (Primary Subject vs Passing Mention)
# ---------------------------------------------------------------------------
def classify_entity_salience(
    title: str,
    content: str,
    *,
    symbol: str,
    canonical_name: str,
) -> tuple[str, float]:
    """Return (salience_tier, weight) in {PRIMARY_SUBJECT, SECONDARY_RELEVANT, PASSING_MENTION}."""
    t_low = (title or "").lower().strip()
    c_low = (content or "")[:1500].lower()

    # Check market-wrap / listicle / compliance noise patterns first
    for pat in _PASSING_MENTION_PATTERNS:
        if re.search(pat, t_low):
            return "PASSING_MENTION", 0.0

    # Build clean entity aliases
    base_sym = symbol.split(".")[0].lower().strip()
    name_tokens = [
        w
        for w in re.findall(r"[a-z0-9]+", (canonical_name or "").lower())
        if w not in ("ltd", "limited", "inc", "corp", "corporation", "plc", "co", "company", "india", "the", "of", "and")
        and len(w) >= 3
    ]
    aliases = [a for a in ([base_sym] + name_tokens[:2]) if len(a) >= 2]

    title_hits = sum(1 for a in aliases if re.search(rf"\b{re.escape(a)}\b", t_low))
    body_hits = sum(len(re.findall(rf"\b{re.escape(a)}\b", c_low)) for a in aliases)

    # Multi-company comma/semicolon listicle check in headline (e.g., "TCS, Infosys, Wipro, HCL...")
    comma_count = t_low.count(",")
    if comma_count >= 2 and title_hits > 0 and body_hits <= 2:
        return "PASSING_MENTION", 0.0

    if title_hits >= 1:
        return "PRIMARY_SUBJECT", 1.0
    if body_hits >= 3:
        return "SECONDARY_RELEVANT", 0.45
    return "PASSING_MENTION", 0.0


def _horizon_bucket(age_days: float) -> tuple[str, float]:
    """Map article age to 10-year multi-horizon bucket & recency weight."""
    if age_days <= 90:
        return "0_3M", 1.00
    if age_days <= 365:
        return "3_12M", 0.72
    if age_days <= 1095:
        return "1_3Y", 0.48
    return "3_10Y", 0.30


def _parse_age_days(published_at: Any, now_utc: datetime) -> float:
    if isinstance(published_at, datetime):
        dt = published_at if published_at.tzinfo else published_at.replace(tzinfo=UTC)
        return max(0.0, (now_utc - dt).total_seconds() / 86400.0)
    if isinstance(published_at, str) and published_at.strip():
        with contextlib.suppress(Exception):
            raw = published_at.strip().replace("Z", "+00:00")
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return max(0.0, (now_utc - dt).total_seconds() / 86400.0)
    return 30.0


def analyze_qualitative_intelligence(
    items: list[Any],
    *,
    symbol: str,
    canonical_name: str,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Run 5-layer qualitative intelligence across up to 10 years of articles & filings."""
    now = now_utc or datetime.now(UTC)

    # Layer 1 & 2: Deduplicate syndicated reprints (SimHash + Jaccard) & Filter Passing Mentions
    canonical_stories: list[dict[str, Any]] = []
    passing_mentions_dropped = 0
    reprints_collapsed = 0
    seen_hashes: list[tuple[int, str, int]] = []  # (simhash, text, story_idx)

    for item in items:
        title = str(getattr(item, "title", "") or (item.get("title", "") if isinstance(item, dict) else ""))
        content = str(getattr(item, "content", "") or (item.get("content", "") if isinstance(item, dict) else ""))
        source = str(getattr(item, "source", "") or (item.get("source", "") if isinstance(item, dict) else "Unknown"))
        pub = getattr(item, "published_at", None) if not isinstance(item, dict) else item.get("published_at")

        salience, sal_w = classify_entity_salience(
            title, content, symbol=symbol, canonical_name=canonical_name
        )
        if salience == "PASSING_MENTION" or sal_w <= 0.0:
            passing_mentions_dropped += 1
            continue

        fp_text = f"{title} {content[:350]}"
        sh = simhash64(fp_text)
        dup_idx: int | None = None
        for prev_sh, prev_text, s_idx in seen_hashes:
            if hamming_distance(sh, prev_sh) <= 3 or jaccard_3gram(title, prev_text) >= 0.55:
                dup_idx = s_idx
                break

        if dup_idx is not None:
            canonical_stories[dup_idx]["reprint_count"] += 1
            reprints_collapsed += 1
            continue

        age_days = _parse_age_days(pub, now)
        bucket, bucket_w = _horizon_bucket(age_days)
        lowered = f"{title} {content[:1800]}".lower()

        # Layer 3: Loughran-McDonald 5-Dimension Scoring
        pos_hits = [t for t in _LM_STRATEGIC_POSITIVE if t in lowered]
        neg_hits = [t for t in _LM_NEGATIVE if t in lowered]
        unc_hits = [t for t in _LM_UNCERTAINTY if t in lowered]
        lit_hits = [t for t in _LM_LITIGIOUS_GOVERNANCE if t in lowered]
        con_hits = [t for t in _LM_CONSTRAINING if t in lowered]

        raw_pol = (
            0.35 * min(3, len(pos_hits))
            - 0.35 * min(3, len(neg_hits))
            - 0.12 * min(2, len(unc_hits))
            - 0.45 * min(2, len(lit_hits))
            - 0.45 * min(2, len(con_hits))
        )
        raw_pol = max(-1.0, min(1.0, raw_pol))

        materiality = (
            "TIER_1_STRATEGIC_OR_GOV"
            if (pos_hits or lit_hits or con_hits)
            else "TIER_2_MATERIAL"
            if (neg_hits or unc_hits)
            else "TIER_3_GENERAL"
        )
        mat_w = 1.35 if materiality == "TIER_1_STRATEGIC_OR_GOV" else 1.0 if materiality == "TIER_2_MATERIAL" else 0.55

        story_idx = len(canonical_stories)
        seen_hashes.append((sh, title, story_idx))
        canonical_stories.append(
            {
                "title": title,
                "source": source,
                "age_days": round(age_days, 1),
                "bucket": bucket,
                "salience": salience,
                "materiality": materiality,
                "polarity": round(raw_pol, 3),
                "weight": round(sal_w * bucket_w * mat_w, 3),
                "reprint_count": 1,
                "pos_hits": pos_hits[:3],
                "neg_hits": neg_hits[:3],
                "litigious_hits": lit_hits[:3],
                "constraining_hits": con_hits[:3],
                "uncertainty_hits": unc_hits[:2],
            }
        )

    # Layer 4: 10-Year Multi-Horizon Aggregation & Corporate Arc
    bucket_counts = {"0_3M": 0, "3_12M": 0, "1_3Y": 0, "3_10Y": 0}
    bucket_pol: dict[str, list[float]] = {"0_3M": [], "3_12M": [], "1_3Y": [], "3_10Y": []}
    governance_red_flags: list[str] = []
    strategic_catalysts: list[str] = []
    distinct_sources: set[str] = set()

    total_w = 0.0
    weighted_sum = 0.0
    pos_n = neg_n = neu_n = 0

    for st in canonical_stories:
        b = st["bucket"]
        bucket_counts[b] += 1
        bucket_pol[b].append(st["polarity"])
        distinct_sources.add(st["source"])

        w = st["weight"]
        total_w += w
        weighted_sum += st["polarity"] * w

        if st["polarity"] >= 0.15:
            pos_n += 1
        elif st["polarity"] <= -0.15:
            neg_n += 1
        else:
            neu_n += 1

        if st["litigious_hits"] or st["constraining_hits"]:
            flag = f"{st['source']} ({b.replace('_', '-')}): {st['title'][:95]}"
            if flag not in governance_red_flags:
                governance_red_flags.append(flag)
        if st["pos_hits"] and st["salience"] == "PRIMARY_SUBJECT":
            cat = f"{st['source']} ({b.replace('_', '-')}): {st['title'][:95]}"
            if cat not in strategic_catalysts:
                strategic_catalysts.append(cat)

    composite = round(weighted_sum / total_w, 4) if total_w > 0 else 0.0
    governance_gate = len(governance_red_flags) >= 1
    if governance_gate and composite > 0.12:
        composite = 0.12

    recent_avg = (
        sum(bucket_pol["0_3M"]) / len(bucket_pol["0_3M"])
        if bucket_pol["0_3M"]
        else composite
    )
    older_list = bucket_pol["1_3Y"] + bucket_pol["3_10Y"]
    older_avg = sum(older_list) / len(older_list) if older_list else recent_avg

    if governance_gate:
        corporate_arc = "GOVERNANCE_OR_REGULATORY_ALERT"
    elif recent_avg >= 0.15 and older_avg >= 0.10:
        corporate_arc = "CONSISTENT_EXECUTION_COMPOUNDER"
    elif recent_avg >= 0.15 and older_avg < 0.0:
        corporate_arc = "IMPROVING_TURNAROUND"
    elif recent_avg <= -0.15:
        corporate_arc = "DETERIORATING_NARRATIVE"
    else:
        corporate_arc = "STEADY_OR_MIXED_NARRATIVE"

    oldest_days = max((st["age_days"] for st in canonical_stories), default=0.0)
    span_years = round(oldest_days / 365.25, 1)

    # Sort canonical stories by weight descending so LLM gets highest-salience stories first
    curated_stories = sorted(canonical_stories, key=lambda x: x["weight"], reverse=True)

    return {
        "composite_score": composite,
        "corporate_arc": corporate_arc,
        "governance_gate_triggered": governance_gate,
        "governance_red_flags": governance_red_flags[:4],
        "strategic_catalysts": strategic_catalysts[:5],
        "horizon_buckets": bucket_counts,
        "span_years": span_years,
        "oldest_age_days": round(oldest_days, 1),
        "canonical_count": len(canonical_stories),
        "passing_mentions_dropped": passing_mentions_dropped,
        "reprints_collapsed": reprints_collapsed,
        "source_breadth": len(distinct_sources),
        "positive": pos_n,
        "neutral": neu_n,
        "negative": neg_n,
        "curated_stories": curated_stories[:16],
    }

"""Curated Institutional Technical Analysis Playbook (RAG Knowledge Base).

Distills battle-tested rules from authoritative technical analysis literature
(Murphy, Bollinger, Wilder, Nison, Minervini, O'Neil, Elder, Appel, Shannon,
Dennis/Eckhardt, Hosoda) for real-time retrieval by ChartPatternAgent and
TechnicalAnalysisAgent without polluting company-specific Evidence Gate items.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class TAPlaybookRule:
    id: str
    book: str
    author: str
    topic: str
    tags: tuple[str, ...]
    rule: str
    action_bias: str


TA_PLAYBOOK_RULES: tuple[TAPlaybookRule, ...] = (
    TAPlaybookRule(
        id="ta_murphy_ma_alignment",
        book="Technical Analysis of the Financial Markets",
        author="John J. Murphy",
        topic="Moving Average Trend Alignment",
        tags=("ma_bull_stack", "above_50dma", "above_200dma", "trend_up"),
        rule=(
            "When Price > EMA20 > EMA50 > SMA200 with rising slopes, the primary trend is firmly bullish; "
            "pullbacks to EMA20/EMA50 offer higher-probability entries than chasing vertical extensions."
        ),
        action_bias="BULLISH",
    ),
    TAPlaybookRule(
        id="ta_murphy_ma_bear_stack",
        book="Technical Analysis of the Financial Markets",
        author="John J. Murphy",
        topic="Downtrend Resistance Stack",
        tags=("ma_bear_stack", "below_50dma", "below_200dma", "trend_down"),
        rule=(
            "When Price < EMA20 < EMA50 < SMA200, moving averages act as overhead dynamic resistance; "
            "rallies into EMA20/EMA50 frequently fail unless reclaimed on expanding volume."
        ),
        action_bias="BEARISH",
    ),
    TAPlaybookRule(
        id="ta_bollinger_squeeze",
        book="Bollinger on Bollinger Bands",
        author="John Bollinger",
        topic="Bollinger / TTM Volatility Squeeze",
        tags=("ttm_squeeze", "bb_squeeze", "nr7", "inside_bar"),
        rule=(
            "Periods of low volatility (Bollinger Bands compressing inside Keltner Channels or tight BB Width) "
            "consistently precede explosive directional expansion; trade the confirmed band breakout with volume."
        ),
        action_bias="BREAKOUT_WATCH",
    ),
    TAPlaybookRule(
        id="ta_bollinger_walk_vs_fade",
        book="Bollinger on Bollinger Bands",
        author="John Bollinger",
        topic="Walking the Band vs Mean Reversion",
        tags=("bb_upper_touch", "bb_lower_touch", "adx_strong", "adx_weak"),
        rule=(
            "A tag of the upper Bollinger Band (%B > 0.95) is NOT an automatic sell when ADX > 25 - strong trends "
            "'walk the band'. Mean-reversion fades at outer bands only work reliably when ADX < 20 (range-bound)."
        ),
        action_bias="CONTEXTUAL",
    ),
    TAPlaybookRule(
        id="ta_wilder_adx_regime",
        book="New Concepts in Technical Trading Systems",
        author="J. Welles Wilder",
        topic="ADX-14 Trend Strength Filter",
        tags=("adx_strong", "adx_weak", "adx_extreme", "di_bull", "di_bear"),
        rule=(
            "ADX < 20 signals a non-trending, choppy market where trend-following breakouts whipsaw. "
            "ADX 25–45 confirms a tradable directional trend aligned with +DI vs -DI; ADX > 45 warns of mature trend exhaustion."
        ),
        action_bias="FILTER",
    ),
    TAPlaybookRule(
        id="ta_wilder_rsi_divergence",
        book="New Concepts in Technical Trading Systems",
        author="J. Welles Wilder",
        topic="RSI Divergence & Regime Shifts",
        tags=("rsi_bull_div", "rsi_bear_div", "rsi_overbought", "rsi_oversold"),
        rule=(
            "Bearish RSI divergence (price makes a higher high while RSI makes a lower high) warns of fading buying power; "
            "bullish RSI divergence (lower price low with higher RSI low) signals capitulation and impending reversal."
        ),
        action_bias="REVERSAL",
    ),
    TAPlaybookRule(
        id="ta_nison_candlesticks",
        book="Japanese Candlestick Charting Techniques",
        author="Steve Nison",
        topic="Candlestick Location & Confirmation",
        tags=("hammer", "shooting_star", "bullish_engulfing", "bearish_engulfing", "morning_star", "evening_star", "doji"),
        rule=(
            "Reversal candles (Hammer, Engulfing, Morning/Evening Star, Shooting Star) carry highest reliability ONLY "
            "at structural extremes (Bollinger bands, 50/200-DMA, or prior swing pivots) and require follow-through volume."
        ),
        action_bias="REVERSAL",
    ),
    TAPlaybookRule(
        id="ta_minervini_stage2_vcp",
        book="Trade Like a Stock Market Wizard",
        author="Mark Minervini",
        topic="Stage 2 Trend Template & VCP",
        tags=("above_50dma", "above_200dma", "ttm_squeeze", "donchian_breakout", "ma_bull_stack"),
        rule=(
            "Stage 2 institutional accumulation requires price above both 50-DMA and 200-DMA, followed by "
            "Volatility Contraction (shrinking daily ranges & dry volume) before breaking pivot highs on heavy volume."
        ),
        action_bias="BULLISH",
    ),
    TAPlaybookRule(
        id="ta_oneil_volume_breakout",
        book="How to Make Money in Stocks",
        author="William O'Neil",
        topic="Institutional Breakout Volume",
        tags=("donchian_breakout", "volume_surge", "obv_bull"),
        rule=(
            "Valid breakouts to new 20-day or 52-week highs require volume at least 40% above 20-day average; "
            "low-volume breakouts lack institutional sponsorship and frequently fail back into the base."
        ),
        action_bias="BULLISH",
    ),
    TAPlaybookRule(
        id="ta_elder_triple_screen",
        book="Trading for a Living",
        author="Alexander Elder",
        topic="Triple Screen Alignment",
        tags=("macd_bull", "macd_bear", "rsi_oversold", "rsi_overbought", "above_200dma"),
        rule=(
            "Trade in the direction of the primary trend tide (200-DMA / MACD), use short-term oscillator waves "
            "(RSI / Stochastic) to enter on pullbacks against the tide rather than chasing extended moves."
        ),
        action_bias="ALIGNED",
    ),
    TAPlaybookRule(
        id="ta_appel_macd",
        book="Technical Analysis: Power Tools for Active Investors",
        author="Gerald Appel",
        topic="MACD Zero-Line & Histogram Momentum",
        tags=("macd_bull", "macd_bear", "macd_hist_rising", "macd_hist_falling"),
        rule=(
            "MACD crossovers above the zero line carry higher trend persistence than counter-trend crosses below zero; "
            "histogram slope inflection anticipates line crossovers 2–4 bars early."
        ),
        action_bias="MOMENTUM",
    ),
    TAPlaybookRule(
        id="ta_shannon_vwap",
        book="Maximum Trading Gains with Anchored VWAP",
        author="Brian Shannon",
        topic="Institutional VWAP Control",
        tags=("above_vwap", "below_vwap", "vwap_pullback"),
        rule=(
            "VWAP represents the volume-weighted average institutional cost basis; buyers control the tape above rising VWAP, "
            "while persistent closes below falling VWAP signal institutional distribution."
        ),
        action_bias="INSTITUTIONAL",
    ),
    TAPlaybookRule(
        id="ta_hosoda_ichimoku",
        book="Ichimoku Kinko Hyo",
        author="Goichi Hosoda",
        topic="Ichimoku Cloud Equilibrium",
        tags=("ichimoku_bull", "ichimoku_bear", "ichimoku_cloud"),
        rule=(
            "Price above the Kumo cloud with Tenkan-sen > Kijun-sen confirms bullish equilibrium; price inside the cloud "
            "signifies equilibrium/chop where breakout conviction should be downgraded."
        ),
        action_bias="EQUILIBRIUM",
    ),
    TAPlaybookRule(
        id="ta_supertrend_trail",
        book="Institutional ATR Trend Systems",
        author="Olivier Seban / Wilder ATR",
        topic="SuperTrend (10, 3x ATR) Trailing Regime",
        tags=("supertrend_bull", "supertrend_bear", "adx_strong"),
        rule=(
            "SuperTrend adapts stops to realized volatility (3×ATR); staying above SuperTrend with ADX > 22 keeps "
            "winners riding through normal pullbacks while flipping cleanly on structural breaks."
        ),
        action_bias="TREND",
    ),
    # --- Expanded Candlestick, Market Structure & Fundamental Valuation Manuals ---
    TAPlaybookRule(
        id="ta_nison_morning_evening_star",
        book="Japanese Candlestick Charting Techniques",
        author="Steve Nison",
        topic="Morning Star & Evening Star 3-Bar Reversals",
        tags=("morning_star", "evening_star", "rsi_oversold", "rsi_overbought"),
        rule=(
            "A Morning Star (tall red bar, small star/doji, strong green close above the midpoint of bar 1) marks "
            "seller exhaustion at demand zones; an Evening Star marks institutional distribution at swing highs."
        ),
        action_bias="REVERSAL",
    ),
    TAPlaybookRule(
        id="ta_nison_marubozu_harami",
        book="Beyond Candlesticks",
        author="Steve Nison",
        topic="Marubozu Conviction vs Harami Inside Indecision",
        tags=("marubozu", "inside_bar", "harami", "nr7", "volume_surge"),
        rule=(
            "Full-body Marubozu candles closing near session highs on >1.5x volume confirm institutional initiative; "
            "Harami/Inside Bars signal temporary equilibrium before directional expansion."
        ),
        action_bias="BREAKOUT_WATCH",
    ),
    TAPlaybookRule(
        id="ta_wyckoff_accumulation",
        book="Studies in Tape Reading & Wyckoff Method",
        author="Richard D. Wyckoff",
        topic="Wyckoff Spring, Sign of Strength & Accumulation",
        tags=("volume_surge", "obv_bull", "above_vwap", "hammer", "donchian_breakout"),
        rule=(
            "True institutional accumulation exhibits shrinking volume on pullbacks (dry supply) and expanding volume "
            "on upward thrusts (Sign of Strength). A false breakdown below range lows (Spring) that rapidly reclaims "
            "support often precedes major mark-up waves."
        ),
        action_bias="BULLISH",
    ),
    TAPlaybookRule(
        id="ta_weinstein_stages",
        book="Secrets for Profiting in Bull and Bear Markets",
        author="Stan Weinstein",
        topic="Four-Stage Market Cycle Analysis",
        tags=("above_200dma", "below_200dma", "ma_bull_stack", "ma_bear_stack"),
        rule=(
            "Avoid long swings in Stage 4 downtrends (below a declining 30-week/150-day SMA); highest-expectancy "
            "entries occur only at the Stage 1→Stage 2 breakout above flattening long-term moving averages on volume."
        ),
        action_bias="FILTER",
    ),
    TAPlaybookRule(
        id="ta_bulkowski_measured_move",
        book="Encyclopedia of Chart Patterns",
        author="Thomas N. Bulkowski",
        topic="Flag / Coil Breakout & Throwback Behavior",
        tags=("ttm_squeeze", "bb_squeeze", "donchian_breakout", "above_50dma"),
        rule=(
            "Tight high-and-tight flags after an initial impulse leg resolve in the prior trend direction ~70% of the "
            "time; initial pullbacks ('throwbacks') to the breakout neckline on declining volume offer low-risk adds."
        ),
        action_bias="BULLISH",
    ),
    TAPlaybookRule(
        id="fund_graham_margin_of_safety",
        book="The Intelligent Investor",
        author="Benjamin Graham",
        topic="Margin of Safety & Leverage Discipline",
        tags=("fund_value", "fund_leverage", "fund_safety", "pe_low", "debt_high"),
        rule=(
            "Intrinsic value must materially exceed market price to provide a Margin of Safety against forecast error. "
            "Elevated debt-to-equity combined with compressed interest coverage erodes margin of safety in downturns."
        ),
        action_bias="FUNDAMENTAL",
    ),
    TAPlaybookRule(
        id="fund_buffett_moat_roic",
        book="The Warren Buffett Way & Berkshire Letters",
        author="Robert Hagstrom / Warren Buffett",
        topic="Economic Moat, ROE/ROIC & Free Cash Flow Conversion",
        tags=("fund_moat", "fund_roe_high", "fund_fcf_strong", "fund_margin_high"),
        rule=(
            "Durable competitive advantages (Moats) manifest as sustained high Return on Equity (>15%), wide operating "
            "margins, and free cash flow consistently tracking or exceeding net income without excessive financial leverage."
        ),
        action_bias="FUNDAMENTAL",
    ),
    TAPlaybookRule(
        id="fund_lynch_garp_peg",
        book="One Up On Wall Street",
        author="Peter Lynch",
        topic="Growth at a Reasonable Price (PEG Discipline)",
        tags=("fund_peg", "fund_growth", "pe_high", "pe_low"),
        rule=(
            "Fairly valued growth equities typically trade near a PEG ratio (P/E divided by annual earnings/sales growth) "
            "of 1.0–1.5; multiples above 45–60x require durable >30% compounding or face severe multiple compression."
        ),
        action_bias="FUNDAMENTAL",
    ),
    TAPlaybookRule(
        id="fund_piotroski_fscore",
        book="Value Investing: The Use of Historical Financial Statement Information",
        author="Joseph D. Piotroski",
        topic="Financial Health & Accrual Quality Check",
        tags=("fund_qoq_weak", "fund_qoq_strong", "fund_fcf_negative", "fund_fcf_strong"),
        rule=(
            "Sequential deterioration in operating margins, negative operating/free cash flow relative to reported net "
            "income (weak accruals), and rising leverage warn of fundamental value traps even at low nominal P/E."
        ),
        action_bias="FUNDAMENTAL",
    ),
)


def retrieve_ta_playbook_rules(
    active_tags: list[str],
    *,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Retrieve the highest-matching technical analysis textbook rules (<1ms, zero network)."""
    if not active_tags:
        return []
    tag_set = {t.strip().lower() for t in active_tags if t}
    scored: list[tuple[int, TAPlaybookRule]] = []
    for rule in TA_PLAYBOOK_RULES:
        overlap = len(tag_set.intersection(rule.tags))
        if overlap > 0:
            scored.append((overlap, rule))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [
        {
            "id": r.id,
            "citation": f"{r.author} ({r.book})",
            "topic": r.topic,
            "rule": r.rule,
            "action_bias": r.action_bias,
            "matched_signals": sorted(tag_set.intersection(r.tags)),
        }
        for _, r in scored[:top_k]
    ]


async def ensure_ta_playbook_indexed_in_qdrant(rag_service: Any) -> int:
    """Optionally index TA Playbook chapters into a separate Qdrant collection for semantic lookup."""
    try:
        from app.domain.schemas.rag import (
            CorpusOrigin,
            DocumentType,
            RAGDocument,
            RAGIngestRequest,
        )

        ingested = 0
        for r in TA_PLAYBOOK_RULES:
            req = RAGIngestRequest(
                document=RAGDocument(
                    id=r.id,
                    title=f"{r.topic} - {r.author} ({r.book})",
                    content=f"{r.topic} ({r.author}, {r.book}): {r.rule}",
                    source=f"TA Playbook: {r.author}",
                    source_url=f"playbook://{r.id}",
                    symbol="TA_PLAYBOOK",
                    company="Technical Analysis Playbook",
                    document_type=DocumentType.KNOWLEDGE,
                    corpus_origin=CorpusOrigin.PERSISTENT,
                    metadata={
                        "playbook": True,
                        "author": r.author,
                        "book": r.book,
                        "tags": list(r.tags),
                    },
                )
            )
            await rag_service.ingest(req)
            ingested += 1
        return ingested
    except Exception:
        return 0

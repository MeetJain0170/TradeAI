"""Same-Sector Peer Intelligence Service for Macro & Relative Valuation Benchmarking."""

from __future__ import annotations

import asyncio
import time
from typing import Any

import numpy as np
import yfinance as yf

# Curated liquid fallback peers per sector when NIFTY500/SP500 sector tags are sparse
_FALLBACK_PEERS: dict[str, list[str]] = {
    "energy_in": ["RELIANCE.NS", "ONGC.NS", "IOC.NS", "BPCL.NS", "GAIL.NS"],
    "it_in": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS"],
    "bank_in": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
    "auto_in": ["MARUTI.NS", "M&M.NS", "TATAMOTORS.NS", "BAJAJ-AUTO.NS", "EICHERMOT.NS"],
    "pharma_in": ["SUNPHARMA.NS", "CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS", "LUPIN.NS"],
    "fmcg_in": ["ITC.NS", "HINDUNILVR.NS", "NESTLEIND.NS", "BRITANNIA.NS", "DABUR.NS"],
    "hospitality_in": ["INDHOTEL.NS", "EIHOTEL.NS", "CHALET.NS", "LEMONTREE.NS", "TAJGVK.NS"],
    "materials_in": ["HINDALCO.NS", "VEDL.NS", "NATIONALUM.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "HINDCOPPER.NS"],
    "tech_us": ["NVDA", "AAPL", "MSFT", "AVGO", "AMD", "GOOGL"],
    "software_us": ["MSFT", "CRM", "NOW", "WDAY", "HUBS", "ADBE"],
    "semi_us": ["NVDA", "AMD", "AVGO", "QCOM", "INTC", "TXN"],
    "bank_us": ["JPM", "BAC", "WFC", "GS", "MS"],
    "health_us": ["LLY", "UNH", "JNJ", "ABBV", "MRK"],
    "biotech_us": ["AMGN", "GILD", "VRTX", "REGN", "BIIB", "MRNA"],
    "restaurants_us": ["MCD", "SBUX", "CMG", "YUM", "DPZ", "QSR"],
    "consumer_us": ["AMZN", "WMT", "COST", "HD", "MCD", "SBUX"],
}

_PEER_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 900.0


def _pick_peers_sync(symbol: str, region: str, sector: str, industry: str, limit: int | None = None) -> list[str]:
    sym = symbol.strip().upper()
    reg = region.strip().upper() or ("IN" if sym.endswith((".NS", ".BO")) else "US")
    sec_low = f"{sector} {industry}".lower()

    try:
        from app.services.intelligence.scanner import _load_universes_sync

        in_meta, us_meta = _load_universes_sync()
        pool = in_meta if reg == "IN" else us_meta
        exact: list[str] = []
        fuzzy: list[str] = []
        sec_tokens = [t for t in sec_low.replace("&", " ").split() if len(t) >= 4 and t not in {"equities", "broad", "market"}]
        for cand, meta in pool.items():
            if cand == sym:
                continue
            c_sec = str(meta.get("sector") or "").lower()
            if sector and c_sec == sector.lower():
                exact.append(cand)
            elif sec_tokens and any(tok in c_sec for tok in sec_tokens):
                fuzzy.append(cand)
        combined = exact if len(exact) >= 3 else (exact + [x for x in fuzzy if x not in exact])
        picked = combined if limit is None or limit <= 0 else combined[:limit]
        if len(picked) >= 3:
            return picked
    except Exception:
        pass

    if reg == "IN":
        if any(k in sec_low for k in ("oil", "gas", "energy", "petro")):
            cands = _FALLBACK_PEERS["energy_in"]
        elif any(k in sec_low for k in ("tech", "software", "it ")):
            cands = _FALLBACK_PEERS["it_in"]
        elif any(k in sec_low for k in ("bank", "financ")):
            cands = _FALLBACK_PEERS["bank_in"]
        elif any(k in sec_low for k in ("auto", "vehicle")):
            cands = _FALLBACK_PEERS["auto_in"]
        elif any(k in sec_low for k in ("pharma", "health")):
            cands = _FALLBACK_PEERS["pharma_in"]
        elif any(k in sec_low for k in ("hotel", "lodg", "hospitality", "resort", "travel", "leisure")):
            cands = _FALLBACK_PEERS["hospitality_in"]
        elif any(k in sec_low for k in ("material", "metal", "copper", "steel", "alumin", "mining", "chemical")):
            cands = _FALLBACK_PEERS["materials_in"]
        else:
            cands = _FALLBACK_PEERS["fmcg_in"]
    else:
        if any(k in sec_low for k in ("semi", "chip")):
            cands = _FALLBACK_PEERS["semi_us"]
        elif any(k in sec_low for k in ("software", "saas", "cloud", "application")):
            cands = _FALLBACK_PEERS["software_us"]
        elif any(k in sec_low for k in ("tech", "ai")):
            cands = _FALLBACK_PEERS["tech_us"]
        elif any(k in sec_low for k in ("bank", "financ")):
            cands = _FALLBACK_PEERS["bank_us"]
        elif any(k in sec_low for k in ("biotech", "biopharma")):
            cands = _FALLBACK_PEERS["biotech_us"]
        elif any(k in sec_low for k in ("health", "pharma")):
            cands = _FALLBACK_PEERS["health_us"]
        elif any(k in sec_low for k in ("restaurant", "dining", "food", "fast", "lodg", "hotel")):
            cands = _FALLBACK_PEERS["restaurants_us"]
        else:
            cands = _FALLBACK_PEERS["consumer_us"]
    filtered = [c for c in cands if c != sym]
    return filtered if limit is None or limit <= 0 else filtered[:limit]


def _target_row_quick(sym: str) -> dict[str, Any] | None:
    """Fast single-ticker 20D/60D snapshot when target is absent from Lakehouse."""
    try:
        from app.services.intelligence.bulk_screener import get_screener_snapshot

        snap = get_screener_snapshot(sym)
        if snap and snap.get("close"):
            return {
                "symbol": sym,
                "price": round(float(snap["close"]), 2),
                "ret_20d_pct": round(float(snap.get("perf_1m") or 0.0), 2),
                "ret_60d_pct": round(float(snap.get("perf_3m") or 0.0), 2),
            }
    except Exception:
        pass
    try:
        hist = yf.Ticker(sym).history(period="6mo", interval="1d", auto_adjust=True)
        if hist is not None and not hist.empty and "Close" in hist:
            c = hist["Close"].dropna().to_numpy(dtype=float)
            if len(c) >= 21 and c[-21] > 0:
                px = float(c[-1])
                r20 = round(((px / float(c[-21])) - 1.0) * 100.0, 2)
                r60 = round(((px / float(c[-60])) - 1.0) * 100.0, 2) if len(c) >= 60 and c[-60] > 0 else r20
                return {"symbol": sym, "price": round(px, 2), "ret_20d_pct": r20, "ret_60d_pct": r60}
    except Exception:
        pass
    return None


def _fetch_sector_peers_sync(symbol: str, region: str, sector: str, industry: str) -> dict[str, Any]:
    sym = symbol.strip().upper()
    reg = region.strip().upper() or ("IN" if sym.endswith((".NS", ".BO")) else "US")
    sec_low = f"{sector} {industry}".lower()

    # Tier 1: Instant (<2ms) lookup from live Bulk Screener snapshot cache (5,000+ liquid equities)
    try:
        from app.services.intelligence.bulk_screener import _LIVE_SCREENER_SNAPSHOTS

        if _LIVE_SCREENER_SNAPSHOTS:
            target_snap = _LIVE_SCREENER_SNAPSHOTS.get(sym)
            target_mcap = float(target_snap.get("market_cap") or 0.0) if target_snap else 0.0
            target_sec = str((target_snap or {}).get("sector") or sector or "").strip().lower()
            sec_tokens = [
                t for t in f"{target_sec} {sec_low}".replace("&", " ").split()
                if len(t) >= 4 and t not in {"equities", "broad", "market", "services", "sector"}
            ]
            exact_rows: list[dict[str, Any]] = []
            fuzzy_rows: list[dict[str, Any]] = []
            for cand_sym, snap in _LIVE_SCREENER_SNAPSHOTS.items():
                if cand_sym == sym or snap.get("market") != reg:
                    continue
                c_sec = str(snap.get("sector") or "").strip().lower()
                if not c_sec:
                    continue
                if target_sec and c_sec == target_sec:
                    exact_rows.append(snap)
                elif sec_tokens and any(tok in c_sec for tok in sec_tokens):
                    fuzzy_rows.append(snap)
            pool_rows = exact_rows if len(exact_rows) >= 3 else (exact_rows + [r for r in fuzzy_rows if r not in exact_rows])
            if len(pool_rows) >= 3:
                if target_mcap > 0:
                    pool_rows.sort(key=lambda r: abs(float(r.get("market_cap") or 0.0) - target_mcap))
                else:
                    pool_rows.sort(key=lambda r: float(r.get("market_cap") or 0.0), reverse=True)
                chosen = pool_rows[:12]
                sc_stats = [
                    {
                        "symbol": str(r["symbol"]),
                        "price": round(float(r["close"]), 2),
                        "ret_20d_pct": round(float(r.get("perf_1m") or 0.0), 2),
                        "ret_60d_pct": round(float(r.get("perf_3m") or 0.0), 2),
                    }
                    for r in chosen
                ]
                sc_target = (
                    {
                        "symbol": sym,
                        "price": round(float(target_snap["close"]), 2),
                        "ret_20d_pct": round(float(target_snap.get("perf_1m") or 0.0), 2),
                        "ret_60d_pct": round(float(target_snap.get("perf_3m") or 0.0), 2),
                    }
                    if target_snap and target_snap.get("close")
                    else _target_row_quick(sym)
                )
                sc_stats.sort(key=lambda x: x["ret_20d_pct"], reverse=True)
                p_med20 = round(float(np.median([p["ret_20d_pct"] for p in sc_stats])), 2)
                p_med60 = round(float(np.median([p["ret_60d_pct"] for p in sc_stats])), 2)
                t20 = sc_target["ret_20d_pct"] if sc_target else None
                t60 = sc_target["ret_60d_pct"] if sc_target else None
                all_r = sorted([*sc_stats, *([sc_target] if sc_target else [])], key=lambda x: x["ret_20d_pct"], reverse=True)
                r_idx = next((idx + 1 for idx, r in enumerate(all_r) if r["symbol"] == sym), None)
                pct_20 = round((1.0 - ((r_idx - 1) / max(1, len(all_r) - 1))) * 100.0, 1) if r_idx else None
                return {
                    "available": True,
                    "sector": sector or (target_snap.get("sector") if target_snap else "Equities"),
                    "peer_count": len(sc_stats),
                    "peers": sc_stats,
                    "peer_median_ret_20d_pct": p_med20,
                    "peer_median_ret_60d_pct": p_med60,
                    "alpha_vs_peers_20d_pct": round(t20 - p_med20, 2) if t20 is not None else None,
                    "alpha_vs_peers_60d_pct": round(t60 - p_med60, 2) if t60 is not None else None,
                    "peer_rank_20d": f"{r_idx}/{len(all_r)}" if r_idx else None,
                    "industry_percentile_20d": pct_20,
                    "top_peer": sc_stats[0]["symbol"],
                }
    except Exception:
        pass

    peers = _pick_peers_sync(sym, reg, sector, industry, limit=None)
    if not peers:
        return {"available": False, "peers": []}

    # Tier 2: Try local Lakehouse Parquet for instant peer distribution without Yahoo throttling
    try:
        from app.ml.lakehouse import OHLCV_PARQUET, query_lakehouse_ohlcv

        if OHLCV_PARQUET.exists():
            lh = query_lakehouse_ohlcv()
            cohort_set = {sym, *peers}
            sub_lh = lh[lh["symbol"].isin(cohort_set)]
            if not sub_lh.empty:
                lh_stats: list[dict[str, Any]] = []
                lh_target: dict[str, Any] | None = None
                for tkr, grp in sub_lh.sort_values("date").groupby("symbol"):
                    c_arr = grp["close"].dropna().to_numpy(dtype=float)
                    if len(c_arr) < 25:
                        continue
                    px = float(c_arr[-1])
                    r20 = round(((px / float(c_arr[-21])) - 1.0) * 100.0, 2) if len(c_arr) >= 21 and c_arr[-21] > 0 else 0.0
                    r60 = round(((px / float(c_arr[-60])) - 1.0) * 100.0, 2) if len(c_arr) >= 60 and c_arr[-60] > 0 else r20
                    row = {"symbol": str(tkr), "price": round(px, 2), "ret_20d_pct": r20, "ret_60d_pct": r60}
                    if str(tkr) == sym:
                        lh_target = row
                    else:
                        lh_stats.append(row)
                if len(lh_stats) >= 3:
                    if lh_target is None:
                        lh_target = _target_row_quick(sym)
                    lh_stats.sort(key=lambda x: x["ret_20d_pct"], reverse=True)
                    p_med20 = round(float(np.median([p["ret_20d_pct"] for p in lh_stats])), 2)
                    p_med60 = round(float(np.median([p["ret_60d_pct"] for p in lh_stats])), 2)
                    t20 = lh_target["ret_20d_pct"] if lh_target else None
                    t60 = lh_target["ret_60d_pct"] if lh_target else None
                    all_r = sorted([*lh_stats, *([lh_target] if lh_target else [])], key=lambda x: x["ret_20d_pct"], reverse=True)
                    r_idx = next((idx + 1 for idx, r in enumerate(all_r) if r["symbol"] == sym), None)
                    pct_20 = round((1.0 - ((r_idx - 1) / max(1, len(all_r) - 1))) * 100.0, 1) if r_idx else None
                    return {
                        "available": True,
                        "sector": sector,
                        "peer_count": len(lh_stats),
                        "peers": lh_stats,
                        "peer_median_ret_20d_pct": p_med20,
                        "peer_median_ret_60d_pct": p_med60,
                        "alpha_vs_peers_20d_pct": round(t20 - p_med20, 2) if t20 is not None else None,
                        "alpha_vs_peers_60d_pct": round(t60 - p_med60, 2) if t60 is not None else None,
                        "peer_rank_20d": f"{r_idx}/{len(all_r)}" if r_idx else None,
                        "industry_percentile_20d": pct_20,
                        "top_peer": lh_stats[0]["symbol"],
                    }
    except Exception:
        pass

    # Tier 3: Fast live yfinance fallback capped to 8 liquid peers (< 2.0s) so it never times out
    live_peers = peers[:8]
    tickers = [sym, *live_peers]
    try:
        raw = yf.download(
            tickers=" ".join(tickers),
            period="6mo",
            interval="1d",
            group_by="ticker",
            auto_adjust=True,
            progress=False,
            threads=True,
        )
    except Exception as exc:
        return {"available": False, "error": str(exc), "peers": []}

    if raw is None or raw.empty:
        return {"available": False, "peers": []}

    is_multi = hasattr(raw.columns, "levels")
    stats: list[dict[str, Any]] = []
    target_row: dict[str, Any] | None = None

    for t in tickers:
        try:
            sub = raw[t] if is_multi and t in raw.columns.get_level_values(0) else (raw if not is_multi and len(tickers) == 1 else None)
            if sub is None or sub.empty or "Close" not in sub:
                continue
            c = sub["Close"].dropna().to_numpy(dtype=float)
            if len(c) < 25:
                continue
            px = float(c[-1])
            ret_20 = round(((px / float(c[-21])) - 1.0) * 100.0, 2) if len(c) >= 21 and c[-21] > 0 else 0.0
            ret_60 = round(((px / float(c[-60])) - 1.0) * 100.0, 2) if len(c) >= 60 and c[-60] > 0 else ret_20
            row = {"symbol": t, "price": round(px, 2), "ret_20d_pct": ret_20, "ret_60d_pct": ret_60}
            if t == sym:
                target_row = row
            else:
                stats.append(row)
        except Exception:
            continue

    if not stats:
        return {"available": False, "peers": []}

    peer_med_20 = round(float(np.median([p["ret_20d_pct"] for p in stats])), 2)
    peer_med_60 = round(float(np.median([p["ret_60d_pct"] for p in stats])), 2)
    t_20 = target_row["ret_20d_pct"] if target_row else None
    t_60 = target_row["ret_60d_pct"] if target_row else None
    alpha_20 = round(t_20 - peer_med_20, 2) if t_20 is not None else None
    alpha_60 = round(t_60 - peer_med_60, 2) if t_60 is not None else None

    all_ranked = sorted([*stats, *([target_row] if target_row else [])], key=lambda x: x["ret_20d_pct"], reverse=True)
    rank_idx = next((idx + 1 for idx, r in enumerate(all_ranked) if r["symbol"] == sym), None)

    stats.sort(key=lambda x: x["ret_20d_pct"], reverse=True)
    return {
        "available": True,
        "sector": sector,
        "peer_count": len(stats),
        "peers": stats,
        "peer_median_ret_20d_pct": peer_med_20,
        "peer_median_ret_60d_pct": peer_med_60,
        "alpha_vs_peers_20d_pct": alpha_20,
        "alpha_vs_peers_60d_pct": alpha_60,
        "peer_rank_20d": f"{rank_idx}/{len(all_ranked)}" if rank_idx else None,
        "top_peer": stats[0]["symbol"] if stats else None,
    }


async def get_sector_peers_telemetry(
    symbol: str,
    region: str,
    sector: str,
    industry: str = "",
) -> dict[str, Any]:
    """Cached async wrapper returning same-sector peer momentum & relative alpha (<1.5s cold, <1ms cached)."""
    key = f"{symbol.strip().upper()}:{region}:{sector}"
    now = time.monotonic()
    cached = _PEER_CACHE.get(key)
    if cached is not None and (now - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]
    res = await asyncio.to_thread(_fetch_sector_peers_sync, symbol, region, sector, industry)
    _PEER_CACHE[key] = (now, res)
    return res

"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchUserWatchlists, saveUserWatchlists } from "@/lib/api";

export type WatchlistGroup = {
  id: string;
  name: string;
  symbols: string[];
};

const MULTI_STORAGE_KEY = "tradeai_watchlists_v2";
const LEGACY_STORAGE_KEY = "traderai_watchlist";

const DEFAULT_GROUPS: WatchlistGroup[] = [
  {
    id: "main",
    name: "Main",
    symbols: ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS", "NVDA"],
  },
  {
    id: "us-tech",
    name: "US Tech Leaders",
    symbols: ["NVDA", "AAPL", "MSFT", "TSLA", "AMZN"],
  },
];

export function useWatchlist(authenticated = false) {
  const [watchlists, setWatchlists] = useState<WatchlistGroup[]>(DEFAULT_GROUPS);
  const [activeId, setActiveId] = useState<string>(DEFAULT_GROUPS[0].id);
  const [hydrated, setHydrated] = useState(false);
  const serverSyncedRef = useRef(false);

  // 1. Hydrate from localStorage on mount (never overwrite existing data with defaults)
  useEffect(() => {
    try {
      const rawV2 = localStorage.getItem(MULTI_STORAGE_KEY);
      if (rawV2) {
        const parsed = JSON.parse(rawV2) as {
          groups?: WatchlistGroup[];
          activeId?: string;
        };
        if (Array.isArray(parsed?.groups) && parsed.groups.length > 0) {
          setWatchlists(parsed.groups);
          setActiveId(
            parsed.activeId && parsed.groups.some((g) => g.id === parsed.activeId)
              ? parsed.activeId
              : parsed.groups[0].id,
          );
          setHydrated(true);
          return;
        }
      }

      const rawLegacy = localStorage.getItem(LEGACY_STORAGE_KEY);
      if (rawLegacy) {
        const legacySymbols = JSON.parse(rawLegacy);
        if (Array.isArray(legacySymbols) && legacySymbols.length > 0) {
          const migrated: WatchlistGroup[] = [
            { id: "main", name: "Main", symbols: legacySymbols },
            DEFAULT_GROUPS[1],
          ];
          setWatchlists(migrated);
          setActiveId("main");
        }
      }
    } catch (error) {
      console.error("Failed to read watchlists from localStorage:", error);
    } finally {
      setHydrated(true);
    }
  }, []);

  // 2. Sync with PostgreSQL when authenticated so watchlists persist across origins & updates
  useEffect(() => {
    if (!hydrated || !authenticated || serverSyncedRef.current) return;
    let active = true;
    fetchUserWatchlists()
      .then((remote) => {
        if (!active) return;
        serverSyncedRef.current = true;
        if (remote && Array.isArray(remote.groups) && remote.groups.length > 0) {
          setWatchlists(remote.groups);
          setActiveId(
            remote.active_id && remote.groups.some((g) => g.id === remote.active_id)
              ? remote.active_id
              : remote.groups[0].id,
          );
        } else {
          // First-time PostgreSQL migration: upload current localStorage/default watchlists
          void saveUserWatchlists({ active_id: activeId, groups: watchlists }).catch(() => {});
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [authenticated, hydrated, activeId, watchlists]);

  // 3. Persist every change to both localStorage and PostgreSQL (debounced)
  useEffect(() => {
    if (!hydrated) return;
    try {
      localStorage.setItem(
        MULTI_STORAGE_KEY,
        JSON.stringify({ groups: watchlists, activeId }),
      );
    } catch (error) {
      console.error("Failed to persist watchlists to localStorage:", error);
    }
    if (!authenticated || !serverSyncedRef.current) return;
    const timer = window.setTimeout(() => {
      void saveUserWatchlists({ active_id: activeId, groups: watchlists }).catch(() => {});
    }, 300);
    return () => window.clearTimeout(timer);
  }, [watchlists, activeId, hydrated, authenticated]);

  const activeWatchlist = useMemo(
    () => watchlists.find((w) => w.id === activeId) ?? watchlists[0],
    [watchlists, activeId],
  );

  const symbols = activeWatchlist?.symbols ?? [];

  const add = useCallback(
    (symbol: string) => {
      const clean = symbol.trim().toUpperCase();
      if (!clean) return;
      setWatchlists((prev) =>
        prev.map((w) =>
          w.id === activeId && !w.symbols.includes(clean)
            ? { ...w, symbols: [...w.symbols, clean] }
            : w,
        ),
      );
    },
    [activeId],
  );

  const remove = useCallback(
    (symbol: string) => {
      setWatchlists((prev) =>
        prev.map((w) =>
          w.id === activeId
            ? { ...w, symbols: w.symbols.filter((s) => s !== symbol) }
            : w,
        ),
      );
    },
    [activeId],
  );

  const createWatchlist = useCallback((name: string) => {
    const cleanName = name.trim();
    if (!cleanName) return;
    const id = `wl-${Date.now()}`;
    setWatchlists((prev) => [...prev, { id, name: cleanName, symbols: [] }]);
    setActiveId(id);
  }, []);

  const renameWatchlist = useCallback((id: string, name: string) => {
    const cleanName = name.trim();
    if (!cleanName) return;
    setWatchlists((prev) =>
      prev.map((w) => (w.id === id ? { ...w, name: cleanName } : w)),
    );
  }, []);

  const deleteWatchlist = useCallback(
    (id: string) => {
      setWatchlists((prev) => {
        if (prev.length <= 1) return prev;
        const next = prev.filter((w) => w.id !== id);
        if (activeId === id && next[0]) {
          setActiveId(next[0].id);
        }
        return next;
      });
    },
    [activeId],
  );

  return {
    watchlists,
    activeWatchlist,
    activeId,
    setActiveId,
    symbols,
    add,
    remove,
    createWatchlist,
    renameWatchlist,
    deleteWatchlist,
    hydrated,
  };
}

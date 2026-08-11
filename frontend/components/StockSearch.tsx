"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { searchCatalog, type CatalogSymbol } from "@/lib/symbols";

export default function StockSearch({
  onSelect,
}: {
  onSelect: (symbol: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [results, setResults] = useState<CatalogSymbol[]>([]);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);

  const containerRef = useRef<HTMLDivElement>(null);

  // Debounce user input before hitting the local catalog search.
  useEffect(() => {
    const timeout = setTimeout(() => setDebouncedQuery(query), 150);
    return () => clearTimeout(timeout);
  }, [query]);

  useEffect(() => {
    setResults(searchCatalog(debouncedQuery));
    setActiveIndex(-1);
  }, [debouncedQuery]);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  function selectResult(item: CatalogSymbol) {
    onSelect(item.symbol);
    setQuery("");
    setResults([]);
    setOpen(false);
    setActiveIndex(-1);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (!open || results.length === 0) return;

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((i) => (i + 1) % results.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((i) => (i <= 0 ? results.length - 1 : i - 1));
    } else if (event.key === "Enter") {
      event.preventDefault();
      const chosen = results[activeIndex] ?? results[0];
      if (chosen) selectResult(chosen);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <div ref={containerRef} className="relative">
      <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-[#090c11] px-3 py-2.5 transition focus-within:border-blue-400/50">
        <svg width="15" height="15" viewBox="0 0 15 15" fill="none" className="text-gray-600">
          <circle cx="6.5" cy="6.5" r="4.5" stroke="currentColor" strokeWidth="1.3" />
          <path d="M10 10l3.5 3.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
        </svg>
        <input
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={handleKeyDown}
          placeholder="Search stocks… (e.g. RELIANCE)"
          className="w-full bg-transparent text-sm text-white outline-none placeholder:text-gray-700"
        />
        {query && (
          <kbd className="hidden rounded border border-white/10 px-1.5 py-0.5 text-[10px] text-gray-600 sm:inline">
            Esc
          </kbd>
        )}
      </div>

      {open && results.length > 0 && (
        <div className="glass-panel absolute z-40 mt-2 w-full overflow-hidden p-1">
          {results.map((item, index) => (
            <button
              key={item.symbol}
              onMouseEnter={() => setActiveIndex(index)}
              onClick={() => selectResult(item)}
              className={`flex w-full items-center justify-between rounded-md px-3 py-2.5 text-left text-sm transition ${
                index === activeIndex ? "bg-blue-400/10" : "hover:bg-white/5"
              }`}
            >
              <div>
                <p className="font-medium text-white">{item.name}</p>
                <p className="mt-0.5 text-xs text-gray-500">
                  {item.symbol} · {item.exchange}
                </p>
              </div>
              {!item.verified && (
                <span className="rounded border border-amber-400/30 bg-amber-400/10 px-1.5 py-0.5 text-[10px] text-amber-300">
                  Unverified
                </span>
              )}
            </button>
          ))}
        </div>
      )}

      {open && debouncedQuery && results.length === 0 && (
        <div className="glass-panel absolute z-40 mt-2 w-full p-4 text-center text-sm text-gray-500">
          No matches in the local catalog.
        </div>
      )}
    </div>
  );
}

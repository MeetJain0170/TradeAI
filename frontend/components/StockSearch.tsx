"use client";

import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import {
  searchMarketSymbols,
  type SymbolSearchResult,
} from "@/lib/api";

export default function StockSearch({
  onSelect,
  placeholder = "Search global stocks or ISIN… (NVDA, BEL.NS, 7203.T)",
}: {
  onSelect: (symbol: string) => void;
  placeholder?: string;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SymbolSearchResult[]>([]);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [loading, setLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const trimmed = query.trim();

    if (!trimmed) {
      setResults([]);
      setLoading(false);
      setActiveIndex(-1);
      return;
    }

    const controller = new AbortController();

    const timeout = window.setTimeout(async () => {
      setLoading(true);
      try {
        const response = await searchMarketSymbols(trimmed, 25, controller.signal);
        if (!controller.signal.aborted) {
          setResults(response?.results ?? []);
          setActiveIndex(-1);
        }
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") return;
        console.error("Stock search failed:", error);
        setResults([]);
        setActiveIndex(-1);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 300);

    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [query]);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  function selectResult(item: SymbolSearchResult) {
    onSelect(item.symbol);
    setQuery("");
    setResults([]);
    setOpen(false);
    setActiveIndex(-1);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      return;
    }

    if (!open || results.length === 0) return;

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((index) => (index + 1) % results.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((index) => (index <= 0 ? results.length - 1 : index - 1));
    } else if (event.key === "Enter") {
      event.preventDefault();
      const selected = results[activeIndex] ?? results[0];
      if (selected) selectResult(selected);
    }
  }

  return (
    <div ref={containerRef} className="relative">
      <div className="tr-input flex min-h-10 items-center gap-2 rounded-xl px-3 py-2">
        <svg width="15" height="15" viewBox="0 0 15 15" fill="none" className="shrink-0" style={{ color: "var(--text-muted)" }} aria-hidden="true">
          <circle cx="6.5" cy="6.5" r="4.5" stroke="currentColor" strokeWidth="1.3" />
          <path d="M10 10l3.5 3.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
        </svg>

        <input
          value={query}
          onChange={(event) => { setQuery(event.target.value); setOpen(true); }}
          onFocus={() => setOpen(true)}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          className="min-w-0 w-full bg-transparent text-[13px] outline-none"
          style={{ color: "var(--text-primary)" }}
          autoComplete="off"
          aria-label="Search stocks"
          role="combobox"
          aria-expanded={open}
          aria-controls="stock-search-listbox"
          aria-autocomplete="list"
        />
        {loading && <span className="shrink-0 text-[10px]" style={{ color: "var(--text-muted)" }}>Searching…</span>}

        {query && !loading && (
          <kbd
            className="hidden shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] sm:inline"
            style={{ borderColor: "var(--glass-border)", color: "var(--text-muted)" }}
          >
            Esc
          </kbd>
        )}
      </div>

      {open && results.length > 0 && (
        <div
          id="stock-search-listbox"
          role="listbox"
          data-lenis-prevent
          onWheel={(e) => e.stopPropagation()}
          className="tr-fade-in absolute left-0 z-[80] mt-2 max-h-[min(28rem,calc(100vh-6rem))] w-full overflow-y-auto overflow-x-hidden overscroll-contain rounded-xl border p-1.5"
          style={{
            backgroundColor: "var(--bg-canvas)",
            borderColor: "var(--border-strong)",
            boxShadow: "var(--glass-shadow)",
          }}
        >
          {results.map((item, index) => (
            <button
              key={`${item.symbol}-${item.exchange ?? ""}-${index}`}
              type="button"
              onMouseEnter={() => setActiveIndex(index)}
              onClick={() => selectResult(item)}
              className="tr-press flex min-h-11 w-full items-center justify-between rounded-lg px-3 py-2 text-left transition-colors duration-150"
              style={{
                backgroundColor: index === activeIndex ? "var(--accent-soft)" : "transparent",
              }}
            >
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold" style={{ color: "var(--text-primary)" }}>
                  {item.name}
                </p>
                <p className="mt-0.5 font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                  {item.symbol}
                  {item.exchange_display && <>{" · "}{item.exchange_display}</>}
                  {item.isin && <>{" · "}{item.isin}</>}
                </p>
              </div>
              <div className="ml-3 flex shrink-0 items-center gap-1">
                {item.currency && (
                  <span
                    className="rounded border px-1.5 py-0.5 font-mono text-[10px]"
                    style={{ borderColor: "var(--glass-border)", color: "var(--accent-primary)" }}
                  >
                    {item.currency}
                  </span>
                )}
                {item.quote_type && (
                  <span
                    className="rounded border px-1.5 py-0.5 font-mono text-[10px]"
                    style={{ borderColor: "var(--glass-border)", color: "var(--text-secondary)" }}
                  >
                    {item.quote_type}
                  </span>
                )}
              </div>
            </button>
          ))}
        </div>
      )}

      {open && loading && query.trim() && (
        <div
          className="tr-fade-in absolute left-0 z-[80] mt-2 w-full rounded-xl border p-4 text-center text-xs"
          style={{
            backgroundColor: "var(--bg-canvas)",
            borderColor: "var(--border-strong)",
            color: "var(--text-secondary)",
            boxShadow: "var(--glass-shadow)",
          }}
        >
          Searching 50,000+ global equities &amp; ISINs…
        </div>
      )}

      {open && !loading && query.trim() && results.length === 0 && (
        <div
          className="tr-fade-in absolute left-0 z-[80] mt-2 w-full rounded-xl border p-4 text-center text-xs"
          style={{
            backgroundColor: "var(--bg-canvas)",
            borderColor: "var(--border-strong)",
            color: "var(--text-secondary)",
            boxShadow: "var(--glass-shadow)",
          }}
        >
          No matching stocks found.
        </div>
      )}
    </div>
  );
}

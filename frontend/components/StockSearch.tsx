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
}: {
  onSelect: (symbol: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SymbolSearchResult[]>([]);
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [loading, setLoading] = useState(false);

  const containerRef = useRef<HTMLDivElement>(null);

  /*
   * Search Yahoo Finance after the user pauses typing.
   */
  useEffect(() => {
    const trimmed = query.trim();

    if (!trimmed) {
      setResults([]);
      setLoading(false);
      setActiveIndex(-1);
      return;
    }

    const timeout = window.setTimeout(async () => {
      setLoading(true);

      try {
        const response = await searchMarketSymbols(trimmed, 12);

        setResults(response?.results ?? []);
        setActiveIndex(-1);
      } catch (error) {
        console.error("Stock search failed:", error);
        setResults([]);
        setActiveIndex(-1);
      } finally {
        setLoading(false);
      }
    }, 300);

    return () => {
      window.clearTimeout(timeout);
    };
  }, [query]);

  /*
   * Close dropdown when clicking outside.
   */
  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);

    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  /*
   * Select a stock.
   */
  function selectResult(item: SymbolSearchResult) {
    onSelect(item.symbol);

    setQuery("");
    setResults([]);
    setOpen(false);
    setActiveIndex(-1);
  }

  /*
   * Keyboard navigation.
   */
  function handleKeyDown(
    event: KeyboardEvent<HTMLInputElement>,
  ) {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      return;
    }

    if (!open || results.length === 0) {
      return;
    }

    if (event.key === "ArrowDown") {
      event.preventDefault();

      setActiveIndex(
        (index) => (index + 1) % results.length,
      );

      return;
    }

    if (event.key === "ArrowUp") {
      event.preventDefault();

      setActiveIndex(
        (index) =>
          index <= 0
            ? results.length - 1
            : index - 1,
      );

      return;
    }

    if (event.key === "Enter") {
      event.preventDefault();

      const selected =
        results[activeIndex] ?? results[0];

      if (selected) {
        selectResult(selected);
      }
    }
  }

  return (
    <div
      ref={containerRef}
      className="relative"
    >
      {/* Search input */}
      <div className="flex items-center gap-2 rounded-lg border border-white/10 bg-[#090c11] px-3 py-2.5 transition focus-within:border-blue-400/50">
        {/* Search icon */}
        <svg
          width="15"
          height="15"
          viewBox="0 0 15 15"
          fill="none"
          className="shrink-0 text-gray-600"
        >
          <circle
            cx="6.5"
            cy="6.5"
            r="4.5"
            stroke="currentColor"
            strokeWidth="1.3"
          />

          <path
            d="M10 10l3.5 3.5"
            stroke="currentColor"
            strokeWidth="1.3"
            strokeLinecap="round"
          />
        </svg>

        {/* Input */}
        <input
          value={query}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
          }}
          onFocus={() => {
            setOpen(true);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Search stocks… (e.g. NVDA)"
          className="w-full bg-transparent text-sm text-white outline-none placeholder:text-gray-700"
          autoComplete="off"
        />

        {/* Loading indicator */}
        {loading && (
          <span className="shrink-0 text-xs text-gray-600">
            Searching…
          </span>
        )}

        {/* Escape hint */}
        {query && !loading && (
          <kbd className="hidden shrink-0 rounded border border-white/10 px-1.5 py-0.5 text-[10px] text-gray-600 sm:inline">
            Esc
          </kbd>
        )}
      </div>

      {/* Search results */}
      {open && results.length > 0 && (
        <div className="glass-panel absolute z-40 mt-2 w-full overflow-hidden p-1">
          {results.map((item, index) => (
            <button
              key={`${item.symbol}-${item.exchange ?? ""}-${index}`}
              type="button"
              onMouseEnter={() => {
                setActiveIndex(index);
              }}
              onClick={() => {
                selectResult(item);
              }}
              className={`flex w-full items-center justify-between rounded-md px-3 py-2.5 text-left text-sm transition ${
                index === activeIndex
                  ? "bg-blue-400/10"
                  : "hover:bg-white/5"
              }`}
            >
              {/* Stock information */}
              <div className="min-w-0">
                <p className="truncate font-medium text-white">
                  {item.name}
                </p>

                <p className="mt-0.5 text-xs text-gray-500">
                  {item.symbol}

                  {item.exchange_display && (
                    <>
                      {" · "}
                      {item.exchange_display}
                    </>
                  )}
                </p>
              </div>

              {/* Security type */}
              {item.quote_type && (
                <span className="ml-3 shrink-0 rounded border border-white/10 px-1.5 py-0.5 text-[10px] text-gray-500">
                  {item.quote_type}
                </span>
              )}
            </button>
          ))}
        </div>
      )}

      {/* Loading state */}
      {open && loading && query.trim() && (
        <div className="glass-panel absolute z-40 mt-2 w-full p-4 text-center text-sm text-gray-500">
          Searching Yahoo Finance…
        </div>
      )}

      {/* No results */}
      {open &&
        !loading &&
        query.trim() &&
        results.length === 0 && (
          <div className="glass-panel absolute z-40 mt-2 w-full p-4 text-center text-sm text-gray-500">
            No matching stocks found.
          </div>
        )}
    </div>
  );
}
"use client";

import { useState } from "react";
import type { IndexItem } from "@/lib/api";

function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";

  const number = Number(value);

  if (Number.isNaN(number)) return String(value);

  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits: 2,
  }).format(number);
}

function formatPercent(value: string | null): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }

  const number = Number(value);

  if (Number.isNaN(number)) return value;

  return `${number >= 0 ? "+" : ""}${number.toFixed(2)}%`;
}

function isPositive(value: string | null): boolean {
  if (value === null) return false;

  return Number(value) >= 0;
}

type TiltCardProps = {
  market: IndexItem;
  onSelect: (symbol: string) => void;
};

function TiltCard({ market, onSelect }: TiltCardProps) {
  const [transform, setTransform] = useState(
    "perspective(1000px) rotateX(0deg) rotateY(0deg) scale3d(1, 1, 1)",
  );

  const [glowPosition, setGlowPosition] = useState({
    x: 50,
    y: 50,
  });

  const [hovered, setHovered] = useState(false);

  function handleMouseMove(
    event: React.MouseEvent<HTMLButtonElement>,
  ) {
    const rect = event.currentTarget.getBoundingClientRect();

    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;

    const centerX = rect.width / 2;
    const centerY = rect.height / 2;

    /*
     * Keep the tilt subtle.
     *
     * Moving horizontally controls rotateY.
     * Moving vertically controls rotateX.
     */
    const rotateY =
      ((x - centerX) / centerX) * 7;

    const rotateX =
      ((centerY - y) / centerY) * 7;

    setTransform(
      `perspective(1000px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) scale3d(1.025, 1.025, 1.025)`,
    );

    setGlowPosition({
      x: (x / rect.width) * 100,
      y: (y / rect.height) * 100,
    });
  }

  function handleMouseEnter() {
    setHovered(true);
  }

  function handleMouseLeave() {
    setHovered(false);

    setTransform(
      "perspective(1000px) rotateX(0deg) rotateY(0deg) scale3d(1, 1, 1)",
    );

    setGlowPosition({
      x: 50,
      y: 50,
    });
  }

  const positive = isPositive(market.change_pct);

  return (
    <button
      type="button"
      onClick={() => onSelect(market.symbol)}
      onMouseMove={handleMouseMove}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      className="group relative w-full text-left"
      style={{
        perspective: "1000px",
      }}
    >
      {/* Outer glow */}
      <div
        className={`pointer-events-none absolute -inset-px rounded-2xl transition-opacity duration-500 ${
          positive
            ? "bg-emerald-400/20"
            : "bg-rose-400/20"
        } ${
          hovered
            ? "opacity-100 blur-xl"
            : "opacity-0"
        }`}
      />

      {/* Card */}
      <div
        className="glass-panel glass-panel-hover relative overflow-hidden rounded-2xl p-5"
        style={{
          transform,
          transformStyle: "preserve-3d",
          transition:
            hovered
              ? "transform 80ms ease-out, box-shadow 250ms ease"
              : "transform 500ms cubic-bezier(0.2, 0.8, 0.2, 1), box-shadow 500ms ease",
          boxShadow: hovered
            ? "0 24px 60px rgba(0, 0, 0, 0.35)"
            : "0 10px 30px rgba(0, 0, 0, 0.12)",
        }}
      >
        {/* Cursor-following light */}
        <div
          className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover:opacity-100"
          style={{
            background: `radial-gradient(
              220px circle at ${glowPosition.x}% ${glowPosition.y}%,
              rgba(255,255,255,0.10),
              transparent 65%
            )`,
          }}
        />

        {/* Top highlight */}
        <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/20 to-transparent" />

        {/* Content */}
        <div
          className="relative"
          style={{
            transform: "translateZ(20px)",
          }}
        >
          {/* Header */}
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="truncate text-sm font-medium text-gray-200">
                {market.name}
              </p>

              <p className="eyebrow mt-1">
                {market.symbol}
              </p>
            </div>

            <span className="shrink-0 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 text-[10px] uppercase tracking-wider text-gray-500 backdrop-blur-md">
              {market.provider}
            </span>
          </div>

          {/* Price */}
          <div className="mt-6 flex items-end justify-between">
            <div>
              <p className="eyebrow mb-1">
                Current
              </p>

              <p className="mono-num text-3xl font-semibold tracking-tight text-white">
                {formatNumber(market.price)}
              </p>
            </div>

            {/* Change */}
            <div className="text-right">
              <p
                className={`mono-num text-sm font-medium ${
                  positive
                    ? "text-emerald-400"
                    : "text-rose-400"
                }`}
              >
                {market.change !== null
                  ? `${
                      isPositive(
                        market.change,
                      )
                        ? "+"
                        : ""
                    }${formatNumber(
                      market.change,
                    )}`
                  : "—"}
              </p>

              <p
                className={`mono-num mt-0.5 text-xs ${
                  positive
                    ? "text-emerald-400/80"
                    : "text-rose-400/80"
                }`}
              >
                {formatPercent(
                  market.change_pct,
                )}
              </p>
            </div>
          </div>

          {/* Mini visual indicator */}
          <div className="mt-5 flex items-center gap-2">
            <div
              className={`h-1 flex-1 overflow-hidden rounded-full bg-white/5`}
            >
              <div
                className={`h-full rounded-full transition-all duration-700 ${
                  positive
                    ? "bg-gradient-to-r from-emerald-500/30 to-emerald-400"
                    : "bg-gradient-to-r from-rose-500/30 to-rose-400"
                }`}
                style={{
                  width: positive
                    ? "72%"
                    : "38%",
                }}
              />
            </div>

            <span
              className={`h-1.5 w-1.5 rounded-full ${
                positive
                  ? "bg-emerald-400"
                  : "bg-rose-400"
              }`}
            />
          </div>

          {/* View chart */}
          <div
            className={`mt-5 flex items-center justify-between rounded-xl border px-3 py-2.5 transition-all duration-300 ${
              hovered
                ? "border-blue-400/30 bg-blue-400/[0.08]"
                : "border-white/10 bg-white/[0.025]"
            }`}
          >
            <span className="text-xs text-gray-400 transition-colors group-hover:text-gray-200">
              View chart
            </span>

            <span className="text-gray-600 transition-all duration-300 group-hover:translate-x-1 group-hover:text-blue-400">
              →
            </span>
          </div>
        </div>
      </div>
    </button>
  );
}

export default function MarketOverview({
  indices,
  loading,
  error,
  onSelect,
}: {
  indices: IndexItem[];
  loading: boolean;
  error: string | null;
  onSelect: (symbol: string) => void;
}) {
  return (
    <section>
      {/* Section heading */}
      <div className="mb-5 flex items-end justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h2 className="text-lg font-semibold tracking-tight text-white">
              Market indices
            </h2>

            <span className="status-dot live bg-emerald-400" />
          </div>

          <p className="mt-1 text-sm text-gray-500">
            Live data from the market-data API
          </p>
        </div>

        <span className="hidden rounded-full border border-emerald-400/20 bg-emerald-400/[0.06] px-3 py-1.5 text-[10px] font-medium uppercase tracking-widest text-emerald-400 sm:block">
          Live API
        </span>
      </div>

      {/* Error */}
      {error && (
        <div className="mb-4 rounded-xl border border-yellow-400/20 bg-yellow-400/[0.05] p-4 text-sm text-yellow-300 backdrop-blur-xl">
          {error}
        </div>
      )}

      {/* Cards */}
      <div className="grid gap-5 md:grid-cols-3">
        {loading ? (
          Array.from({ length: 3 }).map((_, i) => (
            <div
              key={i}
              className="glass-panel h-44 animate-pulse"
            />
          ))
        ) : indices.length > 0 ? (
          indices.map((market) => (
            <TiltCard
              key={market.symbol}
              market={market}
              onSelect={onSelect}
            />
          ))
        ) : (
          <div className="glass-panel p-8 md:col-span-3">
            <p className="font-medium text-white">
              No market indices
            </p>

            <p className="mt-1 text-sm text-gray-500">
              The API returned no index data.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
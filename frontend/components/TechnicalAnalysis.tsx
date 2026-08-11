"use client";

import { useMemo } from "react";
import type { HistoryResponse } from "@/lib/api";
import {
  latestEMA,
  latestMACD,
  latestRSI,
} from "@/lib/indicators";

function Metric({
  label,
  value,
  sublabel,
  accent,
}: {
  label: string;
  value: string;
  sublabel?: string;
  accent?: "blue" | "green" | "violet" | "cyan" | "red";
}) {
  const accentClasses = {
    blue: "text-blue-300",
    green: "text-emerald-300",
    violet: "text-violet-300",
    cyan: "text-cyan-300",
    red: "text-rose-300",
  };

  const glowClasses = {
    blue: "bg-blue-400",
    green: "bg-emerald-400",
    violet: "bg-violet-400",
    cyan: "bg-cyan-400",
    red: "bg-rose-400",
  };

  function handleMouseMove(
    event: React.MouseEvent<HTMLDivElement>,
  ) {
    const card = event.currentTarget;
    const rect = card.getBoundingClientRect();

    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;

    const centerX = rect.width / 2;
    const centerY = rect.height / 2;

    const rotateX =
      ((y - centerY) / centerY) * -6;

    const rotateY =
      ((x - centerX) / centerX) * 6;

    card.style.transform = `
      perspective(700px)
      rotateX(${rotateX}deg)
      rotateY(${rotateY}deg)
      translateY(-2px)
      scale(1.015)
    `;

    card.style.setProperty(
      "--mouse-x",
      `${x}px`,
    );

    card.style.setProperty(
      "--mouse-y",
      `${y}px`,
    );
  }

  function handleMouseLeave(
    event: React.MouseEvent<HTMLDivElement>,
  ) {
    const card = event.currentTarget;

    card.style.transform =
      "perspective(700px) rotateX(0deg) rotateY(0deg) translateY(0) scale(1)";
  }

  return (
    <div
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className="group relative overflow-hidden rounded-xl border border-white/[0.06] bg-white/[0.018] px-4 py-3 transition-[transform,border-color,background,box-shadow] duration-200 ease-out will-change-transform hover:border-white/[0.14] hover:bg-white/[0.035] hover:shadow-[0_12px_35px_rgba(0,0,0,0.25)]"
    >
      {/* Mouse-follow light */}
      <div
        className={`pointer-events-none absolute left-[var(--mouse-x)] top-[var(--mouse-y)] h-24 w-24 -translate-x-1/2 -translate-y-1/2 rounded-full ${accent ? glowClasses[accent] : "bg-blue-400"} opacity-0 blur-3xl transition-opacity duration-200 group-hover:opacity-20`}
      />

      {/* Accent glow */}
      <div
        className={`pointer-events-none absolute -right-8 -top-8 h-16 w-16 rounded-full ${
          accent
            ? glowClasses[accent]
            : "bg-blue-400"
        } opacity-0 blur-2xl transition-opacity duration-300 group-hover:opacity-30`}
      />

      {/* Card content */}
      <div className="relative z-10">
        <p className="eyebrow">
          {label}
        </p>

        <p
          className={`mono-num mt-1.5 text-lg font-semibold ${
            accent
              ? accentClasses[accent]
              : "text-white"
          }`}
        >
          {value}
        </p>

        {sublabel && (
          <p className="mono-num mt-1 text-[9px] text-gray-600">
            {sublabel}
          </p>
        )}
      </div>
    </div>
  );
}

export default function TechnicalAnalysis({
  history,
}: {
  history: HistoryResponse | null;
}) {
  const closes = useMemo(
    () =>
      (history?.bars ?? [])
        .map((bar) => Number(bar.close))
        .filter((v) => !Number.isNaN(v)),
    [history],
  );

  const hasEnoughData = closes.length > 0;

  const rsi = hasEnoughData
    ? latestRSI(closes)
    : null;

  const ema20 = hasEnoughData
    ? latestEMA(closes, 20)
    : null;

  const ema50 = hasEnoughData
    ? latestEMA(closes, 50)
    : null;

  const macd = hasEnoughData
    ? latestMACD(closes)
    : {
        macd: null,
        signal: null,
        histogram: null,
      };

  const fmt = (value: number | null) =>
    value === null
      ? "—"
      : value.toFixed(2);

  const rsiAccent: "blue" | "green" | "red" =
    rsi === null
      ? "blue"
      : rsi >= 70
        ? "red"
        : rsi <= 30
          ? "green"
          : "blue";

  return (
    <div className="w-full">
      {/* Header */}
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="status-dot bg-violet-400" />

          <span className="eyebrow">
            Technical Analysis
          </span>
        </div>

        <span className="rounded-full border border-white/[0.06] bg-white/[0.025] px-2 py-1 text-[9px] uppercase tracking-wider text-gray-600">
          OHLCV Derived
        </span>
      </div>

      {!history ? (
        <div className="rounded-xl border border-dashed border-white/[0.07] bg-white/[0.015] px-4 py-5 text-center">
          <p className="text-xs text-gray-500">
            Select a symbol to calculate
            technical indicators.
          </p>
        </div>
      ) : (
        <>
          {/* Indicator cards */}
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <Metric
              label="RSI · 14"
              value={fmt(rsi)}
              accent={rsiAccent}
            />

            <Metric
              label="EMA · 20"
              value={fmt(ema20)}
              accent="cyan"
            />

            <Metric
              label="EMA · 50"
              value={fmt(ema50)}
              accent="violet"
            />

            <Metric
              label="MACD"
              value={fmt(macd.macd)}
              sublabel={
                macd.signal !== null &&
                macd.histogram !== null
                  ? `SIG ${macd.signal.toFixed(
                      2,
                    )} · HIST ${macd.histogram.toFixed(
                      2,
                    )}`
                  : undefined
              }
              accent="green"
            />
          </div>

          {/* Data provenance */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-[9px] text-gray-700">
              Calculated locally from{" "}
              <span className="text-gray-500">
                {history.count}
              </span>{" "}
              real OHLCV bars
            </p>

            <p className="mono-num text-[9px] text-gray-700">
              {history.symbol} ·{" "}
              {history.interval} ·{" "}
              {history.period}
            </p>
          </div>
        </>
      )}
    </div>
  );
}
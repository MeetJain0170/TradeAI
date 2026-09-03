"use client";

import { useEffect, useMemo, useState } from "react";
import {
  fetchDerivativesAnalytics,
  type DerivativeAnalyticsResponse,
  type DerivativeOption,
  type FutureItem,
} from "@/lib/api";

function compact(value: number | null | undefined) {
  if (value == null || !Number.isFinite(value)) return "—";
  if (Math.abs(value) >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (Math.abs(value) >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (Math.abs(value) >= 1e3) return `${(value / 1e3).toFixed(1)}K`;
  return value.toLocaleString("en-IN");
}

function money(value: number | null | undefined) {
  return value == null || !Number.isFinite(value)
    ? "—"
    : value.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function pct(value: number | null | undefined) {
  return value == null || !Number.isFinite(value) ? "—" : `${value.toFixed(2)}%`;
}

function dateLabel(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

function oiChange(option: DerivativeOption | undefined) {
  if (!option || option.open_interest == null || option.previous_open_interest == null) return null;
  return option.open_interest - option.previous_open_interest;
}

function toneForBias(bias: string | null) {
  if (bias === "Bullish") return "text-emerald-300";
  if (bias === "Bearish") return "text-rose-300";
  return "text-white/75";
}

function Metric({ label, value, tone = "neutral" }: {
  label: string;
  value: string;
  tone?: "neutral" | "positive" | "cyan" | "warning" | "negative";
}) {
  const classes = {
    neutral: "text-white/85",
    positive: "text-emerald-300",
    cyan: "text-cyan-300",
    warning: "text-amber-300",
    negative: "text-rose-300",
  };

  return (
    <div className="tr-panel px-3 py-2.5">
      <p className="eyebrow">{label}</p>
      <p className={`mono-num mt-1 text-sm font-semibold ${classes[tone]}`}>{value}</p>
    </div>
  );
}

function FutureRow({ future, spot }: { future: FutureItem; spot: number | null }) {
  const basis = future.last_price != null && spot != null ? future.last_price - spot : null;
  const basisPct = basis != null && spot ? (basis / spot) * 100 : null;
  const oiDelta = future.open_interest != null && future.previous_open_interest != null
    ? future.open_interest - future.previous_open_interest
    : null;
  const dayChange = future.last_price != null && future.previous_close != null
    ? future.last_price - future.previous_close
    : null;
  const dayChangePct = dayChange != null && future.previous_close
    ? (dayChange / future.previous_close) * 100
    : null;

  return (
    <tr className="border-t border-white/[0.04]">
      <td className="py-2.5 text-white/70">{dateLabel(future.expiry)}</td>
      <td className="mono-num">{money(future.last_price)}</td>
      <td className={dayChange == null ? "mono-num text-white/45" : dayChange >= 0 ? "mono-num text-emerald-300" : "mono-num text-rose-300"}>
        {dayChange == null ? "—" : `${dayChange > 0 ? "+" : ""}${money(dayChange)} (${pct(dayChangePct)})`}
      </td>
      <td className={basis == null ? "mono-num text-white/45" : basis >= 0 ? "mono-num text-emerald-300" : "mono-num text-rose-300"}>
        {basis == null ? "—" : `${money(basis)} (${pct(basisPct)})`}
      </td>
      <td className="mono-num">{compact(future.volume)}</td>
      <td className="mono-num">{compact(future.open_interest)}</td>
      <td className={oiDelta == null ? "mono-num text-white/45" : oiDelta >= 0 ? "mono-num text-emerald-300/80" : "mono-num text-rose-300/80"}>
        {oiDelta == null ? "—" : `${oiDelta > 0 ? "+" : ""}${compact(oiDelta)}`}
      </td>
      <td className="mono-num text-white/55">{future.lot_size ?? "—"}</td>
    </tr>
  );
}

export default function DerivativesPanel({ symbol, spotPrice }: {
  symbol: string;
  spotPrice: number | null;
}) {
  const isNse = symbol.trim().toUpperCase().endsWith(".NS");
  const [data, setData] = useState<DerivativeAnalyticsResponse | null>(null);
  const [expiry, setExpiry] = useState("");
  const [selected, setSelected] = useState<DerivativeOption | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setExpiry("");
    setSelected(null);
    setData(null);
    setError(null);
  }, [symbol]);

  useEffect(() => {
    if (!isNse) {
      setData(null);
      setSelected(null);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetchDerivativesAnalytics(symbol, expiry || undefined, controller.signal)
      .then((result) => {
        if (controller.signal.aborted) return;
        setData(result);
        if (!expiry && result.selected_expiry) setExpiry(result.selected_expiry);
      })
      .catch((e) => {
        if (controller.signal.aborted) return;
        setError(e instanceof Error ? e.message : "Derivatives data is unavailable right now.");
        setData(null);
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [symbol, expiry, isNse]);

  const strikes = useMemo(() => {
    if (!data?.options?.length) return [];

    const values = [...new Set(data.options.map((option) => option.strike))].sort((a, b) => a - b);
    if (spotPrice == null) return values.slice(0, 18);

    const atm = values.findIndex((value) => value >= spotPrice);
    const center = atm < 0 ? values.length - 1 : atm;
    return values.slice(Math.max(0, center - 8), center + 10);
  }, [data, spotPrice]);

  if (!isNse) return null;

  const options = data?.options ?? [];
  const calls = options.filter((option) => option.option_type === "call");
  const puts = options.filter((option) => option.option_type === "put");

  const dataQuality = data?.data_quality;
  const missingFields = dataQuality?.missing_fields ?? [];
  const futures = data?.futures ?? [];
  const unusualActivity = data?.unusual_activity ?? [];

  return (
    <section className="tr-panel p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <span className="status-dot bg-cyan-400/80" />
            <span className="eyebrow">Futures & options</span>
          </div>
          <p className="mt-1 text-[10px] text-white/30">Positioning, option chain, open interest and Greeks</p>
        </div>

        <div className="flex items-center gap-2">
          {data?.selected_expiry && (
            <select
              value={expiry || data.selected_expiry}
              onChange={(event) => {
                setSelected(null);
                setExpiry(event.target.value);
              }}
              className="tr-input h-8 px-2 text-[10px]"
              aria-label="Expiry"
            >
              {(data.expiries ?? []).map((value) => (
                <option key={value} value={value}>{dateLabel(value)}</option>
              ))}
            </select>
          )}

          {loading && <span className="text-[9px] text-cyan-300/60">updating…</span>}
        </div>
      </div>

      {error ? (
        <div className="mt-4 rounded-lg border border-amber-400/10 bg-amber-400/[0.03] p-3 text-[10px] text-amber-200/70">{error}</div>
      ) : !data ? (
        <div className="mt-5 py-8 text-center text-xs text-white/30">Loading derivatives…</div>
      ) : (
        <>
          <div className="mt-4 grid grid-cols-2 gap-2 md:grid-cols-4 xl:grid-cols-9">
            <Metric label="PCR · OI" value={data.pcr_oi == null ? "—" : data.pcr_oi.toFixed(2)} tone={data.pcr_oi != null && data.pcr_oi > 1 ? "positive" : "neutral"} />
            <Metric label="PCR · VOL" value={data.pcr_volume == null ? "—" : data.pcr_volume.toFixed(2)} tone="cyan" />
            <Metric label="MAX PAIN" value={money(data.max_pain)} tone="warning" />
            <Metric label="SUPPORT ZONE" value={money(data.support_strike)} />
            <Metric label="RESISTANCE" value={money(data.resistance_strike)} />
            <Metric label="PUT OI" value={compact(data.put_open_interest)} />
            <Metric label="CALL OI" value={compact(data.call_open_interest)} />
            <Metric label="BIAS" value={data.market_bias ?? "—"} tone={data.market_bias === "Bullish" ? "positive" : data.market_bias === "Bearish" ? "negative" : "neutral"} />
            <Metric label="IV REGIME" value={data.iv_regime ?? "—"} tone="warning" />
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-white/[0.05] bg-white/[0.02] px-3 py-2 text-[9px]">
            {dataQuality ? (
              <>
                <span className={dataQuality.status === "complete" ? "text-emerald-300" : dataQuality.status === "partial" ? "text-amber-300" : "text-rose-300"}>
                  Data quality · {dataQuality.status}
                </span>
                <span className="text-white/25">{dataQuality.options_count ?? 0} option contracts · {dataQuality.futures_count ?? 0} futures</span>
                {missingFields.length > 0 && <span className="text-amber-200/55">Missing: {missingFields.join(", ")}</span>}
              </>
            ) : (
              <span className="text-white/35">Data quality information unavailable</span>
            )}
          </div>

          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <div className="tr-panel-hover px-3 py-2.5">
              <p className="eyebrow">Futures positioning</p>
              <p className={`mt-1 text-xs font-semibold ${toneForBias(
                data.positioning === "Long buildup" || data.positioning === "Short covering"
                  ? "Bullish"
                  : data.positioning === "Short buildup" || data.positioning === "Long unwinding"
                    ? "Bearish"
                    : null,
              )}`}>
                {data.positioning ?? "Insufficient data"}
              </p>
            </div>

            <div className="tr-panel-hover px-3 py-2.5">
              <p className="eyebrow">Call side</p>
              <p className="mt-1 text-xs font-semibold text-white/75">{data.call_positioning ?? "Insufficient data"}</p>
            </div>

            <div className="tr-panel-hover px-3 py-2.5">
              <p className="eyebrow">Put side</p>
              <p className="mt-1 text-xs font-semibold text-white/75">{data.put_positioning ?? "Insufficient data"}</p>
            </div>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-2 md:grid-cols-4">
            {[
              { label: "Call wall", level: data.highest_call_oi },
              { label: "Put wall", level: data.highest_put_oi },
              { label: "Largest call OI Δ", level: data.highest_call_oi_change },
              { label: "Largest put OI Δ", level: data.highest_put_oi_change },
            ].map(({ label, level }) => (
              <div key={label} className="tr-panel px-3 py-2.5">
                <p className="eyebrow">{label}</p>
                <p className="mono-num mt-1 text-sm font-semibold text-white/80">
                  {level ? money(level.strike) : "—"}
                </p>
                <p className="mono-num mt-1 text-[9px] text-white/30">
                  {level?.open_interest_change == null
                    ? "OI Δ —"
                    : `OI Δ ${level.open_interest_change > 0 ? "+" : ""}${compact(level.open_interest_change)}`}
                  {level?.open_interest_change_pct == null
                    ? ""
                    : ` · ${level.open_interest_change_pct > 0 ? "+" : ""}${level.open_interest_change_pct.toFixed(1)}%`}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-5 overflow-x-auto">
            <div className="mb-2 flex items-center justify-between gap-3">
              <p className="eyebrow">Futures</p>
              <span className="text-[9px] text-white/25">{futures.length} expiries</span>
            </div>

            <table className="w-full min-w-[760px] text-left text-[10px]">
              <thead className="text-white/25">
                <tr>
                  <th className="pb-2">Expiry</th><th>LTP</th><th>Day Δ</th><th>Basis</th><th>Volume</th><th>OI</th><th>OI Δ</th><th>Lot</th>
                </tr>
              </thead>
              <tbody>
                {futures.map((future) => (
                  <FutureRow key={future.provider_symbol} future={future} spot={spotPrice ?? data.spot_price} />
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-5 overflow-x-auto">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <p className="eyebrow">Option chain</p>
              <span className="text-[9px] text-white/25">{dateLabel(data.selected_expiry)} · click a contract for Greeks</span>
            </div>

            <table className="w-full min-w-[980px] text-center text-[10px]">
              <thead className="text-white/25">
                <tr>
                  <th colSpan={4} className="pb-1 text-emerald-300/50">CALLS</th>
                  <th className="pb-1">STRIKE</th>
                  <th colSpan={4} className="pb-1 text-rose-300/50">PUTS</th>
                </tr>
                <tr>
                  <th>OI</th><th>OI Δ</th><th>IV</th><th>LTP</th><th>Price</th><th>LTP</th><th>IV</th><th>OI Δ</th><th>OI</th>
                </tr>
              </thead>

              <tbody>
                {strikes.map((strike) => {
                  const call = calls.find((option) => option.strike === strike);
                  const put = puts.find((option) => option.strike === strike);
                  const callOiDelta = oiChange(call);
                  const putOiDelta = oiChange(put);
                  const nearAtm = spotPrice != null && Math.abs(strike - spotPrice) <= Math.max(spotPrice * 0.01, 1);

                  return (
                    <tr key={strike} className={`border-t border-white/[0.04] ${nearAtm ? "bg-cyan-400/[0.035]" : ""}`}>
                      <td className="py-2 mono-num">{compact(call?.open_interest)}</td>
                      <td className={callOiDelta == null ? "mono-num text-white/45" : callOiDelta >= 0 ? "mono-num text-emerald-300/70" : "mono-num text-rose-300/70"}>
                        {callOiDelta == null ? "—" : `${callOiDelta > 0 ? "+" : ""}${compact(callOiDelta)}`}
                      </td>
                      <td className="mono-num">{call?.iv == null ? "—" : `${call.iv.toFixed(1)}%`}</td>
                      <td className="mono-num text-white/75">
                        <button type="button" className="hover:text-emerald-300" onClick={() => call && setSelected(call)}>{money(call?.last_price)}</button>
                      </td>
                      <td className="mono-num font-semibold text-white/70">{money(strike)}</td>
                      <td className="mono-num text-white/75">
                        <button type="button" className="hover:text-rose-300" onClick={() => put && setSelected(put)}>{money(put?.last_price)}</button>
                      </td>
                      <td className="mono-num">{put?.iv == null ? "—" : `${put.iv.toFixed(1)}%`}</td>
                      <td className={putOiDelta == null ? "mono-num text-white/45" : putOiDelta >= 0 ? "mono-num text-emerald-300/70" : "mono-num text-rose-300/70"}>
                        {putOiDelta == null ? "—" : `${putOiDelta > 0 ? "+" : ""}${compact(putOiDelta)}`}
                      </td>
                      <td className="mono-num">{compact(put?.open_interest)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-[1.4fr_1fr]">
            <div className="tr-panel p-3">
              <div className="flex items-center justify-between">
                <p className="eyebrow">High activity</p>
                <span className="text-[9px] text-white/25">volume / OI</span>
              </div>

              {unusualActivity.length ? (
                <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-3">
                  {unusualActivity.map((item) => (
                    <div key={`${item.option_type}-${item.strike}`} className="flex items-center justify-between text-[10px]">
                      <span className={item.option_type === "call" ? "text-emerald-300/70" : "text-rose-300/70"}>
                        {money(item.strike)} {item.option_type === "call" ? "C" : "P"}
                      </span>
                      <span className="mono-num text-right text-white/60" title={item.reason}>
                        {item.volume_oi_ratio.toFixed(2)}×
                        <span className="ml-1 text-[8px] text-white/25">{item.reason}</span>
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-[10px] text-white/30">No unusually active strikes detected.</p>
              )}
            </div>

            <div className="tr-panel p-3">
              <p className="eyebrow">Option details</p>

              {selected ? (
                <div className="mt-2 grid grid-cols-3 gap-2 text-[10px]">
                  <div><span className="text-white/30">Contract</span><p className="mt-1 text-white/75">{selected.symbol}</p></div>
                  <div><span className="text-white/30">IV</span><p className="mono-num mt-1">{selected.iv == null ? "—" : `${selected.iv.toFixed(2)}%`}</p></div>
                  <div><span className="text-white/30">Delta</span><p className="mono-num mt-1">{selected.delta == null ? "—" : selected.delta.toFixed(4)}</p></div>
                  <div><span className="text-white/30">Gamma</span><p className="mono-num mt-1">{selected.gamma == null ? "—" : selected.gamma.toFixed(4)}</p></div>
                  <div><span className="text-white/30">Theta</span><p className="mono-num mt-1">{selected.theta == null ? "—" : selected.theta.toFixed(4)}</p></div>
                  <div><span className="text-white/30">Vega</span><p className="mono-num mt-1">{selected.vega == null ? "—" : selected.vega.toFixed(4)}</p></div>
                  <div><span className="text-white/30">POP</span><p className="mono-num mt-1">{selected.pop == null ? "—" : `${selected.pop.toFixed(2)}%`}</p></div>
                  <div><span className="text-white/30">Bid / Ask</span><p className="mono-num mt-1">{money(selected.bid_price)} / {money(selected.ask_price)}</p></div>
                </div>
              ) : (
                <p className="mt-2 text-[10px] text-white/30">Select a call or put from the chain to inspect its Greeks.</p>
              )}
            </div>
          </div>

          <p className="mt-3 text-[9px] text-white/20">
            Levels are derivatives-derived, and positioning combines price, open-interest and option-premium changes. Confidence is an internal analytical score, not a probability or guarantee of direction.
          </p>
        </>
      )}
    </section>
  );
}
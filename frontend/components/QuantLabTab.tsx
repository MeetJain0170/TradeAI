"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  fetchMasterKnowledgeBase,
  fetchQuantTearsheet,
  runQuantAlphaMining,
  runQuantPortfolioOptimize,
  runQuantStatArb,
  type MasterKnowledgeBaseResponse,
  type MultiAgentAnalysisResponse,
  type QuantAlphaMineResponse,
  type QuantPortfolioOptimizeResponse,
  type QuantStatArbResponse,
  type QuantTearsheetResponse,
} from "@/lib/api";
import HedgeFundQuantPanel from "@/components/HedgeFundQuantPanel";

type QuantSubTab = "hedgefund" | "tearsheet" | "alpha" | "portfolio" | "statarb" | "knowledge";

const SUB_TABS: { key: QuantSubTab; label: string }[] = [
  { key: "hedgefund", label: "Markov & 5-Pod Hedge Fund Lab" },
  { key: "tearsheet", label: "360° Factor & Forensics" },
  { key: "alpha", label: "Alpha101 & LLM AlphaAgent" },
  { key: "portfolio", label: "Black-Litterman, RMT & Tail Risk" },
  { key: "statarb", label: "StatArb & Cointegration" },
  { key: "knowledge", label: "GraphRAG & Knowledge Base" },
];

export default function QuantLabTab({
  symbol,
  watchlist,
  agentResult,
}: {
  symbol: string;
  watchlist: string[];
  agentResult: MultiAgentAnalysisResponse | null;
}) {
  const [subTab, setSubTab] = useState<QuantSubTab>("hedgefund");
  const [period, setPeriod] = useState<string>("2y");
  const [notional, setNotional] = useState<number>(250000);

  const [tearsheet, setTearsheet] = useState<QuantTearsheetResponse | null>(null);
  const [tearsheetLoading, setTearsheetLoading] = useState(false);
  const [tearsheetErr, setTearsheetErr] = useState<string | null>(null);

  const defaultBasket = Array.from(
    new Set([
      symbol,
      ...(watchlist.length >= 3
        ? watchlist.slice(0, 8)
        : symbol.endsWith(".NS") || symbol.endsWith(".BO")
          ? ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "BEL.NS", "INFY.NS"]
          : ["NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "META"]),
    ]),
  ).join(", ");

  const [universeInput, setUniverseInput] = useState<string>(defaultBasket);
  const [customAlphaExpr, setCustomAlphaExpr] = useState<string>(
    "rank(ts_mean(ret, 20) / (ts_std(ret, 20) + 0.001)) - 0.3 * rank(ts_corr(close, volume, 10))",
  );
  const [alphaRes, setAlphaRes] = useState<QuantAlphaMineResponse | null>(null);
  const [alphaLoading, setAlphaLoading] = useState(false);
  const [alphaErr, setAlphaErr] = useState<string | null>(null);
  const alphaAbortRef = useRef<AbortController | null>(null);

  const [baseCurrency, setBaseCurrency] = useState<string>(
    symbol.endsWith(".NS") || symbol.endsWith(".BO") ? "INR" : "USD",
  );
  useEffect(() => {
    setBaseCurrency(symbol.endsWith(".NS") || symbol.endsWith(".BO") ? "INR" : "USD");
  }, [symbol]);
  const [viewExpectedRet, setViewExpectedRet] = useState<number>(18);
  const [viewConfidence, setViewConfidence] = useState<number>(72);
  const [optRes, setOptRes] = useState<QuantPortfolioOptimizeResponse | null>(null);
  const [optLoading, setOptLoading] = useState(false);
  const [optErr, setOptErr] = useState<string | null>(null);

  const [statArbRes, setStatArbRes] = useState<QuantStatArbResponse | null>(null);
  const [statArbLoading, setStatArbLoading] = useState(false);
  const [statArbErr, setStatArbErr] = useState<string | null>(null);

  const [kbRes, setKbRes] = useState<MasterKnowledgeBaseResponse | null>(null);
  const [kbLoading, setKbLoading] = useState(false);
  const [kbErr, setKbErr] = useState<string | null>(null);

  const loadTearsheet = useCallback(async () => {
    setTearsheetLoading(true);
    setTearsheetErr(null);
    try {
      const res = await fetchQuantTearsheet(symbol, period, notional);
      setTearsheet(res);
    } catch (err) {
      setTearsheetErr(err instanceof Error ? err.message : "Failed to load quant tearsheet.");
    } finally {
      setTearsheetLoading(false);
    }
  }, [symbol, period, notional]);

  useEffect(() => {
    void loadTearsheet();
  }, [loadTearsheet]);

  const loadKnowledgeBase = useCallback(async () => {
    setKbLoading(true);
    setKbErr(null);
    try {
      const res = await fetchMasterKnowledgeBase();
      setKbRes(res);
    } catch (err) {
      setKbErr(err instanceof Error ? err.message : "Failed to load Knowledge Base.");
    } finally {
      setKbLoading(false);
    }
  }, []);

  useEffect(() => {
    if (subTab === "knowledge" && !kbRes && !kbLoading && !kbErr) {
      void loadKnowledgeBase();
    }
  }, [subTab, kbRes, kbLoading, kbErr, loadKnowledgeBase]);

  const parseSymbols = () =>
    universeInput
      .split(/[,\s]+/)
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);

  const handleRunAlphaMine = async () => {
    alphaAbortRef.current?.abort();
    const ctrl = new AbortController();
    alphaAbortRef.current = ctrl;
    const timeoutId = window.setTimeout(() => ctrl.abort(), 30_000);
    setAlphaLoading(true);
    setAlphaErr(null);
    try {
      const res = await runQuantAlphaMining(
        {
          symbols: parseSymbols(),
          period,
          custom_expression: customAlphaExpr.trim() || undefined,
          generations: 2,
        },
        ctrl.signal,
      );
      if (!ctrl.signal.aborted) setAlphaRes(res);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setAlphaErr(
          "Alpha mining timed out after 30s (try a shorter horizon like 1Y or 2Y, or rebuild the API container to enable vectorized ts_decay_linear).",
        );
      } else {
        setAlphaErr(err instanceof Error ? err.message : "Alpha mining failed.");
      }
    } finally {
      window.clearTimeout(timeoutId);
      if (alphaAbortRef.current === ctrl) alphaAbortRef.current = null;
      setAlphaLoading(false);
    }
  };

  const handleCancelAlphaMine = () => {
    alphaAbortRef.current?.abort();
    alphaAbortRef.current = null;
    setAlphaLoading(false);
    setAlphaErr("Alpha mining cancelled.");
  };

  const handleRunPortfolioOpt = async () => {
    setOptLoading(true);
    setOptErr(null);
    try {
      const aiConf = agentResult?.conviction?.score_0_100
        ? Math.min(95, Math.max(35, Math.round(Math.abs(agentResult.conviction.score_0_100))))
        : viewConfidence;
      const res = await runQuantPortfolioOptimize({
        symbols: parseSymbols(),
        period,
        base_currency: baseCurrency,
        agent_views: [
          {
            symbol: symbol.toUpperCase(),
            expected_annual_return: viewExpectedRet / 100,
            confidence: aiConf / 100,
          },
        ],
      });
      setOptRes(res);
    } catch (err) {
      setOptErr(err instanceof Error ? err.message : "Portfolio optimization failed.");
    } finally {
      setOptLoading(false);
    }
  };

  const handleRunStatArb = async () => {
    setStatArbLoading(true);
    setStatArbErr(null);
    try {
      const res = await runQuantStatArb({
        symbols: parseSymbols(),
        period,
      });
      setStatArbRes(res);
    } catch (err) {
      setStatArbErr(err instanceof Error ? err.message : "StatArb cointegration scan failed.");
    } finally {
      setStatArbLoading(false);
    }
  };

  return (
    <section className="space-y-4">
      {/* Header & Sub-Navigation */}
      <div className="tr-surface p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
              INSTITUTIONAL QUANTITATIVE WORKSTATION
            </div>
            <h2 className="mt-1 text-lg font-bold tracking-tight">
              Quant Lab - {symbol}
            </h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              aria-label="Historical horizon"
              className="tr-input rounded-lg px-2.5 py-1.5 text-xs font-mono"
            >
              <option value="1y">1Y</option>
              <option value="2y">2Y</option>
              <option value="5y">5Y</option>
              <option value="10y">10Y</option>
              <option value="max">MAX (30Y+)</option>
            </select>
            <button
              type="button"
              onClick={() => void loadTearsheet()}
              disabled={tearsheetLoading}
              className="tr-btn-primary px-3 py-1.5 text-xs font-semibold"
            >
              {tearsheetLoading && subTab === "tearsheet" ? "Computing…" : "Refresh Quant"}
            </button>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5 border-t pt-3" style={{ borderColor: "var(--glass-border)" }}>
          {SUB_TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setSubTab(t.key)}
              className="tr-press rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors"
              style={{
                backgroundColor: subTab === t.key ? "var(--accent-soft)" : "var(--glass-tile)",
                color: subTab === t.key ? "var(--accent-primary)" : "var(--text-secondary)",
                border: `1px solid ${subTab === t.key ? "var(--accent-primary)" : "var(--glass-border)"}`,
              }}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {/* 0. Flagship Markov Chain, Forward-HMM, Jump Model & 5-Pod Institutional Command Center */}
      {subTab === "hedgefund" && (
        <HedgeFundQuantPanel symbol={symbol} period={period} notional={notional} />
      )}

      {/* 1. 360° Factor, Volatility, Microstructure & Forensics Tearsheet */}
      {subTab === "tearsheet" && (
        <div className="space-y-4">
          {tearsheetErr && (
            <div className="tr-surface p-4 text-xs" style={{ color: "var(--negative-ink)" }}>
              {tearsheetErr}
            </div>
          )}

          {tearsheet && (
            <>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <div className="tr-surface p-4">
                  <div className="tr-micro-label">Jensen Multi-Factor Alpha</div>
                  <div
                    className="mt-1 font-mono text-xl font-bold tr-tabular"
                    style={{
                      color:
                        tearsheet.barra_factor_model.alpha_annualized_pct >= 0
                          ? "var(--positive-ink)"
                          : "var(--negative-ink)",
                    }}
                  >
                    {tearsheet.barra_factor_model.alpha_annualized_pct >= 0 ? "+" : ""}
                    {tearsheet.barra_factor_model.alpha_annualized_pct}% / yr
                  </div>
                  <div className="mt-1 text-xs font-mono" style={{ color: "var(--text-muted)" }}>
                    t-stat {tearsheet.barra_factor_model.alpha_t_stat} · R²{" "}
                    {(tearsheet.barra_factor_model.r_squared * 100).toFixed(1)}%
                  </div>
                </div>

                <div className="tr-surface p-4">
                  <div className="tr-micro-label">Piotroski F / Beneish M</div>
                  <div className="mt-1 font-mono text-xl font-bold tr-tabular">
                    F {tearsheet.accounting_forensics.piotroski.f_score}/9 · M{" "}
                    {tearsheet.accounting_forensics.beneish.m_score}
                  </div>
                  <div
                    className="mt-1 text-xs font-semibold"
                    style={{
                      color: tearsheet.accounting_forensics.beneish.manipulation_flag
                        ? "var(--caution-ink)"
                        : "var(--positive-ink)",
                    }}
                  >
                    {tearsheet.accounting_forensics.beneish.manipulation_flag
                      ? "Accrual Flag (> -1.78)"
                      : "Clean Accruals (≤ -1.78)"}
                  </div>
                </div>

                <div className="tr-surface p-4">
                  <div className="tr-micro-label">Altman Z &amp; ROIC-WACC EVA</div>
                  <div className="mt-1 font-mono text-xl font-bold tr-tabular">
                    Z {tearsheet.accounting_forensics.solvency_and_eva.altman_z_score} · EVA{" "}
                    {tearsheet.accounting_forensics.solvency_and_eva.eva_spread_pct >= 0 ? "+" : ""}
                    {tearsheet.accounting_forensics.solvency_and_eva.eva_spread_pct}%
                  </div>
                  <div className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
                    Zone: {tearsheet.accounting_forensics.solvency_and_eva.solvency_zone.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())} · ROIC{" "}
                    {tearsheet.accounting_forensics.solvency_and_eva.roic_pct}%
                  </div>
                </div>

                <div className="tr-surface p-4">
                  <div className="tr-micro-label">GJR-GARCH / HAR-RV Vol</div>
                  <div className="mt-1 font-mono text-xl font-bold tr-tabular">
                    {tearsheet.volatility_econometrics.blended_forecast_annual_vol_pct}%
                  </div>
                  <div className="mt-1 text-xs font-mono" style={{ color: "var(--text-muted)" }}>
                    GJR {tearsheet.volatility_econometrics.gjr_garch_annual_vol_pct}% · HAR{" "}
                    {tearsheet.volatility_econometrics.har_rv_annual_vol_pct}% · YZ{" "}
                    {tearsheet.volatility_econometrics.yang_zhang_ohlc_annual_vol_pct}%
                  </div>
                </div>
              </div>

              {/* Barra Factor Table + Almgren-Chriss Execution */}
              <div className="grid gap-4 xl:grid-cols-12">
                <div className="tr-surface p-5 xl:col-span-7 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold">
                      Barra Structural Factor Decomposition ({tearsheet.exchange_profile.exchange})
                    </h3>
                    <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
                      Systematic {tearsheet.barra_factor_model.systematic_risk_share_pct}% vs Specific{" "}
                      {tearsheet.barra_factor_model.idiosyncratic_alpha_share_pct}%
                    </span>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr style={{ color: "var(--text-muted)", borderColor: "var(--glass-border)" }} className="border-b">
                          <th className="py-2">Factor</th>
                          <th className="py-2">Beta (β)</th>
                          <th className="py-2">t-Stat</th>
                          <th className="py-2">Var Contrib %</th>
                          <th className="py-2">95% Sig</th>
                        </tr>
                      </thead>
                      <tbody className="font-mono">
                        {tearsheet.barra_factor_model.factor_exposures.map((f) => (
                          <tr
                            key={f.factor}
                            className="border-b"
                            style={{ borderColor: "var(--glass-border)" }}
                          >
                            <td className="py-2 font-semibold">{f.factor}</td>
                            <td className="py-2 tr-tabular">{f.beta.toFixed(3)}</td>
                            <td className="py-2 tr-tabular">{f.t_stat.toFixed(2)}</td>
                            <td className="py-2 tr-tabular">{f.variance_contribution_pct.toFixed(1)}%</td>
                            <td className="py-2">
                              <span
                                className="rounded px-1.5 py-0.5 text-[10px]"
                                style={{
                                  backgroundColor: f.significant ? "var(--positive-soft)" : "var(--glass-tile)",
                                  color: f.significant ? "var(--positive-ink)" : "var(--text-muted)",
                                }}
                              >
                                {f.significant ? "SIGNIFICANT" : "NOISE"}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="tr-surface p-5 xl:col-span-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold">Square-Root Impact &amp; Almgren-Chriss</h3>
                    <label className="inline-flex items-center gap-1.5 text-[11px]" style={{ color: "var(--text-muted)" }}>
                      <span>Notional ({tearsheet.exchange_profile.currency})</span>
                      <input
                        type="number"
                        value={notional}
                        onChange={(e) => setNotional(Math.max(1000, Number(e.target.value) || 100000))}
                        aria-label="Order notional"
                        className="tr-input w-28 rounded px-2 py-1 font-mono text-xs"
                      />
                    </label>
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-xs">
                    <div className="tr-glass-tile p-2.5">
                      <div className="tr-micro-label">Square-Root Impact</div>
                      <div className="mt-0.5 font-mono font-bold">
                        {tearsheet.execution_and_impact.square_root_impact_bps} bps
                      </div>
                    </div>
                    <div className="tr-glass-tile p-2.5">
                      <div className="tr-micro-label">All-In 1-Way Cost</div>
                      <div className="mt-0.5 font-mono font-bold">
                        {tearsheet.execution_and_impact.total_expected_one_way_cost_bps} bps
                      </div>
                    </div>
                    <div className="tr-glass-tile p-2.5">
                      <div className="tr-micro-label">CPCV Median OOS Sharpe</div>
                      <div className="mt-0.5 font-mono font-bold">
                        {tearsheet.cpcv_validation.median_oos_sharpe} ({tearsheet.cpcv_validation.combinatorial_splits} paths)
                      </div>
                    </div>
                    <div className="tr-glass-tile p-2.5">
                      <div className="tr-micro-label">Wasserstein Drift</div>
                      <div
                        className="mt-0.5 font-mono font-bold"
                        style={{
                          color: tearsheet.wasserstein_drift.regime_break_alert
                            ? "var(--caution-ink)"
                            : "var(--positive-ink)",
                        }}
                      >
                        z={tearsheet.wasserstein_drift.drift_z_ratio} (×
                        {tearsheet.wasserstein_drift.recommended_risk_multiplier} size)
                      </div>
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <div className="tr-micro-label">Optimal Slice Trajectory ({tearsheet.exchange_profile.currency})</div>
                    {tearsheet.execution_and_impact.execution_schedule.length > 0 ? (
                      <div className="grid grid-cols-3 gap-1.5 font-mono text-[11px]">
                        {tearsheet.execution_and_impact.execution_schedule.map((s) => (
                          <div key={s.slice} className="tr-glass-tile px-2.5 py-1.5">
                            S{s.slice}: {s.pct_of_order}% ({Number.isFinite(s.shares) && s.shares >= 0 && s.shares < 1e7 ? `${Math.round(s.shares).toLocaleString("en-IN")} sh` : "n/a"})
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                        Slice schedule unavailable for this price/horizon snapshot. Try 2Y or click Refresh Quant.
                      </p>
                    )}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* 2. WorldQuant Alpha101, Qlib Alpha158 & Evolutionary LLM AlphaAgent */}
      {subTab === "alpha" && (
        <div className="tr-surface p-5 space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <label className="tr-micro-label">Cross-Sectional Universe (Unbounded Global Symbols)</label>
              <input
                value={universeInput}
                onChange={(e) => setUniverseInput(e.target.value)}
                className="tr-input mt-1 w-full rounded-lg px-3 py-2 font-mono text-xs"
              />
            </div>
            <div>
              <label className="tr-micro-label">
                Custom Symbolic Formula (AST-Safe: rank, zscore, ts_mean, ts_std, ts_corr, ts_decay)
              </label>
              <div className="mt-1 flex gap-2">
                <input
                  value={customAlphaExpr}
                  onChange={(e) => setCustomAlphaExpr(e.target.value)}
                  className="tr-input w-full rounded-lg px-3 py-2 font-mono text-xs"
                />
                {alphaLoading ? (
                  <button
                    type="button"
                    onClick={handleCancelAlphaMine}
                    className="tr-btn-secondary shrink-0 px-4 py-2 text-xs font-semibold"
                    style={{ color: "var(--negative-ink)", borderColor: "var(--bearish)" }}
                  >
                    Cancel (Evolving…)
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => void handleRunAlphaMine()}
                    className="tr-btn-primary shrink-0 px-4 py-2 text-xs font-semibold"
                  >
                    Mine Alphas
                  </button>
                )}
              </div>
            </div>
          </div>

          {!alphaRes && !alphaLoading && !alphaErr && (
            <div className="tr-glass-tile p-4 text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              Click <strong>Mine Alphas</strong> to score WorldQuant Alpha101 &amp; Qlib Alpha158 signals plus evolve your custom formula over the basket above (recommended horizon: <strong>1Y or 2Y</strong> for fastest runs; auto-times out at 30s).
            </div>
          )}

          {alphaErr && <p className="text-xs" style={{ color: "var(--negative-ink)" }}>{alphaErr}</p>}

          {alphaRes && (
            <div className="grid gap-4 xl:grid-cols-2">
              <div className="space-y-2">
                <h3 className="text-sm font-bold">
                  Evolutionary AlphaAgent / QuantaAlpha ({alphaRes.evolutionary_alpha_agent.accepted_count} Accepted ·{" "}
                  {alphaRes.evolutionary_alpha_agent.rejected_count} Pruned for Crowding)
                </h3>
                <div className="space-y-2">
                  {alphaRes.evolutionary_alpha_agent.accepted_alphas.map((a) => (
                    <div key={a.name} className="tr-glass-tile p-3 space-y-1">
                      <div className="flex items-center justify-between text-xs font-bold">
                        <span>{a.name} (Gen {a.generation})</span>
                        <span className="font-mono" style={{ color: "var(--accent-primary)" }}>
                          Rank-IC {a.rank_ic} · IC-IR {a.ic_ir} · t={a.t_stat}
                        </span>
                      </div>
                      <div className="text-[11px]" style={{ color: "var(--text-secondary)" }}>
                        {a.hypothesis}
                      </div>
                      <code className="block rounded border px-2 py-1 font-mono text-[11px]" style={{ backgroundColor: "var(--bg-canvas)", borderColor: "var(--glass-border)" }}>
                        {a.expression}
                      </code>
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="text-sm font-bold">WorldQuant Alpha101 &amp; Qlib Alpha158 Leaderboard</h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead>
                      <tr style={{ color: "var(--text-muted)", borderColor: "var(--glass-border)" }} className="border-b">
                        <th className="py-1.5">Factor</th>
                        <th className="py-1.5">Rank-IC</th>
                        <th className="py-1.5">IC-IR</th>
                        <th className="py-1.5">t-Stat</th>
                        <th className="py-1.5">Grinold IR</th>
                      </tr>
                    </thead>
                    <tbody>
                      {alphaRes.worldquant_qlib_leaderboard.map((row) => (
                        <tr key={row.alpha} className="border-b" style={{ borderColor: "var(--glass-border)" }}>
                          <td className="py-1.5 font-semibold">{row.alpha}</td>
                          <td className="py-1.5 font-semibold tr-tabular" style={{ color: row.rank_ic >= 0 ? "var(--positive-ink)" : "var(--negative-ink)" }}>{row.rank_ic}</td>
                          <td className="py-1.5 tr-tabular">{row.ic_ir}</td>
                          <td className="py-1.5 tr-tabular">{row.t_stat}</td>
                          <td className="py-1.5 tr-tabular">{row.grinold_expected_ir}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 3. Black-Litterman + RMT + NCO/HERC/CVaR + EVT Tail Risk */}
      {subTab === "portfolio" && (
        <div className="tr-surface p-5 space-y-4">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="md:col-span-2">
              <label className="tr-micro-label">Multi-Currency Global Basket (e.g. RELIANCE.NS, NVDA, ASML.AS, 7203.T)</label>
              <input
                value={universeInput}
                onChange={(e) => setUniverseInput(e.target.value)}
                className="tr-input mt-1 w-full rounded-lg px-3 py-2 font-mono text-xs"
              />
            </div>
            <div>
              <label className="tr-micro-label">AI View on {symbol}</label>
              <div className="mt-1 grid grid-cols-2 gap-1.5">
                <label className="space-y-0.5">
                  <span className="block text-[10px]" style={{ color: "var(--text-muted)" }}>Exp. Ann. %</span>
                  <input
                    type="number"
                    value={viewExpectedRet}
                    onChange={(e) => setViewExpectedRet(Number(e.target.value))}
                    aria-label="Expected annual return percent"
                    className="tr-input w-full rounded-lg px-2 py-1.5 font-mono text-xs"
                  />
                </label>
                <label className="space-y-0.5">
                  <span className="block text-[10px]" style={{ color: "var(--text-muted)" }}>Confidence %</span>
                  <input
                    type="number"
                    value={viewConfidence}
                    onChange={(e) => setViewConfidence(Number(e.target.value))}
                    aria-label="View confidence percent"
                    className="tr-input w-full rounded-lg px-2 py-1.5 font-mono text-xs"
                  />
                </label>
              </div>
            </div>
            <div className="flex items-end gap-2">
              <select
                value={baseCurrency}
                onChange={(e) => setBaseCurrency(e.target.value)}
                aria-label="Base currency"
                className="tr-input rounded-lg px-2.5 py-2 font-mono text-xs"
              >
                <option value="USD">USD</option>
                <option value="INR">INR</option>
                <option value="EUR">EUR</option>
                <option value="GBP">GBP</option>
              </select>
              <button
                type="button"
                onClick={() => void handleRunPortfolioOpt()}
                disabled={optLoading}
                className="tr-btn-primary w-full px-3 py-2 text-xs font-semibold"
              >
                {optLoading ? "Optimizing…" : "Optimize"}
              </button>
            </div>
          </div>

          {optErr && <p className="text-xs" style={{ color: "var(--negative-ink)" }}>{optErr}</p>}

          {optRes && (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4 text-xs">
                <div className="tr-glass-tile p-3">
                  <div className="tr-micro-label">Black-Litterman Posterior</div>
                  <div className="mt-1 font-mono text-base font-bold">
                    {optRes.black_litterman.expected_annual_return_pct}% ret · Sharpe{" "}
                    {optRes.black_litterman.expected_sharpe}
                  </div>
                </div>
                <div className="tr-glass-tile p-3">
                  <div className="tr-micro-label">RMT Marchenko-Pastur</div>
                  <div className="mt-1 font-mono text-base font-bold">
                    {optRes.black_litterman.rmt_diagnostics.noise_eigenvalues_cleaned} noise eigs cleaned
                  </div>
                  <div className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Cond# {optRes.black_litterman.rmt_diagnostics.condition_number_before} →{" "}
                    {optRes.black_litterman.rmt_diagnostics.condition_number_after}
                  </div>
                </div>
                <div className="tr-glass-tile p-3">
                  <div className="tr-micro-label">EVT GPD 99% Tail ES</div>
                  <div className="mt-1 font-mono text-sm font-bold" style={{ color: "var(--caution-ink)" }}>
                    -{optRes.cvar_and_evt_tail.evt_daily_es_99_pct}% daily
                  </div>
                  <div className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                    0.25x Kelly: {(optRes.cvar_and_evt_tail.recommended_quarter_kelly_exposure * 100).toFixed(0)}%
                  </div>
                </div>
                <div className="tr-glass-tile p-3">
                  <div className="tr-micro-label">CSCV PBO &amp; Hansen SPA</div>
                  <div className="mt-1 font-mono text-base font-bold">
                    PBO {optRes.overfitting_firewall.cscv_pbo.pbo_pct}% · SPA p=
                    {optRes.overfitting_firewall.hansen_spa_and_whites_rc.hansen_spa_p_value}
                  </div>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr style={{ color: "var(--text-muted)", borderColor: "var(--glass-border)" }} className="border-b">
                      <th className="py-2">Asset</th>
                      <th className="py-2">Ccy</th>
                      <th className="py-2">Eq Prior %</th>
                      <th className="py-2">BL Post %</th>
                      <th className="py-2">Black-Litterman Wt</th>
                      <th className="py-2">NCO Wt</th>
                      <th className="py-2">HERC Wt</th>
                      <th className="py-2">Min-CVaR Wt</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.keys(optRes.black_litterman.weights).map((sym) => (
                      <tr key={sym} className="border-b" style={{ borderColor: "var(--glass-border)" }}>
                        <td className="py-2 font-bold">{sym}</td>
                        <td className="py-2">{optRes.asset_currencies[sym]}</td>
                        <td className="py-2 tr-tabular">
                          {optRes.black_litterman.prior_equilibrium_returns_pct[sym]}%
                        </td>
                        <td className="py-2 tr-tabular">
                          {optRes.black_litterman.posterior_bl_returns_pct[sym]}%
                        </td>
                        <td className="py-2 font-bold tr-tabular">
                          {(optRes.black_litterman.weights[sym] * 100).toFixed(1)}%
                        </td>
                        <td className="py-2 tr-tabular">{((optRes.nco_weights[sym] ?? 0) * 100).toFixed(1)}%</td>
                        <td className="py-2 tr-tabular">{((optRes.herc_weights[sym] ?? 0) * 100).toFixed(1)}%</td>
                        <td className="py-2 tr-tabular">
                          {((optRes.cvar_and_evt_tail.cvar_optimal_weights[sym] ?? 0) * 100).toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 4. StatArb: Johansen VECM, Engle-Granger, Kalman Filter & Ornstein-Uhlenbeck */}
      {subTab === "statarb" && (
        <div className="tr-surface p-5 space-y-4">
          <div className="flex flex-wrap items-end gap-2">
            <div className="min-w-[260px] flex-1">
              <label className="tr-micro-label">Sector / Pair Cointegration Universe</label>
              <input
                value={universeInput}
                onChange={(e) => setUniverseInput(e.target.value)}
                className="tr-input mt-1 w-full rounded-lg px-3 py-2 font-mono text-xs"
              />
            </div>
            <button
              type="button"
              onClick={() => void handleRunStatArb()}
              disabled={statArbLoading}
              className="tr-btn-primary px-4 py-2 text-xs font-semibold"
            >
              {statArbLoading ? "Scanning…" : "Scan Cointegration"}
            </button>
          </div>

          {statArbErr && <p className="text-xs" style={{ color: "var(--negative-ink)" }}>{statArbErr}</p>}

          {statArbRes && (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-3 text-xs font-mono">
                <span className="tr-glass-tile px-3 py-1.5">
                  Johansen Trace(r=0): <strong>{statArbRes.johansen_trace_stat_r0}</strong>
                </span>
                <span className="tr-glass-tile px-3 py-1.5">
                  Max-Eigen(r=0): <strong>{statArbRes.johansen_max_eig_stat_r0}</strong>
                </span>
                <span className="tr-glass-tile px-3 py-1.5">
                  Cointegrated Pairs (5%): <strong>{statArbRes.cointegrated_pairs_found}</strong>
                </span>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr style={{ color: "var(--text-muted)", borderColor: "var(--glass-border)" }} className="border-b">
                      <th className="py-2">Pair</th>
                      <th className="py-2">ADF t-Stat</th>
                      <th className="py-2">Cointegrated</th>
                      <th className="py-2">Kalman β_t</th>
                      <th className="py-2">Live Z-Score</th>
                      <th className="py-2">OU Half-Life</th>
                      <th className="py-2">OU Signal</th>
                    </tr>
                  </thead>
                  <tbody>
                    {statArbRes.pairs.map((p) => (
                      <tr key={p.pair} className="border-b" style={{ borderColor: "var(--glass-border)" }}>
                        <td className="py-2 font-bold">{p.pair}</td>
                        <td className="py-2 tr-tabular">{p.adf_t_stat}</td>
                        <td className="py-2">
                          <span
                            className="rounded px-1.5 py-0.5 text-[10px] font-bold"
                            style={{
                              backgroundColor: p.cointegrated ? "var(--positive-soft)" : "var(--glass-tile)",
                              color: p.cointegrated ? "var(--positive-ink)" : "var(--text-muted)",
                            }}
                          >
                            {p.cointegrated ? "YES (5%)" : "NO"}
                          </span>
                        </td>
                        <td className="py-2 tr-tabular">{p.kalman_hedge_beta}</td>
                        <td className="py-2 tr-tabular">{p.kalman_z_score}</td>
                        <td className="py-2 tr-tabular">{p.half_life_days}d</td>
                        <td className="py-2">
                          <span
                            className="rounded px-1.5 py-0.5 text-[10px] font-bold"
                            style={{
                              backgroundColor:
                                p.ou_signal === "NEUTRAL" ? "var(--glass-tile)" : "var(--accent-soft)",
                              color:
                                p.ou_signal === "NEUTRAL" ? "var(--text-muted)" : "var(--accent-primary)",
                            }}
                          >
                            {p.ou_signal.replace(/_/g, " ")}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 5. Unbounded GraphRAG Supply Chain & Master Authoritative Knowledge Base */}
      {subTab === "knowledge" && (
        <div className="space-y-4">
          {tearsheet && tearsheet.supply_chain_knowledge_graph.edges.length > 0 && (
            <div className="tr-surface p-5 space-y-3">
              <h3 className="text-sm font-bold">
                Bi-Temporal Supply-Chain &amp; Macro Contagion Graph - {symbol}
              </h3>
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 text-xs font-mono">
                {tearsheet.supply_chain_knowledge_graph.edges.map((e, i) => (
                  <div key={i} className="tr-glass-tile p-2.5">
                    <span className="font-bold">{e.source}</span>{" "}
                    <span style={{ color: "var(--accent-primary)" }}>-[{e.relation}]→</span>{" "}
                    <span className="font-bold">{e.target}</span>{" "}
                    <span style={{ color: "var(--text-muted)" }}>(w={e.weight})</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {kbLoading && (
            <div className="tr-surface p-6 text-xs animate-pulse" style={{ color: "var(--text-muted)" }}>
              Loading authoritative knowledge base and security master index…
            </div>
          )}

          {kbErr && (
            <div className="tr-surface flex items-center justify-between gap-3 p-4 text-xs" style={{ color: "var(--negative-ink)" }}>
              <span>{kbErr}</span>
              <button type="button" onClick={() => void loadKnowledgeBase()} className="tr-btn-secondary px-3 py-1 text-xs">
                Retry
              </button>
            </div>
          )}

          {kbRes && (
            <div className="tr-surface p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold">
                  Authoritative Regulatory, Central Bank, XBRL &amp; Academic Factor Knowledge Base
                </h3>
                <span className="font-mono text-xs" style={{ color: "var(--text-muted)" }}>
                  Security Master Indexed: {kbRes.security_master.total_indexed_securities.toLocaleString()} equities ·{" "}
                  {kbRes.security_master.isin_mapped.toLocaleString()} ISINs
                </span>
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                {Object.entries(kbRes.knowledge_base_links).map(([cat, links]) => (
                  <div key={cat} className="tr-glass-tile p-4 space-y-2.5">
                    <div className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                      {cat.replace(/_/g, " ").toUpperCase()}
                    </div>
                    <ul className="space-y-2 text-xs">
                      {links.map((item) => (
                        <li key={item.name} className="space-y-0.5">
                          <a
                            href={item.url}
                            target="_blank"
                            rel="noreferrer"
                            className="font-semibold underline decoration-dotted hover:opacity-80"
                            style={{ color: "var(--text-primary)" }}
                          >
                            {item.name} ({item.jurisdiction}) ↗
                          </a>
                          <p style={{ color: "var(--text-muted)" }}>{item.purpose}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

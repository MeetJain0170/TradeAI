"use client";

import { useEffect, useMemo, useState, useRef } from "react";
import { analyzeResearch, ApiError, type ResearchAnalysis, type ResearchEvent } from "@/lib/api";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Research analysis is unavailable.";
}

function cleanText(input: string | null | undefined): string {
  if (!input) return "";
  return input
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/<[^>]*>/g, "")
    .replace(/\*\*/g, "")
    .replace(/__+/g, "")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/[`*_~]/g, "")
    .replace(/\s+/g, " ")
    .replace(/\s+([,.;!?])/g, "$1")
    .replace(/([.!?])([A-Za-z])/g, "$1 $2")
    .trim();
}

function sentenceGroups(input: string, maxPerGroup = 2): string[] {
  const text = cleanText(input);
  if (!text) return [];
  const sentences = text.match(/[^.!?]+[.!?]+|[^.!?]+$/g) ?? [text];
  const groups: string[] = [];
  for (let i = 0; i < sentences.length; i += maxPerGroup) {
    groups.push(sentences.slice(i, i + maxPerGroup).join(" ").trim());
  }
  return groups.filter(Boolean);
}

function humanReason(input: string): string {
  const labels: Record<string, string> = {
    insufficient_company_specific_evidence: "Fewer than 3 company-specific sources passed entity validation.",
    insufficient_source_diversity: "Fewer than 2 independent sources passed the evidence gate.",
    no_primary_source: "No primary source was available.",
    no_company_specific_evidence: "No company-specific evidence passed entity validation.",
    low_decision_relevance: "Retrieved evidence is not sufficiently relevant to the requested decision horizon.",
  };
  return labels[input] ?? titleCase(input);
}

function newsWindowLabel(value: string | null | undefined): string {
  if (!value || value === "available_articles") return "Current available coverage";
  return titleCase(value);
}

function titleCase(input: string | null | undefined): string {
  if (!input) return "Unavailable";
  return input
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatNumber(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "Unavailable";
  return new Intl.NumberFormat("en-US", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 0,
  }).format(value);
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return date.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function freshnessLabel(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "Freshness unavailable";
  if (value >= 0.75) return "Fresh";
  if (value >= 0.45) return "Recent";
  if (value >= 0.20) return "Aging";
  return "Stale";
}

function signalTone(value: string | null | undefined): "positive" | "negative" | "neutral" {
  const normalized = (value ?? "").toLowerCase();
  if (/(bullish|positive|strong|profitable|improv|growth|buy)/.test(normalized)) return "positive";
  if (/(bearish|negative|weak|sell|risk|poor|declin)/.test(normalized)) return "negative";
  return "neutral";
}

function SignalPill({ value, label }: { value: string; label?: string }) {
  const tone = signalTone(value);
  return (
    <span className={`research-signal research-signal-${tone}`}>
      <span className="research-signal-dot" />
      {label ? `${label} · ` : ""}{titleCase(value)}
    </span>
  );
}

function MetricCard({
  label,
  value,
  tone = "neutral",
  hint,
}: {
  label: string;
  value: string;
  tone?: "positive" | "negative" | "neutral";
  hint?: string;
}) {
  return (
    <div className="research-metric">
      <span className="research-metric-label">{label}</span>
      <span className={`research-metric-value research-${tone}`}>{value}</span>
      {hint && <span className="research-metric-hint">{hint}</span>}
    </div>
  );
}

function SectionHeader({
  eyebrow,
  title,
  count,
}: {
  eyebrow: string;
  title?: string;
  count?: string;
}) {
  return (
    <div className="research-section-header">
      <div>
        <p className="research-eyebrow">{eyebrow}</p>
        {title && <h3 className="research-section-title">{title}</h3>}
      </div>
      {count && <span className="research-count">{count}</span>}
    </div>
  );
}

function EventRow({ event }: { event: ResearchEvent }) {
  const importance = (event.importance ?? "").toLowerCase();
  return (
    <div className="research-event">
      <div className="research-event-marker">
        <span />
      </div>
      <div className="research-event-main">
        <div className="research-event-date">{formatDate(event.event_date)}</div>
        <div className="research-event-title">{cleanText(event.title) || titleCase(event.event_type)}</div>
        <div className="research-event-meta">
          <span>{cleanText(event.source) || "Unknown source"}</span>
          {importance && <span className={`research-importance research-${signalTone(importance)}`}>{titleCase(importance)}</span>}
        </div>
      </div>
      {event.source_url && (
        <a
          href={event.source_url}
          target="_blank"
          rel="noreferrer"
          className="research-open"
          aria-label={`Open ${event.title} source`}
        >
          Open source <span aria-hidden="true">↗</span>
        </a>
      )}
    </div>
  );
}

function EvidenceCard({ item, index }: { item: ResearchAnalysis["evidence"][number]; index: number }) {
  const [expanded, setExpanded] = useState(false);
  const content = cleanText(item.content);
  const metadata = item.metadata ?? {};
  const sourceType = titleCase(item.document_type);
  const published = item.published_at ? formatDate(item.published_at) : null;

  return (
    <article className="research-evidence-card">
      <div className="research-evidence-top">
        <div className="research-rank">{String(index + 1).padStart(2, "0")}</div>
        <div className="min-w-0 flex-1">
          <div className="research-source-line">
            <span>{cleanText(item.source) || "Unknown source"}</span>
            <span>·</span>
            <span>{sourceType}</span>
            {item.source_tier != null && <span>· Tier {item.source_tier}</span>}
            {item.source_primary && <span className="research-primary-badge">Primary</span>}
            {published && (
              <>
                <span>·</span>
                <span>{published}</span>
              </>
            )}
          </div>
          <h4 className="research-evidence-title">{cleanText(item.title) || cleanText(item.source) || "Untitled source"}</h4>
        </div>
        <div className="research-score-stack">
          <span title="Vector retrieval score">
            Retrieval {item.retrieval_score == null ? "Unavailable" : item.retrieval_score.toFixed(2)}
          </span>
          <span title="Reranker score">
            Rerank {item.rerank_score == null ? "Unavailable" : item.rerank_score.toFixed(2)}
          </span>
          <span title="Final evidence score">
            Final {item.final_evidence_score == null ? "Unavailable" : item.final_evidence_score.toFixed(2)}
          </span>
        </div>
      </div>

      <p className={`research-evidence-content ${expanded ? "" : "research-evidence-clamp"}`}>
        {content || "No source excerpt available."}
      </p>

      <div className="research-evidence-actions">
        {content.length > 300 && (
          <button type="button" onClick={() => setExpanded((current) => !current)} className="research-text-button">
            {expanded ? "Show less" : "Read more"}
          </button>
        )}
        {item.source_url && (
          <a href={item.source_url} target="_blank" rel="noreferrer" className="research-open">
            Open source <span aria-hidden="true">↗</span>
          </a>
        )}
      </div>

      {expanded && (
        <details className="research-details">
          <summary>View advanced metadata</summary>
          <div className="research-details-grid">
            <span>Document ID <b>{item.document_id}</b></span>
            <span>Chunk ID <b>{item.chunk_id}</b></span>
            <span>Retrieved <b>{item.retrieved_at ? formatDate(item.retrieved_at) : "Unavailable"}</b></span>
            <span>Source quality <b>{item.source_quality == null ? "Unavailable" : item.source_quality.toFixed(2)}</b></span>
            <span>Freshness <b>{freshnessLabel(item.freshness_score)}</b></span>
            <span>Entity relevance <b>{item.entity_relevance_score.toFixed(2)}</b></span>
            <span>Decision relevance <b>{item.decision_relevance_score.toFixed(2)}</b></span>
            <span>Corroboration <b>{item.corroboration_count}</b></span>
            {Object.entries(metadata).slice(0, 6).map(([key, value]) => (
              <span key={key}>{titleCase(key)} <b>{typeof value === "string" ? cleanText(value) : String(value)}</b></span>
            ))}
          </div>
        </details>
      )}
    </article>
  );
}

function RagDiagnostics({ diagnostics }: { diagnostics: Record<string, unknown> }) {
  const qdrant = (diagnostics.qdrant ?? {}) as Record<string, unknown>;
  const status = String(diagnostics.status ?? "UNKNOWN");
  const candidateCount = Number(diagnostics.candidate_count ?? 0);
  const acceptedCount = Number(diagnostics.accepted_count ?? 0);
  const rejectedCount = Number(diagnostics.rejected_count ?? 0);
  const sourceDiversity = Number(diagnostics.source_diversity ?? 0);
  const primarySources = Number(diagnostics.primary_sources ?? 0);
  const reasons = Array.isArray(diagnostics.gate_reasons)
    ? diagnostics.gate_reasons.map(String)
    : [];

  const qdrantStatus = String(qdrant.status ?? "UNKNOWN");
  const healthy = qdrantStatus === "READY" || qdrantStatus === "EMPTY_CORPUS";

  return (
    <section className="research-card">
      <SectionHeader eyebrow="RAG intelligence" title="Evidence pipeline diagnostics" count={titleCase(status)} />
      <div className="research-metric-grid research-metric-grid-four">
        <MetricCard label="Retrieved" value={String(candidateCount)} hint="Candidate evidence" />
        <MetricCard label="Accepted" value={String(acceptedCount)} tone={acceptedCount ? "positive" : "neutral"} hint="Entity-valid evidence" />
        <MetricCard label="Sources" value={String(sourceDiversity)} hint={`${primarySources} primary`} />
        <MetricCard label="Rejected" value={String(rejectedCount)} tone={rejectedCount ? "negative" : "neutral"} hint="Failed deterministic validation" />
      </div>
      <div className="research-submetrics mt-3">
        <div>
          <span>Qdrant</span>
          <b>{titleCase(qdrantStatus)}</b>
        </div>
        <div>
          <span>Collection</span>
          <b>{String(qdrant.collection ?? "Unavailable")}</b>
        </div>
        <div>
          <span>Vectors</span>
          <b>{String(qdrant.vector_count ?? "Unavailable")}</b>
        </div>
        <div>
          <span>Dimension</span>
          <b>
            {String(qdrant.actual_dimension ?? "—")} / {String(qdrant.expected_dimension ?? "—")}
          </b>
        </div>
      </div>
      {!healthy && Array.isArray(qdrant.errors) && qdrant.errors.length > 0 && (
        <div className="research-error mt-3">
          <div className="research-error-icon">!</div>
          <div>
            <strong>RAG infrastructure issue</strong>
            <p>{qdrant.errors.map(String).join(" ")}</p>
          </div>
        </div>
      )}
      {reasons.length > 0 && (
        <div className="research-bullet-list mt-3">
          {reasons.map((reason) => (
            <div key={reason} className="research-bullet">
              <span>i</span>
              <p>{humanReason(reason)}</p>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function copyReportFallback(text: string): boolean {
  try {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    const copied = document.execCommand("copy");
    document.body.removeChild(textarea);
    return copied;
  } catch {
    return false;
  }
}

function formatResearchReport(analysis: ResearchAnalysis, symbol: string): string {
  const lines: string[] = [];
  const add = (heading: string, value?: string | null) => {
    if (value?.trim()) lines.push(`${heading}\\n${cleanText(value)}`);
  };
  const addList = (heading: string, values?: string[]) => {
    if (!values?.length) return;
    lines.push(`${heading}\\n${values.map((item) => `• ${cleanText(item)}`).join("\\n")}`);
  };

  lines.push(`TRADEAI RESEARCH REPORT — ${symbol}`);
  lines.push(`Generated: ${analysis.generated_at ? formatDate(analysis.generated_at) : "Date unavailable"}`);

  lines.push(
    `MARKET SIGNAL\\nSignal: ${titleCase(analysis.signal ?? analysis.market_view?.trend)}\\n` +
    `Signal score: ${analysis.signal_score == null ? "Unavailable" : analysis.signal_score.toFixed(3)}\\n` +
    `Confidence: ${analysis.confidence == null ? "Unavailable" : `${Math.round(analysis.confidence * 100)}%`}\n` +
    `Trade readiness: ${titleCase(analysis.trade_readiness)}\n` +
    `Forecast alignment: ${titleCase(analysis.forecast_alignment)}`,
  );

  add("TRADE THESIS", analysis.summary);
  add("OVERALL ASSESSMENT", analysis.overall_assessment);

  if (analysis.forecast) {
    lines.push(
      `FORECAST\n` +
      `Direction: ${titleCase(analysis.forecast.direction)}\n` +
      `Expected return: ${analysis.forecast.expected_return == null ? "Unavailable" : `${(analysis.forecast.expected_return * 100).toFixed(2)}%`}\n` +
      `Confidence: ${(analysis.forecast.confidence * 100).toFixed(0)}%\n` +
      `Agreement: ${titleCase(analysis.forecast.agreement)}\n` +
      `Models: ${analysis.forecast.available_model_count}/${analysis.forecast.model_count}`,
    );
  }

  lines.push(
    `DECISION CONTEXT\n` +
    `Readiness: ${titleCase(analysis.decision_context.trade_readiness)}\n` +
    `Forecast alignment: ${titleCase(analysis.decision_context.forecast_alignment)}\n` +
    `Entry/confirmation: ${analysis.decision_context.entry_zone?.length ? analysis.decision_context.entry_zone.map(formatNumber).join(" · ") : "Unavailable"}\n` +
    `Invalidation: ${formatNumber(analysis.decision_context.invalidation)}\n` +
    `Risk/reward: ${analysis.decision_context.risk_reward == null ? "Unavailable" : analysis.decision_context.risk_reward.toFixed(2)}`,
  );

  const components = Object.entries(analysis.signal_components ?? {});
  if (components.length) {
    lines.push(
      `SIGNAL ENGINE\\n${components.map(([name, component]) =>
        `• ${titleCase(name)}: score ${component.score >= 0 ? "+" : ""}${component.score.toFixed(3)}, ` +
        `weight ${(component.weight * 100).toFixed(0)}%, confidence ${(component.confidence * 100).toFixed(0)}%`
      ).join("\\n")}`,
    );
  }

  lines.push(
    `MARKET CONTEXT\\nF&O bias: ${titleCase(analysis.market_view?.fno_bias)}`,
  );

  lines.push(
    `TECHNICAL ANALYSIS\\n` +
    `Trend: ${titleCase(analysis.technical_analysis.trend)}\\n` +
    `Momentum: ${titleCase(analysis.technical_analysis.momentum)}\\n` +
    `RSI: ${formatNumber(analysis.technical_analysis.rsi)}\\n` +
    `MACD: ${formatNumber(analysis.technical_analysis.macd)}\\n` +
    `Volatility: ${titleCase(analysis.technical_analysis.volatility)}`,
  );

  const movingAverages = Object.entries(analysis.technical_analysis.moving_averages ?? {})
    .filter(([, value]) => value != null)
    .map(([key, value]) => `• ${titleCase(key)}: ${formatNumber(value)}`);
  if (movingAverages.length) lines.push(`MOVING AVERAGES\\n${movingAverages.join("\\n")}`);

  lines.push(
    `PRICE LEVELS\\nSupport: ${analysis.technical_analysis.support?.length ? analysis.technical_analysis.support.map(formatNumber).join(" · ") : "Unavailable"}\\n` +
    `Resistance: ${analysis.technical_analysis.resistance?.length ? analysis.technical_analysis.resistance.map(formatNumber).join(" · ") : "Unavailable"}`,
  );

  lines.push(
    `FUNDAMENTALS\\n` +
    `Valuation: ${cleanText(analysis.fundamentals.valuation) || "Unavailable"}\\n` +
    `Growth: ${cleanText(analysis.fundamentals.growth) || "Unavailable"}\\n` +
    `Profitability: ${cleanText(analysis.fundamentals.profitability) || "Unavailable"}\\n` +
    `Financial health: ${cleanText(analysis.fundamentals.financial_health) || "Unavailable"}`,
  );

  lines.push(
    `NEWS SENTIMENT\\n` +
    `Overall: ${titleCase(analysis.news_sentiment.overall)}\\n` +
    `Window: ${newsWindowLabel(analysis.news_sentiment.window)}\\n` +
    `Average score: ${analysis.news_sentiment.average_score == null ? "Unavailable" : analysis.news_sentiment.average_score.toFixed(3)}\\n` +
    `Positive: ${analysis.news_sentiment.positive}\\nNeutral: ${analysis.news_sentiment.neutral}\\nNegative: ${analysis.news_sentiment.negative}\\n` +
    `Confidence: ${analysis.news_sentiment.confidence == null ? "Unavailable" : `${Math.round(analysis.news_sentiment.confidence * 100)}%`}`,
  );

  addList("CATALYSTS", analysis.catalysts);
  addList("RISKS", analysis.risks);

  const decision = analysis.decision_context;
  if (decision) {
    addList("BULLISH CONFIRMATION", decision.bullish_confirmation);
    addList("BEARISH CONFIRMATION", decision.bearish_confirmation);
    addList("KEY UNKNOWNS", decision.key_unknowns);
  }

  if (analysis.claims?.length) {
    lines.push(
      `GROUNDED CLAIMS\\n${analysis.claims.map((claim) =>
        `• ${cleanText(claim.claim)} [Evidence: ${claim.evidence_ids.length}]`
      ).join("\\n")}`,
    );
  }

  if (analysis.upcoming_events?.length) {
    lines.push(
      `UPCOMING / DETECTED EVENTS\\n${analysis.upcoming_events.map((event) =>
        `• ${formatDate(event.event_date)} — ${cleanText(event.title) || titleCase(event.event_type)} — ${cleanText(event.source) || "Unknown source"}${event.importance ? ` — ${titleCase(event.importance)}` : ""}${event.source_url ? ` — ${event.source_url}` : ""}`
      ).join("\\n")}`,
    );
  }

  if (analysis.evidence?.length) {
    lines.push(
      `RAG EVIDENCE / RESEARCH SOURCES\\n${analysis.evidence.map((item, index) => {
        const metadata = item.metadata ?? {};
        const metadataText = Object.entries(metadata)
          .slice(0, 12)
          .map(([key, value]) => `${titleCase(key)}=${typeof value === "string" ? cleanText(value) : String(value)}`)
          .join("; ");

        return [
          `[${String(index + 1).padStart(2, "0")}] ${cleanText(item.title) || cleanText(item.source) || "Untitled source"}`,
          `Source: ${cleanText(item.source) || "Unknown source"} | Type: ${titleCase(item.document_type)} | Tier: ${item.source_tier ?? "Unavailable"} | Primary: ${item.source_primary ? "Yes" : "No"}`,
          `Published: ${item.published_at ? formatDate(item.published_at) : "Unavailable"} | Retrieval: ${item.retrieval_score == null ? "Unavailable" : item.retrieval_score.toFixed(3)} | Rerank: ${item.rerank_score == null ? "Unavailable" : item.rerank_score.toFixed(3)} | Final: ${item.final_evidence_score == null ? "Unavailable" : item.final_evidence_score.toFixed(3)}`,
          `Source quality: ${item.source_quality == null ? "Unavailable" : item.source_quality.toFixed(3)} | Freshness: ${freshnessLabel(item.freshness_score)} | Entity relevance: ${item.entity_relevance_score.toFixed(3)} | Decision relevance: ${item.decision_relevance_score.toFixed(3)} | Corroboration: ${item.corroboration_count}`,
          `URL: ${item.source_url || "Unavailable"}`,
          metadataText ? `Metadata: ${metadataText}` : "",
          `Excerpt: ${cleanText(item.content) || "No source excerpt available."}`,
        ].filter(Boolean).join("\\n");
      }).join("\\n\\n")}`,
    );
  }

  const ragDiagnostics = analysis.rag_diagnostics ?? {};
  lines.push(
    `RAG DIAGNOSTICS\n` +
    `Status: ${titleCase(String(ragDiagnostics.status ?? "Unknown"))}\n` +
    `Retrieved candidates: ${String(ragDiagnostics.candidate_count ?? 0)}\n` +
    `Accepted evidence: ${String(ragDiagnostics.accepted_count ?? analysis.evidence.length)}\n` +
    `Rejected evidence: ${String(ragDiagnostics.rejected_count ?? 0)}\n` +
    `Source diversity: ${String(ragDiagnostics.source_diversity ?? 0)}\n` +
    `Primary sources: ${String(ragDiagnostics.primary_sources ?? 0)}`,
  );

  const qualityEntries = Object.entries(analysis.data_quality ?? {});
  if (qualityEntries.length) {
    lines.push(`PIPELINE HEALTH\\n${qualityEntries.map(([key, value]) => `• ${titleCase(key)}: ${titleCase(value)}`).join("\\n")}`);
  }

  lines.push("\\nThis report was generated from TradeAI's local research pipeline. The deterministic signal engine controls the final signal and confidence; AI synthesis is narrative only.");
  return lines.join("\\n\\n").trim();
}

function ResearchLoading() {
  return (
    <div className="research-loading">
      <div className="research-loading-scanner" aria-hidden="true">
        <span className="research-loading-ring" />
        <span className="research-loading-lens">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="m20 20-4.5-4.5M10.8 17a6.2 6.2 0 1 1 0-12.4 6.2 6.2 0 0 1 0 12.4Z" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
        </span>
        <span className="research-loading-scan" />
      </div>
      <div>
        <p className="research-loading-title">Running local research</p>
        <p className="research-loading-copy">Market data · RAG evidence · forecasting · signal fusion · AI synthesis</p>
      </div>
    </div>
  );
}

export default function ResearchPanel({ symbol }: { symbol: string }) {
  const [query, setQuery] = useState("");
  const [analysis, setAnalysis] = useState<ResearchAnalysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setAnalysis(null);
    setError(null);
  }, [symbol]);

  async function copyResearchReport() {
    if (!analysis) return;
    const report = formatResearchReport(analysis, symbol);
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(report);
      } else if (!copyReportFallback(report)) {
        throw new Error("Clipboard access is unavailable in this browser.");
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      if (copyReportFallback(report)) {
        setCopied(true);
        window.setTimeout(() => setCopied(false), 1800);
      }
    }
  }

  async function runResearch() {
    const question = query.trim();
    if (!question) return;
    setLoading(true);
    setError(null);
    try {
      setAnalysis(
        await analyzeResearch({
          symbol,
          question,
          top_k: 30,
          top_n: 8,
          refresh_news: true,
          news_limit: 24,
          horizon: "medium",
        }),
      );
    } catch (requestError) {
      if (requestError instanceof ApiError && requestError.status === 401) {
        window.dispatchEvent(new Event("tradeai-auth-expired"));
        setAnalysis(null);
        setError("Your session expired. Please sign in again.");
      } else {
        setAnalysis(null);
        setError(errorMessage(requestError));
      }
    } finally {
      setLoading(false);
    }
  }

  const queryRef = useRef<HTMLTextAreaElement | null>(null);
  const scrollTrackRef = useRef<HTMLDivElement | null>(null);
  const scrollThumbRef = useRef<HTMLDivElement | null>(null);

  function updateQueryScrollbar() {
    const textarea = queryRef.current;
    const track = scrollTrackRef.current;
    const thumb = scrollThumbRef.current;

    if (!textarea || !track || !thumb) return;

    const scrollable = textarea.scrollHeight - textarea.clientHeight;

    if (scrollable <= 0) {
      thumb.style.height = "100%";
      thumb.style.top = "0";
      return;
    }

    const trackHeight = track.clientHeight;

    const thumbHeight = Math.max(
      24,
      (textarea.clientHeight / textarea.scrollHeight) * trackHeight,
    );

    const maxThumbTop = trackHeight - thumbHeight;

    const thumbTop =
      (textarea.scrollTop / scrollable) * maxThumbTop;

    thumb.style.height = `${thumbHeight}px`;
    thumb.style.top = `${Math.max(0, Math.min(maxThumbTop, thumbTop))}px`;
  }

  function scrollTextareaFromPointer(clientY: number) {
    const textarea = queryRef.current;
    const track = scrollTrackRef.current;
    const thumb = scrollThumbRef.current;

    if (!textarea || !track || !thumb) return;

    const rect = track.getBoundingClientRect();

    const trackHeight = track.clientHeight;
    const thumbHeight = thumb.offsetHeight;
    const maxThumbTop = trackHeight - thumbHeight;

    const pointerPosition = clientY - rect.top - thumbHeight / 2;

    const thumbTop = Math.max(
      0,
      Math.min(maxThumbTop, pointerPosition),
    );

    const scrollable =
      textarea.scrollHeight - textarea.clientHeight;

    if (maxThumbTop <= 0 || scrollable <= 0) return;

    textarea.scrollTop =
      (thumbTop / maxThumbTop) * scrollable;
  }

  function handleScrollbarPointerDown(
    event: React.PointerEvent<HTMLDivElement>,
  ) {
    const target = event.target as HTMLElement;

    /*
     * If the user grabbed the thumb, dragging is handled
     * separately by handleThumbPointerDown.
     */
    if (target === scrollThumbRef.current) return;

    scrollTextareaFromPointer(event.clientY);
  }

  function handleThumbPointerDown(
    event: React.PointerEvent<HTMLDivElement>,
  ) {
    const textarea = queryRef.current;
    const track = scrollTrackRef.current;
    const thumb = scrollThumbRef.current;

    if (!textarea || !track || !thumb) return;

    event.preventDefault();
    event.stopPropagation();

    const startY = event.clientY;
    const startScrollTop = textarea.scrollTop;

    const trackHeight = track.clientHeight;
    const thumbHeight = thumb.offsetHeight;
    const maxThumbTop = trackHeight - thumbHeight;

    const scrollable =
      textarea.scrollHeight - textarea.clientHeight;

    if (maxThumbTop <= 0 || scrollable <= 0) return;

    const handlePointerMove = (moveEvent: PointerEvent) => {
      const deltaY = moveEvent.clientY - startY;

      const scrollDelta =
        (deltaY / maxThumbTop) * scrollable;

      textarea.scrollTop = Math.max(
        0,
        Math.min(
          scrollable,
          startScrollTop + scrollDelta,
        ),
      );
    };

    const handlePointerUp = () => {
      document.removeEventListener(
        "pointermove",
        handlePointerMove,
      );

      document.removeEventListener(
        "pointerup",
        handlePointerUp,
      );

      document.body.style.userSelect = "";
    };

    document.body.style.userSelect = "none";

    document.addEventListener(
      "pointermove",
      handlePointerMove,
    );

    document.addEventListener(
      "pointerup",
      handlePointerUp,
      { once: true },
    );
  }

  useEffect(() => {
    updateQueryScrollbar();

    const textarea = queryRef.current;
    if (!textarea) return;

    const resizeObserver = new ResizeObserver(() => {
      updateQueryScrollbar();
    });

    resizeObserver.observe(textarea);

    window.addEventListener("resize", updateQueryScrollbar);

    return () => {
      resizeObserver.disconnect();
      window.removeEventListener("resize", updateQueryScrollbar);
    };
  }, [query]);

  const marketTrend = analysis?.signal ?? analysis?.market_view?.trend ?? null;
  const fnoBias = analysis?.market_view?.fno_bias ?? null;
  const signalScore = analysis?.signal_score == null ? null : analysis.signal_score;
  const confidence = analysis?.confidence == null ? null : Math.round(analysis.confidence * 100);
  const summaryGroups = useMemo(() => sentenceGroups(analysis?.summary ?? "", 2), [analysis?.summary]);
  const assessmentGroups = useMemo(() => sentenceGroups(analysis?.overall_assessment ?? "", 2), [analysis?.overall_assessment]);

  const observations = useMemo(() => {
    if (!analysis) return [];
    const items: string[] = [];
    if (analysis.technical_analysis.trend) items.push(`Technical trend is ${titleCase(analysis.technical_analysis.trend)}.`);
    if (analysis.technical_analysis.macd != null) {
      items.push(`MACD is ${formatNumber(analysis.technical_analysis.macd)}.`);
    }
    if (fnoBias) items.push(`F&O positioning is ${titleCase(fnoBias)}.`);
    if (analysis.news_sentiment.overall) items.push(`News sentiment is ${titleCase(analysis.news_sentiment.overall)} across available articles.`);
    if (analysis.fundamentals.growth) items.push(`Growth is assessed as ${cleanText(analysis.fundamentals.growth)}.`);
    return items.slice(0, 5);
  }, [analysis, fnoBias]);

  const sentimentTotal = analysis
    ? Math.max(analysis.news_sentiment.positive + analysis.news_sentiment.neutral + analysis.news_sentiment.negative, 1)
    : 1;

  const signalComponents = analysis
    ? Object.entries(analysis.signal_components ?? {})
    : [];

  return (
    <section className="research-shell tr-fade-in">
      <div className="research-hero">
        <div className="research-hero-glow research-hero-glow-one" />
        <div className="research-hero-glow research-hero-glow-two" />

        <div className="research-hero-top">
          <div className="min-w-0">
            <div className="research-kicker">
              <span className="research-live-dot" />
              PHASE 6 + 7 · LOCAL AI RESEARCH
            </div>
            <div className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <h2 className="research-title">Research Intelligence</h2>
              <span className="research-symbol">{symbol}</span>
            </div>
            <p className="research-subtitle">Market data + research + evidence + Qwen3-8B</p>
          </div>
          <span className="research-evidence-badge">
            <span>✦</span> Evidence-first
          </span>
        </div>

        <div className="research-query">
          <div className="research-query-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none">
              <path
                d="m20 20-4.5-4.5M10.8 17a6.2 6.2 0 1 1 0-12.4 6.2 6.2 0 0 1 0 12.4Z"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
              />
            </svg>
          </div>

          <textarea
            id="research-query-textarea"
            ref={queryRef}
            onScroll={updateQueryScrollbar}
            className="research-query-input research-query-textarea"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                (event.ctrlKey || event.metaKey)
              ) {
                event.preventDefault();
                void runResearch();
              }
            }}
            placeholder={`Ask TradeAI to research ${symbol}…`}
            aria-label="Research question"
            rows={6}
          />

          <button
            type="button"
            onClick={() => void runResearch()}
            disabled={loading || !query.trim()}
            className="research-analyze-button"
          >
            {loading ? "Researching…" : "Analyze"}
            {!loading && <span aria-hidden="true">↗</span>}
          </button>

          <div
            ref={scrollTrackRef}
            className="research-query-scrollbar"
            onPointerDown={handleScrollbarPointerDown}
            role="scrollbar"
            aria-controls="research-query-textarea"
            aria-orientation="vertical"
            aria-label="Research query scroll"
          >
            <div
              ref={scrollThumbRef}
              className="research-query-scroll-thumb"
              onPointerDown={handleThumbPointerDown}
            />
          </div>
        </div>

        {error && (
          <div className="research-error" role="alert">
            <div className="research-error-icon">!</div>
            <div>
              <strong>Research unavailable</strong>
              <p>{error}</p>
            </div>
            <button type="button" onClick={() => void runResearch()} disabled={loading || !query.trim()} className="research-retry">
              Retry
            </button>
          </div>
        )}
      </div>

      {loading && <ResearchLoading />}

      {analysis && !loading && (
        <div className="research-results">
          <section className="research-verdict">
            <div className="research-verdict-main">
              <div className="research-verdict-label">
                <div className="research-verdict-meta">
                  <span className="research-eyebrow">AI market view</span>
                  <span className="research-generated">{analysis.generated_at ? `Generated ${formatDate(analysis.generated_at)}` : ""}</span>
                </div>
                <button
                  type="button"
                  onClick={() => void copyResearchReport()}
                  className={`research-copy-button ${copied ? "research-copy-button-copied" : ""}`}
                  aria-label={copied ? "Research report copied" : "Copy complete research report"}
                  title="Copy the complete research report"
                >
                  {copied ? (
                    <>
                      <span aria-hidden="true">✓</span> Copied
                    </>
                  ) : (
                    <>
                      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                        <rect x="8" y="8" width="11" height="11" rx="2" stroke="currentColor" strokeWidth="1.7" />
                        <path d="M16 8V6.5A1.5 1.5 0 0 0 14.5 5H6.5A1.5 1.5 0 0 0 5 6.5v8A1.5 1.5 0 0 0 6.5 16H8" stroke="currentColor" strokeWidth="1.7" />
                      </svg>
                      Copy report
                    </>
                  )}
                </button>
              </div>

              <div className="research-verdict-heading">
                <div className="research-verdict-signal">
                  {marketTrend ? <SignalPill value={marketTrend} /> : <SignalPill value="neutral" label="View" />}
                  {fnoBias && <SignalPill value={fnoBias} label="F&O" />}
                </div>
                <div className="research-confidence">
                  <span>Confidence</span>
                  <strong>{confidence == null ? "Unavailable" : `${confidence}%`}</strong>
                  {signalScore != null && (
                    <small className="research-confidence-score">
                      Score {signalScore >= 0 ? "+" : ""}{signalScore.toFixed(2)}
                    </small>
                  )}
                  {confidence != null && (
                    <div className="research-confidence-track" aria-label={`Confidence ${confidence}%`}>
                      <span style={{ width: `${Math.max(0, Math.min(100, confidence))}%` }} />
                    </div>
                  )}
                </div>
              </div>

              <div className="research-summary">
                {summaryGroups.length ? summaryGroups.map((paragraph, index) => <p key={index}>{paragraph}</p>) : <p>No executive summary was returned.</p>}
              </div>

              <div className="grid grid-cols-2 gap-3 mt-4">
                <MetricCard
                  label="Trade readiness"
                  value={titleCase(analysis.trade_readiness)}
                  tone={signalTone(analysis.trade_readiness)}
                  hint="Deterministic setup state"
                />
                <MetricCard
                  label="Forecast alignment"
                  value={titleCase(analysis.forecast_alignment)}
                  tone={signalTone(analysis.forecast_alignment)}
                  hint={analysis.forecast ? `${analysis.forecast.available_model_count}/${analysis.forecast.model_count} models available` : "Forecast unavailable"}
                />
              </div>

              {analysis.forecast && (
                <div className="research-summary mt-4">
                  <SectionHeader
                    eyebrow="Forecast intelligence"
                    title={`${titleCase(analysis.forecast.direction)} · ${titleCase(analysis.forecast.agreement)} agreement`}
                  />
                  <p>
                    Ensemble expected return:{" "}
                    {analysis.forecast.expected_return == null
                      ? "Unavailable"
                      : `${(analysis.forecast.expected_return * 100).toFixed(2)}%`}
                    {" · "}
                    Confidence: {(analysis.forecast.confidence * 100).toFixed(0)}%
                    {" · "}
                    Horizon: {titleCase(analysis.forecast.horizon)}
                  </p>
                  <div className="flex flex-wrap gap-2 mt-2">
                    {analysis.forecast.models.map((model) => (
                      <SignalPill
                        key={model.model_name}
                        value={model.status === "AVAILABLE" ? model.direction : "unavailable"}
                        label={titleCase(model.model_name)}
                      />
                    ))}
                  </div>
                </div>
              )}
            </div>

            <aside className="research-verdict-aside">
              <span className="research-eyebrow">Signal stack</span>
              <div className="research-observations">
                {observations.length ? observations.map((item, index) => (
                  <div key={index} className="research-observation">
                    <span className="research-observation-mark">✓</span>
                    <span>{cleanText(item)}</span>
                  </div>
                )) : <span className="research-unavailable">No structured signals available.</span>}
              </div>
            </aside>

            {assessmentGroups.length > 0 && (
              <div className="research-why">
                <div className="research-why-icon">i</div>
                <div>
                  <span className="research-eyebrow">Why it matters</span>
                  <p>{assessmentGroups[0]}</p>
                </div>
              </div>
            )}
          </section>

          {signalComponents.length > 0 && (
            <section className="research-card research-signal-engine-card">
              <SectionHeader
                eyebrow="Deterministic signal engine"
                title="How the research signal was formed"
                count={`${signalComponents.length} components`}
              />
              <div className="research-signal-components">
                {signalComponents.map(([name, component]) => (
                  <div className="research-signal-component" key={name}>
                    <div className="research-signal-component-head">
                      <span>{titleCase(name)}</span>
                      <b>{component.score >= 0 ? "+" : ""}{component.score.toFixed(2)}</b>
                    </div>
                    <div className="research-component-track" aria-label={`${titleCase(name)} score`}>
                      <span
                        className={component.score >= 0 ? "research-component-positive" : "research-component-negative"}
                        style={{ width: `${Math.max(4, Math.min(100, Math.abs(component.score) * 100))}%` }}
                      />
                    </div>
                    <div className="research-signal-component-meta">
                      <span>Weight {(component.weight * 100).toFixed(0)}%</span>
                      <span title="Reliability of the evidence/data supporting this component">Evidence confidence {(component.confidence * 100).toFixed(0)}%</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="research-card research-decision-card">
            <SectionHeader eyebrow="Decision context" title="What would change the signal?" />
            <div className="research-decision-grid">
              <div>
                <span className="research-eyebrow research-positive-eyebrow">Bullish confirmation</span>
                {analysis.decision_context?.bullish_confirmation?.length ? (
                  <ul>
                    {analysis.decision_context.bullish_confirmation.map((item, index) => <li key={index}>{cleanText(item)}</li>)}
                  </ul>
                ) : <p className="research-unavailable">No confirmed bullish condition identified.</p>}
              </div>
              <div>
                <span className="research-eyebrow research-negative-eyebrow">Bearish confirmation</span>
                {analysis.decision_context?.bearish_confirmation?.length ? (
                  <ul>
                    {analysis.decision_context.bearish_confirmation.map((item, index) => <li key={index}>{cleanText(item)}</li>)}
                  </ul>
                ) : <p className="research-unavailable">No confirmed bearish condition identified.</p>}
              </div>
              {analysis.decision_context?.key_unknowns?.length ? (
                <div className="research-decision-unknowns">
                  <span className="research-eyebrow">Key unknowns</span>
                  <ul>
                    {analysis.decision_context.key_unknowns.map((item, index) => <li key={index}>{cleanText(item)}</li>)}
                  </ul>
                </div>
              ) : null}
            </div>
          </section>

          <div className="research-grid-two">
            <section className="research-card">
              <SectionHeader eyebrow="Technical analysis" />
              <div className="research-metric-grid research-metric-grid-four">
                <MetricCard label="Trend" value={titleCase(analysis.technical_analysis.trend)} tone={signalTone(analysis.technical_analysis.trend)} />
                <MetricCard label="Momentum" value={titleCase(analysis.technical_analysis.momentum)} tone={signalTone(analysis.technical_analysis.momentum)} />
                <MetricCard label="RSI" value={formatNumber(analysis.technical_analysis.rsi)} />
                <MetricCard label="MACD" value={formatNumber(analysis.technical_analysis.macd)} tone={analysis.technical_analysis.macd != null && analysis.technical_analysis.macd > 0 ? "positive" : "neutral"} />
              </div>
              <div className="research-submetrics">
                {Object.entries(analysis.technical_analysis.moving_averages ?? {}).filter(([, value]) => value != null).slice(0, 4).map(([key, value]) => (
                  <div key={key}><span>{titleCase(key)}</span><b>{formatNumber(value)}</b></div>
                ))}
                {analysis.technical_analysis.volatility && <div><span>Volatility</span><b>{titleCase(analysis.technical_analysis.volatility)}</b></div>}
              </div>
              <div className="research-levels">
                <div><span>Support</span><b>{analysis.technical_analysis.support?.length ? analysis.technical_analysis.support.map(formatNumber).join(" · ") : "Unavailable"}</b></div>
                <div><span>Resistance</span><b>{analysis.technical_analysis.resistance?.length ? analysis.technical_analysis.resistance.map(formatNumber).join(" · ") : "Unavailable"}</b></div>
              </div>
            </section>

            <section className="research-card">
              <SectionHeader eyebrow="Fundamentals" />
              <div className="research-factor-list">
                {[
                  ["Valuation", analysis.fundamentals.valuation],
                  ["Growth", analysis.fundamentals.growth],
                  ["Profitability", analysis.fundamentals.profitability],
                  ["Financial health", analysis.fundamentals.financial_health],
                ].map(([label, item]) => (
                  <div className="research-factor" key={label}>
                    <div className="research-factor-icon">{label === "Valuation" ? "◈" : label === "Growth" ? "↗" : label === "Profitability" ? "✓" : "◌"}</div>
                    <div>
                      <span>{label}</span>
                      <b className={`research-${signalTone(item as string | null)}`}>{cleanText(item as string | null) || "Unavailable"}</b>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <section className="research-card research-sentiment-card">
            <SectionHeader eyebrow="News sentiment" count={`${newsWindowLabel(analysis.news_sentiment.window)}`} />
            <div className="research-sentiment-head">
              <div>
                <span className="research-sentiment-label">Overall</span>
                <SignalPill value={analysis.news_sentiment.overall || "neutral"} />
              </div>
              <span className="research-sentiment-score">
                Average score {analysis.news_sentiment.average_score == null ? "Unavailable" : analysis.news_sentiment.average_score.toFixed(3)}
              </span>
            </div>
            <div className="research-sentiment-bar" aria-label="News sentiment distribution">
              <span className="research-bar-positive" style={{ width: `${analysis.news_sentiment.positive / sentimentTotal * 100}%` }} />
              <span className="research-bar-neutral" style={{ width: `${analysis.news_sentiment.neutral / sentimentTotal * 100}%` }} />
              <span className="research-bar-negative" style={{ width: `${analysis.news_sentiment.negative / sentimentTotal * 100}%` }} />
            </div>
            <div className="research-sentiment-legend">
              <div><span className="dot positive" /><b>{analysis.news_sentiment.positive}</b><span>Positive</span></div>
              <div><span className="dot neutral" /><b>{analysis.news_sentiment.neutral}</b><span>Neutral</span></div>
              <div><span className="dot negative" /><b>{analysis.news_sentiment.negative}</b><span>Negative</span></div>
            </div>
          </section>

          <div className="research-grid-two">
            <section className="research-card research-list-card">
              <SectionHeader eyebrow="Catalysts" count={`${analysis.catalysts.length} identified`} />
              <div className="research-bullet-list">
                {analysis.catalysts.length ? analysis.catalysts.map((item, index) => (
                  <div key={index} className="research-bullet research-bullet-positive">
                    <span>+</span><p>{cleanText(item)}</p>
                  </div>
                )) : <p className="research-unavailable">No catalysts identified from available evidence.</p>}
              </div>
            </section>

            <section className="research-card research-list-card">
              <SectionHeader eyebrow="Risks" count={`${analysis.risks.length} identified`} />
              <div className="research-bullet-list">
                {analysis.risks.length ? analysis.risks.map((item, index) => (
                  <div key={index} className="research-bullet research-bullet-negative">
                    <span>!</span><p>{cleanText(item)}</p>
                  </div>
                )) : <p className="research-unavailable">No risks identified from available evidence.</p>}
              </div>
            </section>
          </div>

          {analysis.claims?.length > 0 && (
            <section className="research-card research-claims-card">
              <SectionHeader eyebrow="Grounded claims" count={`${analysis.claims.length} validated claims`} />
              <div className="research-bullet-list">
                {analysis.claims.map((claim, index) => (
                  <div key={`${claim.claim}-${index}`} className="research-bullet">
                    <span>✓</span>
                    <p>
                      {cleanText(claim.claim)}
                      <small className="research-claim-evidence">
                        Evidence: {claim.evidence_ids.length}
                      </small>
                    </p>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="research-card">
            <SectionHeader eyebrow="Upcoming / detected events" count={`${analysis.upcoming_events.length} events`} />
            {analysis.upcoming_events.length ? (
              <div className="research-events">
                {analysis.upcoming_events.map((event) => <EventRow key={event.event_id} event={event} />)}
              </div>
            ) : (
              <div className="research-empty-row">No upcoming events detected from available data.</div>
            )}
          </section>

          <RagDiagnostics diagnostics={analysis.rag_diagnostics ?? {}} />

          <section className="research-card research-evidence-section">
            <SectionHeader eyebrow="Evidence" title="Ranked sources supporting this analysis" count={`${analysis.evidence.length} ranked sources`} />
            <div className="research-evidence-list">
              {analysis.evidence.length ? analysis.evidence.map((item, index) => <EvidenceCard key={item.chunk_id} item={item} index={index} />) : (
                <div className="research-empty-row">No evidence was returned for this analysis.</div>
              )}
            </div>
          </section>

          <div className="research-data-quality">
            <div>
              <span className="research-eyebrow">Pipeline health</span>
              <p>Data sources used for this analysis</p>
            </div>
            <div className="research-quality-list">
              {Object.entries(analysis.data_quality ?? {}).map(([key, value]) => (
                <span key={key} className={/^(available|success|ready|partial)$/.test(value) ? "research-quality-good" : value === "error" || value === "failed" ? "research-quality-bad" : "research-quality-muted"}>
                  <i /> {titleCase(key)} · {titleCase(value)}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}

      {!analysis && !loading && !error && (
        <div className="research-empty">
          <div className="research-empty-icon">✦</div>
          <div>
            <strong>Ask TradeAI to investigate {symbol}</strong>
            <p>Search across market context, technicals, fundamentals, news and evidence with the local research stack.</p>
          </div>
        </div>
      )}
    </section>
  );
}

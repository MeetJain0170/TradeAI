"use client";

import { useEffect, useMemo, useState } from "react";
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
            {Object.entries(metadata).slice(0, 6).map(([key, value]) => (
              <span key={key}>{titleCase(key)} <b>{typeof value === "string" ? cleanText(value) : String(value)}</b></span>
            ))}
          </div>
        </details>
      )}
    </article>
  );
}

function ResearchLoading() {
  return (
    <div className="research-loading">
      <div className="research-loading-orbit" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
      <div>
        <p className="research-loading-title">Running local research</p>
        <p className="research-loading-copy">Market data · news intelligence · evidence retrieval · AI synthesis</p>
      </div>
    </div>
  );
}

export default function ResearchPanel({ symbol }: { symbol: string }) {
  const [query, setQuery] = useState("");
  const [analysis, setAnalysis] = useState<ResearchAnalysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setAnalysis(null);
    setError(null);
  }, [symbol]);

  async function runResearch() {
    const question = query.trim();
    if (!question) return;
    setLoading(true);
    setError(null);
    try {
      setAnalysis(await analyzeResearch({ symbol, question, top_k: 20, top_n: 5, refresh_news: true }));
    } catch (requestError) {
      setAnalysis(null);
      setError(errorMessage(requestError));
    } finally {
      setLoading(false);
    }
  }

  const marketTrend = analysis?.market_view?.trend ?? null;
  const fnoBias = analysis?.market_view?.fno_bias ?? null;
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

  return (
    <section className="research-shell tr-fade-in">
      <div className="research-hero">
        <div className="research-hero-glow research-hero-glow-one" />
        <div className="research-hero-glow research-hero-glow-two" />

        <div className="research-hero-top">
          <div className="min-w-0">
            <div className="research-kicker">
              <span className="research-live-dot" />
              PHASE 6 · LOCAL AI RESEARCH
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
              <path d="m20 20-4.5-4.5M10.8 17a6.2 6.2 0 1 1 0-12.4 6.2 6.2 0 0 1 0 12.4Z" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
            </svg>
          </div>
          <input
            className="research-query-input"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") void runResearch();
            }}
            placeholder={`Ask TradeAI to research ${symbol}…`}
            aria-label="Research question"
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
                <span className="research-eyebrow">AI market view</span>
                <span className="research-generated">{analysis.generated_at ? `Generated ${formatDate(analysis.generated_at)}` : ""}</span>
              </div>

              <div className="research-verdict-heading">
                <div className="research-verdict-signal">
                  {marketTrend ? <SignalPill value={marketTrend} /> : <SignalPill value="neutral" label="View" />}
                  {fnoBias && <SignalPill value={fnoBias} label="F&O" />}
                </div>
                <div className="research-confidence">
                  <span>Confidence</span>
                  <strong>{confidence == null ? "Unavailable" : `${confidence}%`}</strong>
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
            <SectionHeader eyebrow="News sentiment" count={`${analysis.news_sentiment.window || "Available articles"}`} />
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
                <span key={key} className={value === "available" ? "research-quality-good" : "research-quality-muted"}>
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

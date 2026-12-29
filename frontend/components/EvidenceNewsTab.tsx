"use client";

import { useState, type ChangeEvent } from "react";
import {
  askStockCopilot,
  uploadRagDocument,
  type MultiAgentAnalysisResponse,
  type QuickBriefNewsItem,
  type QuickBriefResponse,
  type RAGCitation,
  type RAGEvidence,
} from "@/lib/api";
import type { UIMode } from "@/lib/uiMode";

function formatShortDate(raw?: string | null): string {
  if (!raw) return "Recent";
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return "Recent";
  return parsed.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

function classifyArticleTag(item: RAGEvidence): {
  label: string;
  tier: "strategic" | "market" | "routine";
} {
  const text = `${item.title || ""} ${(item.content || "").slice(0, 600)}`.toLowerCase();
  if (/(acquisition|controlling stake|merger|demerger|joint venture)/i.test(text)) {
    return { label: "Strategic · M&A", tier: "strategic" };
  }
  if (/(bagging|receiving of orders|order win|contract award|order book|export order)/i.test(text)) {
    return { label: "Strategic · Order Win", tier: "strategic" };
  }
  if (/(capex|capacity expansion|new plant|commissioning|expansion plan|guidance|turnaround|new product)/i.test(text)) {
    return { label: "Strategic · Expansion", tier: "strategic" };
  }
  if (/(financial results|quarterly results|income statement|earnings|revenue growth|margin expansion|dividend|buyback)/i.test(text)) {
    return { label: "Financials & Earnings", tier: "strategic" };
  }
  if (/(general updates|scrutinizer|srutinizer|trading window|shareholders meeting|voting results|newspaper publication|loss of share certificate|postal ballot|intimation of board meeting)/i.test(text)) {
    return { label: "Routine Notice", tier: "routine" };
  }
  return { label: "Market Coverage", tier: "market" };
}

function timeHorizonTag(raw?: string | null): string {
  if (!raw) return "Recent";
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return "Recent";
  const ageDays = Math.max(0, (Date.now() - parsed.getTime()) / 86_400_000);
  if (ageDays <= 35) return "This Month";
  if (ageDays <= 180) return "1–6M Ago";
  if (ageDays <= 380) return "6–12M Ago";
  return "1Y+ Archive";
}

function shortSnippet(content: string, title: string): string {
  let clean = content.replace(/\s*\u2014\s*/g, " - ").replace(/\u2014/g, "-").replace(/\s+/g, " ").trim();
  const stripLeadingTitle = (text: string) => {
    if (text.toLowerCase().startsWith(title.toLowerCase())) {
      return text.slice(title.length).replace(/^[\s.:\u2014-]+/, "").trim();
    }
    return text;
  };
  clean = stripLeadingTitle(clean);
  clean = clean
    .replace(/^Reported by\s+.+?\s+on\s+\d{4}-\d{2}-\d{2}(?:\s+regarding\s+[^.]*?)?\.\s*/i, "")
    .replace(/^Reported by [^.]+\.\s*/i, "")
    .replace(/^(?:com|in|org|net|co)\s+on\s+\d{4}-\d{2}-\d{2}(?:\s+regarding\s+[^.]*?)?\.\s*/i, "")
    .replace(/^(?:NS|BO|BSE|NSE)\)\s*[.:-]?\s*/i, "")
    .replace(/^[a-z0-9.-]*\.(?:com|in|org|net|co)\s+(?:on\s+\d{4}-\d{2}-\d{2}\s+)?(?:regarding\s+[^.]*?\.\s*)?/i, "")
    .trim();
  clean = stripLeadingTitle(clean);
  // Hide snippet if it merely echoes the title or leaves tiny truncated garbage
  if (!clean || clean.length < 18 || clean.toLowerCase() === title.toLowerCase()) return "";
  return clean.length > 340 ? `${clean.slice(0, 337)}…` : clean;
}

export default function EvidenceNewsTab({
  uiMode = "consumer",
  symbol,
  agentResult,
  quickBrief = null,
  streamedNews = [],
  newsStreaming = false,
  error,
  analyzing,
  onRunDeepAnalysis,
}: {
  uiMode?: UIMode;
  symbol: string;
  agentResult: MultiAgentAnalysisResponse | null;
  quickBrief?: QuickBriefResponse | null;
  streamedNews?: QuickBriefNewsItem[];
  newsStreaming?: boolean;
  error: string | null;
  analyzing: boolean;
  onRunDeepAnalysis: () => void;
}) {
  const [showDiagnostics, setShowDiagnostics] = useState(false);
  const [showRoutineNotices, setShowRoutineNotices] = useState(false);
  const [headlineFilter, setHeadlineFilter] = useState<"ALL" | "strategic" | "market" | "routine">("ALL");
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);
  const [copilotQ, setCopilotQ] = useState("");
  const [asking, setAsking] = useState(false);
  const [copilotAns, setCopilotAns] = useState<{
    answer: string;
    citations: RAGCitation[];
  } | null>(null);

  const handleAskCopilot = async () => {
    const q = copilotQ.trim();
    if (q.length < 3 || asking) return;
    setAsking(true);
    try {
      const res = await askStockCopilot({ symbol, question: q });
      setCopilotAns({ answer: res.answer, citations: res.citations });
    } catch (err) {
      setCopilotAns({
        answer: err instanceof Error ? err.message : "Copilot unavailable.",
        citations: [],
      });
    } finally {
      setAsking(false);
    }
  };

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg(null);
    try {
      const b64 = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ""));
        reader.onerror = () => reject(new Error("Failed to read file."));
        reader.readAsDataURL(file);
      });
      const res = await uploadRagDocument({
        symbol,
        filename: file.name,
        content_base64: b64,
        title: file.name.replace(/\.[^.]+$/, ""),
      });
      setUploadMsg(
        uiMode === "dev"
          ? `Indexed "${file.name}" (${res.pages_parsed} pages → ${res.chunks_ingested} chunks in Qdrant). Re-run Analyze with AI to include it.`
          : `Added "${file.name}" (${res.pages_parsed} pages) to your research library. Re-run Analyze with AI to include it.`,
      );
    } catch (err) {
      setUploadMsg(
        err instanceof Error ? `Upload failed: ${err.message}` : "Upload failed.",
      );
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  if (error && !agentResult) {
    return (
      <section className="tr-surface p-6">
        <div
          className="rounded-lg border p-4 text-sm"
          style={{
            borderColor: "var(--negative)",
            backgroundColor: "var(--negative-soft)",
            color: "var(--negative-ink)",
          }}
        >
          {error}
        </div>
      </section>
    );
  }

  const evidence: RAGEvidence[] = agentResult?.evidence ?? [];
  const newsReport = agentResult?.agent_reports.find(
    (r) => r.agent === "NewsAnalysisAgent",
  );
  const risks = [
    ...(agentResult?.advisory_risk_report.risks ?? []),
    ...(newsReport?.risks ?? []),
  ].slice(0, 3);
  const catalysts = (newsReport?.signals ?? []).slice(0, 3);

  return (
    <section className="tr-surface p-6 space-y-6 tr-fade-in">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="tr-section-title">
            {uiMode === "dev" ? "Filings, News & RAG Copilot" : "News, Filings & AI Q&A"}
          </h2>
          <label className="tr-btn-secondary cursor-pointer px-3.5 py-1.5 text-xs">
            {uploading ? "Indexing PDF…" : "Upload Report PDF"}
            <input
              type="file"
              accept=".pdf,.txt,.md"
              disabled={uploading}
              onChange={(e) => void handleFileUpload(e)}
              className="hidden"
            />
          </label>
        </div>

        <div className="mt-3 flex gap-2">
          <input
            type="text"
            value={copilotQ}
            onChange={(e) => setCopilotQ(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void handleAskCopilot();
            }}
            placeholder={`Ask anything about ${symbol}'s SEC/NSE filings, risks, or uploaded reports…`}
            className="tr-input flex-1 px-3.5 py-2 text-sm"
          />
          <button
            type="button"
            disabled={asking || copilotQ.trim().length < 3}
            onClick={() => void handleAskCopilot()}
            className="tr-btn-primary px-4 py-2 text-xs"
          >
            {asking ? "Answering…" : uiMode === "dev" ? "Ask Copilot" : "Ask AI"}
          </button>
        </div>

        {uploadMsg && (
          <p className="mt-2.5 text-xs" style={{ color: "var(--positive-ink)" }}>
            {uploadMsg}
          </p>
        )}

        {copilotAns && (
          <div
            className="mt-4 border-l-2 pl-4 text-sm leading-relaxed"
            style={{ borderColor: "var(--accent)" }}
          >
            <p className="max-w-[78ch]">{copilotAns.answer}</p>
            {copilotAns.citations.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {copilotAns.citations.slice(0, 4).map((c) => (
                  <span
                    key={c.citation_id}
                    className="rounded px-2 py-0.5 text-xs"
                    style={{
                      backgroundColor: "var(--bg-elevated)",
                      color: "var(--text-secondary)",
                    }}
                  >
                    [{c.citation_id}] {c.canonical_source || c.title}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {!agentResult ? (
        <div
          className="border-t pt-6 space-y-4"
          style={{ borderColor: "var(--border-subtle)" }}
        >
          {(() => {
            const liveItems =
              streamedNews.length > 0 ? streamedNews : (quickBrief?.news ?? []);
            const filteredLive =
              headlineFilter === "ALL"
                ? liveItems
                : liveItems.filter(
                    (it) =>
                      classifyArticleTag({ title: it.title, content: it.snippet } as RAGEvidence).tier === headlineFilter,
                  );
            if (liveItems.length > 0 || newsStreaming) {
              return (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="tr-micro-label" style={{ color: "var(--accent-primary)" }}>
                        Live Headlines for {symbol} ({filteredLive.length}/{liveItems.length})
                      </span>
                      {newsStreaming && (
                        <span
                          className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium"
                          style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent-primary)" }}
                        >
                          <span className="h-1.5 w-1.5 animate-pulse rounded-full" style={{ backgroundColor: "var(--accent-primary)" }} />
                          Streaming articles…
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="inline-flex rounded-lg border p-0.5 text-[11px]" style={{ borderColor: "var(--glass-border)", backgroundColor: "var(--glass-tile)" }}>
                        {(
                          [
                            { id: "ALL" as const, label: "All" },
                            { id: "strategic" as const, label: "Strategic" },
                            { id: "market" as const, label: "Market" },
                            { id: "routine" as const, label: "Routine" },
                          ]
                        ).map((f) => (
                          <button
                            key={f.id}
                            type="button"
                            onClick={() => setHeadlineFilter(f.id)}
                            className="rounded px-2 py-0.5 font-semibold"
                            style={{
                              backgroundColor: headlineFilter === f.id ? "var(--accent-soft)" : "transparent",
                              color: headlineFilter === f.id ? "var(--accent-primary)" : "var(--text-secondary)",
                            }}
                          >
                            {f.label}
                          </button>
                        ))}
                      </div>
                      <button
                        type="button"
                        onClick={onRunDeepAnalysis}
                        disabled={analyzing}
                        className="tr-btn-secondary px-3 py-1 text-xs"
                      >
                        {analyzing ? "Analyzing…" : "Run Deep AI Verification"}
                      </button>
                    </div>
                  </div>
                  <div className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                    {filteredLive.length === 0 ? (
                      <p className="py-4 text-xs" style={{ color: "var(--text-muted)" }}>
                        No {headlineFilter} headlines in the current batch. Switch to All to view every article.
                      </p>
                    ) : filteredLive.map((item, idx) => {
                      const ctx = shortSnippet(item.snippet, item.title);
                      const tag = classifyArticleTag({ title: item.title, content: item.snippet } as RAGEvidence);
                      return (
                        <article key={`${item.title}-${idx}`} className="py-3 tr-fade-in">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-xs" style={{ color: "var(--text-muted)" }}>
                            <span className="inline-flex items-center gap-2">
                              <span>{item.source}</span>
                              <span
                                className="rounded px-1.5 py-0.5 text-[10px] font-semibold"
                                style={{
                                  backgroundColor: tag.tier === "strategic" ? "var(--accent-soft)" : "var(--glass-tile)",
                                  color: tag.tier === "strategic" ? "var(--accent-primary)" : "var(--text-muted)",
                                }}
                              >
                                {tag.label}
                              </span>
                            </span>
                            <span className="font-mono">{formatShortDate(item.published_at)}</span>
                          </div>
                          {item.url ? (
                            <a
                              href={item.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="mt-1 inline-block text-sm font-semibold hover:underline"
                            >
                              {item.title}
                            </a>
                          ) : (
                            <div className="mt-1 text-sm font-semibold">{item.title}</div>
                          )}
                          {ctx && (
                            <p className="mt-1 text-[13.5px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                              {ctx}
                            </p>
                          )}
                        </article>
                      );
                    })}
                  </div>
                </div>
              );
            }
            return (
              <div className="text-center">
                <p className="text-sm" style={{ color: "var(--text-secondary)" }}>
                  Run Analyze with AI to pull verified SEC/NSE filings and company news for {symbol}.
                </p>
                <button
                  type="button"
                  onClick={onRunDeepAnalysis}
                  disabled={analyzing}
                  className="tr-btn-primary mt-4 px-5 py-2 text-xs"
                >
                  {analyzing ? "Fetching Evidence…" : "Analyze with AI"}
                </button>
              </div>
            );
          })()}
        </div>
      ) : (
        <>
          {(catalysts.length > 0 || risks.length > 0) && (
            <div
              className="grid gap-6 border-t pt-5 md:grid-cols-2"
              style={{ borderColor: "var(--border-subtle)" }}
            >
              {catalysts.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold" style={{ color: "var(--positive-ink)" }}>
                    Key Catalysts
                  </h3>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {catalysts.map((item, idx) => (
                      <span
                        key={idx}
                        className="rounded px-2.5 py-1 text-xs"
                        style={{
                          backgroundColor: "var(--positive-soft)",
                          color: "var(--positive-ink)",
                        }}
                      >
                        {item}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {risks.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold" style={{ color: "var(--negative-ink)" }}>
                    Key Risks
                  </h3>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {risks.map((item, idx) => (
                      <span
                        key={idx}
                        className="rounded px-2.5 py-1 text-xs"
                        style={{
                          backgroundColor: "var(--negative-soft)",
                          color: "var(--negative-ink)",
                        }}
                      >
                        {item}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="border-t pt-5" style={{ borderColor: "var(--border-subtle)" }}>
            {(() => {
              const primaryCount = evidence.filter((e) => e.source_primary).length;
              const uniqueSources = new Set(
                evidence.map((e) => (e.canonical_source || e.source || "").trim().toLowerCase()).filter(Boolean),
              ).size;
              const gatePassed =
                agentResult.evidence_status === "SUFFICIENT_EVIDENCE" ||
                agentResult.evidence_status === "STRONG_EVIDENCE";
              const checks = [
                {
                  label: `${evidence.length} Verified Items`,
                  ok: evidence.length >= 3,
                },
                {
                  label: `${uniqueSources} Unique Publishers`,
                  ok: uniqueSources >= 2,
                },
                {
                  label: primaryCount > 0 ? `${primaryCount} Primary Filing${primaryCount > 1 ? "s" : ""}` : "No Primary Filing",
                  ok: primaryCount >= 1,
                },
              ];
              return (
                <>
                  <div className="flex flex-wrap items-center justify-between gap-3 pb-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-sm font-semibold">
                        Verified News &amp; Filings ({evidence.length})
                      </h3>
                      <span
                        className="rounded px-2 py-0.5 font-mono text-[11px] font-medium"
                        style={{
                          backgroundColor: gatePassed
                            ? "var(--positive-soft)"
                            : "var(--caution-soft)",
                          color: gatePassed
                            ? "var(--positive-ink)"
                            : "var(--caution-ink)",
                        }}
                      >
                        {agentResult.evidence_status.replace(/_/g, " ")} ·{" "}
                        {Math.round(agentResult.evidence_confidence * 100)}%
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      {checks.map((c) => (
                        <span
                          key={c.label}
                          className="inline-flex items-center gap-1.5 rounded px-2 py-0.5 font-mono text-[11px]"
                          style={{
                            backgroundColor: c.ok
                              ? "var(--positive-soft)"
                              : "var(--bg-elevated)",
                            color: c.ok
                              ? "var(--positive-ink)"
                              : "var(--text-muted)",
                          }}
                        >
                          <span
                            className="h-1.5 w-1.5 rounded-full"
                            style={{
                              backgroundColor: c.ok
                                ? "var(--positive)"
                                : "var(--text-muted)",
                            }}
                          />
                          {c.label}
                        </span>
                      ))}
                    </div>
                  </div>
                </>
              );
            })()}

            {evidence.length === 0 ? (
              <p className="py-4 text-sm" style={{ color: "var(--caution-ink)" }}>
                No verified news or filings matched {symbol} yet. Upload an Annual Report PDF above or re-run analysis.
              </p>
            ) : (() => {
              const tagged = evidence.map((item) => ({ item, tag: classifyArticleTag(item) }));
              const mainItems = tagged.filter((x) => x.tag.tier !== "routine");
              const routineItems = tagged.filter((x) => x.tag.tier === "routine");
              const displayList = mainItems.length > 0 ? mainItems : tagged;
              const renderArticle = ({ item, tag }: { item: RAGEvidence; tag: { label: string; tier: "strategic" | "market" | "routine" } }, idx: number) => {
                const isBareHomepage = (raw?: string | null) => {
                  if (!raw) return true;
                  try {
                    const u = new URL(raw);
                    return u.pathname.replace(/\/+$/, "") === "" && !u.search;
                  } catch {
                    return false;
                  }
                };
                const url = !isBareHomepage(item.canonical_url)
                  ? item.canonical_url
                  : item.source_url || item.canonical_url;
                const excerpt = shortSnippet(item.content || "", item.title || "");
                return (
                  <article
                    key={`${item.document_id}-${idx}`}
                    className="py-4"
                    style={{ borderColor: "var(--border-subtle)" }}
                  >
                    <div
                      className="flex flex-wrap items-center justify-between gap-2 text-xs"
                      style={{ color: "var(--text-secondary)" }}
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold" style={{ color: "var(--accent)" }}>
                          {item.canonical_source || item.source}
                        </span>
                        <span
                          className="rounded px-2 py-0.5 text-[11px] font-semibold"
                          style={{
                            backgroundColor:
                              tag.tier === "strategic"
                                ? "var(--accent-soft)"
                                : tag.tier === "routine"
                                  ? "var(--glass-tile)"
                                  : "var(--bg-elevated)",
                            color:
                              tag.tier === "strategic"
                                ? "var(--accent-primary)"
                                : "var(--text-secondary)",
                          }}
                        >
                          {tag.label}
                        </span>
                        {item.source_primary && (
                          <span
                            className="rounded px-1.5 py-0.5 text-[11px] font-medium"
                            style={{
                              backgroundColor: "var(--positive-soft)",
                              color: "var(--positive-ink)",
                            }}
                          >
                            Primary Filing
                          </span>
                        )}
                        {uiMode === "dev" && item.source_tier != null && (
                          <span style={{ color: "var(--text-muted)" }}>
                            Tier {item.source_tier}
                          </span>
                        )}
                      </div>
                      <span className="font-mono text-[11px]" style={{ color: "var(--text-muted)" }}>
                        {timeHorizonTag(item.published_at)} · {formatShortDate(item.published_at)}
                      </span>
                    </div>

                    {url ? (
                      <a
                        href={url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1.5 inline-flex items-center gap-1.5 text-[15px] font-semibold hover:underline"
                      >
                        <span>{item.title}</span>
                        <svg className="h-3.5 w-3.5 shrink-0" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.75}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M13.5 6H5.25A2.25 2.25 0 003 8.25v10.5A2.25 2.25 0 005.25 21h10.5A2.25 2.25 0 0018 18.75V10.5m-10.5 6L21 3m0 0h-5.25M21 3v5.25" />
                        </svg>
                      </a>
                    ) : (
                      <div className="mt-1.5 text-[15px] font-semibold">{item.title}</div>
                    )}

                    {excerpt && (
                      <p
                        className="mt-1.5 max-w-[78ch] text-[14px] leading-relaxed"
                        style={{ color: "var(--text-secondary)" }}
                      >
                        {excerpt}
                      </p>
                    )}
                  </article>
                );
              };
              return (
                <>
                  <div className="divide-y" style={{ borderColor: "var(--border-subtle)" }}>
                    {displayList.map(renderArticle)}
                  </div>
                  {mainItems.length > 0 && routineItems.length > 0 && (
                    <div className="mt-4 border-t pt-3" style={{ borderColor: "var(--border-subtle)" }}>
                      <button
                        type="button"
                        onClick={() => setShowRoutineNotices((v) => !v)}
                        className="tr-btn-secondary px-3 py-1.5 text-xs font-medium"
                      >
                        {showRoutineNotices
                          ? `Hide Routine Exchange Notices (${routineItems.length}) ↑`
                          : `Show Routine Exchange Notices (${routineItems.length}) ↓`}
                      </button>
                      {showRoutineNotices && (
                        <div className="mt-2 divide-y opacity-80" style={{ borderColor: "var(--border-subtle)" }}>
                          {routineItems.map(renderArticle)}
                        </div>
                      )}
                    </div>
                  )}
                </>
              );
            })()}
          </div>

          {uiMode === "dev" && (
            <div className="border-t pt-4" style={{ borderColor: "var(--border-subtle)" }}>
              <button
                type="button"
                onClick={() => setShowDiagnostics((v) => !v)}
                className="flex w-full items-center justify-between text-xs font-medium"
                style={{ color: "var(--text-secondary)" }}
              >
                <span>Pipeline Diagnostics</span>
                <span>{showDiagnostics ? "Hide" : "Show"}</span>
              </button>
              {showDiagnostics && (
                <div className="mt-3 grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">
                  <div>
                    <div style={{ color: "var(--text-muted)" }}>Evidence Gate</div>
                    <div className="mt-0.5 font-mono">{agentResult.evidence_status}</div>
                  </div>
                  <div>
                    <div style={{ color: "var(--text-muted)" }}>Citations</div>
                    <div className="mt-0.5 font-mono">{agentResult.citations.length}</div>
                  </div>
                  <div>
                    <div style={{ color: "var(--text-muted)" }}>Total Time</div>
                    <div className="mt-0.5 font-mono">
                      {agentResult.timings_ms?.total
                        ? `${(agentResult.timings_ms.total / 1000).toFixed(1)}s`
                        : "-"}
                    </div>
                  </div>
                  <div>
                    <div style={{ color: "var(--text-muted)" }}>Run ID</div>
                    <div className="mt-0.5 font-mono">{agentResult.run_id.slice(0, 8)}</div>
                  </div>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </section>
  );
}

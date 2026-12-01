"""RAG API endpoints, document metadata persistence, and retrieval logging."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from time import perf_counter

from config.settings import get_settings
from fastapi import APIRouter, Query

from app.api.dependencies import AutomationOrActiveUserDep, DbSession
from app.api.envelope import SuccessResponse, success_response
from app.domain.schemas.rag import (
    RAGDocumentListResponse,
    RAGDocumentMetadataResponse,
    RAGIngestBatchRequest,
    RAGIngestRequest,
    RAGIngestResponse,
    RAGQueryRequest,
    RAGQueryResponse,
    RAGSearchRequest,
    RAGSearchResponse,
    RAGStatusResponse,
)
from app.infrastructure.database.repositories.rag_repository import (
    DocumentRepository,
    RetrievalLogRepository,
)
from app.services.rag.citations import attach_citations
from app.services.rag.context_budget import fit_prompt
from app.services.rag.langchain.ingestion import LangChainIngestionPipeline
from app.services.rag.langchain.prompt_templates import (
    SYSTEM_PROMPT_TEMPLATE,
    get_prompt_spec,
)
from app.services.rag.runtime import (
    build_gate_policy,
    get_llm_provider,
    get_rag_service,
)
from app.services.research.entity import enrich_evidence_metadata, resolve_company
from app.services.research.evidence_gate import evaluate_evidence
from app.services.research.evidence_selection import select_evidence

router = APIRouter(prefix="/rag", tags=["RAG"])
_logger = logging.getLogger(__name__)


async def _persist_document_metadata(
    session: DbSession,
    documents: Sequence[object],
    responses: list[RAGIngestResponse],
) -> None:
    try:
        repo = DocumentRepository(session)
        for doc, res in zip(documents, responses, strict=False):
            identity = resolve_company(
                getattr(doc, "symbol", None) or "",
                getattr(doc, "company", None),
            )
            canonical_url = getattr(doc, "canonical_url", None) or getattr(
                doc, "source_url", None
            )
            discovery_url = getattr(doc, "discovery_url", None)
            await repo.upsert_metadata(
                {
                    "document_id": res.document_id,
                    "title": getattr(doc, "title", "Untitled")[:500],
                    "source": getattr(doc, "source", "Unknown")[:200],
                    "canonical_source": getattr(doc, "canonical_source", None),
                    "canonical_url": str(canonical_url) if canonical_url else None,
                    "discovery_url": str(discovery_url) if discovery_url else None,
                    "document_type": getattr(
                        getattr(doc, "document_type", None),
                        "value",
                        str(getattr(doc, "document_type", "OTHER")),
                    ),
                    "symbol": getattr(doc, "symbol", None),
                    "canonical_company_id": getattr(
                        doc, "canonical_company_id", None
                    )
                    or identity.ticker,
                    "corpus_origin": res.corpus_origin,
                    "region": identity.region,
                    "content_hash": res.content_hash,
                    "chunk_count": res.chunks_ingested,
                    "collection": res.collection,
                    "published_at": getattr(doc, "published_at", None),
                    "retrieved_at": getattr(doc, "retrieved_at", None),
                    "metadata_json": getattr(doc, "metadata", None) or {},
                }
            )
    except Exception as exc:
        if hasattr(session, "rollback"):
            await session.rollback()
        _logger.warning("Failed to persist document metadata: %s", exc)


async def _persist_retrieval_log(
    session: DbSession,
    *,
    user_id: object,
    query: str,
    symbol: str | None,
    resolved_company: str | None,
    collection: str,
    retrieval_status: str,
    evidence_gate_status: str | None,
    candidate_count: int,
    accepted_count: int,
    rejected_count: int,
    rejection_reasons: Mapping[str, object] | None,
    stages: Mapping[str, object] | None,
    latency_ms: float,
) -> None:
    settings = get_settings()
    try:
        repo = RetrievalLogRepository(session)
        await repo.log_retrieval(
            {
                "user_id": user_id,
                "query": query[:2_000],
                "symbol": symbol,
                "resolved_company": resolved_company,
                "collection": collection,
                "retrieval_status": retrieval_status,
                "evidence_gate_status": evidence_gate_status,
                "candidate_count": candidate_count,
                "accepted_count": accepted_count,
                "rejected_count": rejected_count,
                "rejection_reasons": rejection_reasons,
                "stages": stages,
                "latency_ms": round(latency_ms, 2),
                "embedding_model": settings.RAG_EMBEDDING_MODEL,
                "reranker_model": settings.RAG_RERANKER_MODEL,
                "llm_model": settings.OLLAMA_MODEL,
            }
        )
    except Exception as exc:
        if hasattr(session, "rollback"):
            await session.rollback()
        _logger.warning("Failed to persist retrieval log: %s", exc)


@router.post("/ingest", response_model=SuccessResponse[RAGIngestResponse])
async def ingest_document(
    request: RAGIngestRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[RAGIngestResponse]:
    del user
    pipeline = LangChainIngestionPipeline(get_rag_service())
    result = (await pipeline.ingest_documents([request.document]))[0]
    await _persist_document_metadata(session, [request.document], [result])
    return success_response(result)


@router.post(
    "/ingest/batch",
    response_model=SuccessResponse[list[RAGIngestResponse]],
)
async def ingest_documents(
    request: RAGIngestBatchRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[list[RAGIngestResponse]]:
    del user
    pipeline = LangChainIngestionPipeline(get_rag_service())
    results = await pipeline.ingest_documents(request.documents)
    await _persist_document_metadata(session, request.documents, results)
    return success_response(results)


@router.get("/documents", response_model=SuccessResponse[RAGDocumentListResponse])
async def list_documents(
    _user: AutomationOrActiveUserDep,
    session: DbSession,
    symbol: str | None = Query(default=None, max_length=64),
    document_type: str | None = Query(default=None, max_length=64),
    corpus_origin: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> SuccessResponse[RAGDocumentListResponse]:
    """List ingested RAG document metadata tracked in PostgreSQL."""
    repo = DocumentRepository(session)
    rows, total = await repo.list_documents(
        symbol=symbol,
        document_type=document_type,
        corpus_origin=corpus_origin,
        limit=limit,
        offset=offset,
    )
    items = [
        RAGDocumentMetadataResponse(
            document_id=row.document_id,
            title=row.title,
            source=row.source,
            canonical_source=row.canonical_source,
            canonical_url=row.canonical_url,
            discovery_url=row.discovery_url,
            document_type=row.document_type,
            symbol=row.symbol,
            canonical_company_id=row.canonical_company_id,
            corpus_origin=row.corpus_origin,
            region=row.region,
            content_hash=row.content_hash,
            chunk_count=row.chunk_count,
            collection=row.collection,
            published_at=row.published_at,
            retrieved_at=row.retrieved_at,
        )
        for row in rows
    ]
    return success_response(
        RAGDocumentListResponse(
            total=total,
            limit=limit,
            offset=offset,
            documents=items,
        )
    )


@router.post("/search", response_model=SuccessResponse[RAGSearchResponse])
async def search_knowledge(
    request: RAGSearchRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[RAGSearchResponse]:
    started = perf_counter()
    service = get_rag_service()
    response = await service.search(request)
    latency_ms = (perf_counter() - started) * 1000
    resolved = (
        resolve_company(request.symbol).canonical_name if request.symbol else None
    )
    await _persist_retrieval_log(
        session,
        user_id=user.id,
        query=request.query,
        symbol=request.symbol,
        resolved_company=resolved,
        collection=response.collection,
        retrieval_status=response.retrieval_status,
        evidence_gate_status=None,
        candidate_count=response.candidates,
        accepted_count=len(response.evidence),
        rejected_count=max(0, response.candidates - len(response.evidence)),
        rejection_reasons=None,
        stages=response.diagnostics,
        latency_ms=latency_ms,
    )
    return success_response(response)


@router.post("/query", response_model=SuccessResponse[RAGQueryResponse])
async def query_knowledge(
    request: RAGQueryRequest,
    user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[RAGQueryResponse]:
    """Retrieve, gate, cite, and synthesize an evidence-grounded RAG answer."""
    started = perf_counter()
    service = get_rag_service()
    settings = get_settings()
    search_resp = await service.search(
        RAGSearchRequest(
            query=request.query,
            symbol=request.symbol,
            top_k=request.top_k,
            top_n=request.top_n,
            freshness_days=request.freshness_days,
            horizon=request.horizon,
            rerank=True,
        )
    )
    candidates = list(search_resp.evidence)
    identity = resolve_company(request.symbol) if request.symbol else None
    if identity is not None:
        entity_valid = []
        for item in candidates:
            rel = enrich_evidence_metadata(item, identity)
            if rel.score >= 0.75 and not rel.negative_entity_match:
                entity_valid.append(
                    item.model_copy(
                        update={
                            "entity_relevance_score": rel.score,
                            "metadata": dict(item.metadata),
                        }
                    )
                )
    else:
        entity_valid = candidates

    selection = select_evidence(entity_valid)
    selected, citations = attach_citations(selection.selected)
    gate = evaluate_evidence(
        selected,
        policy=build_gate_policy(),
        rejected_count=max(0, len(candidates) - len(selected)),
        rejection_reasons=selection.reasons,
    )

    answer = "Insufficient verified evidence to answer this query confidently."
    if selected:
        budget = fit_prompt(
            header=f"SYMBOL: {request.symbol or 'GENERAL'}\nQUESTION: {request.query}",
            blocks=[],
            render_evidence=lambda chars: [
                (
                    f"E{idx + 1:02d}",
                    f"SOURCE={item.source}\nTITLE={item.title}\nEXCERPT={item.content[:chars]}",
                )
                for idx, item in enumerate(selected)
            ],
            budget_tokens=settings.RAG_LLM_CONTEXT_BUDGET_TOKENS,
        )
        try:
            llm = get_llm_provider()
            generated = await llm.generate_json(
                SYSTEM_PROMPT_TEMPLATE,
                budget.prompt,
            )
            candidate_answer = str(generated.get("summary") or "").strip()
            if candidate_answer:
                answer = (
                    candidate_answer
                    if gate.passed
                    else f"Provisional ({gate.status}): {candidate_answer}"
                )
        except Exception:
            if gate.passed:
                answer = f"Retrieved {len(selected)} qualifying evidence sources; LLM synthesis unavailable."

    latency_ms = (perf_counter() - started) * 1000
    diagnostics = {
        "retrieval_status": search_resp.retrieval_status,
        "gate_status": gate.status,
        "gate_reasons": list(gate.reasons),
        "candidate_accounting": selection.accounting,
        "prompt_version": get_prompt_spec("evidence_synthesis").version,
        "latency_ms": round(latency_ms, 2),
    }
    await _persist_retrieval_log(
        session,
        user_id=user.id,
        query=request.query,
        symbol=request.symbol,
        resolved_company=identity.canonical_name if identity else None,
        collection=search_resp.collection,
        retrieval_status=search_resp.retrieval_status,
        evidence_gate_status=gate.status,
        candidate_count=len(candidates),
        accepted_count=len(selected),
        rejected_count=max(0, len(candidates) - len(selected)),
        rejection_reasons=selection.reasons,
        stages=diagnostics,
        latency_ms=latency_ms,
    )
    return success_response(
        RAGQueryResponse(
            query=request.query,
            symbol=request.symbol,
            answer=answer,
            evidence_gate_status=gate.status,
            evidence=selected,
            citations=citations,
            diagnostics=diagnostics,
        )
    )


@router.get("/status", response_model=SuccessResponse[RAGStatusResponse])
async def rag_status(
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[RAGStatusResponse]:
    service = get_rag_service()
    settings = get_settings()
    diagnostics = await service.diagnostics()
    qdrant = diagnostics.get("qdrant", {})
    embedding = diagnostics.get("embedding", {})
    reranker = diagnostics.get("reranker", {})
    missing = list(qdrant.get("missing_payload_indexes", []))
    return success_response(
        RAGStatusResponse(
            collection=settings.RAG_COLLECTION,
            qdrant_available=bool(qdrant.get("qdrant_reachable", False)),
            embedding_model=settings.RAG_EMBEDDING_MODEL,
            embedding_available=embedding.get("status") == "READY",
            reranker_model=settings.RAG_RERANKER_MODEL,
            reranker_available=reranker.get("status") == "READY",
            embedding_dimension=embedding.get("dimension"),
            collection_dimension=qdrant.get("actual_dimension"),
            vector_count=int(qdrant.get("vector_count", 0)),
            collection_exists=bool(qdrant.get("collection_exists", False)),
            payload_indexes_healthy=not missing,
            missing_payload_indexes=missing,
            corpus_status=str(qdrant.get("status", "UNKNOWN")),
            retrieval_status=(
                "READY"
                if diagnostics.get("status") in {"READY", "EMPTY_CORPUS"}
                else "FAILED"
            ),
            diagnostics=diagnostics,
        )
    )


@router.get("/diagnostics", response_model=SuccessResponse[dict[str, object]])
async def rag_diagnostics(
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, object]]:
    """Run the full local RAG infrastructure diagnostic."""
    service = get_rag_service()
    return success_response(await service.diagnostics())


@router.post("/upload-document", response_model=SuccessResponse[dict[str, object]])
async def upload_rag_document(
    payload: dict[str, object],
    _user: AutomationOrActiveUserDep,
    session: DbSession,
) -> SuccessResponse[dict[str, object]]:
    """Parse an uploaded PDF/TXT/MD report (base64) and index into Qdrant."""
    import base64
    import io
    from datetime import UTC, datetime

    from fastapi import HTTPException
    from pypdf import PdfReader

    from app.domain.schemas.rag import DocumentType, RAGDocument

    symbol = str(payload.get("symbol") or "").strip().upper()
    filename = str(payload.get("filename") or "report.pdf").strip()
    raw_b64 = str(payload.get("content_base64") or "").strip()
    title = str(payload.get("title") or filename).strip()[:300]
    if not symbol or not raw_b64:
        raise HTTPException(
            status_code=422, detail="symbol and content_base64 are required."
        )

    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        raw_bytes = base64.b64decode(raw_b64)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid base64: {exc}") from exc

    pages_parsed = 1
    if filename.lower().endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages_parsed = len(reader.pages)
            parts: list[str] = []
            for idx, page in enumerate(reader.pages[:80], start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    parts.append(f"[Page {idx}]\n{txt}")
            extracted_text = "\n\n".join(parts).strip()
        except Exception as exc:
            raise HTTPException(
                status_code=422, detail=f"PDF extraction failed: {exc}"
            ) from exc
    else:
        extracted_text = raw_bytes.decode("utf-8", errors="ignore").strip()

    if len(extracted_text) < 50:
        raise HTTPException(
            status_code=422,
            detail="Document did not contain enough readable text (min 50 chars).",
        )

    identity = resolve_company(symbol)
    rag_doc = RAGDocument(
        title=f"{identity.canonical_name} ({symbol}) — {title}"[:500],
        content=extracted_text[:120_000],
        source="Uploaded Report",
        symbol=symbol,
        company=identity.canonical_name,
        document_type=DocumentType.FILING,
        published_at=datetime.now(UTC),
        metadata={
            "provider": "user_upload",
            "filename": filename,
            "pages_parsed": pages_parsed,
            "source_tier": 1,
            "source_primary": True,
            "source_quality": 0.98,
            "extraction_status": "EXTRACTED",
            "title_match": True,
        },
    )
    service = get_rag_service()
    res = await service.ingest(RAGIngestRequest(document=rag_doc))
    await _persist_document_metadata(session, [rag_doc], [res])
    return success_response(
        {
            "document_id": res.document_id,
            "symbol": symbol,
            "title": rag_doc.title,
            "filename": filename,
            "pages_parsed": pages_parsed,
            "chars_extracted": len(extracted_text),
            "chunks_ingested": res.chunks_ingested,
            "collection": res.collection,
        }
    )


@router.post("/ask", response_model=SuccessResponse[dict[str, object]])
async def ask_stock_copilot(
    payload: dict[str, object],
    _user: AutomationOrActiveUserDep,
) -> SuccessResponse[dict[str, object]]:
    """Interactive Ask-TradeAI RAG Copilot grounded in indexed filings & news."""
    import asyncio
    from fastapi import HTTPException

    symbol = str(payload.get("symbol") or "").strip().upper()
    question = str(payload.get("question") or "").strip()
    if not symbol or len(question) < 3:
        raise HTTPException(
            status_code=422, detail="symbol and question (min 3 chars) are required."
        )

    identity = resolve_company(symbol)
    service = get_rag_service()
    search_res = await service.search(
        RAGSearchRequest(
            query=f"{identity.canonical_name} ({symbol}) {question}",
            symbol=symbol,
            region=identity.region,
            top_k=24,
            top_n=12,
            rerank=True,
        )
    )
    # Deduplicate by document_id so citations span distinct filings & articles
    seen_docs: set[str] = set()
    diverse_evidence = []
    for ev in search_res.evidence:
        if ev.document_id in seen_docs:
            continue
        seen_docs.add(ev.document_id)
        diverse_evidence.append(ev)
        if len(diverse_evidence) >= 8:
            break
    evidence = diverse_evidence
    cited_ev, citations = attach_citations(evidence)
    context_lines = [
        f"[{c.citation_id}] ({ev.source}) {ev.title}: {ev.content[:240]}"
        for ev, c in zip(cited_ev, citations, strict=False)
    ]
    context_block = "\n".join(context_lines) if context_lines else "No indexed documents found for this stock yet."

    answer = ""
    try:
        llm = get_llm_provider()
        raw = await asyncio.wait_for(
            llm.generate_json(
                (
                    "You are TradeAI Copilot. Answer concisely in 2-4 plain-English sentences "
                    "grounded strictly in the provided context, citing sources like [1], [2]. "
                    'Return JSON: {"answer": "..."}'
                ),
                f"STOCK: {identity.canonical_name} ({symbol})\nQUESTION: {question}\nCONTEXT:\n{context_block}",
                schema={
                    "type": "object",
                    "properties": {"answer": {"type": "string"}},
                    "required": ["answer"],
                },
            ),
            timeout=20.0,
        )
        answer = str(raw.get("answer") or "").strip()
    except Exception:
        answer = ""

    if not answer:
        if cited_ev:
            top_sources = "; ".join(
                f"[{i + 1}] {ev.title} ({ev.source})"
                for i, ev in enumerate(cited_ev[:3])
            )
            answer = (
                f"Grounded in {len(cited_ev)} indexed sources for {identity.canonical_name}: "
                f"{top_sources}."
            )
        else:
            answer = (
                f"No indexed filings or articles found for {symbol} yet. "
                "Click 'Analyze with AI' or upload an Annual Report PDF first."
            )

    return success_response(
        {
            "symbol": symbol,
            "question": question,
            "answer": answer,
            "evidence_count": len(cited_ev),
            "citations": [c.model_dump(mode="json") for c in citations],
        }
    )

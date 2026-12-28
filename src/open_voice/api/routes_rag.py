"""FastAPI routes for Agentic Career RAG: CV/JD ingestion, hybrid retrieval, interview drill prep, and answer verification."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from open_voice.rag import CareerRAGEngine

from .schemas import (
    CareerDocumentIngestRequest,
    CareerSearchRequest,
    InterviewPrepareRequest,
    InterviewVerifyRequest,
)

router = APIRouter(prefix="/api/v1/rag", tags=["rag"])


def _get_rag(request: Request) -> CareerRAGEngine:
    rag: CareerRAGEngine | None = getattr(request.app.state, "rag_engine", None)
    if rag is None:
        raise HTTPException(status_code=503, detail="Career RAG engine is not initialized.")
    return rag


@router.post("/documents")
async def ingest_document(req: CareerDocumentIngestRequest, request: Request) -> dict:
    """Chunk, index (FTS5 BM25 + dense vector), and extract skills/facts from a CV, JD, or project note."""
    rag = _get_rag(request)
    doc = await rag.ingest_document(
        learner_id=req.learner_id,
        doc_kind=req.doc_kind,
        title=req.title,
        content=req.content,
    )
    return doc.model_dump()


@router.get("/learners/{learner_id}/documents")
async def list_documents(learner_id: str, request: Request) -> dict:
    """List all indexed career documents for a learner."""
    rag = _get_rag(request)
    docs = await rag.list_documents(learner_id)
    return {
        "learner_id": learner_id,
        "count": len(docs),
        "documents": [d.model_dump() for d in docs],
    }


@router.delete("/documents/{doc_id}")
async def delete_document(
    doc_id: str,
    request: Request,
    learner_id: str = Query(default="anon", min_length=1, max_length=120),
) -> dict:
    """Delete an indexed career document and its FTS5/vector chunks."""
    rag = _get_rag(request)
    deleted = await rag.delete_document(learner_id, doc_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Document '{doc_id}' not found for learner '{learner_id}'.")
    return {"deleted": True, "doc_id": doc_id, "learner_id": learner_id}


@router.post("/search")
async def search_career_documents(req: CareerSearchRequest, request: Request) -> dict:
    """Run query rewriting + hybrid RRF / BM25 / vector retrieval over a learner's indexed career docs."""
    rag = _get_rag(request)
    rewritten = rag.rewrite_query(req.query, target_skills=req.target_skills or None)
    hits = await rag.retrieve(
        req.learner_id,
        req.query,
        top_k=req.top_k,
        doc_kind=req.doc_kind,
        mode=req.mode,
        target_skills=req.target_skills or None,
    )
    return {
        "learner_id": req.learner_id,
        "mode": req.mode,
        "rewritten_query": rewritten.model_dump(),
        "count": len(hits),
        "results": [h.model_dump() for h in hits],
    }


@router.post("/interview/prepare")
async def prepare_interview_drill(req: InterviewPrepareRequest, request: Request) -> dict:
    """Synthesize a personalized STAR/technical mock interview question grounded in CV x JD retrieval."""
    rag = _get_rag(request)
    drill = await rag.prepare_interview_drill(
        req.learner_id,
        focus_topic=req.focus_topic,
        locale=req.locale,
    )
    return drill.model_dump()


@router.post("/interview/verify")
async def verify_interview_answer(req: InterviewVerifyRequest, request: Request) -> dict:
    """Verify a learner's interview answer against CV facts and target JD skills for faithfulness & alignment."""
    rag = _get_rag(request)
    verification = await rag.verify_grounded_answer(
        req.learner_id,
        question=req.question,
        answer=req.answer,
        locale=req.locale,
    )
    return verification.model_dump()

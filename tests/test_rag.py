"""Tests for Agentic Career RAG: chunking, hybrid BM25+Vector RRF retrieval, interview prep, verification, and API routes."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from open_voice.api.app import create_app
from open_voice.config import Settings
from open_voice.rag import CareerRAGEngine, chunk_career_document

SAMPLE_CV = """
# Summary
Applied AI & Agentic LLM Engineer building production multi-agent systems with Python, FastAPI, and LangGraph.

# Experience
## AI Engineer - CairoTech (2024 - Present)
- Designed a LangGraph multi-agent voice tutor serving 12,000 monthly learners with p95 latency reduced by 42% (from 1.8s to 1.04s).
- Built a hybrid BM25 + dense vector RAG pipeline using SQLite FTS5 and Reciprocal Rank Fusion, improving Recall@3 by 28%.
- Deployed FastAPI and WebSocket voice services in Docker with OpenTelemetry tracing and automated pytest CI/CD.

# Projects
- Open Voice: Full-duplex streaming voice pipeline with WebRTC VAD and real-time pronunciation scoring.
"""

SAMPLE_JD = """
# Senior Applied AI Engineer
We are looking for an Applied AI Engineer to build production LLM agents and retrieval pipelines.

## Requirements
- Strong Python, FastAPI, and LangGraph experience for multi-agent orchestration.
- Hands-on experience with hybrid RAG (BM25 + vector search), evaluation harnesses, and latency optimization.
- Production deployment with Docker, CI/CD, and OpenTelemetry observability.
"""


def test_chunker_extracts_sections_skills_and_metrics() -> None:
    chunks, skills = chunk_career_document(
        SAMPLE_CV, doc_id="doc-cv-1", learner_id="mostafa", doc_kind="cv"
    )
    assert len(chunks) >= 2
    assert "python" in skills
    assert "langgraph" in skills
    assert "fastapi" in skills
    all_facts = [fact for ch in chunks for fact in ch.extracted_facts]
    assert any("42%" in f or "12,000" in f for f in all_facts)


@pytest.mark.asyncio
async def test_rag_engine_hybrid_vs_bm25_vs_vector_and_verification() -> None:
    rag = CareerRAGEngine(db_path=":memory:")
    await rag.init()
    try:
        cv_doc = await rag.ingest_document(
            learner_id="mostafa",
            doc_kind="cv",
            title="Mostafa CV 2026",
            content=SAMPLE_CV,
        )
        jd_doc = await rag.ingest_document(
            learner_id="mostafa",
            doc_kind="job_description",
            title="Applied AI Engineer JD",
            content=SAMPLE_JD,
        )
        assert cv_doc.chunk_count >= 2
        assert jd_doc.chunk_count >= 1

        docs = await rag.list_documents("mostafa")
        assert len(docs) == 2

        # Query rewriting expands latency/agent intent
        rewritten = rag.rewrite_query("How did you optimize agent latency?", target_skills=["langgraph"])
        assert "langgraph" in rewritten.expanded_keywords
        assert "p95" in rewritten.expanded_keywords

        # Compare retrieval modes
        hybrid_hits = await rag.retrieve("mostafa", "latency optimization LangGraph", mode="hybrid", doc_kind="cv")
        bm25_hits = await rag.retrieve("mostafa", "latency optimization LangGraph", mode="bm25", doc_kind="cv")
        vector_hits = await rag.retrieve("mostafa", "latency optimization LangGraph", mode="vector", doc_kind="cv")
        assert hybrid_hits and bm25_hits and vector_hits
        assert any("42%" in h.chunk.content for h in hybrid_hits)

        # Interview drill cites CV chunks and aligns with JD skills
        drill = await rag.prepare_interview_drill("mostafa", focus_topic="agent latency", locale="ar-EG")
        assert drill.question
        assert drill.cited_cv_chunk_ids
        assert drill.target_jd_skills
        assert drill.masri_coaching_hint

        # Grounded answer with real CV metrics -> high faithfulness, no ungrounded numbers
        good_verify = await rag.verify_grounded_answer(
            "mostafa",
            question=drill.question,
            answer=(
                "At CairoTech I built a LangGraph multi-agent voice tutor in Python and FastAPI "
                "for 12,000 learners and cut p95 latency by 42% using hybrid RAG and Docker with OpenTelemetry."
            ),
            locale="ar-EG",
        )
        assert good_verify.faithfulness_score >= 0.7
        assert good_verify.quantified_impact_used is True
        assert good_verify.ungrounded_numeric_claims == []
        assert good_verify.matched_jd_skills
        assert good_verify.teddy_feedback_en
        assert good_verify.teddy_feedback_masri

        # Hallucinated numbers -> flagged in ungrounded_numeric_claims
        bad_verify = await rag.verify_grounded_answer(
            "mostafa",
            question=drill.question,
            answer="I worked on a small script and improved speed by 99% for 500000 users.",
            locale="en",
        )
        assert "99%" in bad_verify.ungrounded_numeric_claims or "500000" in bad_verify.ungrounded_numeric_claims
        assert bad_verify.faithfulness_score < good_verify.faithfulness_score

        # Delete document removes it cleanly
        assert await rag.delete_document("mostafa", jd_doc.doc_id) is True
        assert await rag.delete_document("mostafa", jd_doc.doc_id) is False
        assert len(await rag.list_documents("mostafa")) == 1
    finally:
        await rag.close()


@pytest.mark.asyncio
async def test_rag_api_endpoints_and_health() -> None:
    settings = Settings(
        llm_provider="local",
        db_path=Path(":memory:"),
        checkpoint_path=Path(":memory:"),
    )
    app = create_app(settings=settings)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            health = (await client.get("/api/v1/health")).json()
            assert health["status"] == "ok"
            assert health["rag"] is True

            # Ingest CV & JD
            r_cv = await client.post(
                "/api/v1/rag/documents",
                json={
                    "learner_id": "api-learner",
                    "doc_kind": "cv",
                    "title": "Resume",
                    "content": SAMPLE_CV,
                },
            )
            assert r_cv.status_code == 200
            cv_id = r_cv.json()["doc_id"]

            r_jd = await client.post(
                "/api/v1/rag/documents",
                json={
                    "learner_id": "api-learner",
                    "doc_kind": "job_description",
                    "title": "AI Engineer JD",
                    "content": SAMPLE_JD,
                },
            )
            assert r_jd.status_code == 200

            # List documents
            r_list = await client.get("/api/v1/rag/learners/api-learner/documents")
            assert r_list.status_code == 200
            assert r_list.json()["count"] == 2

            # Hybrid search
            r_search = await client.post(
                "/api/v1/rag/search",
                json={
                    "learner_id": "api-learner",
                    "query": "hybrid RAG Recall@3",
                    "mode": "hybrid",
                    "top_k": 3,
                },
            )
            assert r_search.status_code == 200
            assert r_search.json()["count"] >= 1

            # Prepare interview drill
            r_prep = await client.post(
                "/api/v1/rag/interview/prepare",
                json={
                    "learner_id": "api-learner",
                    "focus_topic": "RAG and latency",
                    "locale": "ar-EG",
                },
            )
            assert r_prep.status_code == 200
            drill = r_prep.json()
            assert drill["question"]
            assert drill["cited_cv_chunk_ids"]

            # Verify answer
            r_ver = await client.post(
                "/api/v1/rag/interview/verify",
                json={
                    "learner_id": "api-learner",
                    "question": drill["question"],
                    "answer": "I built a hybrid BM25 and vector RAG pipeline in Python and improved Recall@3 by 28%.",
                    "locale": "ar-EG",
                },
            )
            assert r_ver.status_code == 200
            ver = r_ver.json()
            assert ver["faithfulness_score"] >= 0.6
            assert ver["quantified_impact_used"] is True

            # Interview scenario tutor turn runs smoothly with RAG attached
            r_start = await client.post(
                "/api/v1/tutor/sessions",
                json={
                    "learner_id": "api-learner",
                    "mode": "conversation",
                    "item_id": "interview",
                    "locale": "en",
                },
            )
            assert r_start.status_code == 200
            session_id = r_start.json()["session_id"]

            r_turn = await client.post(
                f"/api/v1/tutor/sessions/{session_id}/turn",
                json={
                    "learner_id": "api-learner",
                    "mode": "conversation",
                    "item_id": "interview",
                    "user_input": "I built a LangGraph multi-agent voice tutor and reduced latency by 42%.",
                    "locale": "en",
                },
            )
            assert r_turn.status_code == 200
            assert r_turn.json()["reply"]

            # Delete CV
            r_del = await client.delete(f"/api/v1/rag/documents/{cv_id}?learner_id=api-learner")
            assert r_del.status_code == 200
            assert r_del.json()["deleted"] is True

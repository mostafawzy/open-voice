"""Pydantic v2 schemas for Agentic Career RAG (CV + Job Description grounded coaching)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

DocumentKind = Literal["cv", "job_description", "project_notes"]
RetrievalMode = Literal["hybrid", "bm25", "vector"]


class CareerDocument(BaseModel):
    doc_id: str
    learner_id: str
    doc_kind: DocumentKind
    title: str
    chunk_count: int
    extracted_skills: list[str] = Field(default_factory=list)
    created_at: float


class DocumentChunk(BaseModel):
    chunk_id: str
    doc_id: str
    learner_id: str
    doc_kind: DocumentKind
    section_title: str
    content: str
    extracted_facts: list[str] = Field(default_factory=list)
    extracted_skills: list[str] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    chunk: DocumentChunk
    score: float
    bm25_rank: int | None = None
    vector_rank: int | None = None
    cosine_similarity: float = 0.0


class RewrittenQuery(BaseModel):
    original_query: str
    sub_queries: list[str] = Field(default_factory=list)
    expanded_keywords: list[str] = Field(default_factory=list)


class GroundedInterviewDrill(BaseModel):
    """Personalized STAR/technical mock interview question grounded in CV x JD retrieval."""

    drill_id: str
    title: str
    question: str
    follow_up_probe: str
    target_jd_skills: list[str] = Field(default_factory=list)
    cited_cv_chunk_ids: list[str] = Field(default_factory=list)
    suggested_cv_facts: list[str] = Field(default_factory=list)
    masri_coaching_hint: str = ""


class GroundedAnswerVerification(BaseModel):
    """Faithfulness, quantified impact, and Job Description alignment audit of a learner's answer."""

    faithfulness_score: float = Field(ge=0.0, le=1.0)
    jd_alignment_score: float = Field(ge=0.0, le=1.0)
    quantified_impact_used: bool = False
    cited_facts: list[str] = Field(default_factory=list)
    missed_high_impact_facts: list[str] = Field(default_factory=list)
    matched_jd_skills: list[str] = Field(default_factory=list)
    missing_jd_skills: list[str] = Field(default_factory=list)
    ungrounded_numeric_claims: list[str] = Field(default_factory=list)
    teddy_feedback_en: str
    teddy_feedback_masri: str
    supporting_chunks: list[RetrievedChunk] = Field(default_factory=list)

"""Pydantic v2 request and response schemas for the FastAPI endpoints."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class StartSessionRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    mode: Literal["conversation", "lesson"] = "conversation"
    item_id: str = Field(min_length=1, max_length=80)
    locale: Literal["en", "ar-EG"] = "en"


class StartSessionResponse(BaseModel):
    session_id: str
    learner_id: str
    mode: Literal["conversation", "lesson"]
    item_id: str
    title: str
    cefr_level: str
    pal_id: str
    pal_name: str
    opening_prompt: str
    masri_hint: str = ""
    goals: list[str] = Field(default_factory=list)
    top_error_categories: list[str] = Field(default_factory=list)


class TurnRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    mode: Literal["conversation", "lesson"] = "conversation"
    item_id: str = Field(min_length=1, max_length=80)
    user_input: str = Field(min_length=1, max_length=2400)
    locale: Literal["en", "ar-EG"] = "en"


class DiagnosticsBundle(BaseModel):
    grammar: dict[str, Any] = Field(default_factory=dict)
    argument: dict[str, Any] = Field(default_factory=dict)
    fluency: dict[str, Any] = Field(default_factory=dict)


class TurnResponse(BaseModel):
    trace_id: str
    session_id: str
    turn_number: int
    pal_id: str
    pal_expression: str
    reply: str
    goals_achieved: list[str] = Field(default_factory=list)
    hidden_constraint_triggered: bool = False
    follow_up_focus: str = ""
    session_complete: bool = False
    overall_score: float = 0.0
    memory_updated: bool = False
    guardrail: dict[str, Any] = Field(default_factory=dict)
    diagnostics: DiagnosticsBundle
    bilingual_scaffold: dict[str, Any] = Field(default_factory=dict)
    telemetry_nodes: list[dict[str, Any]] = Field(default_factory=list)
    total_latency_ms: float = 0.0
    total_cost_usd: float = 0.0


class LessonEvaluateRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    user_input: str = Field(min_length=1, max_length=2400)
    locale: Literal["en", "ar-EG"] = "en"
    session_id: str | None = None


class ReviewSynthesizeRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    locale: Literal["en", "ar-EG"] = "en"


class PronunciationEvaluateRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    audio_b64: str = Field(min_length=4)
    input_sample_rate: int = Field(default=16000, ge=8000, le=96000)
    transcript: str = Field(default="", max_length=2400)
    lesson_id: str | None = None
    target_stress_words: list[str] = Field(default_factory=list)
    locale: Literal["en", "ar-EG"] = "en"


class CareerDocumentIngestRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    doc_kind: Literal["cv", "job_description", "project_notes"] = "cv"
    title: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=10, max_length=40000)


class CareerSearchRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    query: str = Field(min_length=1, max_length=500)
    mode: Literal["hybrid", "bm25", "vector"] = "hybrid"
    doc_kind: Literal["cv", "job_description", "project_notes"] | None = None
    top_k: int = Field(default=4, ge=1, le=20)
    target_skills: list[str] = Field(default_factory=list)


class InterviewPrepareRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    focus_topic: str = Field(default="", max_length=240)
    locale: Literal["en", "ar-EG"] = "en"


class InterviewVerifyRequest(BaseModel):
    learner_id: str = Field(default="anon", min_length=1, max_length=120)
    question: str = Field(min_length=3, max_length=1000)
    answer: str = Field(min_length=3, max_length=4000)
    locale: Literal["en", "ar-EG"] = "en"



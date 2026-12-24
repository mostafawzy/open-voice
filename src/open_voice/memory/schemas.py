"""Pydantic v2 models for the 3-tier learner memory store."""

from __future__ import annotations

from pydantic import BaseModel, Field


class LearnerProfile(BaseModel):
    learner_id: str
    display_name: str = "Learner"
    preferred_locale: str = "en"
    estimated_cefr: str = "A2"
    daily_goal: int = 1
    created_at: float
    updated_at: float


class EpisodicTurnRecord(BaseModel):
    id: int
    learner_id: str
    session_id: str
    lesson_or_scenario_id: str
    mode: str
    turn_index: int
    user_text: str
    agent_reply: str
    pal_id: str
    grammar_score: float
    argument_score: float
    fluency_score: float
    overall_score: float
    detected_errors: list[dict] = Field(default_factory=list)
    created_at: float


class ErrorPatternRecord(BaseModel):
    learner_id: str
    category: str
    count: int
    severity_ema: float
    mastery_score: float
    is_l1_arabic_transfer: bool
    latest_example: str
    latest_correction: str
    last_seen_at: float


class ReviewItemRecord(BaseModel):
    learner_id: str
    item_id: str
    easiness_factor: float
    interval_days: int
    repetitions: int
    last_quality: int
    last_reviewed_at: float
    due_at: float
    latest_note: str = ""
    is_due: bool = False


class HybridSearchResult(BaseModel):
    episode: EpisodicTurnRecord
    rrf_score: float
    bm25_rank: int | None = None
    vector_rank: int | None = None
    cosine_similarity: float = 0.0


class MemoryContextSnapshot(BaseModel):
    profile: LearnerProfile
    top_error_patterns: list[ErrorPatternRecord] = Field(default_factory=list)
    recent_episodes: list[EpisodicTurnRecord] = Field(default_factory=list)
    relevant_episodes: list[HybridSearchResult] = Field(default_factory=list)
    due_reviews: list[ReviewItemRecord] = Field(default_factory=list)
    due_review_count: int = 0

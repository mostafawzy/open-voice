"""Strict Pydantic v2 schemas for multi-agent structured outputs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from open_voice.observability.telemetry import NodeTelemetry

ModelTier = Literal["fast", "reasoning"]
CEFRLevel = Literal["A1", "A2", "B1", "B2", "C1"]
Severity = Literal["low", "medium", "high"]
RegisterFit = Literal["too_informal", "appropriate", "too_formal"]


class GuardrailVerdict(BaseModel):
    safe: bool = True
    reason: str = "Input is safe for English tutoring."
    detected_arabic_script: bool = False
    detected_franco_arab: bool = False
    learner_hesitant: bool = False
    injection_detected: bool = False


class RoleplayTurnOutput(BaseModel):
    reply: str
    goals_achieved: list[str] = Field(default_factory=list)
    hidden_constraint_triggered: bool = False
    follow_up_focus: str = ""
    session_complete: bool = False


class DetectedError(BaseModel):
    category: str
    span: str
    correction: str
    explanation: str
    is_l1_arabic_transfer: bool = False
    severity: Severity = "medium"


class GrammarDiagnostic(BaseModel):
    """Structured output produced by Pip (Grammar Detective)."""

    score: float = Field(ge=0.0, le=1.0)
    errors: list[DetectedError] = Field(default_factory=list)
    corrected_sentence: str
    praise: str
    tip: str


class ArgumentDiagnostic(BaseModel):
    """Structured output produced by Finn (Discussion Host)."""

    score: float = Field(ge=0.0, le=1.0)
    has_clear_claim: bool = False
    has_explicit_reason: bool = False
    has_concrete_example: bool = False
    has_personal_ownership: bool = False
    addressed_constraint: bool = False
    estimated_cefr: CEFRLevel = "A2"
    strength: str
    next_improvement: str


class FluencyDiagnostic(BaseModel):
    """Structured output produced by Milo (Pronunciation & Register Buddy)."""

    score: float = Field(ge=0.0, le=1.0)
    register_fit: RegisterFit = "appropriate"
    clarity_feedback: str
    stress_focus_words: list[str] = Field(default_factory=list)
    natural_upgrade: str


class BilingualScaffoldOutput(BaseModel):
    """Egyptian Arabic (ar-EG) scaffolding hint when the learner needs L1 support."""

    needed: bool = False
    masri_hint: str = ""
    english_starter: str = ""
    vocabulary_bridge: list[str] = Field(default_factory=list)


class SynthesizedReviewLesson(BaseModel):
    """Dynamically synthesized transfer challenge targeting top recurring errors."""

    lesson_id: str
    target_error_categories: list[str] = Field(default_factory=list)
    title: str
    masri_title: str
    pal_id: str
    scenario_context: str
    model_response: str
    prompt: str
    masri_hint: str
    check_question: str
    check_options: list[str] = Field(min_length=3, max_length=3)
    correct_index: int = Field(ge=0, le=2)


class LLMCallResult[T: BaseModel](BaseModel):
    parsed: T
    telemetry: NodeTelemetry

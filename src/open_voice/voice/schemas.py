"""Pydantic v2 schemas for realtime VAD, STT/TTS streaming, and pronunciation scoring."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

VADEventKind = Literal[
    "silence",
    "speech_start",
    "speech_frame",
    "barge_in",
    "endpoint_detected",
]
PacingVerdict = Literal["too_short", "too_slow", "optimal", "too_fast"]


class WordTiming(BaseModel):
    """Word-level timestamp and acoustic stress prominence."""

    word: str
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    energy_db: float = -24.0
    prominence_zscore: float = 0.0
    is_stressed: bool = False
    is_target_focus: bool = False


class PhonemeDrill(BaseModel):
    """Targeted pronunciation / phonological articulation cue (including ar-EG L1->L2)."""

    category: str
    word: str
    target_sound: str
    tip_en: str
    tip_masri: str
    is_l1_arabic_transfer: bool = True


class PronunciationReport(BaseModel):
    """Milo's acoustic prosody, word-stress, and phonological pronunciation scorecard."""

    overall_score: float = Field(ge=0.0, le=1.0)
    stress_accuracy_score: float = Field(ge=0.0, le=1.0)
    pacing_score: float = Field(ge=0.0, le=1.0)
    clarity_score: float = Field(ge=0.0, le=1.0)
    duration_sec: float = Field(ge=0.0)
    words_per_minute: float = Field(ge=0.0)
    articulation_wpm: float = Field(ge=0.0)
    pause_ratio: float = Field(ge=0.0, le=1.0)
    snr_db: float = 0.0
    dynamic_range_db: float = 0.0
    pacing_verdict: PacingVerdict = "optimal"
    target_stress_words: list[str] = Field(default_factory=list)
    stressed_target_hits: list[str] = Field(default_factory=list)
    missed_stress_targets: list[str] = Field(default_factory=list)
    word_timings: list[WordTiming] = Field(default_factory=list)
    phoneme_drills: list[PhonemeDrill] = Field(default_factory=list)
    milo_coaching_en: str
    milo_coaching_masri: str


class VADEvent(BaseModel):
    """State transition or frame telemetry emitted by StreamingVAD."""

    kind: VADEventKind
    rms_dbfs: float
    noise_floor_dbfs: float
    zcr: float
    is_speech: bool
    speech_duration_ms: float = 0.0
    utterance_pcm16: bytes = Field(default=b"", exclude=True)


class TranscriptResult(BaseModel):
    """Speech-to-text transcription output with optional word timestamps."""

    text: str
    language: str = "en"
    provider: str
    model: str
    latency_ms: float
    words: list[WordTiming] = Field(default_factory=list)
    fallback_used: bool = False


class TTSChunk(BaseModel):
    """Single streamed audio chunk from the TTS engine."""

    sequence: int
    pcm16: bytes = Field(default=b"", exclude=True)
    sample_rate: int = 16000
    duration_ms: float
    is_final: bool = False

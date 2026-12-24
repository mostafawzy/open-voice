"""Realtime voice pipeline: streaming VAD, STT/TTS adapters, pronunciation scoring, and duplex barge-in sessions."""

from .pronunciation import PronunciationScorer, estimate_syllables, infer_target_stress_words
from .providers import SpeechToTextEngine, TextToSpeechEngine
from .schemas import (
    PhonemeDrill,
    PronunciationReport,
    TranscriptResult,
    TTSChunk,
    VADEvent,
    WordTiming,
)
from .session import VoiceSessionController
from .vad import (
    TARGET_SAMPLE_RATE,
    StreamingVAD,
    compute_frame_features,
    decode_audio_to_pcm16_16k,
    encode_pcm16_to_wav,
    synthesize_speech_like_pcm16,
)

__all__ = [
    "PhonemeDrill",
    "PronunciationReport",
    "PronunciationScorer",
    "SpeechToTextEngine",
    "StreamingVAD",
    "TARGET_SAMPLE_RATE",
    "TTSChunk",
    "TextToSpeechEngine",
    "TranscriptResult",
    "VADEvent",
    "VoiceSessionController",
    "WordTiming",
    "compute_frame_features",
    "decode_audio_to_pcm16_16k",
    "encode_pcm16_to_wav",
    "estimate_syllables",
    "infer_target_stress_words",
    "synthesize_speech_like_pcm16",
]

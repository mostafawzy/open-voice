"""Application settings and provider resolution."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["auto", "local", "openai", "gemini", "anthropic"]
ResolvedProvider = Literal["local", "openai", "gemini", "anthropic"]
STTProvider = Literal["auto", "local", "openai", "gemini"]
ResolvedSTTProvider = Literal["local", "openai", "gemini"]
TTSProvider = Literal["auto", "local", "openai"]
ResolvedTTSProvider = Literal["local", "openai"]

DEFAULT_FAST_MODELS: dict[ResolvedProvider, str] = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-haiku-4-5",
    "local": "local-heuristic-fast",
}

DEFAULT_REASONING_MODELS: dict[ResolvedProvider, str] = {
    "openai": "gpt-4o",
    "gemini": "gemini-2.5-pro",
    "anthropic": "claude-sonnet-4-5",
    "local": "local-heuristic-reasoning",
}

DEFAULT_STT_MODELS: dict[ResolvedSTTProvider, str] = {
    "openai": "whisper-1",
    "gemini": "gemini-2.5-flash",
    "local": "local-acoustic-stt",
}

DEFAULT_TTS_MODELS: dict[ResolvedTTSProvider, str] = {
    "openai": "tts-1",
    "local": "local-harmonic-tts",
}


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_prefix="OPEN_VOICE_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    llm_provider: LLMProvider = "auto"
    fast_model: str = ""
    reasoning_model: str = ""

    stt_provider: STTProvider = "auto"
    stt_model: str = ""
    tts_provider: TTSProvider = "auto"
    tts_model: str = ""
    tts_voice: str = "nova"
    tts_pace_scale: float = 0.02

    vad_silence_timeout_ms: float = 500.0
    vad_barge_in_ms: float = 140.0
    vad_min_speech_ms: float = 100.0

    openai_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENAI_API_KEY", "OPEN_VOICE_OPENAI_API_KEY"),
    )
    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        validation_alias=AliasChoices("OPENAI_BASE_URL", "OPEN_VOICE_OPENAI_BASE_URL"),
    )
    gemini_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("GEMINI_API_KEY", "OPEN_VOICE_GEMINI_API_KEY"),
    )
    anthropic_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("ANTHROPIC_API_KEY", "OPEN_VOICE_ANTHROPIC_API_KEY"),
    )

    fallback_to_local: bool = True
    max_structured_retries: int = 2
    request_timeout_seconds: float = 30.0

    db_path: Path = Path("data/open_voice.db")
    checkpoint_path: Path = Path("data/checkpoints.db")
    dist_dir: Path = Path("dist")

    otel_service_name: str = "open-voice-agentic"
    otel_exporter_otlp_endpoint: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "OTEL_EXPORTER_OTLP_ENDPOINT", "OPEN_VOICE_OTEL_EXPORTER_OTLP_ENDPOINT"
        ),
    )

    def _has_openai_endpoint(self) -> bool:
        return bool(
            self.openai_api_key
            or "localhost" in self.openai_base_url
            or "127.0.0.1" in self.openai_base_url
        )

    def resolve_active_provider(self) -> ResolvedProvider:
        """Select the active LLM provider based on config and available API keys."""
        if self.llm_provider == "local":
            return "local"
        if self.llm_provider == "openai":
            return "openai" if self._has_openai_endpoint() else "local"
        if self.llm_provider == "gemini":
            return "gemini" if self.gemini_api_key else "local"
        if self.llm_provider == "anthropic":
            return "anthropic" if self.anthropic_api_key else "local"
        # "auto"
        if self.openai_api_key:
            return "openai"
        if self.gemini_api_key:
            return "gemini"
        if self.anthropic_api_key:
            return "anthropic"
        return "local"

    def resolve_model_name(
        self, tier: Literal["fast", "reasoning"], provider: ResolvedProvider | None = None
    ) -> str:
        """Return the configured or default model identifier for a routing tier."""
        active = provider or self.resolve_active_provider()
        if tier == "fast":
            return self.fast_model or DEFAULT_FAST_MODELS[active]
        return self.reasoning_model or DEFAULT_REASONING_MODELS[active]

    def resolve_stt_provider(self) -> ResolvedSTTProvider:
        if self.stt_provider == "local":
            return "local"
        if self.stt_provider == "openai":
            return "openai" if self._has_openai_endpoint() else "local"
        if self.stt_provider == "gemini":
            return "gemini" if self.gemini_api_key else "local"
        if self.llm_provider == "local":
            return "local"
        if self.openai_api_key:
            return "openai"
        if self.gemini_api_key:
            return "gemini"
        return "local"

    def resolve_stt_model(self, provider: ResolvedSTTProvider | None = None) -> str:
        active = provider or self.resolve_stt_provider()
        return self.stt_model or DEFAULT_STT_MODELS[active]

    def resolve_tts_provider(self) -> ResolvedTTSProvider:
        if self.tts_provider == "local":
            return "local"
        if self.tts_provider == "openai":
            return "openai" if self._has_openai_endpoint() else "local"
        if self.llm_provider == "local":
            return "local"
        if self.openai_api_key:
            return "openai"
        return "local"

    def resolve_tts_model(self, provider: ResolvedTTSProvider | None = None) -> str:
        active = provider or self.resolve_tts_provider()
        return self.tts_model or DEFAULT_TTS_MODELS[active]

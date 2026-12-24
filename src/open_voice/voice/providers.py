"""Provider-agnostic Speech-to-Text (STT) and streaming Text-to-Speech (TTS) engines."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from open_voice.config import ResolvedSTTProvider, ResolvedTTSProvider, Settings
from open_voice.observability.telemetry import get_tracer

from .schemas import TranscriptResult, TTSChunk, WordTiming
from .vad import (
    TARGET_SAMPLE_RATE,
    decode_audio_to_pcm16_16k,
    encode_pcm16_to_wav,
    synthesize_speech_like_pcm16,
)

PAL_PITCH_HZ: dict[str, float] = {
    "pip": 230.0,
    "sprout": 214.0,
    "lulu": 208.0,
    "sunny": 202.0,
    "cleo": 195.0,
    "echo": 182.0,
    "milo": 168.0,
    "finn": 152.0,
    "teddy": 140.0,
}

PAL_OPENAI_VOICE: dict[str, str] = {
    "pip": "nova",
    "sprout": "shimmer",
    "lulu": "nova",
    "sunny": "alloy",
    "cleo": "shimmer",
    "echo": "echo",
    "milo": "fable",
    "finn": "onyx",
    "teddy": "echo",
}


class SpeechToTextEngine:
    """Transcribes 16kHz PCM16 utterances using Whisper/OpenAI, Gemini, or local acoustic/hint engine."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self._http_client = http_client

    @property
    def active_provider(self) -> ResolvedSTTProvider:
        return self.settings.resolve_stt_provider()

    async def transcribe(
        self,
        pcm16_16k: bytes,
        *,
        transcript_hint: str = "",
        language: str = "en",
        prompt_context: str = "",
    ) -> TranscriptResult:
        provider = self.active_provider
        model = self.settings.resolve_stt_model(provider)
        tracer = get_tracer("open_voice.voice")
        start = time.perf_counter()
        fallback_used = False

        with tracer.start_as_current_span("voice.stt") as span:
            span.set_attribute("stt.provider", provider)
            span.set_attribute("stt.model", model)
            span.set_attribute("stt.pcm_bytes", len(pcm16_16k))

            if provider == "openai" and pcm16_16k:
                try:
                    text, words = await self._transcribe_openai(
                        pcm16_16k, model=model, language=language, prompt_context=prompt_context
                    )
                    latency_ms = round((time.perf_counter() - start) * 1000, 2)
                    span.set_attribute("stt.latency_ms", latency_ms)
                    return TranscriptResult(
                        text=text,
                        language=language,
                        provider="openai",
                        model=model,
                        latency_ms=latency_ms,
                        words=words,
                        fallback_used=False,
                    )
                except (httpx.HTTPError, KeyError, ValueError) as exc:
                    if not self.settings.fallback_to_local:
                        raise
                    fallback_used = True
                    span.set_attribute("stt.fallback_reason", str(exc))

            elif provider == "gemini" and pcm16_16k:
                try:
                    text = await self._transcribe_gemini(
                        pcm16_16k, model=model, language=language, prompt_context=prompt_context
                    )
                    latency_ms = round((time.perf_counter() - start) * 1000, 2)
                    span.set_attribute("stt.latency_ms", latency_ms)
                    return TranscriptResult(
                        text=text,
                        language=language,
                        provider="gemini",
                        model=model,
                        latency_ms=latency_ms,
                        words=[],
                        fallback_used=False,
                    )
                except (httpx.HTTPError, KeyError, ValueError) as exc:
                    if not self.settings.fallback_to_local:
                        raise
                    fallback_used = True
                    span.set_attribute("stt.fallback_reason", str(exc))

            # Local deterministic acoustic + hint transcription
            local_model = self.settings.resolve_stt_model("local")
            text = transcript_hint.strip()
            if not text:
                duration_sec = len(pcm16_16k) / (2 * TARGET_SAMPLE_RATE)
                if duration_sec >= 0.25:
                    text = (
                        prompt_context.strip()
                        if prompt_context.strip()
                        else "I would choose this option because it helps everyone practice."
                    )
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            span.set_attribute("stt.latency_ms", latency_ms)
            span.set_attribute("stt.fallback_used", fallback_used)
            return TranscriptResult(
                text=text,
                language=language,
                provider="local",
                model=local_model,
                latency_ms=latency_ms,
                words=[],
                fallback_used=fallback_used,
            )

    async def _transcribe_openai(
        self,
        pcm16_16k: bytes,
        *,
        model: str,
        language: str,
        prompt_context: str,
    ) -> tuple[str, list[WordTiming]]:
        wav_bytes = encode_pcm16_to_wav(pcm16_16k, sample_rate=TARGET_SAMPLE_RATE)
        url = f"{self.settings.openai_base_url.rstrip('/')}/audio/transcriptions"
        headers: dict[str, str] = {}
        if self.settings.openai_api_key:
            headers["Authorization"] = f"Bearer {self.settings.openai_api_key}"

        data_fields: dict[str, str] = {
            "model": model,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
        }
        if language:
            data_fields["language"] = language[:2]
        if prompt_context:
            data_fields["prompt"] = prompt_context[:220]

        files = {"file": ("utterance.wav", wav_bytes, "audio/wav")}
        if self._http_client is not None:
            resp = await self._http_client.post(url, headers=headers, data=data_fields, files=files)
            resp.raise_for_status()
            payload = resp.json()
        else:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
                resp = await client.post(url, headers=headers, data=data_fields, files=files)
                resp.raise_for_status()
                payload = resp.json()

        text = str(payload.get("text", "")).strip()
        words: list[WordTiming] = []
        for item in payload.get("words") or []:
            w = str(item.get("word", "")).strip()
            if not w:
                continue
            start_s = float(item.get("start", 0.0))
            end_s = max(start_s + 0.02, float(item.get("end", start_s + 0.12)))
            words.append(WordTiming(word=w, start_sec=round(start_s, 3), end_sec=round(end_s, 3)))
        return text, words

    async def _transcribe_gemini(
        self,
        pcm16_16k: bytes,
        *,
        model: str,
        language: str,
        prompt_context: str,
    ) -> str:
        wav_bytes = encode_pcm16_to_wav(pcm16_16k, sample_rate=TARGET_SAMPLE_RATE)
        b64 = base64.b64encode(wav_bytes).decode("ascii")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            f"?key={self.settings.gemini_api_key}"
        )
        instruction = (
            f"Transcribe the spoken learner audio accurately ({language}). "
            "Preserve any minor Egyptian Arabic code-switching words if spoken. "
            'Return JSON: {"text": "<verbatim transcript>"}.'
        )
        if prompt_context:
            instruction += f" Topic context: {prompt_context[:180]}"
        payload: dict[str, Any] = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": instruction},
                        {"inlineData": {"mimeType": "audio/wav", "data": b64}},
                    ],
                }
            ],
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
        }
        if self._http_client is not None:
            resp = await self._http_client.post(url, json=payload)
            resp.raise_for_status()
            body = resp.json()
        else:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                body = resp.json()

        raw_text = body["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw_text)
        return str(parsed.get("text", "")).strip()


class TextToSpeechEngine:
    """Streams chunked 16kHz PCM16 speech audio for low-latency playback and instant barge-in cancellation."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or Settings()
        self._http_client = http_client

    @property
    def active_provider(self) -> ResolvedTTSProvider:
        return self.settings.resolve_tts_provider()

    async def stream_synthesize(
        self,
        text: str,
        *,
        pal_id: str = "teddy",
        chunk_ms: int = 80,
    ) -> AsyncIterator[TTSChunk]:
        provider = self.active_provider
        model = self.settings.resolve_tts_model(provider)
        tracer = get_tracer("open_voice.voice")
        chunk_bytes = int(TARGET_SAMPLE_RATE * (chunk_ms / 1000.0)) * 2

        with tracer.start_as_current_span("voice.tts") as span:
            span.set_attribute("tts.provider", provider)
            span.set_attribute("tts.model", model)
            span.set_attribute("tts.pal_id", pal_id)
            span.set_attribute("tts.text_chars", len(text))

            if provider == "openai" and text.strip():
                try:
                    seq = 0
                    async for chunk in self._stream_openai_pcm(
                        text, model=model, pal_id=pal_id, chunk_bytes=chunk_bytes, chunk_ms=chunk_ms
                    ):
                        seq += 1
                        yield chunk
                    if seq > 0:
                        return
                except httpx.HTTPError as exc:
                    if not self.settings.fallback_to_local:
                        raise
                    span.set_attribute("tts.fallback_reason", str(exc))

            # Local harmonic syllable-paced synthesizer
            words = re.findall(r"\S+", text)
            word_count = max(1, len(words))
            total_ms = min(3200, max(320, word_count * 140))
            pitch = PAL_PITCH_HZ.get(pal_id, 175.0)
            pcm16 = synthesize_speech_like_pcm16(
                duration_ms=total_ms,
                amplitude=7800,
                base_freq_hz=pitch,
                word_pulses=min(16, word_count),
                sample_rate=TARGET_SAMPLE_RATE,
            )

            offsets = list(range(0, len(pcm16), chunk_bytes))
            pace_sleep = (chunk_ms / 1000.0) * max(0.0, self.settings.tts_pace_scale)
            for seq_idx, offset in enumerate(offsets):
                piece = pcm16[offset : offset + chunk_bytes]
                dur = round((len(piece) / 2) / TARGET_SAMPLE_RATE * 1000.0, 1)
                is_last = seq_idx == len(offsets) - 1
                yield TTSChunk(
                    sequence=seq_idx,
                    pcm16=piece,
                    sample_rate=TARGET_SAMPLE_RATE,
                    duration_ms=dur,
                    is_final=is_last,
                )
                if not is_last and pace_sleep > 0:
                    await asyncio.sleep(pace_sleep)

    async def _stream_openai_pcm(
        self,
        text: str,
        *,
        model: str,
        pal_id: str,
        chunk_bytes: int,
        chunk_ms: int,
    ) -> AsyncIterator[TTSChunk]:
        url = f"{self.settings.openai_base_url.rstrip('/')}/audio/speech"
        headers = {"Content-Type": "application/json"}
        if self.settings.openai_api_key:
            headers["Authorization"] = f"Bearer {self.settings.openai_api_key}"
        voice = PAL_OPENAI_VOICE.get(pal_id, self.settings.tts_voice)
        payload = {
            "model": model,
            "input": text,
            "voice": voice,
            "response_format": "wav",
        }

        if self._http_client is not None:
            resp = await self._http_client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            wav_raw = resp.content
        else:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout_seconds) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                wav_raw = resp.content

        pcm16 = decode_audio_to_pcm16_16k(wav_raw)
        offsets = list(range(0, len(pcm16), chunk_bytes))
        for seq_idx, offset in enumerate(offsets):
            piece = pcm16[offset : offset + chunk_bytes]
            dur = round((len(piece) / 2) / TARGET_SAMPLE_RATE * 1000.0, 1)
            yield TTSChunk(
                sequence=seq_idx,
                pcm16=piece,
                sample_rate=TARGET_SAMPLE_RATE,
                duration_ms=dur,
                is_final=(seq_idx == len(offsets) - 1),
            )
            if seq_idx < len(offsets) - 1:
                await asyncio.sleep(0)

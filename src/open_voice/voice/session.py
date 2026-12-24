"""Full-duplex realtime voice session controller with VAD endpointing and barge-in cancellation."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from open_voice.agents.graph import TutorService
from open_voice.config import Settings
from open_voice.curriculum.loader import CurriculumRegistry
from open_voice.llm.schemas import DetectedError
from open_voice.memory.store import MemoryStore
from open_voice.observability.telemetry import get_tracer

from .pronunciation import PronunciationScorer
from .providers import SpeechToTextEngine, TextToSpeechEngine
from .vad import TARGET_SAMPLE_RATE, StreamingVAD, decode_audio_to_pcm16_16k

SendEventCallback = Callable[[dict[str, Any]], Awaitable[None]]


class VoiceSessionController:
    """Coordinates streaming VAD, STT, LangGraph multi-agent turn, Milo pronunciation, and interruptible TTS."""

    def __init__(
        self,
        *,
        session_id: str,
        settings: Settings,
        curriculum: CurriculumRegistry,
        tutor_service: TutorService,
        memory_store: MemoryStore,
        stt_engine: SpeechToTextEngine,
        tts_engine: TextToSpeechEngine,
        pronunciation_scorer: PronunciationScorer,
        send_event: SendEventCallback,
    ) -> None:
        self.session_id = session_id
        self.settings = settings
        self.curriculum = curriculum
        self.tutor = tutor_service
        self.memory = memory_store
        self.stt = stt_engine
        self.tts = tts_engine
        self.pronunciation = pronunciation_scorer
        self._send_raw = send_event
        self._send_lock = asyncio.Lock()

        self.learner_id: str = "anon"
        self.mode: Literal["conversation", "lesson"] = "conversation"
        self.item_id: str = "opinion"
        self.locale: Literal["en", "ar-EG"] = "en"

        self.vad = StreamingVAD(
            sample_rate=TARGET_SAMPLE_RATE,
            frame_ms=20,
            min_speech_ms=settings.vad_min_speech_ms,
            barge_in_ms=settings.vad_barge_in_ms,
            silence_timeout_ms=settings.vad_silence_timeout_ms,
        )

        self._transcript_hint: str = ""
        self._speech_frame_counter: int = 0
        self._generation: int = 0
        self._closed: bool = False
        self._turn_task: asyncio.Task[None] | None = None
        self._tts_task: asyncio.Task[None] | None = None

    async def _emit(self, payload: dict[str, Any]) -> None:
        if self._closed:
            return
        async with self._send_lock:
            if not self._closed:
                await self._send_raw(payload)

    def _resolve_pal_id(self) -> str:
        if self.mode == "lesson":
            lesson = self.curriculum.get_lesson(self.item_id)
            return lesson.pal_id if lesson else "sprout"
        scenario = self.curriculum.get_scenario(self.item_id)
        return scenario.pal_id if scenario else "teddy"

    def _resolve_target_stress_words(self) -> list[str] | None:
        if self.mode == "lesson":
            lesson = self.curriculum.get_lesson(self.item_id)
            if lesson and lesson.id == "stress":
                return ["Saturday"]
            if lesson and lesson.id == "present":
                return ["First", "Next", "Finally"]
        return None

    async def configure(
        self,
        *,
        learner_id: str | None = None,
        mode: Literal["conversation", "lesson"] | None = None,
        item_id: str | None = None,
        locale: Literal["en", "ar-EG"] | None = None,
    ) -> None:
        if learner_id:
            self.learner_id = learner_id
        if mode in ("conversation", "lesson"):
            self.mode = mode
        if item_id:
            self.item_id = item_id
        if locale in ("en", "ar-EG"):
            self.locale = locale

        await self._emit(
            {
                "type": "session.ready",
                "session_id": self.session_id,
                "learner_id": self.learner_id,
                "mode": self.mode,
                "item_id": self.item_id,
                "locale": self.locale,
                "pal_id": self._resolve_pal_id(),
                "sample_rate": TARGET_SAMPLE_RATE,
                "frame_ms": 20,
                "stt_provider": self.stt.active_provider,
                "tts_provider": self.tts.active_provider,
            }
        )

    def add_transcript_hint(self, text: str) -> None:
        cleaned = text.strip()
        if cleaned:
            self._transcript_hint = cleaned

    async def trigger_barge_in(self, reason: str = "client_signal") -> None:
        """Cancel active TTS/agent generation immediately when the learner interrupts."""
        self._generation += 1
        current_gen = self._generation
        self.vad.set_assistant_speaking(False)

        cancelled_tts = False
        if self._tts_task is not None and not self._tts_task.done():
            self._tts_task.cancel()
            cancelled_tts = True
        if self._turn_task is not None and not self._turn_task.done():
            self._turn_task.cancel()

        await self._emit(
            {
                "type": "barge_in_ack",
                "reason": reason,
                "cancelled_tts": cancelled_tts,
                "generation": current_gen,
                "pal_expression": "listening",
            }
        )

    async def ingest_audio_bytes(
        self, audio_bytes: bytes, *, input_sample_rate: int = TARGET_SAMPLE_RATE
    ) -> None:
        """Process incoming raw PCM16 or WAV audio chunk through StreamingVAD."""
        pcm16 = decode_audio_to_pcm16_16k(audio_bytes, input_sample_rate=input_sample_rate)
        events = self.vad.process_chunk(pcm16)
        for ev in events:
            if ev.kind == "barge_in":
                await self.trigger_barge_in(reason="vad_voice_activity")
            elif ev.kind == "speech_start":
                self._speech_frame_counter = 0
                await self._emit(
                    {
                        "type": "vad.state",
                        "state": "speech_start",
                        "rms_dbfs": ev.rms_dbfs,
                        "noise_floor_dbfs": ev.noise_floor_dbfs,
                    }
                )
                await self._emit(
                    {"type": "expression_change", "pal_expression": "listening"}
                )
            elif ev.kind == "speech_frame":
                self._speech_frame_counter += 1
                if self._speech_frame_counter % 5 == 0:
                    await self._emit(
                        {
                            "type": "vad.level",
                            "rms_dbfs": ev.rms_dbfs,
                            "speech_duration_ms": ev.speech_duration_ms,
                        }
                    )
            elif ev.kind == "endpoint_detected":
                await self._launch_turn(ev.utterance_pcm16, ev.speech_duration_ms)

    async def commit_audio(self) -> None:
        """Force-endpoint buffered audio (e.g. push-to-talk release or explicit stop)."""
        flushed = self.vad.flush()
        if flushed is not None and flushed.utterance_pcm16:
            await self._launch_turn(flushed.utterance_pcm16, flushed.speech_duration_ms)
        elif self._transcript_hint:
            # Client submitted a speech transcript hint even with minimal buffered PCM
            await self._launch_turn(b"", 0.0)

    async def _launch_turn(self, utterance_pcm16: bytes, speech_duration_ms: float) -> None:
        hint = self._transcript_hint
        self._transcript_hint = ""
        self._generation += 1
        gen = self._generation

        if self._tts_task is not None and not self._tts_task.done():
            self._tts_task.cancel()
        if self._turn_task is not None and not self._turn_task.done():
            self._turn_task.cancel()

        await self._emit(
            {
                "type": "vad.state",
                "state": "endpoint_detected",
                "speech_duration_ms": speech_duration_ms,
            }
        )
        self._turn_task = asyncio.create_task(
            self._execute_voice_turn(utterance_pcm16=utterance_pcm16, hint=hint, generation=gen)
        )

    async def _execute_voice_turn(
        self, *, utterance_pcm16: bytes, hint: str, generation: int
    ) -> None:
        tracer = get_tracer("open_voice.voice")
        endpoint_ts = time.perf_counter()

        try:
            with tracer.start_as_current_span("voice.turn") as span:
                span.set_attribute("voice.session_id", self.session_id)
                span.set_attribute("voice.mode", self.mode)
                span.set_attribute("voice.item_id", self.item_id)

                await self._emit({"type": "expression_change", "pal_expression": "thinking"})

                # 1. Speech-to-Text
                stt_res = await self.stt.transcribe(
                    utterance_pcm16,
                    transcript_hint=hint,
                    language="en",
                )
                if generation != self._generation:
                    return

                await self._emit(
                    {
                        "type": "stt.transcript",
                        "text": stt_res.text,
                        "provider": stt_res.provider,
                        "model": stt_res.model,
                        "latency_ms": stt_res.latency_ms,
                    }
                )

                if not stt_res.text.strip():
                    await self._emit({"type": "expression_change", "pal_expression": "idle"})
                    return

                # 2. Run Milo's acoustic pronunciation analysis alongside the LangGraph turn
                target_words = self._resolve_target_stress_words()
                pron_report = None
                if utterance_pcm16:
                    pron_report = self.pronunciation.evaluate(
                        audio_bytes=utterance_pcm16,
                        transcript=stt_res.text,
                        target_stress_words=target_words,
                        word_timings=stt_res.words or None,
                    )

                final_payload: dict[str, Any] | None = None
                async for event_name, data in self.tutor.stream_turn(
                    session_id=self.session_id,
                    learner_id=self.learner_id,
                    mode=self.mode,
                    item_id=self.item_id,
                    user_input=stt_res.text,
                    locale=self.locale,
                ):
                    if generation != self._generation:
                        return
                    if event_name == "complete":
                        final_payload = data
                    else:
                        await self._emit(
                            {"type": "agent.event", "event": event_name, "data": data}
                        )

                if final_payload is None or generation != self._generation:
                    return

                if pron_report is not None:
                    # Feed acoustic / L1 phonology findings into the 3-tier Semantic Error Graph
                    phon_errors: list[DetectedError] = [
                        DetectedError(
                            category=d.category,
                            span=d.word,
                            correction=f"{d.word} ({d.target_sound})",
                            explanation=d.tip_en,
                            is_l1_arabic_transfer=d.is_l1_arabic_transfer,
                            severity="low",
                        )
                        for d in pron_report.phoneme_drills
                    ]
                    if pron_report.missed_stress_targets and pron_report.stress_accuracy_score < 0.68:
                        missed = ", ".join(pron_report.missed_stress_targets[:2])
                        phon_errors.append(
                            DetectedError(
                                category="prosody_flat_stress",
                                span=missed,
                                correction=f"Stress: {missed.upper()}",
                                explanation="Key focus word lacked vocal stress prominence.",
                                is_l1_arabic_transfer=False,
                                severity="low",
                            )
                        )
                    if phon_errors:
                        await self.memory.upsert_error_patterns(
                            self.learner_id,
                            phon_errors,
                            overall_score=pron_report.overall_score,
                        )
                    await self._emit(
                        {
                            "type": "pronunciation.score",
                            "report": pron_report.model_dump(),
                        }
                    )

                await self._emit({"type": "agent.complete", "turn": final_payload})
                await self._emit(
                    {
                        "type": "expression_change",
                        "pal_expression": final_payload.get("pal_expression", "hint"),
                    }
                )

                # 3. Stream TTS reply chunks (interruptible via barge-in)
                reply_text = str(final_payload.get("reply", "")).strip()
                pal_id = str(final_payload.get("pal_id", self._resolve_pal_id()))
                if not reply_text or generation != self._generation:
                    return

                self._tts_task = asyncio.create_task(
                    self._stream_tts_reply(
                        reply_text=reply_text,
                        pal_id=pal_id,
                        endpoint_ts=endpoint_ts,
                        generation=generation,
                    )
                )
                await self._tts_task
        except asyncio.CancelledError:
            self.vad.set_assistant_speaking(False)
            raise

    async def _stream_tts_reply(
        self,
        *,
        reply_text: str,
        pal_id: str,
        endpoint_ts: float,
        generation: int,
    ) -> None:
        self.vad.set_assistant_speaking(True)
        first_chunk_ms: float | None = None
        chunk_count = 0
        try:
            async for chunk in self.tts.stream_synthesize(reply_text, pal_id=pal_id):
                if generation != self._generation:
                    return
                if first_chunk_ms is None:
                    first_chunk_ms = round((time.perf_counter() - endpoint_ts) * 1000, 2)
                chunk_count += 1
                await self._emit(
                    {
                        "type": "tts.chunk",
                        "sequence": chunk.sequence,
                        "audio_b64": base64.b64encode(chunk.pcm16).decode("ascii"),
                        "sample_rate": chunk.sample_rate,
                        "duration_ms": chunk.duration_ms,
                        "is_final": chunk.is_final,
                        "voice_turnaround_ms": first_chunk_ms,
                    }
                )
            if generation == self._generation:
                await self._emit(
                    {
                        "type": "tts.done",
                        "total_chunks": chunk_count,
                        "voice_turnaround_ms": first_chunk_ms or 0.0,
                    }
                )
        finally:
            self.vad.set_assistant_speaking(False)

    async def wait_for_active_turn(self) -> None:
        """Await any in-flight turn/TTS tasks (useful in tests and clean teardown)."""
        if self._turn_task is not None and not self._turn_task.done():
            with contextlib.suppress(asyncio.CancelledError):
                await self._turn_task
        if self._tts_task is not None and not self._tts_task.done():
            with contextlib.suppress(asyncio.CancelledError):
                await self._tts_task

    async def close(self) -> None:
        self._closed = True
        self.vad.set_assistant_speaking(False)
        for task in (self._tts_task, self._turn_task):
            if task is not None and not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

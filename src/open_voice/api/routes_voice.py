"""Realtime full-duplex WebSocket voice session and pronunciation scoring endpoints."""

from __future__ import annotations

import base64
import binascii
import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect

from open_voice.config import Settings
from open_voice.curriculum.loader import CurriculumRegistry
from open_voice.llm.schemas import DetectedError
from open_voice.memory.store import MemoryStore
from open_voice.voice import (
    TARGET_SAMPLE_RATE,
    PronunciationScorer,
    SpeechToTextEngine,
    VoiceSessionController,
    decode_audio_to_pcm16_16k,
)

from .schemas import PronunciationEvaluateRequest

router = APIRouter(prefix="/api/v1/voice", tags=["voice"])


@router.get("/capabilities")
async def get_voice_capabilities(request: Request) -> dict:
    cfg: Settings = request.app.state.settings
    stt_prov = cfg.resolve_stt_provider()
    tts_prov = cfg.resolve_tts_provider()
    return {
        "sample_rate": TARGET_SAMPLE_RATE,
        "frame_ms": 20,
        "stt_provider": stt_prov,
        "stt_model": cfg.resolve_stt_model(stt_prov),
        "tts_provider": tts_prov,
        "tts_model": cfg.resolve_tts_model(tts_prov),
        "vad_barge_in_ms": cfg.vad_barge_in_ms,
        "vad_silence_timeout_ms": cfg.vad_silence_timeout_ms,
        "vad_min_speech_ms": cfg.vad_min_speech_ms,
    }


@router.post("/pronunciation/evaluate")
async def evaluate_pronunciation(body: PronunciationEvaluateRequest, request: Request) -> dict:
    try:
        raw_audio = base64.b64decode(body.audio_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 audio payload: {exc}") from exc

    try:
        pcm16 = decode_audio_to_pcm16_16k(raw_audio, input_sample_rate=body.input_sample_rate)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    stt: SpeechToTextEngine = request.app.state.stt_engine
    scorer: PronunciationScorer = request.app.state.pronunciation_scorer
    memory: MemoryStore = request.app.state.memory_store
    curriculum: CurriculumRegistry = request.app.state.curriculum

    prompt_context = ""
    targets = list(body.target_stress_words)
    if body.lesson_id:
        lesson = curriculum.get_lesson(body.lesson_id)
        if lesson is not None:
            prompt_context = lesson.model
            if not targets and lesson.id == "stress":
                targets = ["Saturday"]
            elif not targets and lesson.id == "present":
                targets = ["First", "Next", "Finally"]

    word_timings = None
    transcript = body.transcript.strip()
    stt_provider = stt.active_provider
    if not transcript:
        stt_res = await stt.transcribe(
            pcm16,
            language="en",
            prompt_context=prompt_context,
        )
        transcript = stt_res.text
        stt_provider = stt_res.provider
        word_timings = stt_res.words or None

    report = scorer.evaluate(
        audio_bytes=pcm16,
        transcript=transcript,
        target_stress_words=targets or None,
        word_timings=word_timings,
    )

    # Record phonological L1->L2 transfer observations into the learner's Semantic Error Graph
    phon_errors = [
        DetectedError(
            category=d.category,
            span=d.word,
            correction=f"{d.word} ({d.target_sound})",
            explanation=d.tip_en,
            is_l1_arabic_transfer=d.is_l1_arabic_transfer,
            severity="low",
        )
        for d in report.phoneme_drills
    ]
    if report.missed_stress_targets and report.stress_accuracy_score < 0.68:
        missed = ", ".join(report.missed_stress_targets[:2])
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
        await memory.upsert_error_patterns(
            body.learner_id,
            phon_errors,
            overall_score=report.overall_score,
        )

    return {
        "learner_id": body.learner_id,
        "transcript": transcript,
        "stt_provider": stt_provider,
        "report": report.model_dump(),
    }


@router.websocket("/ws/{session_id}")
async def voice_session_websocket(
    websocket: WebSocket,
    session_id: str,
    learner_id: str = "anon",
    mode: Literal["conversation", "lesson"] = "conversation",
    item_id: str = "opinion",
    locale: Literal["en", "ar-EG"] = "en",
) -> None:
    await websocket.accept()
    app = websocket.app
    controller = VoiceSessionController(
        session_id=session_id,
        settings=app.state.settings,
        curriculum=app.state.curriculum,
        tutor_service=app.state.tutor_service,
        memory_store=app.state.memory_store,
        stt_engine=app.state.stt_engine,
        tts_engine=app.state.tts_engine,
        pronunciation_scorer=app.state.pronunciation_scorer,
        send_event=websocket.send_json,
    )
    await controller.configure(
        learner_id=learner_id,
        mode=mode,
        item_id=item_id,
        locale=locale,
    )

    try:
        while True:
            message = await websocket.receive()
            msg_type = message.get("type")
            if msg_type == "websocket.disconnect":
                break

            raw_bytes = message.get("bytes")
            if raw_bytes is not None:
                await controller.ingest_audio_bytes(raw_bytes)
                continue

            raw_text = message.get("text")
            if not raw_text:
                continue

            try:
                frame = json.loads(raw_text)
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "detail": "Invalid JSON control frame"})
                continue

            frame_type = frame.get("type")
            if frame_type == "session.config":
                await controller.configure(
                    learner_id=frame.get("learner_id"),
                    mode=frame.get("mode"),
                    item_id=frame.get("item_id"),
                    locale=frame.get("locale"),
                )
            elif frame_type == "audio.chunk":
                b64 = frame.get("audio_b64", "")
                sr = int(frame.get("sample_rate", TARGET_SAMPLE_RATE))
                if b64:
                    audio_bytes = base64.b64decode(b64)
                    await controller.ingest_audio_bytes(audio_bytes, input_sample_rate=sr)
            elif frame_type == "speech.hint":
                controller.add_transcript_hint(str(frame.get("text", "")))
            elif frame_type == "audio.commit":
                await controller.commit_audio()
            elif frame_type == "barge_in":
                await controller.trigger_barge_in(reason="client_barge_in")
            elif frame_type == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        await controller.close()

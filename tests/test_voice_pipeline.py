"""Tests for StreamingVAD, WAV/PCM16 codecs, STT/TTS providers, Milo pronunciation scorer, and live barge-in."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from open_voice.agents import TutorService
from open_voice.config import Settings
from open_voice.curriculum import get_curriculum
from open_voice.llm import LLMRouter
from open_voice.memory import MemoryStore
from open_voice.observability import TelemetryLedger
from open_voice.voice import (
    PronunciationScorer,
    SpeechToTextEngine,
    StreamingVAD,
    TextToSpeechEngine,
    VoiceSessionController,
    decode_audio_to_pcm16_16k,
    encode_pcm16_to_wav,
    synthesize_speech_like_pcm16,
)


def test_wav_roundtrip_and_48khz_stereo_resampling() -> None:
    pcm_16k = synthesize_speech_like_pcm16(duration_ms=200, sample_rate=16000)
    wav_16k = encode_pcm16_to_wav(pcm_16k, sample_rate=16000)
    decoded = decode_audio_to_pcm16_16k(wav_16k)
    assert decoded == pcm_16k

    # 48kHz WAV resamples cleanly down to 16kHz (~1/3 byte length)
    pcm_48k = synthesize_speech_like_pcm16(duration_ms=300, sample_rate=48000)
    wav_48k = encode_pcm16_to_wav(pcm_48k, sample_rate=48000)
    downsampled = decode_audio_to_pcm16_16k(wav_48k)
    expected_bytes = int(16000 * 0.3) * 2
    assert abs(len(downsampled) - expected_bytes) <= 4


def test_streaming_vad_detects_speech_onset_endpoint_and_barge_in() -> None:
    vad = StreamingVAD(
        sample_rate=16000,
        frame_ms=20,
        min_speech_ms=80,
        barge_in_ms=100,
        silence_timeout_ms=200,
    )
    silence_100ms = b"\x00\x00" * 1600
    speech_300ms = synthesize_speech_like_pcm16(duration_ms=300, amplitude=11000)
    trailing_silence_260ms = b"\x00\x00" * int(16000 * 0.26)

    ev_s = vad.process_chunk(silence_100ms)
    assert all(e.kind == "silence" for e in ev_s)

    ev_sp = vad.process_chunk(speech_300ms)
    kinds = [e.kind for e in ev_sp]
    assert "speech_start" in kinds
    assert vad.in_speech is True

    ev_end = vad.process_chunk(trailing_silence_260ms)
    endpoints = [e for e in ev_end if e.kind == "endpoint_detected"]
    assert len(endpoints) == 1
    assert len(endpoints[0].utterance_pcm16) > len(speech_300ms)
    assert vad.in_speech is False

    # Now simulate assistant TTS playing while user barges in
    vad.set_assistant_speaking(True)
    barge_events = vad.process_chunk(speech_300ms)
    assert any(e.kind == "barge_in" for e in barge_events)


def test_milo_pronunciation_scorer_detects_stressed_contrast_word_and_l1_drills() -> None:
    scorer = PronunciationScorer()
    # 7-word utterance with strong emphasis on pulse 4 ("Saturday")
    transcript = "I think we can meet Saturday next"
    lead_silence = b"\x00\x00" * 1600
    speech = synthesize_speech_like_pcm16(
        duration_ms=2100,
        amplitude=9000,
        word_pulses=7,
        emphasized_pulse=5,
    )
    tail_silence = b"\x00\x00" * 1600
    report = scorer.evaluate(
        audio_bytes=lead_silence + speech + tail_silence,
        transcript=transcript,
        target_stress_words=["Saturday"],
    )
    assert report.overall_score >= 0.65
    assert "Saturday" in report.stressed_target_hits
    assert report.pacing_verdict == "optimal"
    assert report.snr_db > 10.0
    drill_cats = {d.category for d in report.phoneme_drills}
    assert "l1_phonology_th" in drill_cats
    assert "l1_phonology_clusters" in drill_cats
    assert report.milo_coaching_masri


async def test_openai_stt_verbose_json_word_timestamps_and_fallback() -> None:
    def ok_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "text": "I recommend the workshop because pairs practice together.",
                "words": [
                    {"word": "I", "start": 0.0, "end": 0.12},
                    {"word": "recommend", "start": 0.12, "end": 0.55},
                    {"word": "the", "start": 0.55, "end": 0.68},
                    {"word": "workshop", "start": 0.68, "end": 1.15},
                ],
            },
        )

    pcm = synthesize_speech_like_pcm16(duration_ms=800)
    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as client:
        stt = SpeechToTextEngine(
            Settings(stt_provider="openai", openai_api_key="test-key"),
            http_client=client,
        )
        res = await stt.transcribe(pcm, language="en")
    assert res.provider == "openai"
    assert "workshop" in res.text
    assert len(res.words) == 4
    assert res.words[1].word == "recommend"
    assert res.words[1].end_sec == pytest.approx(0.55)


async def test_duplex_voice_session_streams_turn_and_cancels_tts_on_barge_in() -> None:
    # Slow down local TTS pacing slightly so we can deterministically barge in mid-stream
    settings = Settings(
        llm_provider="local",
        stt_provider="local",
        tts_provider="local",
        tts_pace_scale=0.35,
        vad_barge_in_ms=80,
        vad_min_speech_ms=60,
        vad_silence_timeout_ms=220,
    )
    curriculum = get_curriculum()
    router = LLMRouter(settings)
    memory = MemoryStore(":memory:")
    await memory.init()
    ledger = TelemetryLedger(":memory:")
    await ledger.init(conn=memory.connection)
    tutor = TutorService(
        curriculum=curriculum,
        router=router,
        memory=memory,
        telemetry_ledger=ledger,
    )

    emitted: list[dict] = []
    first_tts_chunk_seen = asyncio.Event()

    async def capture_event(ev: dict) -> None:
        emitted.append(ev)
        if ev.get("type") == "tts.chunk":
            first_tts_chunk_seen.set()

    controller = VoiceSessionController(
        session_id="voice-sess-1",
        settings=settings,
        curriculum=curriculum,
        tutor_service=tutor,
        memory_store=memory,
        stt_engine=SpeechToTextEngine(settings),
        tts_engine=TextToSpeechEngine(settings),
        pronunciation_scorer=PronunciationScorer(),
        send_event=capture_event,
    )

    try:
        await controller.configure(
            learner_id="youssef",
            mode="conversation",
            item_id="opinion",
            locale="ar-EG",
        )
        controller.add_transcript_hint(
            "I think we should pick the workshop because beginners practice together."
        )
        speech = synthesize_speech_like_pcm16(duration_ms=700, amplitude=10500)
        await controller.ingest_audio_bytes(speech)
        await controller.commit_audio()

        # Wait until the first TTS audio chunk arrives, then immediately barge in with speech!
        await asyncio.wait_for(first_tts_chunk_seen.wait(), timeout=3.0)
        barge_speech = synthesize_speech_like_pcm16(duration_ms=220, amplitude=13000)
        await controller.ingest_audio_bytes(barge_speech)
        await controller.wait_for_active_turn()

        event_types = [e["type"] for e in emitted]
        assert "session.ready" in event_types
        assert "stt.transcript" in event_types
        assert "pronunciation.score" in event_types
        assert "agent.complete" in event_types
        assert "tts.chunk" in event_types
        assert "barge_in_ack" in event_types
        # Because we barged in mid-TTS, tts.done for the interrupted turn should NOT have fired after barge_in_ack
        barge_idx = next(i for i, e in enumerate(emitted) if e["type"] == "barge_in_ack")
        assert emitted[barge_idx]["cancelled_tts"] is True
        assert not any(e["type"] == "tts.done" for e in emitted[barge_idx:])

        # Check that L1 phonology patterns detected by Milo were stored in learner memory
        patterns = await memory.get_top_error_patterns("youssef")
        assert any(p.category.startswith("l1_phonology_") for p in patterns)
    finally:
        await controller.close()
        await ledger.close()
        await memory.close()

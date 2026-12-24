"""End-to-end FastAPI tests for voice capabilities, pronunciation evaluation, and full-duplex WebSocket voice session."""

from __future__ import annotations

import base64
from pathlib import Path

from fastapi.testclient import TestClient

from open_voice.api import create_app
from open_voice.config import Settings
from open_voice.voice import encode_pcm16_to_wav, synthesize_speech_like_pcm16


def _make_voice_settings() -> Settings:
    return Settings(
        llm_provider="local",
        stt_provider="local",
        tts_provider="local",
        tts_pace_scale=0.0,
        vad_min_speech_ms=60,
        vad_silence_timeout_ms=180,
        vad_barge_in_ms=80,
        db_path=Path(":memory:"),
        checkpoint_path=Path(":memory:"),
        dist_dir=Path("dist"),
    )


def test_voice_capabilities_and_pronunciation_endpoint() -> None:
    app = create_app(_make_voice_settings())
    with TestClient(app) as client:
        caps = client.get("/api/v1/voice/capabilities")
        assert caps.status_code == 200
        assert caps.json()["sample_rate"] == 16000
        assert caps.json()["stt_provider"] == "local"

        pcm = synthesize_speech_like_pcm16(
            duration_ms=1800,
            amplitude=9200,
            word_pulses=6,
            emphasized_pulse=4,
        )
        wav_b64 = base64.b64encode(encode_pcm16_to_wav(pcm)).decode("ascii")
        resp = client.post(
            "/api/v1/voice/pronunciation/evaluate",
            json={
                "learner_id": "mariam",
                "audio_b64": wav_b64,
                "transcript": "Can we meet on Saturday instead of Friday?",
                "lesson_id": "stress",
                "locale": "ar-EG",
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "Saturday" in body["report"]["target_stress_words"]
        assert body["report"]["overall_score"] >= 0.6
        assert body["report"]["milo_coaching_masri"]


def test_websocket_duplex_voice_turn_and_explicit_barge_in() -> None:
    app = create_app(_make_voice_settings())
    with TestClient(app) as client:
        with client.websocket_connect(
            "/api/v1/voice/ws/ws-session-1?learner_id=mariam&mode=conversation&item_id=team&locale=ar-EG"
        ) as ws:
            ready = ws.receive_json()
            assert ready["type"] == "session.ready"
            assert ready["pal_id"] == "sunny"

            # Send ping/pong check
            ws.send_json({"type": "ping"})
            assert ws.receive_json()["type"] == "pong"

            # Stream speech hint + binary 16kHz PCM frames + trailing silence to trigger automatic VAD endpoint!
            ws.send_json(
                {
                    "type": "speech.hint",
                    "text": "I recommend we demo the tested features on Friday because reliability matters.",
                }
            )
            speech_pcm = synthesize_speech_like_pcm16(duration_ms=480, amplitude=10500)
            silence_pcm = b"\x00\x00" * int(16000 * 0.24)
            ws.send_bytes(speech_pcm)
            ws.send_bytes(silence_pcm)

            seen_types: list[str] = []
            for _ in range(120):
                msg = ws.receive_json()
                seen_types.append(msg["type"])
                if msg["type"] == "tts.done":
                    break

            assert "vad.state" in seen_types
            assert "stt.transcript" in seen_types
            assert "pronunciation.score" in seen_types
            assert "agent.complete" in seen_types
            assert "tts.chunk" in seen_types
            assert "tts.done" in seen_types

            # Explicit barge-in control frame acknowledgement
            ws.send_json({"type": "barge_in"})
            ack = ws.receive_json()
            assert ack["type"] == "barge_in_ack"
            assert ack["pal_expression"] == "listening"

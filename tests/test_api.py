"""End-to-end API tests covering health, curriculum, tutor sessions, SSE streaming, memory, telemetry, and static dist/."""

from pathlib import Path

from fastapi.testclient import TestClient

from open_voice.api import create_app
from open_voice.config import Settings


def _make_settings() -> Settings:
    return Settings(
        llm_provider="local",
        db_path=Path(":memory:"),
        checkpoint_path=Path(":memory:"),
        dist_dir=Path("dist"),
    )


def test_health_curriculum_and_static_serving() -> None:
    app = create_app(_make_settings())
    with TestClient(app) as client:
        h = client.get("/api/v1/health")
        assert h.status_code == 200
        body = h.json()
        assert body["status"] == "ok"
        assert body["provider"] == "local"
        assert body["lessons_count"] == 44
        assert body["pals_count"] == 9

        c = client.get("/api/v1/curriculum")
        assert c.status_code == 200
        assert c.json()["scenarios_count"] == 3

        index = client.get("/")
        assert index.status_code == 200
        assert "Open Voice" in index.text
        assert "agent-client.js" in index.text

        conv = client.get("/conversation.html")
        assert conv.status_code == 200
        assert "agent-client.js" in conv.text


def test_session_turn_stream_lesson_eval_memory_and_telemetry() -> None:
    app = create_app(_make_settings())
    with TestClient(app) as client:
        # 1. Start session
        s = client.post(
            "/api/v1/tutor/sessions",
            json={"learner_id": "sara", "mode": "conversation", "item_id": "team", "locale": "ar-EG"},
        )
        assert s.status_code == 200
        session_id = s.json()["session_id"]

        # 2. Run sync turn with L1 preposition transfer
        t = client.post(
            f"/api/v1/tutor/sessions/{session_id}/turn",
            json={
                "learner_id": "sara",
                "mode": "conversation",
                "item_id": "team",
                "user_input": "Our release depends from the export bug, so I recommend we test it first.",
                "locale": "ar-EG",
            },
        )
        assert t.status_code == 200
        turn = t.json()
        assert turn["turn_number"] == 1
        assert turn["bilingual_scaffold"]["needed"] is True
        assert any(e["category"] == "l1_preposition_transfer" for e in turn["diagnostics"]["grammar"]["errors"])

        # 3. Stream turn via SSE
        with client.stream(
            "POST",
            f"/api/v1/tutor/sessions/{session_id}/turn/stream",
            json={
                "learner_id": "sara",
                "mode": "conversation",
                "item_id": "team",
                "user_input": "For example, I can show the tested flow on Friday and share a recorded backup for the client.",
                "locale": "en",
            },
        ) as resp:
            assert resp.status_code == 200
            raw = resp.read().decode("utf-8")
        assert "event: node_update" in raw
        assert "event: diagnostic" in raw
        assert "event: complete" in raw

        # 4. Lesson evaluation
        ev = client.post(
            "/api/v1/tutor/lessons/intro/evaluate",
            json={
                "learner_id": "sara",
                "user_input": "Hi, I am Sara. I am from Alexandria and I like reading.",
                "locale": "en",
            },
        )
        assert ev.status_code == 200
        assert ev.json()["overall_score"] >= 0.7

        # 5. Synthesize targeted review based on semantic error graph
        syn = client.post(
            "/api/v1/tutor/review/synthesize",
            json={"learner_id": "sara", "locale": "ar-EG"},
        )
        assert syn.status_code == 200
        assert syn.json()["lesson"]["target_error_categories"]
        assert "l1_preposition_transfer" in syn.json()["lesson"]["target_error_categories"]

        # 6. Profile & hybrid memory search
        prof = client.get("/api/v1/learners/sara/profile")
        assert prof.status_code == 200
        assert len(prof.json()["top_error_patterns"]) >= 1
        assert len(prof.json()["recent_episodes"]) == 3

        search = client.get("/api/v1/learners/sara/search", params={"q": "export bug Friday", "top_k": 2})
        assert search.status_code == 200
        assert len(search.json()["results"]) >= 1

        # 7. Telemetry summary
        tel = client.get("/api/v1/telemetry/summary")
        assert tel.status_code == 200
        assert tel.json()["total_runs"] == 3
        assert "fast" in tel.json()["by_tier"]
        assert "reasoning" in tel.json()["by_tier"]


def test_unknown_lesson_returns_404() -> None:
    app = create_app(_make_settings())
    with TestClient(app) as client:
        r = client.post(
            "/api/v1/tutor/lessons/does-not-exist/evaluate",
            json={"learner_id": "sara", "user_input": "Hello world"},
        )
        assert r.status_code == 404

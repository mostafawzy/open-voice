"""Tests for 3-tier learner memory store: episodic RRF search, error graph, and SM-2."""

from open_voice.llm.schemas import DetectedError
from open_voice.memory import MemoryStore, compute_sm2


async def test_learner_profile_and_hybrid_rrf_search() -> None:
    store = MemoryStore(":memory:")
    await store.init()
    try:
        profile = await store.get_or_create_learner("alice", preferred_locale="ar-EG")
        assert profile.learner_id == "alice"
        assert profile.preferred_locale == "ar-EG"

        await store.record_episode(
            learner_id="alice",
            session_id="s1",
            lesson_or_scenario_id="cafe",
            mode="lesson",
            turn_index=1,
            user_text="Could I have regular milk instead of oat milk please?",
            agent_reply="Sure! Coming right up.",
            pal_id="sunny",
            grammar_score=0.9,
            argument_score=0.8,
            fluency_score=0.9,
            overall_score=0.86,
            detected_errors=[],
        )
        await store.record_episode(
            learner_id="alice",
            session_id="s2",
            lesson_or_scenario_id="team",
            mode="conversation",
            turn_index=1,
            user_text="The export feature has a bug so I recommend we delay the demo until Monday.",
            agent_reply="Thanks for flagging the deadline risk.",
            pal_id="sunny",
            grammar_score=0.88,
            argument_score=0.9,
            fluency_score=0.85,
            overall_score=0.88,
            detected_errors=[],
        )

        hits = await store.hybrid_search_episodes("alice", "oat milk cafe order", top_k=2)
        assert len(hits) >= 1
        assert hits[0].episode.lesson_or_scenario_id == "cafe"
        assert hits[0].rrf_score > 0
        assert hits[0].bm25_rank == 1
        assert hits[0].vector_rank == 1
    finally:
        await store.close()


async def test_error_pattern_accumulation_and_mastery_recovery() -> None:
    store = MemoryStore(":memory:")
    await store.init()
    try:
        err = DetectedError(
            category="l1_preposition_transfer",
            span="depend from",
            correction="depend on",
            explanation="Use depend on.",
            is_l1_arabic_transfer=True,
            severity="medium",
        )
        await store.upsert_error_patterns("bob", [err], overall_score=0.55)
        first = await store.get_top_error_patterns("bob")
        assert first[0].category == "l1_preposition_transfer"
        assert first[0].count == 1
        assert first[0].is_l1_arabic_transfer is True
        m1 = first[0].mastery_score

        # Repeat error -> count increments, mastery decreases
        await store.upsert_error_patterns("bob", [err], overall_score=0.5)
        second = await store.get_top_error_patterns("bob")
        assert second[0].count == 2
        assert second[0].mastery_score < m1
        m2 = second[0].mastery_score

        # Strong clean turn -> mastery improves
        await store.upsert_error_patterns("bob", [], overall_score=0.92)
        third = await store.get_top_error_patterns("bob")
        assert third[0].mastery_score > m2
    finally:
        await store.close()


async def test_sm2_interval_progression_and_reset() -> None:
    ef, interval, reps, q = compute_sm2(
        overall_score=0.9, easiness_factor=2.5, interval_days=1, repetitions=0
    )
    assert q >= 4 and reps == 1 and interval == 1

    ef2, interval2, reps2, _ = compute_sm2(
        overall_score=0.9, easiness_factor=ef, interval_days=interval, repetitions=reps
    )
    assert reps2 == 2 and interval2 == 6

    ef3, interval3, reps3, _ = compute_sm2(
        overall_score=0.9, easiness_factor=ef2, interval_days=interval2, repetitions=reps2
    )
    assert reps3 == 3 and interval3 > 6

    # Low score resets repetitions and interval back to 1 day
    _, reset_interval, reset_reps, low_q = compute_sm2(
        overall_score=0.3, easiness_factor=ef3, interval_days=interval3, repetitions=reps3
    )
    assert low_q < 3 and reset_reps == 0 and reset_interval == 1

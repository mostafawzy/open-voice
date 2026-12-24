"""Tests for the single-source-of-truth Open Voice curriculum registry."""

from open_voice.curriculum import CurriculumRegistry, get_curriculum


def test_catalog_counts_match_frontend() -> None:
    registry = get_curriculum()
    assert isinstance(registry, CurriculumRegistry)
    assert len(registry.pals) == 9
    assert len(registry.stages) == 3
    assert len(registry.worlds) == 7
    assert registry.unit_count == 21
    assert registry.lesson_count == 44
    assert len(registry.scenarios) == 3


def test_lessons_have_masri_localization_and_valid_pal() -> None:
    registry = get_curriculum()
    for lesson in registry.list_lessons():
        assert lesson.pal_id in registry.pals
        assert lesson.masri_title
        assert lesson.masri_hint
        assert 0 <= lesson.correct_index < len(lesson.options)


def test_scenarios_enriched_with_goals_and_hidden_constraint() -> None:
    registry = get_curriculum()
    for scenario_id in ("opinion", "interview", "team"):
        scenario = registry.get_scenario(scenario_id)
        assert scenario is not None
        assert scenario.pal_id in registry.pals
        assert len(scenario.goals) >= 3
        assert scenario.hidden_constraint
        assert len(scenario.rubric_criteria) >= 3


def test_filtering_by_skill_and_world() -> None:
    registry = get_curriculum()
    speaking = registry.list_lessons(skill="Speaking")
    assert len(speaking) >= 5
    everyday = registry.list_lessons(world_id="everyday")
    assert len(everyday) == 6

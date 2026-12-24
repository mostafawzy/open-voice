"""Loader and indexed registry for the curriculum catalog."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .models import CurriculumCatalog, LessonSpec, PalSpec, ScenarioSpec, StageSpec, WorldSpec

DEFAULT_CATALOG_PATH = Path(__file__).with_name("catalog.json")


class CurriculumRegistry:
    """Fast indexed lookup over stages, worlds, units, lessons, pals, and scenarios."""

    def __init__(self, catalog: CurriculumCatalog) -> None:
        self.catalog = catalog
        self._lessons: dict[str, LessonSpec] = {}
        self._worlds: dict[str, WorldSpec] = {w.id: w for w in catalog.worlds}
        self._scenarios: dict[str, ScenarioSpec] = {s.id: s for s in catalog.scenarios}
        self._stages: dict[str, StageSpec] = {st.id: st for st in catalog.stages}
        for world in catalog.worlds:
            for unit in world.units:
                for lesson in unit.lessons:
                    self._lessons[lesson.id] = lesson

    @classmethod
    def from_json(cls, path: Path = DEFAULT_CATALOG_PATH) -> CurriculumRegistry:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(CurriculumCatalog.model_validate(raw))

    @property
    def pals(self) -> dict[str, PalSpec]:
        return self.catalog.pals

    @property
    def stages(self) -> list[StageSpec]:
        return self.catalog.stages

    @property
    def worlds(self) -> list[WorldSpec]:
        return self.catalog.worlds

    @property
    def scenarios(self) -> list[ScenarioSpec]:
        return self.catalog.scenarios

    @property
    def lesson_count(self) -> int:
        return len(self._lessons)

    @property
    def unit_count(self) -> int:
        return sum(len(world.units) for world in self.catalog.worlds)

    def get_lesson(self, lesson_id: str) -> LessonSpec | None:
        return self._lessons.get(lesson_id)

    def get_scenario(self, scenario_id: str) -> ScenarioSpec | None:
        return self._scenarios.get(scenario_id)

    def get_pal(self, pal_id: str) -> PalSpec | None:
        return self.catalog.pals.get(pal_id)

    def get_world(self, world_id: str) -> WorldSpec | None:
        return self._worlds.get(world_id)

    def get_stage(self, stage_id: str) -> StageSpec | None:
        return self._stages.get(stage_id)

    def list_lessons(
        self, skill: str | None = None, world_id: str | None = None
    ) -> list[LessonSpec]:
        items = list(self._lessons.values())
        if skill:
            items = [item for item in items if item.skill.lower() == skill.lower()]
        if world_id:
            items = [item for item in items if item.world_id == world_id]
        return items

    def list_scenarios(self) -> list[ScenarioSpec]:
        return list(self.catalog.scenarios)

    def summary(self) -> dict:
        return {
            "pals_count": len(self.catalog.pals),
            "stages_count": len(self.catalog.stages),
            "worlds_count": len(self.catalog.worlds),
            "units_count": self.unit_count,
            "lessons_count": self.lesson_count,
            "scenarios_count": len(self.catalog.scenarios),
            "pals": [pal.model_dump() for pal in self.catalog.pals.values()],
            "stages": [stage.model_dump() for stage in self.catalog.stages],
            "worlds": [
                {
                    "id": w.id,
                    "name": w.name,
                    "masri_name": w.masri_name,
                    "level": w.level,
                    "color": w.color,
                    "icon": w.icon,
                    "summary": w.summary,
                    "units_count": len(w.units),
                    "lessons_count": sum(len(u.lessons) for u in w.units),
                }
                for w in self.catalog.worlds
            ],
            "scenarios": [sc.model_dump() for sc in self.catalog.scenarios],
        }


@lru_cache(maxsize=1)
def get_curriculum() -> CurriculumRegistry:
    """Return the cached singleton CurriculumRegistry."""
    return CurriculumRegistry.from_json()

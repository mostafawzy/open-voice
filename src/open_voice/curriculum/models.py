"""Pydantic v2 models for the Open Voice curriculum catalog."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PalSpec(BaseModel):
    id: str
    name: str
    role: str
    masri_role: str = ""
    line: str
    masri_line: str = ""


class LessonSpec(BaseModel):
    id: str
    title: str
    masri_title: str = ""
    skill: str
    pal_id: str
    world_id: str
    unit_name: str
    cefr_level: str
    model: str
    question: str
    options: list[str]
    correct_index: int
    prompt: str
    masri_hint: str = ""


class UnitSpec(BaseModel):
    name: str
    masri_name: str = ""
    lessons: list[LessonSpec]


class WorldSpec(BaseModel):
    id: str
    name: str
    masri_name: str = ""
    level: str
    color: str
    icon: str
    summary: str
    masri_summary: str = ""
    units: list[UnitSpec]


class StageSpec(BaseModel):
    id: str
    name: str
    masri_name: str = ""
    level: str
    world_ids: list[str]


class ScenarioSpec(BaseModel):
    id: str
    title: str
    topic: str
    time_minutes: int
    prompt: str
    example: str
    follow_up: str
    pal_id: str = "teddy"
    cefr_level: str = "A2-B1"
    goals: list[str] = Field(default_factory=list)
    hidden_constraint: str = ""
    rubric_criteria: list[str] = Field(default_factory=list)


class CurriculumCatalog(BaseModel):
    pals: dict[str, PalSpec]
    stages: list[StageSpec]
    worlds: list[WorldSpec]
    scenarios: list[ScenarioSpec]

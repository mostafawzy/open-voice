"""Typed LangGraph state definition for the Open Voice multi-agent tutor."""

from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict


class TurnMessage(TypedDict):
    role: Literal["user", "assistant"]
    content: str
    pal_id: str


class TutorGraphState(TypedDict, total=False):
    # Per-turn invocation metadata
    trace_id: str
    turn_started_at: float
    session_id: str
    learner_id: str
    mode: Literal["conversation", "lesson"]
    item_id: str
    locale: Literal["en", "ar-EG"]
    user_input: str

    # Persistent conversation state
    turn_number: int
    active_pal: str
    scenario_context: dict
    goals_achieved: list[str]
    hidden_constraint_triggered: bool
    history: Annotated[list[TurnMessage], operator.add]

    # Memory context loaded by orchestrator
    memory_snapshot: dict

    # Guardrails
    guardrail_verdict: dict

    # Parallel fan-out branch outputs (each owned by exactly one node)
    roleplay_output: dict
    grammar_diagnostic: dict
    argument_diagnostic: dict
    fluency_diagnostic: dict

    # Fan-in & consolidation outputs
    bilingual_scaffold: dict
    pal_expression: str
    overall_score: float
    session_complete: bool
    memory_updated: bool
    final_reply: str

    # Append-only per-node telemetry and stream events (stamped with trace_id)
    telemetry: Annotated[list[dict], operator.add]
    events: Annotated[list[dict], operator.add]

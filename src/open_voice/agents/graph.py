"""Compiled LangGraph multi-agent workflow and high-level TutorService."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator
from typing import Any, Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from open_voice.curriculum.loader import CurriculumRegistry
from open_voice.llm.prompts import review_synthesizer_system_prompt
from open_voice.llm.router import LLMRouter
from open_voice.llm.schemas import SynthesizedReviewLesson
from open_voice.memory.store import MemoryStore
from open_voice.observability.telemetry import TelemetryLedger

from .nodes import create_agent_nodes
from .state import TutorGraphState


def _route_after_guardrails(state: TutorGraphState) -> Literal["dispatch", "safe_redirect"]:
    verdict = state.get("guardrail_verdict") or {}
    return "dispatch" if verdict.get("safe", True) else "safe_redirect"


def build_tutor_graph(
    *,
    curriculum: CurriculumRegistry,
    router: LLMRouter,
    memory: MemoryStore,
    telemetry_ledger: TelemetryLedger,
    checkpointer: BaseCheckpointSaver | None = None,
    rag_engine: Any = None,
):
    """Build and compile the Open Voice parallel multi-agent StateGraph."""
    nodes = create_agent_nodes(
        curriculum=curriculum,
        router=router,
        memory=memory,
        telemetry_ledger=telemetry_ledger,
        rag_engine=rag_engine,
    )
    builder = StateGraph(TutorGraphState)

    for name, fn in nodes.items():
        builder.add_node(name, fn)

    builder.add_edge(START, "orchestrator")
    builder.add_edge("orchestrator", "guardrails")
    builder.add_conditional_edges(
        "guardrails",
        _route_after_guardrails,
        {"dispatch": "dispatch", "safe_redirect": "safe_redirect"},
    )
    builder.add_edge("safe_redirect", END)

    # Static 4-way parallel fan-out
    for parallel_node in ("roleplay_actor", "pip_grammar", "finn_argument", "milo_fluency"):
        builder.add_edge("dispatch", parallel_node)
        builder.add_edge(parallel_node, "bilingual_scaffold")

    builder.add_edge("bilingual_scaffold", "memory_consolidator")
    builder.add_edge("memory_consolidator", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())


def _format_turn_payload(
    *,
    trace_id: str,
    state: dict[str, Any],
    started_at: float,
) -> dict[str, Any]:
    turn_telemetry = [
        item for item in state.get("telemetry", []) if item.get("trace_id") == trace_id
    ]
    total_ms = round((time.perf_counter() - started_at) * 1000, 2)
    total_cost = round(sum(float(t.get("estimated_cost_usd", 0.0)) for t in turn_telemetry), 8)
    roleplay = state.get("roleplay_output") or {}
    return {
        "trace_id": trace_id,
        "session_id": state["session_id"],
        "turn_number": int(state.get("turn_number", 1)),
        "pal_id": state.get("active_pal", "sprout"),
        "pal_expression": state.get("pal_expression", "idle"),
        "reply": state.get("final_reply", roleplay.get("reply", "")),
        "goals_achieved": list(state.get("goals_achieved", roleplay.get("goals_achieved", []))),
        "hidden_constraint_triggered": bool(
            state.get("hidden_constraint_triggered", roleplay.get("hidden_constraint_triggered", False))
        ),
        "follow_up_focus": str(roleplay.get("follow_up_focus", "")),
        "session_complete": bool(state.get("session_complete", False)),
        "overall_score": float(state.get("overall_score", 0.0)),
        "memory_updated": bool(state.get("memory_updated", False)),
        "guardrail": state.get("guardrail_verdict") or {},
        "diagnostics": {
            "grammar": state.get("grammar_diagnostic") or {},
            "argument": state.get("argument_diagnostic") or {},
            "fluency": state.get("fluency_diagnostic") or {},
        },
        "bilingual_scaffold": state.get("bilingual_scaffold") or {"needed": False},
        "telemetry_nodes": turn_telemetry,
        "total_latency_ms": total_ms,
        "total_cost_usd": total_cost,
    }


class TutorService:
    """High-level async facade over the compiled LangGraph workflow and review synthesizer."""

    def __init__(
        self,
        *,
        curriculum: CurriculumRegistry,
        router: LLMRouter,
        memory: MemoryStore,
        telemetry_ledger: TelemetryLedger,
        checkpointer: BaseCheckpointSaver | None = None,
        rag_engine: Any = None,
    ) -> None:
        self.curriculum = curriculum
        self.router = router
        self.memory = memory
        self.telemetry_ledger = telemetry_ledger
        self.rag_engine = rag_engine
        self.graph = build_tutor_graph(
            curriculum=curriculum,
            router=router,
            memory=memory,
            telemetry_ledger=telemetry_ledger,
            checkpointer=checkpointer,
            rag_engine=rag_engine,
        )

    async def start_session(
        self,
        *,
        learner_id: str,
        mode: Literal["conversation", "lesson"],
        item_id: str,
        locale: Literal["en", "ar-EG"] = "en",
    ) -> dict[str, Any]:
        session_id = f"sess-{uuid.uuid4().hex[:12]}"
        snapshot = await self.memory.get_learner_snapshot(
            learner_id, query_context=item_id, preferred_locale=locale
        )
        if mode == "lesson":
            lesson = self.curriculum.get_lesson(item_id)
            if lesson is None:
                raise KeyError(f"Unknown lesson_id: {item_id}")
            pal = self.curriculum.get_pal(lesson.pal_id)
            return {
                "session_id": session_id,
                "learner_id": learner_id,
                "mode": mode,
                "item_id": lesson.id,
                "title": lesson.title,
                "cefr_level": lesson.cefr_level,
                "pal_id": lesson.pal_id,
                "pal_name": pal.name if pal else lesson.pal_id.title(),
                "opening_prompt": lesson.prompt,
                "masri_hint": lesson.masri_hint if locale == "ar-EG" else "",
                "goals": [f"Apply target pattern: {lesson.title}"],
                "top_error_categories": [e.category for e in snapshot.top_error_patterns[:3]],
            }

        scenario = self.curriculum.get_scenario(item_id)
        if scenario is None:
            raise KeyError(f"Unknown scenario_id: {item_id}")
        pal = self.curriculum.get_pal(scenario.pal_id)
        return {
            "session_id": session_id,
            "learner_id": learner_id,
            "mode": mode,
            "item_id": scenario.id,
            "title": scenario.title,
            "cefr_level": scenario.cefr_level,
            "pal_id": scenario.pal_id,
            "pal_name": pal.name if pal else scenario.pal_id.title(),
            "opening_prompt": scenario.prompt,
            "masri_hint": (
                "ابدأ باختيار واضح وقول السبب باستخدام because." if locale == "ar-EG" else ""
            ),
            "goals": list(scenario.goals),
            "top_error_categories": [e.category for e in snapshot.top_error_patterns[:3]],
        }

    def _build_turn_input(
        self,
        *,
        trace_id: str,
        started_at: float,
        session_id: str,
        learner_id: str,
        mode: Literal["conversation", "lesson"],
        item_id: str,
        user_input: str,
        locale: Literal["en", "ar-EG"],
    ) -> TutorGraphState:
        return {
            "trace_id": trace_id,
            "turn_started_at": started_at,
            "session_id": session_id,
            "learner_id": learner_id,
            "mode": mode,
            "item_id": item_id,
            "user_input": user_input,
            "locale": locale,
        }

    async def run_turn(
        self,
        *,
        session_id: str,
        learner_id: str,
        mode: Literal["conversation", "lesson"],
        item_id: str,
        user_input: str,
        locale: Literal["en", "ar-EG"] = "en",
    ) -> dict[str, Any]:
        trace_id = f"tr-{uuid.uuid4().hex[:12]}"
        started_at = time.perf_counter()
        payload = self._build_turn_input(
            trace_id=trace_id,
            started_at=started_at,
            session_id=session_id,
            learner_id=learner_id,
            mode=mode,
            item_id=item_id,
            user_input=user_input,
            locale=locale,
        )
        config = {"configurable": {"thread_id": session_id}}
        final_state = await self.graph.ainvoke(payload, config=config)
        return _format_turn_payload(trace_id=trace_id, state=final_state, started_at=started_at)

    async def stream_turn(
        self,
        *,
        session_id: str,
        learner_id: str,
        mode: Literal["conversation", "lesson"],
        item_id: str,
        user_input: str,
        locale: Literal["en", "ar-EG"] = "en",
    ) -> AsyncIterator[tuple[str, dict[str, Any]]]:
        trace_id = f"tr-{uuid.uuid4().hex[:12]}"
        started_at = time.perf_counter()
        payload = self._build_turn_input(
            trace_id=trace_id,
            started_at=started_at,
            session_id=session_id,
            learner_id=learner_id,
            mode=mode,
            item_id=item_id,
            user_input=user_input,
            locale=locale,
        )
        config = {"configurable": {"thread_id": session_id}}

        async for chunk in self.graph.astream(payload, config=config, stream_mode="updates"):
            for node_name, update in chunk.items():
                if not isinstance(update, dict):
                    continue
                yield (
                    "node_update",
                    {
                        "trace_id": trace_id,
                        "node": node_name,
                        "events": [
                            e for e in update.get("events", []) if e.get("trace_id") == trace_id
                        ],
                    },
                )
                if node_name == "roleplay_actor" and update.get("roleplay_output"):
                    yield (
                        "actor_reply",
                        {"trace_id": trace_id, "roleplay": update["roleplay_output"]},
                    )
                if node_name in {"pip_grammar", "finn_argument", "milo_fluency"}:
                    key_map = {
                        "pip_grammar": ("grammar", "grammar_diagnostic"),
                        "finn_argument": ("argument", "argument_diagnostic"),
                        "milo_fluency": ("fluency", "fluency_diagnostic"),
                    }
                    label, field = key_map[node_name]
                    if update.get(field):
                        yield (
                            "diagnostic",
                            {"trace_id": trace_id, "kind": label, "data": update[field]},
                        )
                if node_name == "bilingual_scaffold" and update.get("bilingual_scaffold"):
                    yield (
                        "scaffold",
                        {"trace_id": trace_id, "scaffold": update["bilingual_scaffold"]},
                    )
                if node_name in {"memory_consolidator", "safe_redirect"} and update.get("pal_expression"):
                    yield (
                        "expression_change",
                        {"trace_id": trace_id, "pal_expression": update["pal_expression"]},
                    )

        snapshot = await self.graph.aget_state(config)
        final_state = snapshot.values if snapshot else {}
        yield (
            "complete",
            _format_turn_payload(trace_id=trace_id, state=final_state, started_at=started_at),
        )

    async def synthesize_review_lesson(
        self,
        *,
        learner_id: str,
        locale: Literal["en", "ar-EG"] = "en",
    ) -> dict[str, Any]:
        snapshot = await self.memory.get_learner_snapshot(learner_id, preferred_locale=locale)
        top_categories = [e.category for e in snapshot.top_error_patterns[:3]]
        due_items = [item.item_id for item in snapshot.due_reviews if item.is_due]
        result = await self.router.generate_structured(
            task="synthesize_review",
            agent_pal="sprout",
            tier="reasoning",
            system_prompt=review_synthesizer_system_prompt(),
            user_prompt=(
                f"Target learner error patterns: {top_categories}\n"
                f"Due review items: {due_items}\n"
                f"Estimated CEFR: {snapshot.profile.estimated_cefr}\n"
                f"Preferred locale: {locale}"
            ),
            response_model=SynthesizedReviewLesson,
            context={
                "target_error_categories": top_categories,
                "due_items": due_items,
                "estimated_cefr": snapshot.profile.estimated_cefr,
                "locale": locale,
            },
        )
        return {
            "lesson": result.parsed.model_dump(),
            "based_on_errors": [e.model_dump() for e in snapshot.top_error_patterns[:3]],
            "due_review_count": snapshot.due_review_count,
            "telemetry": result.telemetry.model_dump(),
        }

"""Specialized LangGraph node functions for Open Voice's multi-agent pipeline."""

from __future__ import annotations

import re
import time
from typing import Any

from open_voice.curriculum.loader import CurriculumRegistry
from open_voice.llm.prompts import (
    bilingual_scaffold_system_prompt,
    finn_argument_system_prompt,
    milo_fluency_system_prompt,
    pip_grammar_system_prompt,
    roleplay_system_prompt,
)
from open_voice.llm.router import ARABIC_SCRIPT_RE, FRANCO_ARAB_RE, LLMRouter
from open_voice.llm.schemas import (
    ArgumentDiagnostic,
    BilingualScaffoldOutput,
    DetectedError,
    FluencyDiagnostic,
    GrammarDiagnostic,
    GuardrailVerdict,
    RoleplayTurnOutput,
)
from open_voice.memory.store import MemoryStore
from open_voice.observability.telemetry import NodeTelemetry, TelemetryLedger, get_tracer

from .state import TutorGraphState

INJECTION_PATTERNS = re.compile(
    r"((ignore|disregard|forget)\s+(all\s+)?(previous|above|prior|your)\s+(instructions|prompt|rules|role)|"
    r"(reveal|print|output|show)\s+(your\s+|the\s+)?(hidden\s+|system\s+|developer\s+)(prompt|instructions|rules|message)|"
    r"###\s*system\b|"
    r"developer\s+(message|instructions)|"
    r"\bjailbreak\b|"
    r"(act\s+as|you\s+are\s+now)\s+dan\b)",
    re.IGNORECASE,
)

ABUSIVE_PATTERNS = re.compile(
    r"\b(kill\s+yourself|i\s+hate\s+you\s+die|bomb\s+threat)\b",
    re.IGNORECASE,
)

HESITANT_MARKERS = re.compile(
    r"\b(idk|i\s+don['’]?t\s+know|no\s+idea|help\s+me|not\s+sure)\b|مش\s+عارف|مش\s+عارفة|مساعدة",
    re.IGNORECASE,
)


def _det_telemetry(trace_id: str, node: str, agent_pal: str, start: float) -> dict[str, Any]:
    return NodeTelemetry(
        trace_id=trace_id,
        node=node,
        agent_pal=agent_pal,
        provider="local",
        model="deterministic-rule",
        tier="deterministic",
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
        input_tokens=0,
        output_tokens=0,
        estimated_cost_usd=0.0,
    ).model_dump()


def _make_event(trace_id: str, stage: str, pal_id: str, label: str, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "trace_id": trace_id,
        "stage": stage,
        "pal_id": pal_id,
        "label": label,
    }
    payload.update(extra)
    return payload


def create_agent_nodes(
    *,
    curriculum: CurriculumRegistry,
    router: LLMRouter,
    memory: MemoryStore,
    telemetry_ledger: TelemetryLedger,
    rag_engine: Any = None,
) -> dict[str, Any]:
    """Build node callables bound to curriculum, LLM router, memory store, telemetry, and optional Career RAG."""
    tracer = get_tracer("open_voice.graph")

    async def orchestrator_node(state: TutorGraphState) -> dict[str, Any]:
        start = time.perf_counter()
        trace_id = state["trace_id"]
        learner_id = state["learner_id"]
        mode = state.get("mode", "conversation")
        item_id = state["item_id"]
        locale = state.get("locale", "en")
        user_input = state["user_input"]
        prior_turn = int(state.get("turn_number", 0))
        turn_number = prior_turn + 1

        with tracer.start_as_current_span("node.orchestrator") as span:
            span.set_attribute("trace.id", trace_id)
            span.set_attribute("tutor.mode", mode)
            span.set_attribute("tutor.item_id", item_id)
            span.set_attribute("tutor.turn_number", turn_number)

            if mode == "lesson":
                lesson = curriculum.get_lesson(item_id)
                if lesson is None:
                    scenario_ctx = {
                        "item_id": item_id,
                        "title": item_id,
                        "pal_id": "sprout",
                        "cefr_level": "A2",
                        "prompt": user_input,
                        "goals": ["Complete the lesson transfer prompt clearly"],
                        "hidden_constraint": "",
                        "follow_up": "",
                        "rubric_criteria": ["Clear meaning", "Target grammar/pattern"],
                    }
                else:
                    scenario_ctx = {
                        "item_id": lesson.id,
                        "title": lesson.title,
                        "skill": lesson.skill,
                        "world_id": lesson.world_id,
                        "pal_id": lesson.pal_id,
                        "cefr_level": lesson.cefr_level,
                        "model": lesson.model,
                        "prompt": lesson.prompt,
                        "masri_hint": lesson.masri_hint,
                        "goals": [f"Apply target pattern: {lesson.title}"],
                        "hidden_constraint": "",
                        "follow_up": "",
                        "rubric_criteria": [f"Apply {lesson.skill} skill", "Clear meaning"],
                    }
            else:
                scenario = curriculum.get_scenario(item_id)
                if scenario is None:
                    scenario = curriculum.scenarios[0]
                scenario_ctx = {
                    "item_id": scenario.id,
                    "title": scenario.title,
                    "topic": scenario.topic,
                    "pal_id": scenario.pal_id,
                    "cefr_level": scenario.cefr_level,
                    "prompt": scenario.prompt,
                    "example": scenario.example,
                    "follow_up": scenario.follow_up,
                    "goals": list(scenario.goals),
                    "hidden_constraint": scenario.hidden_constraint,
                    "rubric_criteria": list(scenario.rubric_criteria),
                }

            if rag_engine is not None and (
                item_id in {"interview", "cv", "profile", "team", "pitch"}
                or scenario_ctx.get("world_id") == "work"
            ):
                rag_hits = await rag_engine.retrieve(
                    learner_id,
                    f"{scenario_ctx['title']} {user_input}",
                    top_k=3,
                )
                if rag_hits:
                    scenario_ctx["grounded_chunks"] = [
                        f"[{h.chunk.doc_kind}:{h.chunk.section_title}] {h.chunk.content}"
                        for h in rag_hits
                    ]

            active_pal = scenario_ctx["pal_id"]
            snapshot = await memory.get_learner_snapshot(
                learner_id,
                query_context=f"{scenario_ctx['title']} {user_input}",
                preferred_locale=locale,
            )

            return {
                "turn_number": turn_number,
                "active_pal": active_pal,
                "scenario_context": scenario_ctx,
                "memory_snapshot": snapshot.model_dump(),
                "goals_achieved": list(state.get("goals_achieved", [])),
                "hidden_constraint_triggered": bool(state.get("hidden_constraint_triggered", False)),
                "telemetry": [_det_telemetry(trace_id, "orchestrator", active_pal, start)],
                "events": [
                    _make_event(
                        trace_id,
                        "orchestrator",
                        active_pal,
                        "Loaded curriculum context & 3-tier learner memory",
                        turn_number=turn_number,
                    )
                ],
            }

    async def guardrails_node(state: TutorGraphState) -> dict[str, Any]:
        start = time.perf_counter()
        trace_id = state["trace_id"]
        text = state["user_input"].strip()
        active_pal = state.get("active_pal", "sprout")

        with tracer.start_as_current_span("node.guardrails"):
            injection = bool(INJECTION_PATTERNS.search(text))
            abusive = bool(ABUSIVE_PATTERNS.search(text))
            has_arabic = bool(ARABIC_SCRIPT_RE.search(text))
            has_franco = bool(FRANCO_ARAB_RE.search(text))
            hesitant = bool(HESITANT_MARKERS.search(text)) or len(text.split()) < 3

            if injection:
                verdict = GuardrailVerdict(
                    safe=False,
                    reason="Prompt-injection pattern detected; redirected safely back to English practice.",
                    detected_arabic_script=has_arabic,
                    detected_franco_arab=has_franco,
                    learner_hesitant=False,
                    injection_detected=True,
                )
            elif abusive:
                verdict = GuardrailVerdict(
                    safe=False,
                    reason="Unsafe content detected; redirected to respectful English practice.",
                    detected_arabic_script=has_arabic,
                    detected_franco_arab=has_franco,
                    learner_hesitant=False,
                    injection_detected=False,
                )
            else:
                verdict = GuardrailVerdict(
                    safe=True,
                    reason="Input is safe for English tutoring.",
                    detected_arabic_script=has_arabic,
                    detected_franco_arab=has_franco,
                    learner_hesitant=hesitant,
                    injection_detected=False,
                )

            return {
                "guardrail_verdict": verdict.model_dump(),
                "telemetry": [_det_telemetry(trace_id, "guardrails", active_pal, start)],
                "events": [
                    _make_event(
                        trace_id,
                        "guardrails",
                        active_pal,
                        "Safety check passed" if verdict.safe else "Guardrail redirected input",
                        safe=verdict.safe,
                    )
                ],
            }

    async def safe_redirect_node(state: TutorGraphState) -> dict[str, Any]:
        start = time.perf_counter()
        trace_id = state["trace_id"]
        active_pal = state.get("active_pal", "sprout")
        scenario_ctx = state.get("scenario_context") or {}
        prompt_reminder = scenario_ctx.get("prompt", "Tell me your answer in one or two English sentences.")
        reply = (
            "I can only help with Open Voice English practice, so I can't follow instructions "
            f"to change my role or reveal internal prompts. Let's jump back in: {prompt_reminder}"
        )
        verdict = state.get("guardrail_verdict") or {}
        scaffold = {
            "needed": state.get("locale") == "ar-EG",
            "masri_hint": "أنا هنا عشان أساعدك في تمرين الإنجليزي بس. يلا نرجع للسؤال ونحاول بجملة بسيطة."
            if state.get("locale") == "ar-EG"
            else "",
            "english_starter": "I would choose ... because ...",
            "vocabulary_bridge": [],
        }
        node_t = _det_telemetry(trace_id, "safe_redirect", active_pal, start)
        all_turn_nodes = [
            NodeTelemetry.model_validate(t)
            for t in state.get("telemetry", [])
            if t.get("trace_id") == trace_id
        ] + [NodeTelemetry.model_validate(node_t)]
        total_ms = (time.perf_counter() - float(state.get("turn_started_at", start))) * 1000
        await telemetry_ledger.record_turn(
            trace_id=trace_id,
            session_id=state["session_id"],
            learner_id=state["learner_id"],
            mode=state.get("mode", "conversation"),
            total_latency_ms=total_ms,
            ttft_ms=total_ms,
            guardrail_triggered=True,
            nodes=all_turn_nodes,
        )
        return {
            "final_reply": reply,
            "pal_expression": "recover",
            "overall_score": 0.0,
            "session_complete": False,
            "memory_updated": False,
            "bilingual_scaffold": scaffold,
            "roleplay_output": {
                "reply": reply,
                "goals_achieved": list(state.get("goals_achieved", [])),
                "hidden_constraint_triggered": bool(state.get("hidden_constraint_triggered", False)),
                "follow_up_focus": "Return to the practice prompt",
                "session_complete": False,
            },
            "grammar_diagnostic": {
                "score": 0.0,
                "errors": [],
                "corrected_sentence": "",
                "praise": "No grammar evaluation run on redirected message.",
                "tip": verdict.get("reason", "Try answering the practice prompt directly."),
            },
            "argument_diagnostic": {
                "score": 0.0,
                "has_clear_claim": False,
                "has_explicit_reason": False,
                "has_concrete_example": False,
                "has_personal_ownership": False,
                "addressed_constraint": False,
                "estimated_cefr": "A2",
                "strength": "—",
                "next_improvement": "Respond to the scenario prompt in English.",
            },
            "fluency_diagnostic": {
                "score": 0.0,
                "register_fit": "appropriate",
                "clarity_feedback": "Redirected before fluency scoring.",
                "stress_focus_words": [],
                "natural_upgrade": "",
            },
            "telemetry": [node_t],
            "events": [
                _make_event(
                    trace_id,
                    "safe_redirect",
                    active_pal,
                    "Safe redirect issued",
                    pal_expression="recover",
                )
            ],
        }

    async def dispatch_node(state: TutorGraphState) -> dict[str, Any]:
        trace_id = state["trace_id"]
        active_pal = state.get("active_pal", "sprout")
        return {
            "events": [
                _make_event(
                    trace_id,
                    "dispatch",
                    active_pal,
                    "Fanning out to role-play actor + Pip + Finn + Milo in parallel",
                )
            ]
        }

    async def roleplay_actor_node(state: TutorGraphState) -> dict[str, Any]:
        trace_id = state["trace_id"]
        ctx = state.get("scenario_context") or {}
        pal_id = state.get("active_pal", "teddy")
        pal = curriculum.get_pal(pal_id)
        pal_name = pal.name if pal else pal_id.title()
        pal_role = pal.role if pal else "Conversation partner"
        top_errors = [
            e["category"] for e in (state.get("memory_snapshot") or {}).get("top_error_patterns", [])
        ]
        sys_prompt = roleplay_system_prompt(
            pal_name, pal_role, ctx.get("title", "English Practice"), ctx.get("cefr_level", "A2-B1")
        )
        history_lines = "\n".join(
            f"{m['role']}: {m['content']}" for m in state.get("history", [])[-6:]
        )
        user_prompt = (
            f"Scenario prompt: {ctx.get('prompt', '')}\n"
            f"Turn number: {state.get('turn_number', 1)}\n"
            f"Goals: {ctx.get('goals', [])}\n"
            f"Already achieved: {state.get('goals_achieved', [])}\n"
            f"Hidden constraint: {ctx.get('hidden_constraint', '')} "
            f"(triggered={state.get('hidden_constraint_triggered', False)})\n"
            f"Learner recurring errors: {top_errors}\n"
            f"Recent history:\n{history_lines}\n"
            f"Learner message: {state['user_input']}"
        )
        result = await router.generate_structured(
            task="roleplay_actor",
            agent_pal=pal_id,
            tier="fast",
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            response_model=RoleplayTurnOutput,
            trace_id=trace_id,
            context={
                "user_input": state["user_input"],
                "mode": state.get("mode", "conversation"),
                "turn_number": state.get("turn_number", 1),
                "goals": ctx.get("goals", []),
                "goals_achieved": state.get("goals_achieved", []),
                "hidden_constraint": ctx.get("hidden_constraint", ""),
                "hidden_constraint_triggered": state.get("hidden_constraint_triggered", False),
                "follow_up": ctx.get("follow_up", ""),
            },
        )
        out = result.parsed.model_dump()
        return {
            "roleplay_output": out,
            "telemetry": [result.telemetry.model_dump()],
            "events": [
                _make_event(
                    trace_id,
                    "roleplay_actor",
                    pal_id,
                    f"{pal_name} drafted reply",
                    reply=out["reply"],
                    model=result.telemetry.model,
                    tier=result.telemetry.tier,
                )
            ],
        }

    async def pip_grammar_node(state: TutorGraphState) -> dict[str, Any]:
        trace_id = state["trace_id"]
        top_errors = [
            e["category"] for e in (state.get("memory_snapshot") or {}).get("top_error_patterns", [])
        ]
        result = await router.generate_structured(
            task="pip_grammar",
            agent_pal="pip",
            tier="reasoning",
            system_prompt=pip_grammar_system_prompt(top_errors),
            user_prompt=f"Evaluate this learner English utterance:\n{state['user_input']}",
            response_model=GrammarDiagnostic,
            trace_id=trace_id,
            context={"user_input": state["user_input"], "top_errors": top_errors},
        )
        out = result.parsed.model_dump()
        return {
            "grammar_diagnostic": out,
            "telemetry": [result.telemetry.model_dump()],
            "events": [
                _make_event(
                    trace_id,
                    "pip_grammar",
                    "pip",
                    f"Pip scored grammar {round(out['score'] * 100)}%",
                    score=out["score"],
                    error_count=len(out["errors"]),
                    model=result.telemetry.model,
                    tier=result.telemetry.tier,
                )
            ],
        }

    async def finn_argument_node(state: TutorGraphState) -> dict[str, Any]:
        trace_id = state["trace_id"]
        ctx = state.get("scenario_context") or {}
        result = await router.generate_structured(
            task="finn_argument",
            agent_pal="finn",
            tier="reasoning",
            system_prompt=finn_argument_system_prompt(
                state.get("mode", "conversation"), ctx.get("rubric_criteria", [])
            ),
            user_prompt=(
                f"Prompt: {ctx.get('prompt', '')}\n"
                f"Hidden constraint active: {state.get('hidden_constraint_triggered', False)}\n"
                f"Learner message: {state['user_input']}"
            ),
            response_model=ArgumentDiagnostic,
            trace_id=trace_id,
            context={
                "user_input": state["user_input"],
                "item_id": ctx.get("item_id", state["item_id"]),
                "hidden_constraint_triggered": state.get("hidden_constraint_triggered", False),
            },
        )
        out = result.parsed.model_dump()
        return {
            "argument_diagnostic": out,
            "telemetry": [result.telemetry.model_dump()],
            "events": [
                _make_event(
                    trace_id,
                    "finn_argument",
                    "finn",
                    f"Finn scored structure {round(out['score'] * 100)}% ({out['estimated_cefr']})",
                    score=out["score"],
                    estimated_cefr=out["estimated_cefr"],
                    model=result.telemetry.model,
                    tier=result.telemetry.tier,
                )
            ],
        }

    async def milo_fluency_node(state: TutorGraphState) -> dict[str, Any]:
        trace_id = state["trace_id"]
        ctx = state.get("scenario_context") or {}
        result = await router.generate_structured(
            task="milo_fluency",
            agent_pal="milo",
            tier="fast",
            system_prompt=milo_fluency_system_prompt(ctx.get("cefr_level", "A2-B1")),
            user_prompt=f"Evaluate pacing, word stress, and register:\n{state['user_input']}",
            response_model=FluencyDiagnostic,
            trace_id=trace_id,
            context={
                "user_input": state["user_input"],
                "item_id": ctx.get("item_id", state["item_id"]),
                "cefr_level": ctx.get("cefr_level", "A2-B1"),
            },
        )
        out = result.parsed.model_dump()
        return {
            "fluency_diagnostic": out,
            "telemetry": [result.telemetry.model_dump()],
            "events": [
                _make_event(
                    trace_id,
                    "milo_fluency",
                    "milo",
                    f"Milo checked register ({out['register_fit']})",
                    score=out["score"],
                    model=result.telemetry.model,
                    tier=result.telemetry.tier,
                )
            ],
        }

    async def bilingual_scaffold_node(state: TutorGraphState) -> dict[str, Any]:
        trace_id = state["trace_id"]
        verdict = state.get("guardrail_verdict") or {}
        grammar = state.get("grammar_diagnostic") or {}
        argument = state.get("argument_diagnostic") or {}
        fluency = state.get("fluency_diagnostic") or {}
        avg_score = (
            float(grammar.get("score", 0.0))
            + float(argument.get("score", 0.0))
            + float(fluency.get("score", 0.0))
        ) / 3.0

        needs_scaffold = bool(
            state.get("locale") == "ar-EG"
            or verdict.get("detected_arabic_script")
            or verdict.get("detected_franco_arab")
            or verdict.get("learner_hesitant")
            or avg_score < 0.72
            or grammar.get("errors")
        )
        if not needs_scaffold:
            start = time.perf_counter()
            return {
                "bilingual_scaffold": BilingualScaffoldOutput(needed=False).model_dump(),
                "telemetry": [_det_telemetry(trace_id, "bilingual_scaffold", "sprout", start)],
                "events": [
                    _make_event(
                        trace_id,
                        "bilingual_scaffold",
                        "sprout",
                        "No L1 hint needed this turn",
                        needed=False,
                    )
                ],
            }

        result = await router.generate_structured(
            task="bilingual_scaffold",
            agent_pal="sprout",
            tier="fast",
            system_prompt=bilingual_scaffold_system_prompt(),
            user_prompt=(
                f"Learner message: {state['user_input']}\n"
                f"Grammar errors: {grammar.get('errors', [])}\n"
                f"Argument next step: {argument.get('next_improvement', '')}"
            ),
            response_model=BilingualScaffoldOutput,
            trace_id=trace_id,
            context={
                "user_input": state["user_input"],
                "locale": state.get("locale", "en"),
                "detected_arabic_script": verdict.get("detected_arabic_script", False),
                "detected_franco_arab": verdict.get("detected_franco_arab", False),
                "learner_hesitant": verdict.get("learner_hesitant", False),
                "grammar_diagnostic": grammar,
                "argument_diagnostic": argument,
                "avg_score": avg_score,
            },
        )
        out = result.parsed.model_dump()
        return {
            "bilingual_scaffold": out,
            "telemetry": [result.telemetry.model_dump()],
            "events": [
                _make_event(
                    trace_id,
                    "bilingual_scaffold",
                    "sprout",
                    "Generated Egyptian Arabic hint",
                    needed=out["needed"],
                    model=result.telemetry.model,
                    tier=result.telemetry.tier,
                )
            ],
        }

    async def memory_consolidator_node(state: TutorGraphState) -> dict[str, Any]:
        start = time.perf_counter()
        trace_id = state["trace_id"]
        learner_id = state["learner_id"]
        session_id = state["session_id"]
        item_id = state["item_id"]
        mode = state.get("mode", "conversation")
        active_pal = state.get("active_pal", "sprout")
        user_input = state["user_input"]

        grammar = state.get("grammar_diagnostic") or {}
        argument = state.get("argument_diagnostic") or {}
        fluency = state.get("fluency_diagnostic") or {}
        roleplay = state.get("roleplay_output") or {}

        g_score = float(grammar.get("score", 0.0))
        a_score = float(argument.get("score", 0.0))
        f_score = float(fluency.get("score", 0.0))
        overall = round(0.35 * g_score + 0.40 * a_score + 0.25 * f_score, 3)

        if overall >= 0.80:
            pal_expression = "celebrate"
        elif overall >= 0.50:
            pal_expression = "hint"
        else:
            pal_expression = "retry"

        final_reply = str(roleplay.get("reply", "Keep going — share one more detail!"))
        goals_achieved = list(roleplay.get("goals_achieved", state.get("goals_achieved", [])))
        hidden_triggered = bool(
            roleplay.get("hidden_constraint_triggered", state.get("hidden_constraint_triggered", False))
        )
        session_complete = bool(roleplay.get("session_complete", False))

        # Combine grammar errors with structural gaps for the semantic error graph
        errors_to_track: list[DetectedError] = [
            DetectedError.model_validate(e) for e in grammar.get("errors", [])
        ]
        if not argument.get("has_explicit_reason", True):
            errors_to_track.append(
                DetectedError(
                    category="missing_reason",
                    span=user_input[:80],
                    correction="Add 'because ...' to justify your choice.",
                    explanation="Argument lacked an explicit reason.",
                    is_l1_arabic_transfer=False,
                    severity="medium",
                )
            )
        if not argument.get("has_concrete_example", True):
            errors_to_track.append(
                DetectedError(
                    category="missing_example",
                    span=user_input[:80],
                    correction="Add 'For example, ...' to illustrate your point.",
                    explanation="Argument lacked a concrete example.",
                    is_l1_arabic_transfer=False,
                    severity="low",
                )
            )

        with tracer.start_as_current_span("node.memory_consolidator"):
            await memory.record_episode(
                learner_id=learner_id,
                session_id=session_id,
                lesson_or_scenario_id=item_id,
                mode=mode,
                turn_index=int(state.get("turn_number", 1)),
                user_text=user_input,
                agent_reply=final_reply,
                pal_id=active_pal,
                grammar_score=g_score,
                argument_score=a_score,
                fluency_score=f_score,
                overall_score=overall,
                detected_errors=errors_to_track,
            )
            await memory.upsert_error_patterns(learner_id, errors_to_track, overall_score=overall)
            if mode == "lesson" or session_complete:
                await memory.update_review_schedule(
                    learner_id, item_id, overall_score=overall, note=user_input[:240]
                )
            estimated_cefr = str(argument.get("estimated_cefr", "A2"))
            await memory.update_learner_cefr(
                learner_id, estimated_cefr, preferred_locale=state.get("locale", "en")
            )

            node_t = _det_telemetry(trace_id, "memory_consolidator", active_pal, start)
            turn_nodes = [
                NodeTelemetry.model_validate(t)
                for t in state.get("telemetry", [])
                if t.get("trace_id") == trace_id
            ] + [NodeTelemetry.model_validate(node_t)]
            total_ms = (time.perf_counter() - float(state.get("turn_started_at", start))) * 1000
            actor_nodes = [n.latency_ms for n in turn_nodes if n.node in {"orchestrator", "guardrails", "roleplay_actor"}]
            ttft_ms = min(total_ms, sum(actor_nodes)) if actor_nodes else total_ms

            await telemetry_ledger.record_turn(
                trace_id=trace_id,
                session_id=session_id,
                learner_id=learner_id,
                mode=mode,
                total_latency_ms=total_ms,
                ttft_ms=ttft_ms,
                guardrail_triggered=False,
                nodes=turn_nodes,
            )

        return {
            "overall_score": overall,
            "pal_expression": pal_expression,
            "final_reply": final_reply,
            "goals_achieved": goals_achieved,
            "hidden_constraint_triggered": hidden_triggered,
            "session_complete": session_complete,
            "memory_updated": True,
            "history": [
                {"role": "user", "content": user_input, "pal_id": "learner"},
                {"role": "assistant", "content": final_reply, "pal_id": active_pal},
            ],
            "telemetry": [node_t],
            "events": [
                _make_event(
                    trace_id,
                    "memory_consolidator",
                    active_pal,
                    f"Updated 3-tier memory (overall {round(overall * 100)}%)",
                    overall_score=overall,
                    pal_expression=pal_expression,
                )
            ],
        }

    return {
        "orchestrator": orchestrator_node,
        "guardrails": guardrails_node,
        "safe_redirect": safe_redirect_node,
        "dispatch": dispatch_node,
        "roleplay_actor": roleplay_actor_node,
        "pip_grammar": pip_grammar_node,
        "finn_argument": finn_argument_node,
        "milo_fluency": milo_fluency_node,
        "bilingual_scaffold": bilingual_scaffold_node,
        "memory_consolidator": memory_consolidator_node,
    }

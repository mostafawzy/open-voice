"""Tests for tiered LLM routing, L1->L2 Egyptian Arabic heuristics, and Pydantic self-repair."""

from __future__ import annotations

import json

import httpx
import pytest

from open_voice.config import Settings
from open_voice.llm import (
    ArgumentDiagnostic,
    FluencyDiagnostic,
    GrammarDiagnostic,
    LLMRouter,
)


async def test_pip_detects_egyptian_arabic_l1_transfer_patterns() -> None:
    router = LLMRouter(Settings(llm_provider="local"))
    utterance = (
        "Yesterday I go with my friend who is married from Cairo. "
        "He ready to discuss about the life and the experience because we happy, ya3ni."
    )
    res = await router.generate_structured(
        task="pip_grammar",
        agent_pal="pip",
        tier="reasoning",
        system_prompt="test",
        user_prompt=utterance,
        response_model=GrammarDiagnostic,
        context={"user_input": utterance},
    )
    categories = {err.category for err in res.parsed.errors}
    assert "l1_preposition_transfer" in categories
    assert "l1_missing_copula" in categories
    assert "l1_article_overuse" in categories
    assert "tense_aspect_mismatch" in categories
    assert "code_switching_interference" in categories
    assert "married to" in res.parsed.corrected_sentence
    assert res.telemetry.tier == "reasoning"
    assert res.telemetry.provider == "local"


async def test_finn_checks_star_ownership_reasoning_and_examples() -> None:
    router = LLMRouter(Settings(llm_provider="local"))
    strong = (
        "I built the registration form because our team needed to track attendance reliably. "
        "For example, we tested it with 20 students before Friday's showcase so that beginners could register easily."
    )
    res = await router.generate_structured(
        task="finn_argument",
        agent_pal="finn",
        tier="reasoning",
        system_prompt="test",
        user_prompt=strong,
        response_model=ArgumentDiagnostic,
        context={"user_input": strong, "item_id": "interview", "hidden_constraint_triggered": True},
    )
    assert res.parsed.has_clear_claim is True
    assert res.parsed.has_explicit_reason is True
    assert res.parsed.has_concrete_example is True
    assert res.parsed.has_personal_ownership is True
    assert res.parsed.addressed_constraint is True
    assert res.parsed.score >= 0.85
    assert res.parsed.estimated_cefr in {"B1", "B2"}


async def test_milo_flags_informal_register_in_workplace_context() -> None:
    router = LLMRouter(Settings(llm_provider="local"))
    text = "I'm gonna tell the boss whatever, we gotta ship it."
    res = await router.generate_structured(
        task="milo_fluency",
        agent_pal="milo",
        tier="fast",
        system_prompt="test",
        user_prompt=text,
        response_model=FluencyDiagnostic,
        context={"user_input": text, "item_id": "team", "cefr_level": "B1-B2"},
    )
    assert res.parsed.register_fit == "too_informal"
    assert res.parsed.score < 0.7
    assert "going to" in res.parsed.natural_upgrade


async def test_router_self_repairs_invalid_json_with_pydantic_retry() -> None:
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            # Missing required fields / out-of-range score triggers ValidationError
            bad_content = json.dumps({"score": 9.9, "errors": []})
        else:
            bad_content = json.dumps(
                {
                    "score": 0.91,
                    "errors": [],
                    "corrected_sentence": "I am ready for the interview.",
                    "praise": "Clear and accurate!",
                    "tip": "Add a concrete example next.",
                }
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": bad_content}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 45},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        settings = Settings(
            llm_provider="openai",
            openai_api_key="test-key-not-real",
            max_structured_retries=2,
            fallback_to_local=True,
        )
        router = LLMRouter(settings=settings, http_client=client)
        res = await router.generate_structured(
            task="pip_grammar",
            agent_pal="pip",
            tier="reasoning",
            system_prompt="sys",
            user_prompt="I am ready for the interview.",
            response_model=GrammarDiagnostic,
            context={"user_input": "I am ready for the interview."},
        )
    assert calls["count"] == 2
    assert res.telemetry.retries == 1
    assert res.telemetry.fallback_used is False
    assert res.telemetry.provider == "openai"
    assert res.parsed.score == pytest.approx(0.91)
    assert res.telemetry.estimated_cost_usd > 0.0


async def test_router_falls_back_to_local_after_remote_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="upstream down")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        settings = Settings(
            llm_provider="openai",
            openai_api_key="test-key-not-real",
            fallback_to_local=True,
        )
        router = LLMRouter(settings=settings, http_client=client)
        res = await router.generate_structured(
            task="pip_grammar",
            agent_pal="pip",
            tier="reasoning",
            system_prompt="sys",
            user_prompt="We depend from our mentor.",
            response_model=GrammarDiagnostic,
            context={"user_input": "We depend from our mentor."},
        )
    assert res.telemetry.fallback_used is True
    assert res.telemetry.provider == "local"
    assert "depend on" in res.parsed.corrected_sentence

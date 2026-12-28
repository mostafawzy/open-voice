"""Tests for the Open Voice MCP 2.x server (tools, resources, and prompts)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from open_voice.config import Settings
from open_voice.mcp import create_mcp_server


def _extract_tool_json(call_result: Any) -> dict[str, Any]:
    """Extract JSON dict from MCP 2.x CallToolResult (or tuple/list fallback)."""
    structured = getattr(call_result, "structured_content", None)
    if isinstance(structured, dict):
        return structured
    content = getattr(call_result, "content", None)
    if content is not None:
        return json.loads(content[0].text)
    if isinstance(call_result, tuple):
        blocks, extra = call_result
        if isinstance(extra, dict):
            return extra
        return json.loads(blocks[0].text)
    return json.loads(call_result[0].text)


def _extract_resource_json(read_result: Any) -> dict[str, Any]:
    """Extract JSON dict from MCP 2.x ReadResourceResult (or list fallback)."""
    contents = getattr(read_result, "contents", None)
    items = contents if contents is not None else read_result
    if isinstance(items, list):
        item = items[0]
        raw = getattr(item, "content", None) or getattr(item, "text", None) or str(item)
        return json.loads(raw)
    return json.loads(str(items))


@pytest.mark.asyncio
async def test_mcp_server_tools_resources_and_prompts() -> None:
    settings = Settings(
        llm_provider="local",
        db_path=Path(":memory:"),
        checkpoint_path=Path(":memory:"),
    )
    server, runtime = create_mcp_server(settings=settings)
    try:
        tools = await server.list_tools()
        tool_names = {t.name for t in tools}
        expected_tools = {
            "get_learner_memory_profile",
            "search_episodic_memory",
            "generate_targeted_review",
            "ingest_career_document",
            "prepare_grounded_interview",
            "verify_interview_answer",
            "evaluate_english_response",
        }
        assert expected_tools.issubset(tool_names)

        # 1. Evaluate an English response through the LangGraph multi-agent tutor
        eval_res = _extract_tool_json(
            await server.call_tool(
                "evaluate_english_response",
                {
                    "learner_id": "mcp-user",
                    "item_id": "interview",
                    "mode": "conversation",
                    "user_input": "I am working on Python and LangGraph since 2024 and it depend on FastAPI.",
                    "locale": "ar-EG",
                },
            )
        )
        assert eval_res["reply"]
        assert "diagnostics" in eval_res

        # 2. Learner memory profile reflects the evaluated turn
        profile = _extract_tool_json(
            await server.call_tool("get_learner_memory_profile", {"learner_id": "mcp-user"})
        )
        assert profile["profile"]["learner_id"] == "mcp-user"
        assert len(profile["recent_episodes"]) >= 1

        # 3. Hybrid episodic memory search
        search_res = _extract_tool_json(
            await server.call_tool(
                "search_episodic_memory",
                {"learner_id": "mcp-user", "query": "Python LangGraph FastAPI", "top_k": 3},
            )
        )
        assert search_res["count"] >= 1

        # 4. Targeted SM-2 review synthesis
        review = _extract_tool_json(
            await server.call_tool(
                "generate_targeted_review",
                {"learner_id": "mcp-user", "locale": "ar-EG"},
            )
        )
        assert review["lesson"]["title"]
        assert review["lesson"]["prompt"]

        # 5. Career RAG ingest + prepare + verify
        ingest_cv = _extract_tool_json(
            await server.call_tool(
                "ingest_career_document",
                {
                    "learner_id": "mcp-user",
                    "doc_kind": "cv",
                    "title": "Engineer CV",
                    "content": (
                        "# Experience\n"
                        "- Built a FastAPI and LangGraph voice agent serving 5,000 users with 35% lower latency."
                    ),
                },
            )
        )
        assert ingest_cv["chunk_count"] >= 1

        ingest_jd = _extract_tool_json(
            await server.call_tool(
                "ingest_career_document",
                {
                    "learner_id": "mcp-user",
                    "doc_kind": "job_description",
                    "title": "AI Engineer JD",
                    "content": "# Requirements\nPython, FastAPI, LangGraph, latency optimization, Docker.",
                },
            )
        )
        assert ingest_jd["chunk_count"] >= 1

        drill = _extract_tool_json(
            await server.call_tool(
                "prepare_grounded_interview",
                {"learner_id": "mcp-user", "focus_topic": "latency", "locale": "ar-EG"},
            )
        )
        assert drill["question"]
        assert drill["cited_cv_chunk_ids"]

        verify = _extract_tool_json(
            await server.call_tool(
                "verify_interview_answer",
                {
                    "learner_id": "mcp-user",
                    "question": drill["question"],
                    "answer": "I built a FastAPI and LangGraph voice agent for 5,000 users and cut latency by 35%.",
                    "locale": "ar-EG",
                },
            )
        )
        assert verify["faithfulness_score"] >= 0.7
        assert verify["quantified_impact_used"] is True

        # 6. Read MCP resources
        curr_data = _extract_resource_json(await server.read_resource("openvoice://curriculum/summary"))
        assert curr_data["lessons_count"] == 44
        assert curr_data["scenarios_count"] == 3

        err_data = _extract_resource_json(await server.read_resource("openvoice://learner/mcp-user/errors"))
        assert err_data["learner_id"] == "mcp-user"

        tel_data = _extract_resource_json(await server.read_resource("openvoice://telemetry/summary"))
        assert tel_data["total_runs"] >= 1

        # 7. Prompt template
        prompt_res = await server.get_prompt(
            "egyptian_english_coaching_prompt", {"topic": "System Design Interview", "cefr_level": "B2"}
        )
        assert prompt_res.messages
    finally:
        await runtime.close()

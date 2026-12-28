"""Open Voice MCP server (MCP 2.x MCPServer) exposing 3-tier memory, Career RAG, and LangGraph tutoring."""

from __future__ import annotations

import json
import uuid
from typing import Any, Literal

from langgraph.checkpoint.memory import MemorySaver
from mcp.server.mcpserver import MCPServer

from open_voice import __version__
from open_voice.agents.graph import TutorService
from open_voice.config import Settings
from open_voice.curriculum.loader import CurriculumCatalog, get_curriculum
from open_voice.llm.router import LLMRouter
from open_voice.memory.store import MemoryStore
from open_voice.observability.telemetry import TelemetryLedger
from open_voice.rag import CareerRAGEngine


class MCPRuntime:
    """Lazy-initialized runtime container shared by all MCP tools and resources."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        self.curriculum: CurriculumCatalog = get_curriculum()
        self.router = LLMRouter(settings=self.settings)
        self.memory = MemoryStore(db_path=self.settings.db_path)
        self.telemetry = TelemetryLedger(db_path=self.settings.db_path)
        self.rag = CareerRAGEngine(db_path=self.settings.db_path, router=self.router)
        self.tutor: TutorService | None = None
        self._initialized = False

    async def ensure_ready(self) -> None:
        if self._initialized:
            return
        await self.memory.init()
        await self.telemetry.init(conn=self.memory.connection)
        await self.rag.init(conn=self.memory.connection)
        self.tutor = TutorService(
            curriculum=self.curriculum,
            router=self.router,
            memory=self.memory,
            telemetry_ledger=self.telemetry,
            checkpointer=MemorySaver(),
            rag_engine=self.rag,
        )
        self._initialized = True

    async def close(self) -> None:
        if not self._initialized:
            return
        await self.rag.close()
        await self.telemetry.close()
        await self.memory.close()
        self._initialized = False


def create_mcp_server(
    settings: Settings | None = None,
    runtime: MCPRuntime | None = None,
) -> tuple[MCPServer, MCPRuntime]:
    """Create the Open Voice MCPServer wired to 3-tier memory, Career RAG, and LangGraph tutoring."""
    rt = runtime or MCPRuntime(settings=settings)
    mcp = MCPServer(
        name="open-voice",
        title="Open Voice Agentic English & Career Coach",
        description=(
            "Model Context Protocol server for Open Voice: 3-tier learner memory, "
            "SM-2 spaced repetition, Agentic Career RAG (CV x JD grounded mock interviews), "
            "and LangGraph multi-agent English diagnostics with Egyptian Arabic (Masri) scaffolding."
        ),
        version=__version__,
    )

    @mcp.tool()
    async def get_learner_memory_profile(learner_id: str = "anon") -> dict[str, Any]:
        """Return a learner's CEFR profile, top Egyptian Arabic L1 error patterns, SM-2 review queue, and recent episodes."""
        await rt.ensure_ready()
        snapshot = await rt.memory.get_learner_snapshot(learner_id)
        return snapshot.model_dump()

    @mcp.tool()
    async def search_episodic_memory(
        learner_id: str,
        query: str,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Run hybrid BM25 + dense vector RRF search over a learner's past coaching turns."""
        await rt.ensure_ready()
        hits = await rt.memory.hybrid_search_episodes(learner_id, query, top_k=max(1, min(top_k, 20)))
        return {
            "learner_id": learner_id,
            "query": query,
            "count": len(hits),
            "episodes": [h.model_dump() for h in hits],
        }

    @mcp.tool()
    async def generate_targeted_review(
        learner_id: str = "anon",
        locale: Literal["en", "ar-EG"] = "en",
    ) -> dict[str, Any]:
        """Synthesize a personalized SM-2 spaced-repetition micro-drill targeting the learner's top L1 error patterns."""
        await rt.ensure_ready()
        assert rt.tutor is not None
        return await rt.tutor.synthesize_review_lesson(learner_id=learner_id, locale=locale)

    @mcp.tool()
    async def ingest_career_document(
        learner_id: str,
        doc_kind: Literal["cv", "job_description", "project_notes"],
        title: str,
        content: str,
    ) -> dict[str, Any]:
        """Chunk and index a CV, job description, or project notes into Career RAG (FTS5 BM25 + dense vector)."""
        await rt.ensure_ready()
        doc = await rt.rag.ingest_document(
            learner_id=learner_id,
            doc_kind=doc_kind,
            title=title,
            content=content,
        )
        return doc.model_dump()

    @mcp.tool()
    async def prepare_grounded_interview(
        learner_id: str = "anon",
        focus_topic: str = "",
        locale: Literal["en", "ar-EG"] = "en",
    ) -> dict[str, Any]:
        """Generate a personalized STAR/technical mock interview question grounded in the learner's CV and target JD."""
        await rt.ensure_ready()
        drill = await rt.rag.prepare_interview_drill(
            learner_id, focus_topic=focus_topic, locale=locale
        )
        return drill.model_dump()

    @mcp.tool()
    async def verify_interview_answer(
        learner_id: str,
        question: str,
        answer: str,
        locale: Literal["en", "ar-EG"] = "en",
    ) -> dict[str, Any]:
        """Audit an interview answer for faithfulness against CV facts, quantified impact, JD skill alignment, and ungrounded numbers."""
        await rt.ensure_ready()
        verification = await rt.rag.verify_grounded_answer(
            learner_id, question=question, answer=answer, locale=locale
        )
        return verification.model_dump()

    @mcp.tool()
    async def evaluate_english_response(
        learner_id: str,
        item_id: str,
        user_input: str,
        mode: Literal["conversation", "lesson"] = "lesson",
        locale: Literal["en", "ar-EG"] = "en",
    ) -> dict[str, Any]:
        """Run the full LangGraph multi-agent tutor (guardrails, parallel Pip/Finn/Milo diagnostics, Teddy coaching, Masri scaffold, memory update)."""
        await rt.ensure_ready()
        assert rt.tutor is not None
        session_id = f"mcp-{uuid.uuid4().hex[:10]}"
        return await rt.tutor.run_turn(
            session_id=session_id,
            learner_id=learner_id,
            mode=mode,
            item_id=item_id,
            user_input=user_input,
            locale=locale,
        )

    @mcp.resource("openvoice://curriculum/summary")
    async def curriculum_summary_resource() -> str:
        """Read-only JSON summary of Open Voice worlds, lessons, pals, and conversation scenarios."""
        await rt.ensure_ready()
        payload = {
            "version": __version__,
            "worlds_count": len(rt.curriculum.worlds),
            "lessons_count": rt.curriculum.lesson_count,
            "pals_count": len(rt.curriculum.pals),
            "scenarios_count": len(rt.curriculum.scenarios),
            "worlds": [
                {
                    "id": w.id,
                    "name": w.name,
                    "level": w.level,
                    "lessons": sum(len(u.lessons) for u in w.units),
                }
                for w in rt.curriculum.worlds
            ],
            "scenarios": [
                {"id": s.id, "title": s.title, "cefr_level": s.cefr_level}
                for s in rt.curriculum.scenarios
            ],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @mcp.resource("openvoice://learner/{learner_id}/errors")
    async def learner_errors_resource(learner_id: str) -> str:
        """Read-only JSON list of tracked L1 error patterns and mastery scores for a learner."""
        await rt.ensure_ready()
        patterns = await rt.memory.get_top_error_patterns(learner_id, limit=15)
        payload = {
            "learner_id": learner_id,
            "count": len(patterns),
            "error_patterns": [p.model_dump() for p in patterns],
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)

    @mcp.resource("openvoice://telemetry/summary")
    async def telemetry_summary_resource() -> str:
        """Read-only JSON summary of Open Voice token usage, estimated USD cost, and latency metrics."""
        await rt.ensure_ready()
        summary = await rt.telemetry.get_summary()
        return json.dumps(summary.model_dump(), ensure_ascii=False, indent=2)

    @mcp.prompt()
    def egyptian_english_coaching_prompt(topic: str, cefr_level: str = "B1") -> str:
        """Prompt template for coaching an Egyptian Arabic speaker on a target English topic."""
        return (
            f"You are Teddy, an encouraging English coach for an Egyptian Arabic (Masri) speaker at CEFR {cefr_level}. "
            f"Practice the topic: '{topic}'. Watch for common ar-EG L1 transfer patterns "
            "(missing copula, present perfect vs past simple, preposition transfer like 'depend on', article drops). "
            "Keep your reply concise in clear natural English, and add one brief Masri coaching tip when helpful."
        )

    return mcp, rt

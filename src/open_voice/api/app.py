"""FastAPI application factory, lifespan wiring, health check, and static dist/ serving."""

from __future__ import annotations

from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from open_voice import __version__
from open_voice.agents.graph import TutorService
from open_voice.config import Settings
from open_voice.curriculum.loader import get_curriculum
from open_voice.llm.router import LLMRouter
from open_voice.memory.store import MemoryStore
from open_voice.observability.telemetry import TelemetryLedger, configure_telemetry
from open_voice.rag import CareerRAGEngine
from open_voice.voice import PronunciationScorer, SpeechToTextEngine, TextToSpeechEngine

from .routes_memory import router as memory_router
from .routes_rag import router as rag_router
from .routes_tutor import router as tutor_router
from .routes_voice import router as voice_router


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the Open Voice FastAPI application."""
    cfg = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_telemetry(service_name=cfg.otel_service_name)
        curriculum = get_curriculum()
        router = LLMRouter(settings=cfg)
        stt_engine = SpeechToTextEngine(settings=cfg)
        tts_engine = TextToSpeechEngine(settings=cfg)
        pronunciation_scorer = PronunciationScorer()
        memory_store = MemoryStore(db_path=cfg.db_path)
        await memory_store.init()

        ledger = TelemetryLedger(db_path=cfg.db_path)
        # Share the single SQLite connection to avoid write locks and support ':memory:'.
        await ledger.init(conn=memory_store.connection)

        rag_engine = CareerRAGEngine(db_path=cfg.db_path, router=router)
        await rag_engine.init(conn=memory_store.connection)

        async with AsyncExitStack() as stack:
            if str(cfg.checkpoint_path) == ":memory:":
                checkpointer = MemorySaver()
            else:
                Path(cfg.checkpoint_path).parent.mkdir(parents=True, exist_ok=True)
                checkpointer = await stack.enter_async_context(
                    AsyncSqliteSaver.from_conn_string(str(cfg.checkpoint_path))
                )

            tutor_service = TutorService(
                curriculum=curriculum,
                router=router,
                memory=memory_store,
                telemetry_ledger=ledger,
                checkpointer=checkpointer,
                rag_engine=rag_engine,
            )

            app.state.settings = cfg
            app.state.curriculum = curriculum
            app.state.llm_router = router
            app.state.stt_engine = stt_engine
            app.state.tts_engine = tts_engine
            app.state.pronunciation_scorer = pronunciation_scorer
            app.state.memory_store = memory_store
            app.state.telemetry_ledger = ledger
            app.state.rag_engine = rag_engine
            app.state.tutor_service = tutor_service
            try:
                yield
            finally:
                await rag_engine.close()
                await ledger.close()
                await memory_store.close()

    app = FastAPI(
        title="Open Voice Agentic API",
        version=__version__,
        description="Multi-agent English learning platform powered by LangGraph, FastAPI, duplex voice streaming, Agentic Career RAG, 3-tier memory, and OpenTelemetry.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health", tags=["system"])
    async def health() -> dict:
        provider = cfg.resolve_active_provider()
        stt_provider = cfg.resolve_stt_provider()
        tts_provider = cfg.resolve_tts_provider()
        curriculum = get_curriculum()
        return {
            "status": "ok",
            "version": __version__,
            "provider": provider,
            "fast_model": cfg.resolve_model_name("fast", provider),
            "reasoning_model": cfg.resolve_model_name("reasoning", provider),
            "stt_provider": stt_provider,
            "tts_provider": tts_provider,
            "voice_ws": True,
            "rag": True,
            "lessons_count": curriculum.lesson_count,
            "pals_count": len(curriculum.pals),
            "scenarios_count": len(curriculum.scenarios),
        }

    app.include_router(tutor_router)
    app.include_router(memory_router)
    app.include_router(voice_router)
    app.include_router(rag_router)

    dist_path = Path(cfg.dist_dir)
    if dist_path.exists():
        app.mount("/", StaticFiles(directory=str(dist_path), html=True), name="static")

    return app


app = create_app()

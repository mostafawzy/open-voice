"""Learner 3-tier memory profile, hybrid search, and telemetry analytics routes."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from open_voice.memory.store import MemoryStore
from open_voice.observability.telemetry import TelemetryLedger, TelemetrySummary

router = APIRouter(prefix="/api/v1", tags=["memory-and-telemetry"])


def _get_memory(request: Request) -> MemoryStore:
    return request.app.state.memory_store


def _get_ledger(request: Request) -> TelemetryLedger:
    return request.app.state.telemetry_ledger


@router.get("/learners/{learner_id}/profile")
async def get_learner_profile(learner_id: str, request: Request) -> dict:
    memory = _get_memory(request)
    snapshot = await memory.get_learner_snapshot(learner_id)
    return snapshot.model_dump()


@router.get("/learners/{learner_id}/search")
async def search_learner_memory(
    learner_id: str,
    request: Request,
    q: str = Query(min_length=1, max_length=300),
    top_k: int = Query(default=3, ge=1, le=20),
) -> dict:
    memory = _get_memory(request)
    results = await memory.hybrid_search_episodes(learner_id, q, top_k=top_k)
    return {
        "learner_id": learner_id,
        "query": q,
        "results": [r.model_dump() for r in results],
    }


@router.get("/telemetry/summary", response_model=TelemetrySummary)
async def get_telemetry_summary(request: Request) -> TelemetrySummary:
    ledger = _get_ledger(request)
    return await ledger.get_summary()

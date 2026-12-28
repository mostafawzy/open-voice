"""Tutor, curriculum, lesson evaluation, SSE streaming, and review synthesis routes."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from open_voice.agents.graph import TutorService
from open_voice.curriculum.loader import CurriculumRegistry

from .schemas import (
    LessonEvaluateRequest,
    ReviewSynthesizeRequest,
    StartSessionRequest,
    StartSessionResponse,
    TurnRequest,
    TurnResponse,
)

router = APIRouter(prefix="/api/v1", tags=["tutor"])


def _get_tutor(request: Request) -> TutorService:
    return request.app.state.tutor_service


def _get_curriculum(request: Request) -> CurriculumRegistry:
    return request.app.state.curriculum


@router.get("/curriculum")
async def get_curriculum_summary(request: Request) -> dict:
    return _get_curriculum(request).summary()


@router.get("/curriculum/characters")
async def get_character_sheets() -> dict:
    """Return the 18 plushie character sheets, personas, and animated expression definitions."""
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "curriculum" / "characters.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Character sheets registry not found.")
    return json.loads(path.read_text(encoding="utf-8"))


@router.post("/tutor/sessions", response_model=StartSessionResponse)
async def start_session(body: StartSessionRequest, request: Request) -> StartSessionResponse:
    tutor = _get_tutor(request)
    try:
        data = await tutor.start_session(
            learner_id=body.learner_id,
            mode=body.mode,
            item_id=body.item_id,
            locale=body.locale,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return StartSessionResponse(**data)


@router.post("/tutor/sessions/{session_id}/turn", response_model=TurnResponse)
async def run_session_turn(
    session_id: str, body: TurnRequest, request: Request
) -> TurnResponse:
    tutor = _get_tutor(request)
    data = await tutor.run_turn(
        session_id=session_id,
        learner_id=body.learner_id,
        mode=body.mode,
        item_id=body.item_id,
        user_input=body.user_input,
        locale=body.locale,
    )
    return TurnResponse(**data)


@router.post("/tutor/sessions/{session_id}/turn/stream")
async def stream_session_turn(
    session_id: str, body: TurnRequest, request: Request
) -> StreamingResponse:
    tutor = _get_tutor(request)

    async def event_generator() -> AsyncIterator[str]:
        async for event_name, payload in tutor.stream_turn(
            session_id=session_id,
            learner_id=body.learner_id,
            mode=body.mode,
            item_id=body.item_id,
            user_input=body.user_input,
            locale=body.locale,
        ):
            data = json.dumps(payload, ensure_ascii=False)
            yield f"event: {event_name}\ndata: {data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/tutor/lessons/{lesson_id}/evaluate", response_model=TurnResponse)
async def evaluate_lesson(
    lesson_id: str, body: LessonEvaluateRequest, request: Request
) -> TurnResponse:
    curriculum = _get_curriculum(request)
    if curriculum.get_lesson(lesson_id) is None:
        raise HTTPException(status_code=404, detail=f"Unknown lesson_id: {lesson_id}")
    tutor = _get_tutor(request)
    session_id = body.session_id or f"lesson-{lesson_id}-{uuid.uuid4().hex[:8]}"
    data = await tutor.run_turn(
        session_id=session_id,
        learner_id=body.learner_id,
        mode="lesson",
        item_id=lesson_id,
        user_input=body.user_input,
        locale=body.locale,
    )
    return TurnResponse(**data)


@router.post("/tutor/review/synthesize")
async def synthesize_review(body: ReviewSynthesizeRequest, request: Request) -> dict:
    tutor = _get_tutor(request)
    return await tutor.synthesize_review_lesson(
        learner_id=body.learner_id,
        locale=body.locale,
    )

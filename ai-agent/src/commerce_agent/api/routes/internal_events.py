"""Spring Boot outbox → AI 服务事件入口（T-12）。"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from commerce_agent.api.dependencies import get_proactive_engine
from commerce_agent.api.errors import ApiError
from commerce_agent.clients import BackendUnavailable
from commerce_agent.proactive.engine import ProactiveEngine
from commerce_agent.schemas.events import EventEnvelope

router = APIRouter()


@router.post("/events", status_code=202)
async def ingest_event(
    envelope: EventEnvelope,
    engine: Annotated[ProactiveEngine, Depends(get_proactive_engine)],
) -> dict[str, Any]:
    try:
        await engine.accept_event(envelope)
    except BackendUnavailable:
        await engine.rollback()
        raise ApiError(
            status_code=503,
            code="SERVICE_UNAVAILABLE",
            detail="事件暂时无法处理，请稍后重试。",
        ) from None
    await engine.commit()
    return {"accepted": True, "eventId": str(envelope.eventId)}

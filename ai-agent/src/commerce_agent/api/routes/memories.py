"""记忆 API（T-11）。"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from commerce_agent.api.dependencies import (
    Actor,
    get_current_actor,
    get_memory_service,
)
from commerce_agent.api.serializers import memory_json
from commerce_agent.memory.service import MemoryService

router = APIRouter()


@router.get("/memories")
async def list_memories(
    actor: Annotated[Actor, Depends(get_current_actor)],
    service: Annotated[MemoryService, Depends(get_memory_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query(max_length=500)] = None,
) -> dict[str, Any]:
    page = await service.list_for_actor(actor, limit=limit, cursor=cursor)
    return {
        "items": [memory_json(fact) for fact in page.items],
        "nextCursor": page.next_cursor,
    }


@router.delete("/memories/{fact_id}", status_code=204)
async def delete_memory(
    fact_id: UUID,
    actor: Annotated[Actor, Depends(get_current_actor)],
    service: Annotated[MemoryService, Depends(get_memory_service)],
) -> Response:
    await service.delete(actor, fact_id)
    await service.commit()
    return Response(status_code=204)

"""主动动作 API（T-12/T-13）。"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from commerce_agent.api.dependencies import (
    Actor,
    get_current_actor,
    get_proactive_store,
)
from commerce_agent.api.errors import ApiError
from commerce_agent.api.serializers import action_json
from commerce_agent.proactive.store import ProactiveStore
from commerce_agent.services.timefmt import utcnow

router = APIRouter()

_ACTIVE_STATUSES = frozenset({"DELIVERED", "ACKED", "DISMISSED"})


def _subject_type(actor: Actor) -> str:
    return "CUSTOMER" if actor.role == "customer" else "MERCHANT"


@router.get("/proactive-actions")
async def list_proactive_actions(
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ProactiveStore, Depends(get_proactive_store)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query(max_length=500)] = None,
) -> dict[str, Any]:
    page = await store.list_delivered(
        _subject_type(actor),
        actor.actor_id,
        now=utcnow(),
        limit=limit,
        cursor=cursor,
    )
    return {
        "items": [action_json(action) for action in page.items],
        "nextCursor": page.next_cursor,
    }


async def _settle(
    *,
    action_id: UUID,
    actor: Actor,
    store: ProactiveStore,
    decision: str,
) -> dict[str, Any]:
    action = await store.get_action_owned(action_id, _subject_type(actor), actor.actor_id)
    if action is None or action.status not in _ACTIVE_STATUSES:
        raise ApiError(status_code=404, code="NOT_FOUND", detail="主动动作不存在。")
    now = utcnow()
    if decision == "ack":
        if action.status == "DELIVERED":
            action.status = "ACKED"
            action.updated_at = now
            await store.commit()
    else:
        if action.status in {"DELIVERED", "ACKED"}:
            action.status = "DISMISSED"
            action.updated_at = now
            await store.commit()
    return action_json(action, include_status=True)


@router.post("/proactive-actions/{action_id}/ack")
async def ack_proactive_action(
    action_id: UUID,
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ProactiveStore, Depends(get_proactive_store)],
) -> dict[str, Any]:
    return await _settle(action_id=action_id, actor=actor, store=store, decision="ack")


@router.post("/proactive-actions/{action_id}/dismiss")
async def dismiss_proactive_action(
    action_id: UUID,
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ProactiveStore, Depends(get_proactive_store)],
) -> dict[str, Any]:
    return await _settle(action_id=action_id, actor=actor, store=store, decision="dismiss")

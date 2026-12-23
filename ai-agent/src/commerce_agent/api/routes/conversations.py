"""会话与消息的 HTTP / SSE 入口（T-10）。"""

from __future__ import annotations

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from commerce_agent.api.dependencies import (
    Actor,
    get_agent_runtime,
    get_conversation_store,
    get_current_actor,
    get_memory_service,
)
from commerce_agent.api.errors import ApiError
from commerce_agent.api.serializers import conversation_json, message_json
from commerce_agent.core.logging import get_request_id
from commerce_agent.memory.service import MemoryService
from commerce_agent.schemas.requests import ConversationCreate, MessageCreate
from commerce_agent.services.agent_runtime import AgentRuntime
from commerce_agent.services.conversation_store import (
    ConversationStore,
    DuplicateClientMessageError,
)
from commerce_agent.services.timefmt import utcnow

router = APIRouter()

ChannelQuery = Literal["shopping", "merchant"]


@router.post("/conversations", status_code=201)
async def create_conversation(
    body: ConversationCreate,
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
) -> dict[str, Any]:
    required_role = "customer" if body.channel == "shopping" else "merchant"
    if actor.role != required_role:
        raise ApiError(
            status_code=403,
            code="FORBIDDEN",
            detail="当前主体不能创建该频道的会话。",
        )
    conversation = await store.create_conversation(actor, body.channel)
    await store.commit()
    return conversation_json(conversation)


@router.get("/conversations")
async def list_conversations(
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
    channel: Annotated[ChannelQuery | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query(max_length=500)] = None,
) -> dict[str, Any]:
    page = await store.list_conversations(actor, channel=channel, limit=limit, cursor=cursor)
    return {
        "items": [conversation_json(item) for item in page.items],
        "nextCursor": page.next_cursor,
    }


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID,
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Annotated[str | None, Query(max_length=500)] = None,
) -> dict[str, Any]:
    conversation = await store.get_owned(conversation_id, actor)
    if conversation is None:
        raise ApiError(status_code=404, code="NOT_FOUND", detail="会话不存在。")
    page = await store.list_messages(conversation.id, limit=limit, cursor=cursor)
    return {
        "items": [message_json(item) for item in page.items],
        "nextCursor": page.next_cursor,
    }


@router.post("/conversations/{conversation_id}/messages")
async def post_message(
    conversation_id: UUID,
    body: MessageCreate,
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
    memory_service: Annotated[MemoryService, Depends(get_memory_service)],
    runtime: Annotated[AgentRuntime, Depends(get_agent_runtime)],
) -> StreamingResponse:
    conversation = await store.get_owned(conversation_id, actor)
    if conversation is None:
        raise ApiError(status_code=404, code="NOT_FOUND", detail="会话不存在。")
    agent = runtime.agent_for(conversation.channel)
    if agent is None or agent.role != actor.role:
        raise ApiError(status_code=404, code="NOT_FOUND", detail="会话不存在。")

    content = body.content.strip()
    if not content:
        raise ApiError(
            status_code=400,
            code="VALIDATION_FAILED",
            detail="消息内容不能为空。",
        )
    existing = await store.find_message_by_client_id(conversation.id, body.clientMessageId)
    if existing is not None:
        raise ApiError(
            status_code=409,
            code="DUPLICATE_CLIENT_MESSAGE",
            detail="这条消息已经处理过，请重新读取历史消息。",
        )
    try:
        user_message = await store.add_user_message(
            conversation,
            content=content,
            client_message_id=body.clientMessageId,
            created_at=utcnow(),
        )
        await store.commit()
    except DuplicateClientMessageError:
        raise ApiError(
            status_code=409,
            code="DUPLICATE_CLIENT_MESSAGE",
            detail="这条消息已经处理过，请重新读取历史消息。",
        ) from None

    stream = runtime.stream_turn(
        actor=actor,
        conversation=conversation,
        user_message=user_message,
        store=store,
        memory_service=memory_service,
        trace_id=get_request_id(),
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

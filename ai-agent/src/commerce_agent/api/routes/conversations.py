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

# 当前主体由 get_current_actor 依赖注入，全部接口都只操作该主体名下的数据。
router = APIRouter()

# 频道决定使用哪个 Agent：shopping 对应客户导购，merchant 对应商家运营。
ChannelQuery = Literal["shopping", "merchant"]


# ########################################################################
# 会话接口：创建会话、分页列出会话、分页读取历史消息、发送消息（SSE）
# 调用关系：前端 -> 本路由 -> ConversationStore / AgentRuntime -> 持久化与模型循环
# ########################################################################
@router.post("/conversations", status_code=201)
async def create_conversation(
    body: ConversationCreate,
    actor: Annotated[Actor, Depends(get_current_actor)],
    store: Annotated[ConversationStore, Depends(get_conversation_store)],
) -> dict[str, Any]:
    # 1. 频道与角色必须匹配：shopping 只允许客户创建，merchant 只允许商家创建。
    required_role = "customer" if body.channel == "shopping" else "merchant"
    if actor.role != required_role:
        raise ApiError(
            status_code=403,
            code="FORBIDDEN",
            detail="当前主体不能创建该频道的会话。",
        )
    # 2. 会话归属当前主体保存，提交后返回统一 JSON 结构。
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
    # 只查询当前主体自己的会话；channel 可选过滤，limit 限制 1~100 条，cursor 为游标分页。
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
    # 校验会话归属；不存在与不属于当前主体统一返回 404，避免泄露会话是否存在。
    conversation = await store.get_owned(conversation_id, actor)
    if conversation is None:
        raise ApiError(status_code=404, code="NOT_FOUND", detail="会话不存在。")
    # 按游标分页读取历史消息，返回消息列表和下一页游标。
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
    # 1. 校验会话归属，以及该会话频道对应的 Agent 与当前主体角色一致。
    conversation = await store.get_owned(conversation_id, actor)
    if conversation is None:
        raise ApiError(status_code=404, code="NOT_FOUND", detail="会话不存在。")
    agent = runtime.agent_for(conversation.channel)
    if agent is None or agent.role != actor.role:
        raise ApiError(status_code=404, code="NOT_FOUND", detail="会话不存在。")

    # 2. 空白消息直接拒绝，不进入模型循环。
    content = body.content.strip()
    if not content:
        raise ApiError(
            status_code=400,
            code="VALIDATION_FAILED",
            detail="消息内容不能为空。",
        )
    # 3. 幂等去重：同一客户端的 clientMessageId 已处理过时返回 409，提示重新读取历史。
    existing = await store.find_message_by_client_id(conversation.id, body.clientMessageId)
    if existing is not None:
        raise ApiError(
            status_code=409,
            code="DUPLICATE_CLIENT_MESSAGE",
            detail="这条消息已经处理过，请重新读取历史消息。",
        )
    # 4. 先保存用户消息并提交事务；流式响应开始后 SSE 才会逐步产生助手输出。
    try:
        user_message = await store.add_user_message(
            conversation,
            content=content,
            client_message_id=body.clientMessageId,
            created_at=utcnow(),
        )
        await store.commit()
    except DuplicateClientMessageError:
        # 并发重复请求兜底：唯一约束冲突同样映射为 409。
        raise ApiError(
            status_code=409,
            code="DUPLICATE_CLIENT_MESSAGE",
            detail="这条消息已经处理过，请重新读取历史消息。",
        ) from None

    # 5. 启动模型—工具循环，得到的异步生成器产出已校验的 SSE 事件字符串。
    stream = runtime.stream_turn(
        actor=actor,
        conversation=conversation,
        user_message=user_message,
        store=store,
        memory_service=memory_service,
        trace_id=get_request_id(),
    )
    # 6. 以 text/event-stream 返回；禁用缓存和反向代理缓冲，保证事件实时下发。
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

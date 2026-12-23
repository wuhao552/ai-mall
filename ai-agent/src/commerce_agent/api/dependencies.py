"""身份、内部令牌与共享资源依赖。"""

from __future__ import annotations

import secrets
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from commerce_agent.agents.registry import build_proactive_engine
from commerce_agent.api.errors import ApiError
from commerce_agent.clients import BackendClient
from commerce_agent.core.config import Settings
from commerce_agent.core.llm import LLMService
from commerce_agent.db import Database
from commerce_agent.memory.service import MemoryService
from commerce_agent.memory.store import MemoryStore
from commerce_agent.proactive.engine import ProactiveEngine
from commerce_agent.proactive.store import ProactiveStore
from commerce_agent.services.agent_runtime import AgentRuntime
from commerce_agent.services.conversation_store import ConversationStore

ActorRole = Literal["customer", "merchant"]

DEMO_CUSTOMER_HEADER = "X-Demo-Customer-Id"
DEMO_MERCHANT_HEADER = "X-Demo-Merchant-Id"
INTERNAL_TOKEN_HEADER = "X-Internal-Token"


@dataclass(frozen=True, slots=True)
class Actor:
    actor_id: UUID
    role: ActorRole


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_database(request: Request) -> Database:
    return cast(Database, request.app.state.database)


def get_llm(request: Request) -> LLMService:
    return cast(LLMService, request.app.state.llm)


async def get_db_session(
    database: Annotated[Database, Depends(get_database)],
) -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


SettingsDependency = Annotated[Settings, Depends(get_settings)]


def get_backend(request: Request) -> BackendClient:
    return cast(BackendClient, request.app.state.backend)


def get_agent_runtime(request: Request) -> AgentRuntime:
    return cast(AgentRuntime, request.app.state.agent_runtime)


def get_conversation_store(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ConversationStore:
    return ConversationStore(session)


def get_memory_store(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> MemoryStore:
    return MemoryStore(session)


def get_proactive_store(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProactiveStore:
    return ProactiveStore(session)


def get_memory_service(
    store: Annotated[MemoryStore, Depends(get_memory_store)],
    backend: Annotated[BackendClient, Depends(get_backend)],
) -> MemoryService:
    return MemoryService(store=store, backend=backend)


def get_proactive_engine(
    store: Annotated[ProactiveStore, Depends(get_proactive_store)],
    backend: Annotated[BackendClient, Depends(get_backend)],
    settings: SettingsDependency,
) -> ProactiveEngine:
    return build_proactive_engine(store=store, backend=backend, settings=settings)


def _parse_demo_uuid(value: str, header_name: str) -> UUID:
    try:
        return UUID(value)
    except (ValueError, AttributeError):
        raise ApiError(
            status_code=400,
            code="VALIDATION_FAILED",
            detail=f"{header_name} 必须是合法的 UUID。",
        ) from None


def parse_demo_actor(
    settings: Settings,
    customer_header: str | None,
    merchant_header: str | None,
) -> Actor:
    """解析仅限 local 的开发态主体；非 local 环境不信任任何 demo 头。"""

    if not settings.is_local:
        raise ApiError(
            status_code=401,
            code="UNAUTHENTICATED",
            detail="当前环境未启用开发态身份，请求未认证。",
        )

    customer = (customer_header or "").strip()
    merchant = (merchant_header or "").strip()
    if customer and merchant:
        raise ApiError(
            status_code=400,
            code="VALIDATION_FAILED",
            detail=f"只能携带 {DEMO_CUSTOMER_HEADER} 或 {DEMO_MERCHANT_HEADER} 其中一个。",
        )
    if not customer and not merchant:
        raise ApiError(
            status_code=401,
            code="UNAUTHENTICATED",
            detail="缺少开发态主体请求头。",
        )
    if customer:
        return Actor(
            actor_id=_parse_demo_uuid(customer, DEMO_CUSTOMER_HEADER),
            role="customer",
        )
    return Actor(
        actor_id=_parse_demo_uuid(merchant, DEMO_MERCHANT_HEADER),
        role="merchant",
    )


async def get_current_actor(
    request: Request,
    settings: SettingsDependency,
) -> Actor:
    return parse_demo_actor(
        settings,
        request.headers.get(DEMO_CUSTOMER_HEADER),
        request.headers.get(DEMO_MERCHANT_HEADER),
    )


def require_actor(role: ActorRole) -> Callable[..., Actor]:
    """生成要求特定主体角色的依赖；用于后续业务路由。"""

    async def dependency(actor: Annotated[Actor, Depends(get_current_actor)]) -> Actor:
        if actor.role != role:
            raise ApiError(
                status_code=403,
                code="FORBIDDEN",
                detail="当前主体无权访问该资源。",
            )
        return actor

    return dependency


async def require_internal_agent_token(
    request: Request,
    settings: SettingsDependency,
) -> None:
    """校验 Spring Boot 投递内部事件时使用的 `X-Internal-Token`。"""

    expected = settings.internal_agent_token.get_secret_value().encode()
    provided = request.headers.get(INTERNAL_TOKEN_HEADER, "").encode()
    if not provided or not secrets.compare_digest(provided, expected):
        raise ApiError(
            status_code=401,
            code="UNAUTHENTICATED",
            detail="内部服务令牌缺失或无效。",
        )

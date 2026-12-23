"""Agent 与内部事件路由装配。"""

from fastapi import APIRouter, Depends

from commerce_agent.api.dependencies import get_current_actor, require_internal_agent_token
from commerce_agent.api.routes import conversations, internal_events, memories, proactive

agent_router = APIRouter(
    prefix="/agent/v1",
    tags=["agent"],
    dependencies=[Depends(get_current_actor)],
)
agent_router.include_router(conversations.router, tags=["conversations"])
agent_router.include_router(memories.router, tags=["memories"])
agent_router.include_router(proactive.router, tags=["proactive"])

internal_router = APIRouter(
    prefix="/internal/v1",
    tags=["internal"],
    dependencies=[Depends(require_internal_agent_token)],
)
internal_router.include_router(internal_events.router, tags=["events"])

"""尚未承载业务路由的装配点；后续任务在此接入会话与事件接口。"""

from fastapi import APIRouter, Depends

from commerce_agent.api.dependencies import get_current_actor, require_internal_agent_token

agent_router = APIRouter(
    prefix="/agent/v1",
    tags=["agent"],
    dependencies=[Depends(get_current_actor)],
)

internal_router = APIRouter(
    prefix="/internal/v1",
    tags=["internal"],
    dependencies=[Depends(require_internal_agent_token)],
)

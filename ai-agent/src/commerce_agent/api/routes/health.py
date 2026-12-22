"""存活与就绪检查。"""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from commerce_agent.api.dependencies import get_database
from commerce_agent.api.errors import ApiError
from commerce_agent.db import Database

router = APIRouter(tags=["health"])
_LOGGER = logging.getLogger("commerce_agent.health")
_READINESS_TIMEOUT_SECONDS = 3.0


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadyResponse(BaseModel):
    status: Literal["ready"]


@router.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/readyz", response_model=ReadyResponse)
async def readyz(database: Annotated[Database, Depends(get_database)]) -> ReadyResponse:
    try:
        async with asyncio.timeout(_READINESS_TIMEOUT_SECONDS):
            await database.ping()
    except Exception as exc:  # noqa: BLE001 - 任何数据库异常都只暴露统一 503
        _LOGGER.warning("readiness_check_failed", extra={"errorType": type(exc).__name__})
        raise ApiError(
            status_code=503,
            code="SERVICE_UNAVAILABLE",
            detail="数据库暂不可用，服务尚未就绪。",
        ) from None
    return ReadyResponse(status="ready")

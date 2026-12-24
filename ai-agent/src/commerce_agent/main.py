"""FastAPI ASGI 入口。

启动：uvicorn commerce_agent.main:create_app --factory
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime

from fastapi import FastAPI

from commerce_agent import __version__
from commerce_agent.agents.registry import build_proactive_engine
from commerce_agent.api.errors import register_exception_handlers
from commerce_agent.api.middleware import RequestContextMiddleware
from commerce_agent.api.router import agent_router, internal_router
from commerce_agent.api.routes.health import router as health_router
from commerce_agent.clients import BackendClient
from commerce_agent.core.config import Settings
from commerce_agent.core.llm import build_llm_service
from commerce_agent.core.logging import configure_logging
from commerce_agent.db import Database
from commerce_agent.proactive.store import ProactiveStore
from commerce_agent.services.agent_runtime import AgentRuntime

_LOGGER = logging.getLogger("commerce_agent.scheduler")


async def _run_scheduler(database: Database, backend: BackendClient, settings: Settings) -> None:
    """单实例轮询：到期主动动作 + 商家经营提醒。

    多实例部署前应把调度迁移到共享队列/数据库锁；当前每个进程都会轮询，
    `dedupe_key` 唯一约束保证动作不会重复创建。
    """

    loop = asyncio.get_running_loop()
    next_merchant_scan = loop.time() + settings.agent_merchant_scan_interval_seconds
    while True:
        await asyncio.sleep(settings.agent_scheduler_interval_seconds)
        try:
            async with database.session() as session:
                store = ProactiveStore(session)
                engine = build_proactive_engine(store=store, backend=backend, settings=settings)
                now = datetime.now(UTC)
                await engine.run_scheduled(now)
                if loop.time() >= next_merchant_scan:
                    await engine.run_merchant_scan(now)
                    next_merchant_scan = loop.time() + settings.agent_merchant_scan_interval_seconds
                await session.commit()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 调度失败不能拖垮 HTTP 服务
            _LOGGER.warning(
                "proactive_scheduler_failed",
                extra={"errorType": type(exc).__name__},
            )


def create_app(settings: Settings | None = None) -> FastAPI:
    current_settings = settings or Settings()
    configure_logging("commerce-agent")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(current_settings.agent_database_url.get_secret_value())
        app.state.database = database
        backend: BackendClient | None = None
        scheduler_task: asyncio.Task[None] | None = None
        try:
            app.state.llm = build_llm_service(
                current_settings.llm_config(),
                fallback=current_settings.llm_fallback_config(),
            )
            backend = BackendClient(
                base_url=str(current_settings.backend_internal_url).rstrip("/"),
                internal_token=current_settings.internal_backend_token.get_secret_value(),
                timeout_seconds=current_settings.agent_tool_timeout_seconds,
                retry_attempts=current_settings.agent_tool_retry_attempts,
                allow_demo_headers=current_settings.is_local,
            )
            app.state.backend = backend
            app.state.agent_runtime = AgentRuntime(
                llm=app.state.llm,
                backend=backend,
                settings=current_settings,
            )
            if current_settings.agent_scheduler_enabled:
                scheduler_task = asyncio.create_task(
                    _run_scheduler(database, backend, current_settings)
                )
                app.state.scheduler_task = scheduler_task
            yield
        finally:
            if scheduler_task is not None:
                scheduler_task.cancel()
                with suppress(asyncio.CancelledError):
                    await scheduler_task
            if backend is not None:
                await backend.aclose()
            await database.dispose()

    app = FastAPI(
        title="Proactive Commerce AI Service",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = current_settings
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(agent_router)
    app.include_router(internal_router)
    return app

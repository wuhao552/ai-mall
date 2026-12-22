"""FastAPI ASGI 入口。

启动：uvicorn commerce_agent.main:create_app --factory
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from commerce_agent import __version__
from commerce_agent.api.errors import register_exception_handlers
from commerce_agent.api.middleware import RequestContextMiddleware
from commerce_agent.api.router import agent_router, internal_router
from commerce_agent.api.routes.health import router as health_router
from commerce_agent.core.config import Settings
from commerce_agent.core.llm import build_llm_service
from commerce_agent.core.logging import configure_logging
from commerce_agent.db import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    current_settings = settings or Settings()
    configure_logging("commerce-agent")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database = Database(current_settings.agent_database_url.get_secret_value())
        app.state.database = database
        try:
            app.state.llm = build_llm_service(current_settings.llm_config())
            yield
        finally:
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

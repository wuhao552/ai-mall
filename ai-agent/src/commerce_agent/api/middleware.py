"""请求 ID、访问日志与兜底 500 响应。"""

from __future__ import annotations

import logging
import re
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from commerce_agent.api.errors import internal_error_response
from commerce_agent.core.logging import (
    REQUEST_ID_HEADER,
    reset_request_id,
    set_request_id,
)

_LOGGER = logging.getLogger("commerce_agent.http")
_REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,128}")


class RequestContextMiddleware:
    """为每个 HTTP 请求绑定 requestId，并输出不包含请求体的访问日志。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        supplied = Headers(scope=scope).get(REQUEST_ID_HEADER)
        request_id = (
            supplied if supplied and _REQUEST_ID_PATTERN.fullmatch(supplied) else uuid4().hex
        )
        state = scope.get("state")
        if not isinstance(state, dict):
            state = {}
            scope["state"] = state
        state["request_id"] = request_id

        token = set_request_id(request_id)
        started = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started, status_code
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:  # noqa: BLE001 - 未处理异常统一转为不泄露细节的 500
            if response_started:
                raise
            _LOGGER.error("unhandled_exception", extra={"errorType": type(exc).__name__})
            response = internal_error_response(scope.get("path", ""))
            await response(scope, receive, send_wrapper)
        finally:
            _LOGGER.info(
                "request_completed",
                extra={
                    "method": scope.get("method"),
                    "path": scope.get("path"),
                    "statusCode": status_code,
                    "durationMs": round((time.perf_counter() - started) * 1000, 2),
                },
            )
            reset_request_id(token)

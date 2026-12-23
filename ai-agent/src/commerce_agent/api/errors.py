"""与 Spring Boot 语义一致的 RFC 9457 错误响应。"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from commerce_agent.core.logging import REQUEST_ID_HEADER, get_request_id

PROBLEM_MEDIA_TYPE = "application/problem+json"
PROBLEM_TYPE_BASE = "https://proactive-commerce.local/errors"

_LOGGER = logging.getLogger("commerce_agent.api")

_ERROR_TITLES = {
    "VALIDATION_FAILED": "Request validation failed",
    "UNAUTHENTICATED": "Authentication required",
    "FORBIDDEN": "Forbidden",
    "NOT_FOUND": "Resource not found",
    "CONFLICT": "Conflict",
    "DUPLICATE_CLIENT_MESSAGE": "Duplicate client message",
    "STALE_TARGET_VERSION": "Stale target version",
    "IDEMPOTENCY_CONFLICT": "Idempotency conflict",
    "METHOD_NOT_ALLOWED": "Method not allowed",
    "INTERNAL_ERROR": "Internal server error",
    "SERVICE_UNAVAILABLE": "Service unavailable",
}


class ApiError(Exception):
    """可安全返回给客户端的业务/协议错误。"""

    def __init__(
        self,
        status_code: int,
        code: str,
        detail: str,
        *,
        title: str | None = None,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.title = title or _ERROR_TITLES.get(code, "Request failed")
        self.detail = detail
        self.errors = errors
        super().__init__(detail)


def _problem_type(code: str) -> str:
    return f"{PROBLEM_TYPE_BASE}/{code.lower().replace('_', '-')}"


def _problem_response(
    *,
    status_code: int,
    code: str,
    title: str,
    detail: str,
    instance: str,
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": _problem_type(code),
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": instance,
        "code": code,
    }
    if errors:
        body["errors"] = errors
    return JSONResponse(
        content=body,
        status_code=status_code,
        headers=headers,
        media_type=PROBLEM_MEDIA_TYPE,
    )


def api_error_response(request: Request, exc: ApiError) -> JSONResponse:
    return _problem_response(
        status_code=exc.status_code,
        code=exc.code,
        title=exc.title,
        detail=exc.detail,
        instance=request.url.path,
        errors=exc.errors,
    )


def internal_error_response(instance: str) -> JSONResponse:
    return _problem_response(
        status_code=500,
        code="INTERNAL_ERROR",
        title=_ERROR_TITLES["INTERNAL_ERROR"],
        detail="服务内部错误，请稍后重试。",
        instance=instance,
    )


async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    return api_error_response(request, exc)


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {
            "field": ".".join(str(part) for part in error.get("loc", ())),
            "message": str(error.get("msg", "Invalid value")),
        }
        for error in exc.errors()
    ]
    return _problem_response(
        status_code=400,
        code="VALIDATION_FAILED",
        title=_ERROR_TITLES["VALIDATION_FAILED"],
        detail="请求参数校验失败。",
        instance=request.url.path,
        errors=errors,
    )


async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    status_code = exc.status_code
    if status_code == 404:
        code, detail = "NOT_FOUND", "资源不存在或尚未实现。"
    elif status_code == 405:
        code, detail = "METHOD_NOT_ALLOWED", "该路径不支持此 HTTP 方法。"
    elif status_code == 401:
        code, detail = "UNAUTHENTICATED", "请求未认证。"
    elif status_code == 403:
        code, detail = "FORBIDDEN", "无权访问该资源。"
    elif status_code == 422:
        code, detail = "VALIDATION_FAILED", "请求参数校验失败。"
    elif status_code == 503:
        code, detail = "SERVICE_UNAVAILABLE", "服务暂时不可用。"
    else:
        code = "HTTP_ERROR"
        detail = exc.detail if isinstance(exc.detail, str) and exc.detail else "请求失败。"
    return _problem_response(
        status_code=status_code,
        code=code,
        title=_ERROR_TITLES.get(code, "Request failed"),
        detail=detail,
        instance=request.url.path,
        headers=exc.headers,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    _LOGGER.error("unhandled_exception", extra={"errorType": type(exc).__name__})
    response = internal_error_response(request.url.path)
    request_id = getattr(request.state, "request_id", None) or get_request_id()
    if request_id:
        response.headers[REQUEST_ID_HEADER] = request_id
    return response


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)

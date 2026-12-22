"""结构化 JSON 日志与请求追踪上下文。"""

from __future__ import annotations

import json
import logging
import re
from contextvars import ContextVar, Token
from datetime import UTC, datetime

REQUEST_ID_HEADER = "X-Request-Id"
_LOGGER_NAME = "commerce_agent"
_EXTRA_FIELDS = ("method", "path", "statusCode", "durationMs", "errorType")
_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9._-]{12,}"),
    re.compile(
        r"(?i)\b(x-internal-token|x-api-key|authorization)\b"
        r"(\s*[:=]\s*)(?:(?:bearer|basic)\s+)?([^\s,;]+)"
    ),
)

_request_id: ContextVar[str | None] = ContextVar("commerce_agent_request_id", default=None)


def get_request_id() -> str | None:
    return _request_id.get()


def set_request_id(request_id: str) -> Token[str | None]:
    return _request_id.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    _request_id.reset(token)


def redact_secrets(value: str) -> str:
    redacted = _SECRET_PATTERNS[0].sub("***", value)
    return _SECRET_PATTERNS[1].sub(r"\1\2***", redacted)


class JsonFormatter(logging.Formatter):
    """单行 JSON 日志；只输出白名单扩展字段，不打印请求体或提示词。"""

    def __init__(self, service_name: str) -> None:
        super().__init__()
        self._service_name = service_name

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self._service_name,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        request_id = get_request_id()
        if request_id:
            payload["requestId"] = request_id
        for field in _EXTRA_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if record.exc_info and record.exc_info[0] is not None:
            payload["exceptionType"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(service_name: str = "commerce-agent") -> None:
    """配置 `commerce_agent` 日志树。重复调用会替换处理器，避免重复输出。"""

    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter(service_name))
    logger.addHandler(handler)

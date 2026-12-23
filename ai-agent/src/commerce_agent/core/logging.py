"""结构化 JSON 日志与请求追踪上下文。"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any

REQUEST_ID_HEADER = "X-Request-Id"
_LOGGER_NAME = "commerce_agent"
_EXTRA_FIELDS = (
    "method",
    "path",
    "statusCode",
    "durationMs",
    "errorType",
    "traceId",
    "toolName",
    "errorCode",
    "triggerType",
    "reason",
    "eventType",
    "conversationId",
    "policyVersion",
)
_SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9._-]{12,}"),
    re.compile(
        r"(?i)\b(x-internal-token|x-api-key|authorization)\b"
        r"(\s*[:=]\s*)(?:(?:bearer|basic)\s+)?([^\s,;]+)"
    ),
)
_CONTACT_PATTERNS = (
    re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),
    re.compile(r"(?<!\d)(?:\+?86[-\s]?)?1[3-9]\d{9}(?!\d)"),
    re.compile(r"(?<!\d)0\d{2,3}[-\s]?\d{7,8}(?!\d)"),
    re.compile(r"(?<!\w)\+\d{1,3}[-\s]?(?:\d[-\s]?){7,14}\d(?!\w)"),
)
_SENSITIVE_LOG_KEYS = frozenset(
    {
        "prompt",
        "systemprompt",
        "messages",
        "modelinput",
        "modeloutput",
        "rawprompt",
        "rawoutput",
        "rawcontent",
        "toolarguments",
        "toolresult",
        "completion",
        "content",
        "parts",
        "text",
        "authorization",
        "xinternaltoken",
        "xapikey",
        "internaltoken",
        "accesstoken",
        "refreshtoken",
        "apikey",
        "llmapikey",
        "token",
        "password",
        "secret",
    }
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


def redact_contact_info(value: str) -> str:
    """遮蔽邮箱、手机号、座机和带国际区号的电话号码。"""

    redacted = value
    for pattern in _CONTACT_PATTERNS:
        redacted = pattern.sub("***", redacted)
    return redacted


def redact_log_text(value: str) -> str:
    """日志文本通用脱敏：令牌/密钥以及联系方式。"""

    return redact_contact_info(redact_secrets(value))


def _normalize_log_key(key: object) -> str:
    return str(key).lower().replace("_", "").replace("-", "")


def _redact_log_value(value: Any, *, _depth: int) -> Any:
    if _depth > 8:
        return "***"
    if isinstance(value, Mapping):
        return redact_log_payload(value, _depth=_depth)
    if isinstance(value, (list, tuple)):
        return [_redact_log_value(item, _depth=_depth + 1) for item in value]
    if isinstance(value, str):
        return redact_log_text(value)
    return value


def redact_log_payload(payload: Mapping[str, Any], *, _depth: int = 0) -> dict[str, Any]:
    """递归脱敏待写入日志的结构化数据。

    提示词、模型原始输入输出、工具原始参数/结果和令牌类字段直接替换为 `***`；
    其他字符串值也经过令牌与联系方式脱敏。
    """

    if _depth > 8:
        return {"truncated": "***"}
    result: dict[str, Any] = {}
    for key, value in payload.items():
        normalized = _normalize_log_key(key)
        if normalized in _SENSITIVE_LOG_KEYS:
            result[str(key)] = "***"
        else:
            result[str(key)] = _redact_log_value(value, _depth=_depth + 1)
    return result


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
            "message": redact_log_text(record.getMessage()),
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
        return json.dumps(redact_log_payload(payload), ensure_ascii=False, default=str)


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

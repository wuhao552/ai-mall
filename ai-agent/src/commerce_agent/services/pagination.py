"""不透明游标分页辅助。"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from commerce_agent.api.errors import ApiError


@dataclass(slots=True)
class PageResult:
    items: list[Any]
    next_cursor: str | None = None


def encode_cursor(*parts: str) -> str:
    payload = json.dumps(list(parts), ensure_ascii=False, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(payload).decode().rstrip("=")


def decode_cursor(cursor: str | None, expected_parts: int) -> list[str] | None:
    if cursor is None or cursor == "":
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode()).decode()
        parsed = json.loads(decoded)
    except Exception:
        raise _invalid_cursor() from None
    if (
        not isinstance(parsed, list)
        or len(parsed) != expected_parts
        or not all(isinstance(part, str) and part for part in parsed)
    ):
        raise _invalid_cursor()
    return parsed


def _invalid_cursor() -> ApiError:
    return ApiError(status_code=400, code="VALIDATION_FAILED", detail="cursor 无效。")


def decode_time_id_cursor(cursor: str | None) -> tuple[datetime, UUID] | None:
    """解码形如 `(ISO 时间, UUID)` 的游标，用于按时间 + ID 降序分页。"""

    parts = decode_cursor(cursor, 2)
    if parts is None:
        return None
    try:
        parsed = datetime.fromisoformat(parts[0])
    except ValueError:
        raise _invalid_cursor() from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise _invalid_cursor()
    try:
        identifier = UUID(parts[1])
    except ValueError:
        raise _invalid_cursor() from None
    return parsed.astimezone(UTC), identifier

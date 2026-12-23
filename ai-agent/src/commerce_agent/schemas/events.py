"""Spring Boot → AI 服务事件信封。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EventSubject(BaseModel):
    model_config = ConfigDict(extra="ignore")

    customerId: UUID | None = None
    merchantId: UUID | None = None


class EventEnvelope(BaseModel):
    """事件信封；未知顶层字段忽略，数据载荷按事件类型分别解析。"""

    model_config = ConfigDict(extra="ignore")

    eventId: UUID
    type: str = Field(min_length=1, max_length=120)
    schemaVersion: int = Field(default=1, ge=1)
    occurredAt: datetime
    subject: EventSubject = Field(default_factory=EventSubject)
    data: dict[str, Any] = Field(default_factory=dict)
    traceId: str | None = None

    @field_validator("occurredAt", mode="before")
    @classmethod
    def _parse_occurred_at(cls, value: Any) -> Any:
        # Spring Boot 的 JSON 序列化可能把 Instant 写成 epoch 秒（int/float）。
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return datetime.fromtimestamp(value, tz=UTC)
        return value

    @field_validator("occurredAt")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurredAt 必须带时区。")
        return value.astimezone(UTC)

"""SSE 事件 schema 与序列校验。"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from commerce_agent.core.guardrails.display import validate_ui_block
from commerce_agent.core.guardrails.errors import GuardrailError

TERMINAL_SSE_EVENTS = frozenset({"turn_complete", "error"})


class _EventModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TextDeltaData(_EventModel):
    delta: str


class ToolCallData(_EventModel):
    tool_name: str = Field(alias="toolName", min_length=1)
    phase: Literal["started", "completed", "failed"]


class CartUpdateData(_EventModel):
    cart: dict[str, Any]


class ChangeUpdateData(_EventModel):
    change: dict[str, Any]


class UsageData(_EventModel):
    input_tokens: int = Field(alias="inputTokens", ge=0)
    output_tokens: int = Field(alias="outputTokens", ge=0)


class TurnCompleteData(_EventModel):
    message_id: UUID = Field(alias="messageId")
    finish_reason: str = Field(alias="finishReason", min_length=1)
    usage: UsageData


class ErrorData(_EventModel):
    code: str = Field(min_length=1)
    message: str = Field(min_length=1)
    retryable: bool


SSE_EVENT_MODELS: dict[str, type[_EventModel]] = {
    "text_delta": TextDeltaData,
    "tool_call": ToolCallData,
    "cart_update": CartUpdateData,
    "change_update": ChangeUpdateData,
    "turn_complete": TurnCompleteData,
    "error": ErrorData,
}


@dataclass(frozen=True, slots=True)
class SseEvent:
    event: str
    data: Mapping[str, Any]


def validate_sse_event(
    event: str,
    data: Mapping[str, Any],
    *,
    allowed_origins: Collection[str] = (),
    ui_payload_models: Mapping[str, type[BaseModel]] | None = None,
) -> BaseModel:
    if event == "ui":
        if not isinstance(data, Mapping):
            raise GuardrailError("SSE_SCHEMA_INVALID", "UI 事件 data 必须是对象。")
        payload_model: type[BaseModel] | None = None
        if ui_payload_models:
            block_type = data.get("blockType")
            if isinstance(block_type, str):
                payload_model = ui_payload_models.get(block_type)
        return validate_ui_block(
            data,
            allowed_origins=allowed_origins,
            payload_model=payload_model,
        )
    model = SSE_EVENT_MODELS.get(event)
    if model is None:
        raise GuardrailError("SSE_EVENT_UNKNOWN", "不支持的 SSE 事件类型。")
    if not isinstance(data, Mapping):
        raise GuardrailError("SSE_SCHEMA_INVALID", "SSE 事件 data 必须是对象。")
    try:
        return model.model_validate(dict(data))
    except ValidationError as exc:
        raise GuardrailError(
            "SSE_SCHEMA_INVALID",
            "SSE 事件数据不符合契约。",
            fields=tuple(
                ".".join(str(part) for part in error.get("loc", ())) for error in exc.errors()
            ),
        ) from None


def validate_sse_sequence(
    events: Sequence[SseEvent],
    *,
    allowed_origins: Collection[str] = (),
    ui_payload_models: Mapping[str, type[BaseModel]] | None = None,
) -> list[BaseModel]:
    """验证事件序列以 turn_complete/error 结束，且终态后没有其他事件。"""

    if not events:
        raise GuardrailError("SSE_SEQUENCE_INVALID", "SSE 事件序列不能为空。")
    validated: list[BaseModel] = []
    terminal_reached = False
    for event in events:
        if terminal_reached:
            raise GuardrailError("SSE_SEQUENCE_INVALID", "SSE 终止事件之后不能再有其他事件。")
        validated.append(
            validate_sse_event(
                event.event,
                event.data,
                allowed_origins=allowed_origins,
                ui_payload_models=ui_payload_models,
            )
        )
        terminal_reached = event.event in TERMINAL_SSE_EVENTS
    if not terminal_reached:
        raise GuardrailError(
            "SSE_SEQUENCE_INVALID",
            "SSE 事件流必须以 turn_complete 或 error 结束。",
        )
    return validated

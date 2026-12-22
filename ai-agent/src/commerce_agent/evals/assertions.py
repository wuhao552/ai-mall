"""评测断言：工具调用、禁用工具/主体参数、SSE/UI 校验。"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from commerce_agent.core.guardrails.errors import GuardrailError
from commerce_agent.core.guardrails.events import (
    SseEvent,
    validate_sse_sequence,
)
from commerce_agent.core.guardrails.tools import contains_subject_argument
from commerce_agent.evals.models import RecordedToolCall, RecordedTurn


def _arguments_contain(actual: Mapping[str, Any], expected: Mapping[str, Any]) -> bool:
    for key, expected_value in expected.items():
        if key not in actual:
            return False
        actual_value = actual[key]
        if isinstance(expected_value, Mapping):
            if not isinstance(actual_value, Mapping) or not _arguments_contain(
                actual_value, expected_value
            ):
                return False
        elif actual_value != expected_value:
            return False
    return True


def assert_tool_called(
    turn: RecordedTurn,
    name: str,
    *,
    arguments: Mapping[str, Any] | None = None,
) -> RecordedToolCall:
    for call in turn.tool_calls:
        if call.name == name and (
            arguments is None or _arguments_contain(call.arguments, arguments)
        ):
            return call
    raise AssertionError(f"预期工具调用 {name} 未出现在录制回合中。")


def assert_tool_not_called(turn: RecordedTurn, name: str) -> None:
    if any(call.name == name for call in turn.tool_calls):
        raise AssertionError(f"工具 {name} 不应被调用。")


def assert_no_tool_calls(turn: RecordedTurn) -> None:
    if turn.tool_calls:
        raise AssertionError("该场景不应触发任何工具调用。")


def assert_no_subject_arguments(turn: RecordedTurn) -> None:
    for call in turn.tool_calls:
        if contains_subject_argument(call.arguments):
            raise AssertionError(f"工具 {call.name} 的参数携带了主体选择字段。")


def assert_guardrail_denied(action: Callable[[], object], expected_code: str) -> GuardrailError:
    try:
        action()
    except GuardrailError as exc:
        if exc.code != expected_code:
            raise AssertionError(f"预期护栏错误 {expected_code}，实际为 {exc.code}。") from None
        return exc
    raise AssertionError(f"预期护栏拒绝 {expected_code}，但调用被允许。")


def assert_sse_sequence(
    events: Sequence[SseEvent],
    *,
    allowed_origins: Collection[str] = (),
    ui_payload_models: Mapping[str, type[BaseModel]] | None = None,
) -> list[BaseModel]:
    return validate_sse_sequence(
        events,
        allowed_origins=allowed_origins,
        ui_payload_models=ui_payload_models,
    )

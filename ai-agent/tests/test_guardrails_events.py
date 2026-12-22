from uuid import uuid4

import pytest

from commerce_agent.core.guardrails.errors import GuardrailError
from commerce_agent.core.guardrails.events import (
    SseEvent,
    validate_sse_event,
    validate_sse_sequence,
)


def _turn_complete() -> SseEvent:
    return SseEvent(
        "turn_complete",
        {
            "messageId": str(uuid4()),
            "finishReason": "stop",
            "usage": {"inputTokens": 10, "outputTokens": 2},
        },
    )


def _assert_code(exc_info: pytest.ExceptionInfo[GuardrailError], code: str) -> None:
    assert exc_info.value.code == code


def test_valid_sse_sequence_ends_with_terminal_event() -> None:
    events = [
        SseEvent("text_delta", {"delta": "Found coffee."}),
        SseEvent("tool_call", {"toolName": "search_products", "phase": "started"}),
        SseEvent("tool_call", {"toolName": "search_products", "phase": "completed"}),
        SseEvent(
            "ui",
            {
                "blockType": "product_cards",
                "payload": {"items": [{"imageUrl": "/media/products/coffee.webp"}]},
            },
        ),
        _turn_complete(),
    ]

    validated = validate_sse_sequence(events)

    assert len(validated) == 5
    assert validate_sse_event("text_delta", {"delta": "x"})


def test_error_event_is_a_valid_terminal_event() -> None:
    events = [
        SseEvent("text_delta", {"delta": "partial"}),
        SseEvent("error", {"code": "MODEL_TIMEOUT", "message": "请重试", "retryable": True}),
    ]

    assert len(validate_sse_sequence(events)) == 2


def test_sequence_requires_terminal_event_and_no_events_after_it() -> None:
    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_sequence([])
    _assert_code(exc_info, "SSE_SEQUENCE_INVALID")

    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_sequence([SseEvent("text_delta", {"delta": "still streaming"})])
    _assert_code(exc_info, "SSE_SEQUENCE_INVALID")

    terminal = _turn_complete()
    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_sequence([terminal, SseEvent("text_delta", {"delta": "after terminal"})])
    _assert_code(exc_info, "SSE_SEQUENCE_INVALID")


def test_unknown_events_and_extra_or_snake_case_fields_are_rejected() -> None:
    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_event("heartbeat", {})
    _assert_code(exc_info, "SSE_EVENT_UNKNOWN")

    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_event(
            "tool_call", {"toolName": "search_products", "phase": "started", "args": {}}
        )
    _assert_code(exc_info, "SSE_SCHEMA_INVALID")

    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_event("text_delta", {"delta": "x", "extra": True})
    _assert_code(exc_info, "SSE_SCHEMA_INVALID")

    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_event(
            "turn_complete",
            {
                "message_id": str(uuid4()),
                "finishReason": "stop",
                "usage": {"inputTokens": 1, "outputTokens": 1},
            },
        )
    _assert_code(exc_info, "SSE_SCHEMA_INVALID")


def test_ui_event_rejects_external_or_unsafe_urls() -> None:
    with pytest.raises(GuardrailError) as exc_info:
        validate_sse_event(
            "ui",
            {
                "blockType": "product_cards",
                "payload": {"items": [{"imageUrl": "https://evil.example/image.png"}]},
            },
        )
    _assert_code(exc_info, "URL_NOT_ALLOWED")

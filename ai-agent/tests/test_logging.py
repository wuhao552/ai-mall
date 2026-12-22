import json
import logging

from commerce_agent.core.logging import (
    JsonFormatter,
    configure_logging,
    get_request_id,
    redact_contact_info,
    redact_log_payload,
    redact_log_text,
    redact_secrets,
    reset_request_id,
    set_request_id,
)


def _record(message: str = "hello") -> logging.LogRecord:
    return logging.LogRecord(
        name="commerce_agent.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=None,
    )


def test_json_formatter_outputs_structured_fields_and_request_id() -> None:
    record = _record("request_completed")
    record.method = "GET"
    record.path = "/healthz"
    record.statusCode = 200
    record.durationMs = 1.25
    record.prompt = "must never be logged"
    record.errorType = "RuntimeError"

    token = set_request_id("req-123")
    try:
        payload = json.loads(JsonFormatter("commerce-agent").format(record))
    finally:
        reset_request_id(token)

    assert payload["service"] == "commerce-agent"
    assert payload["level"] == "INFO"
    assert payload["message"] == "request_completed"
    assert payload["requestId"] == "req-123"
    assert payload["method"] == "GET"
    assert payload["path"] == "/healthz"
    assert payload["statusCode"] == 200
    assert payload["durationMs"] == 1.25
    assert payload["errorType"] == "RuntimeError"
    assert "timestamp" in payload
    assert "prompt" not in payload


def test_json_formatter_redacts_secrets_in_messages() -> None:
    record = _record(
        "key=sk-ws-H.test-secret-token "
        "X-Internal-Token: internal-secret "
        "Authorization: Bearer bearer-secret"
    )

    payload = json.loads(JsonFormatter("commerce-agent").format(record))

    message = payload["message"]
    assert "sk-ws-H" not in message
    assert "internal-secret" not in message
    assert "bearer-secret" not in message
    assert "***" in message


def test_redact_secrets_handles_direct_input() -> None:
    redacted = redact_secrets("sk-ws-abcdefghijklmnop and X-Api-Key: value-123")

    assert "abcdefghijklmnop" not in redacted
    assert "value-123" not in redacted


def test_redact_contact_info_hides_email_and_phone_numbers() -> None:
    text = "买家 buyer@example.com，手机 13800138000，座机 010-12345678，国际 +86 13900139000"

    redacted = redact_contact_info(text)

    assert "buyer@example.com" not in redacted
    assert "13800138000" not in redacted
    assert "010-12345678" not in redacted
    assert "13900139000" not in redacted


def test_redact_log_text_combines_secret_and_contact_redaction() -> None:
    redacted = redact_log_text("key=sk-ws-abcdefghijklmnop email=ops@example.com")

    assert "abcdefghijklmnop" not in redacted
    assert "ops@example.com" not in redacted


def test_redact_log_payload_drops_prompt_and_raw_content_fields_recursively() -> None:
    payload = {
        "prompt": "raw system prompt with secret instructions",
        "messages": [{"content": "raw user content"}],
        "toolArguments": {"query": "coffee"},
        "authorization": "Bearer token-value",
        "safe": "order placed",
        "nested": {
            "items": [
                {"note": "call 13800138000", "email": "buyer@example.com"},
                ["nested", "buyer2@example.com"],
            ]
        },
    }

    redacted = redact_log_payload(payload)

    assert redacted["prompt"] == "***"
    assert redacted["messages"] == "***"
    assert redacted["toolArguments"] == "***"
    assert redacted["authorization"] == "***"
    assert redacted["safe"] == "order placed"
    serialized = json.dumps(redacted, ensure_ascii=False)
    assert "raw system prompt" not in serialized
    assert "raw user content" not in serialized
    assert "13800138000" not in serialized
    assert "buyer@example.com" not in serialized
    assert "buyer2@example.com" not in serialized


def test_json_formatter_redacts_contact_info_in_messages() -> None:
    record = _record("buyer@example.com called 13800138000")

    payload = json.loads(JsonFormatter("commerce-agent").format(record))

    assert "buyer@example.com" not in payload["message"]
    assert "13800138000" not in payload["message"]


def test_request_id_context_is_reset() -> None:
    assert get_request_id() is None

    token = set_request_id("req-1")
    assert get_request_id() == "req-1"
    reset_request_id(token)

    assert get_request_id() is None


def test_configure_logging_is_idempotent() -> None:
    configure_logging("commerce-agent")
    configure_logging("commerce-agent")

    logger = logging.getLogger("commerce_agent")
    assert len(logger.handlers) == 1
    assert isinstance(logger.handlers[0].formatter, JsonFormatter)
    assert logger.propagate is False

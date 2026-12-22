from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

from commerce_agent.core.guardrails.display import (
    UiBlockEnvelope,
    validate_display_url,
    validate_ui_block,
)
from commerce_agent.core.guardrails.errors import GuardrailError


class CardPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[dict[str, Any]]


def _assert_code(exc_info: pytest.ExceptionInfo[GuardrailError], code: str) -> None:
    assert exc_info.value.code == code


def test_internal_paths_and_explicitly_allowed_origins_only() -> None:
    assert validate_display_url("/media/products/coffee.webp") == "/media/products/coffee.webp"
    assert validate_display_url("/checkout?source=cart") == "/checkout?source=cart"
    allowed = validate_display_url(
        "https://shop.example/checkout",
        allowed_origins=["https://shop.example/"],
    )
    assert allowed == "https://shop.example/checkout"

    with pytest.raises(GuardrailError) as exc_info:
        validate_display_url("https://evil.example/checkout")
    _assert_code(exc_info, "URL_NOT_ALLOWED")


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "data:text/html,hi",
        "//evil.example/path",
        "/a/../secret",
        "/%2e%2e/secret",
        "/a\\b",
        "/a b",
        "https://user:pass@shop.example/checkout",
    ],
)
def test_rejects_unsafe_or_malformed_urls(url: str) -> None:
    with pytest.raises(GuardrailError) as exc_info:
        validate_display_url(url, allowed_origins=["https://shop.example"])
    _assert_code(exc_info, "URL_NOT_ALLOWED")


def test_ui_block_envelope_url_whitelist_and_payload_schema() -> None:
    block = {
        "blockType": "product_cards",
        "payload": {
            "items": [{"productId": "product-1", "imageUrl": "/media/products/coffee.webp"}]
        },
    }
    validated = validate_ui_block(block, payload_model=CardPayload)
    assert isinstance(validated, UiBlockEnvelope)
    assert validated.block_type == "product_cards"

    with pytest.raises(GuardrailError) as exc_info:
        validate_ui_block({"blockType": "unknown_block", "payload": {}})
    _assert_code(exc_info, "UI_SCHEMA_INVALID")

    with pytest.raises(GuardrailError) as exc_info:
        validate_ui_block({"blockType": "product_cards", "payload": {}, "debug": True})
    _assert_code(exc_info, "UI_SCHEMA_INVALID")

    with pytest.raises(GuardrailError) as exc_info:
        validate_ui_block(
            {
                "blockType": "product_cards",
                "payload": {
                    "items": [],
                    "imageUrl": "https://evil.example/image.png",
                },
            }
        )
    _assert_code(exc_info, "URL_NOT_ALLOWED")

    with pytest.raises(GuardrailError) as exc_info:
        validate_ui_block(
            {"blockType": "product_cards", "payload": {"items": [], "debug": True}},
            payload_model=CardPayload,
        )
    _assert_code(exc_info, "UI_SCHEMA_INVALID")

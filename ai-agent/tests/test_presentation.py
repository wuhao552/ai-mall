from __future__ import annotations

import copy
from uuid import uuid4

import pytest

from commerce_agent.agents.merchant.tools import build_merchant_tools
from commerce_agent.agents.shopping.tools import (
    PresentProductCardsArgs,
    PresentShoppingPlanArgs,
    ProductSelection,
    ShoppingPlanStepArgs,
    build_shopping_tools,
    present_product_cards,
    present_shopping_plan,
)
from commerce_agent.clients import BackendActor
from commerce_agent.core.config import Settings
from commerce_agent.core.guardrails import validate_ui_block
from commerce_agent.schemas.ui import UI_PAYLOAD_MODELS
from commerce_agent.services.presentation import (
    build_product_card,
    build_product_comparison,
)
from commerce_agent.services.tooling import (
    DENIED_TOOL_NAMES,
    ToolContext,
    ToolError,
)
from tests.fakes import (
    BASE_TIME,
    CUSTOMER_ID,
    PRODUCT_ID,
    VARIANT_ID,
    FakeBackend,
    make_conversation,
    make_user_message,
    product_detail,
)


def _second_product() -> dict:
    product = copy.deepcopy(product_detail())
    product["id"] = "10000000-0000-4000-8000-000000000002"
    product["title"] = "拾光 Playroom 太阳系科普海报套装（4 张）"
    product["attributes"] = {"brand": "拾光", "theme": "太空"}
    product["variants"] = [
        {
            "id": "20000000-0000-4000-8000-000000000010",
            "sku": "SG-POSTER-001",
            "title": "4 张套装",
            "attributes": {"color": "多色"},
            "priceMinor": 6900,
            "currency": "CNY",
            "available": True,
        }
    ]
    return product


def test_product_card_uses_backend_facts_and_rejects_unknown_variant() -> None:
    product = product_detail()
    card = build_product_card(product, variant_id=str(VARIANT_ID), reason="适合新手")

    assert card["productId"] == str(PRODUCT_ID)
    assert card["variantId"] == str(VARIANT_ID)
    assert card["title"] == "拾光 Signature 意式半自动咖啡机"
    assert card["variantTitle"] == "哑光黑 · 15 巴"
    assert card["priceMinor"] == 159900
    assert card["currency"] == "CNY"
    assert card["available"] is True
    assert card["imageUrl"] == "/media/products/coffee-machine.webp"
    assert card["reason"] == "适合新手"

    with pytest.raises(ValueError):
        build_product_card(product, variant_id=str(uuid4()))


def test_product_comparison_aligns_attributes_and_missing_values() -> None:
    products = [product_detail(), _second_product()]
    cards, attributes = build_product_comparison(products)

    assert [card["priceMinor"] for card in cards] == [159900, 6900]
    labels = {row["label"]: row["values"] for row in attributes}
    assert labels["品牌"] == ["拾光", "拾光"]
    assert labels["主题"] == [None, "太空"]
    assert labels["颜色"] == ["黑色", "多色"]


async def test_shopping_plan_totals_from_backend_and_requires_read_entities(
    settings: Settings,
) -> None:
    backend = FakeBackend()
    ctx = ToolContext(
        actor=BackendActor("customer", CUSTOMER_ID),
        conversation=make_conversation(),
        user_message=make_user_message(),
        backend=backend,
        settings=settings,
        memory_service=None,
        now=BASE_TIME,
    )
    ctx.seen_products.add(str(PRODUCT_ID))
    ctx.seen_variants.add(str(VARIANT_ID))
    args = PresentShoppingPlanArgs(
        title="入门咖啡角",
        intro="预算内的第一杯",
        steps=[
            ShoppingPlanStepArgs(
                label="咖啡机",
                detail="15 巴泵压",
                productId=PRODUCT_ID,
                variantId=VARIANT_ID,
            )
        ],
    )

    outcome = await present_shopping_plan(ctx, args)
    payload = outcome.ui_blocks[0][1]

    assert payload["totalMinor"] == 159900
    assert payload["currency"] == "CNY"
    assert payload["steps"][0]["item"]["priceMinor"] == 159900
    validate_ui_block(
        {"blockType": "shopping_plan", "payload": payload},
        allowed_origins=(settings.frontend_origin,),
        payload_model=UI_PAYLOAD_MODELS["shopping_plan"],
    )

    fresh = ToolContext(
        actor=BackendActor("customer", CUSTOMER_ID),
        conversation=make_conversation(),
        user_message=make_user_message(),
        backend=backend,
        settings=settings,
        memory_service=None,
        now=BASE_TIME,
    )
    with pytest.raises(ToolError) as exc_info:
        await present_shopping_plan(fresh, args)
    assert exc_info.value.code == "PRODUCT_NOT_READ"


def test_tool_registries_exclude_approval_and_direct_write_tools() -> None:
    shopping = build_shopping_tools().names
    merchant = build_merchant_tools().names

    assert {"search_products", "add_to_cart", "present_shopping_plan"} <= shopping
    assert {
        "get_analytics_overview",
        "create_staged_change",
        "present_change_preview",
    } <= merchant
    assert not ((shopping | merchant) & DENIED_TOOL_NAMES)
    assert "create_staged_change" not in shopping
    assert "approve_staged_change" not in merchant
    assert "reject_staged_change" not in merchant
    assert "update_inventory" not in merchant


async def test_present_product_cards_requires_prior_read(settings: Settings) -> None:
    ctx = ToolContext(
        actor=BackendActor("customer", CUSTOMER_ID),
        conversation=make_conversation(),
        user_message=make_user_message(),
        backend=FakeBackend(),
        settings=settings,
        memory_service=None,
        now=BASE_TIME,
    )
    args = PresentProductCardsArgs(
        items=[ProductSelection(productId=PRODUCT_ID, variantId=VARIANT_ID, reason="适合新手")]
    )

    with pytest.raises(ToolError) as exc_info:
        await present_product_cards(ctx, args)

    assert exc_info.value.code == "PRODUCT_NOT_READ"

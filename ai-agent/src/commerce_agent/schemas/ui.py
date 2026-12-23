"""结构化展示块 payload schema。

字段与 `docs/api-and-events.md` 3.1 及前端 `BlockPayloads` 一致。
这些模型由服务端构造、在任何 SSE 事件发出前校验；模型提供的展示字段不会直接进入这里。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class _StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProductCard(_StrictPayload):
    productId: str = Field(min_length=1, max_length=64)
    variantId: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=500)
    variantTitle: str = Field(default="", max_length=500)
    imageUrl: str | None = None
    priceMinor: int = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    available: bool
    reason: str | None = Field(default=None, max_length=500)


class ProductCardsPayload(_StrictPayload):
    items: list[ProductCard]


class ComparisonAttribute(_StrictPayload):
    label: str = Field(min_length=1, max_length=100)
    values: list[str | None]


class ProductComparisonPayload(_StrictPayload):
    items: list[ProductCard]
    attributes: list[ComparisonAttribute]


class ShoppingPlanStep(_StrictPayload):
    label: str = Field(min_length=1, max_length=120)
    detail: str | None = Field(default=None, max_length=500)
    item: ProductCard


class ShoppingPlanPayload(_StrictPayload):
    title: str = Field(min_length=1, max_length=200)
    intro: str | None = Field(default=None, max_length=1000)
    steps: list[ShoppingPlanStep]
    totalMinor: int = Field(ge=0)
    budgetMinor: int | None = Field(default=None, ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class OrderSummaryPayload(_StrictPayload):
    order: dict[str, Any]


class CheckoutHandoffPayload(_StrictPayload):
    checkoutUrl: str
    cart: dict[str, Any]


class StorePolicyPayload(_StrictPayload):
    type: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=20000)


class CartSnapshotPayload(_StrictPayload):
    cart: dict[str, Any]


class ChangePreviewPayload(_StrictPayload):
    change: dict[str, Any]


class AnalyticsSummaryPayload(_StrictPayload):
    from_: str = Field(alias="from")
    to: str
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    metrics: dict[str, Any]
    definitions: list[dict[str, Any]]


class InventorySummaryPayload(_StrictPayload):
    items: list[dict[str, Any]]


UI_PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    "product_cards": ProductCardsPayload,
    "product_comparison": ProductComparisonPayload,
    "shopping_plan": ShoppingPlanPayload,
    "order_summary": OrderSummaryPayload,
    "checkout_handoff": CheckoutHandoffPayload,
    "store_policy": StorePolicyPayload,
    "cart_snapshot": CartSnapshotPayload,
    "change_preview": ChangePreviewPayload,
    "analytics_summary": AnalyticsSummaryPayload,
    "inventory_summary": InventorySummaryPayload,
}

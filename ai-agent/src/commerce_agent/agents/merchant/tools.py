"""商家 Agent 工具：经营读取 + 仅创建待审批变更 + 展示补全。

批准、拒绝和直接改商品/价格/库存/促销的工具永远不在此列表中。
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from commerce_agent.services.timefmt import iso_utc
from commerce_agent.services.tooling import (
    ToolContext,
    ToolError,
    ToolOutcome,
    ToolRegistry,
    ToolSpec,
    idempotency_key_for,
)

_CHANGE_TYPE_TO_TARGET = {
    "PRODUCT_UPDATE": "PRODUCT",
    "VARIANT_PRICE_UPDATE": "PRODUCT_VARIANT",
    "INVENTORY_ADJUST": "PRODUCT_VARIANT",
    "PROMOTION_UPSERT": "MARKETING_ITEM",
    "CAMPAIGN_UPSERT": "MARKETING_ITEM",
}
_NEW_MARKETING_TYPES = frozenset({"PROMOTION_UPSERT", "CAMPAIGN_UPSERT"})
_PRODUCT_TARGET_TYPES = frozenset({"PRODUCT_UPDATE"})
_VARIANT_TARGET_TYPES = frozenset({"VARIANT_PRICE_UPDATE", "INVENTORY_ADJUST"})


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmptyArgs(_Strict):
    pass


class AnalyticsArgs(_Strict):
    days: int = Field(default=7, ge=1, le=90, description="时间范围（天），从当前时刻往前")


class ListProductsArgs(_Strict):
    q: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    status: Literal["DRAFT", "ACTIVE", "ARCHIVED"] | None = None
    limit: int = Field(default=20, ge=1, le=100)


class MerchantGetProductArgs(_Strict):
    productId: UUID


class ListInventoryArgs(_Strict):
    limit: int = Field(default=100, ge=1, le=100)


class ListMarketingArgs(_Strict):
    limit: int = Field(default=20, ge=1, le=100)


class ListChangesArgs(_Strict):
    status: Literal["PENDING", "APPLIED", "REJECTED", "EXPIRED"] | None = None
    limit: int = Field(default=20, ge=1, le=100)


class GetChangeArgs(_Strict):
    changeId: UUID


class CreateChangeArgs(_Strict):
    changeType: Literal[
        "PRODUCT_UPDATE",
        "VARIANT_PRICE_UPDATE",
        "INVENTORY_ADJUST",
        "PROMOTION_UPSERT",
        "CAMPAIGN_UPSERT",
    ]
    targetId: UUID | None = None
    proposedPayload: dict[str, Any]
    rationale: str = Field(min_length=1, max_length=1000)
    baseVersion: int | None = Field(default=None, ge=1)


class PresentChangePreviewArgs(_Strict):
    changeId: UUID


class PresentAnalyticsSummaryArgs(_Strict):
    days: int | None = Field(default=None, ge=1, le=90)


class AnalyticsOverviewOut(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    merchantId: str
    from_: str = Field(alias="from")
    to: str
    timezone: str
    currency: str
    metrics: dict[str, Any]
    definitions: list[dict[str, Any]]


class ProductPerformanceOut(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    merchantId: str
    from_: str = Field(alias="from")
    to: str
    timezone: str
    currency: str
    items: list[dict[str, Any]]
    definitions: list[dict[str, Any]]


class ProductOut(BaseModel):
    product: dict[str, Any]


class ProductsOut(BaseModel):
    items: list[dict[str, Any]]
    nextCursor: str | None = None


class InventoryOut(BaseModel):
    items: list[dict[str, Any]]
    nextCursor: str | None = None


class MarketingOut(BaseModel):
    items: list[dict[str, Any]]
    nextCursor: str | None = None


class ChangesOut(BaseModel):
    items: list[dict[str, Any]]
    nextCursor: str | None = None


class ChangeOut(BaseModel):
    change: dict[str, Any]


class PoliciesOut(BaseModel):
    policies: list[dict[str, Any]]


class PresentedOut(BaseModel):
    presented: int


def _range(ctx: ToolContext, days: int) -> tuple[str, str]:
    to = ctx.now
    return iso_utc(to - timedelta(days=days)), iso_utc(to)


def _merchant_id(ctx: ToolContext) -> UUID:
    return ctx.actor.actor_id


async def get_analytics_overview(ctx: ToolContext, args: AnalyticsArgs) -> ToolOutcome:
    from_iso, to_iso = _range(ctx, args.days)
    data = await ctx.backend.get_analytics_overview(
        ctx.actor, _merchant_id(ctx), from_iso=from_iso, to_iso=to_iso
    )
    ctx.seen_analytics = True
    ctx.analytics_range = (from_iso, to_iso)
    return ToolOutcome(data=AnalyticsOverviewOut.model_validate(data))


async def get_product_performance(ctx: ToolContext, args: AnalyticsArgs) -> ToolOutcome:
    from_iso, to_iso = _range(ctx, args.days)
    data = await ctx.backend.get_product_performance(
        ctx.actor, _merchant_id(ctx), from_iso=from_iso, to_iso=to_iso
    )
    return ToolOutcome(data=ProductPerformanceOut.model_validate(data))


async def list_products(ctx: ToolContext, args: ListProductsArgs) -> ToolOutcome:
    page = await ctx.backend.list_merchant_products(
        ctx.actor,
        _merchant_id(ctx),
        q=args.q,
        category=args.category,
        status=args.status,
        limit=args.limit,
    )
    items = [item for item in (page.get("items") or []) if isinstance(item, dict)]
    for item in items:
        ctx.remember_product(item)
    return ToolOutcome(
        data=ProductsOut(
            items=items,
            nextCursor=page.get("nextCursor") if isinstance(page.get("nextCursor"), str) else None,
        )
    )


async def get_product(ctx: ToolContext, args: MerchantGetProductArgs) -> ToolOutcome:
    product = await ctx.backend.get_merchant_product(ctx.actor, _merchant_id(ctx), args.productId)
    ctx.remember_product(product)
    return ToolOutcome(data=ProductOut(product=product))


async def list_inventory(ctx: ToolContext, args: ListInventoryArgs) -> ToolOutcome:
    page = await ctx.backend.list_inventory(ctx.actor, _merchant_id(ctx), limit=args.limit)
    items = [item for item in (page.get("items") or []) if isinstance(item, dict)]
    for item in items:
        if item.get("variantId") is not None:
            ctx.seen_variants.add(str(item["variantId"]))
    ctx.seen_inventory = True
    return ToolOutcome(
        data=InventoryOut(
            items=items,
            nextCursor=page.get("nextCursor") if isinstance(page.get("nextCursor"), str) else None,
        )
    )


async def list_promotions(ctx: ToolContext, args: ListMarketingArgs) -> ToolOutcome:
    page = await ctx.backend.list_promotions(ctx.actor, _merchant_id(ctx), limit=args.limit)
    items = [item for item in (page.get("items") or []) if isinstance(item, dict)]
    for item in items:
        if item.get("id") is not None:
            ctx.seen_marketing.add(str(item["id"]))
    return ToolOutcome(
        data=MarketingOut(
            items=items,
            nextCursor=page.get("nextCursor") if isinstance(page.get("nextCursor"), str) else None,
        )
    )


async def list_campaigns(ctx: ToolContext, args: ListMarketingArgs) -> ToolOutcome:
    page = await ctx.backend.list_campaigns(ctx.actor, _merchant_id(ctx), limit=args.limit)
    items = [item for item in (page.get("items") or []) if isinstance(item, dict)]
    for item in items:
        if item.get("id") is not None:
            ctx.seen_marketing.add(str(item["id"]))
    return ToolOutcome(
        data=MarketingOut(
            items=items,
            nextCursor=page.get("nextCursor") if isinstance(page.get("nextCursor"), str) else None,
        )
    )


async def get_staged_changes(ctx: ToolContext, args: ListChangesArgs) -> ToolOutcome:
    page = await ctx.backend.list_changes(
        ctx.actor, _merchant_id(ctx), status=args.status, limit=args.limit
    )
    items = [item for item in (page.get("items") or []) if isinstance(item, dict)]
    for item in items:
        if item.get("id") is not None:
            ctx.seen_changes.add(str(item["id"]))
    return ToolOutcome(
        data=ChangesOut(
            items=items,
            nextCursor=page.get("nextCursor") if isinstance(page.get("nextCursor"), str) else None,
        )
    )


async def get_staged_change(ctx: ToolContext, args: GetChangeArgs) -> ToolOutcome:
    change = await ctx.backend.get_change(ctx.actor, _merchant_id(ctx), args.changeId)
    ctx.seen_changes.add(str(change.get("id") or args.changeId))
    return ToolOutcome(data=ChangeOut(change=change))


async def get_store_policies(ctx: ToolContext, _: EmptyArgs) -> ToolOutcome:
    policies = await ctx.backend.get_merchant_policies(ctx.actor, _merchant_id(ctx))
    return ToolOutcome(
        data=PoliciesOut(policies=[p for p in policies or [] if isinstance(p, dict)])
    )


async def create_staged_change(ctx: ToolContext, args: CreateChangeArgs) -> ToolOutcome:
    """先读取目标及其版本，再创建待审批变更；实际应用只能由人工审批触发。"""
    if len(json.dumps(args.proposedPayload, ensure_ascii=False)) > 8000:
        raise ToolError("VALIDATION_FAILED", "变更内容过大，请精简后再提交。")
    if not args.rationale.strip():
        raise ToolError("VALIDATION_FAILED", "必须提供变更理由。")
    change_type = args.changeType
    target_type = _CHANGE_TYPE_TO_TARGET[change_type]
    is_new_marketing = change_type in _NEW_MARKETING_TYPES
    if is_new_marketing:
        if (args.targetId is None) != (args.baseVersion is None):
            raise ToolError(
                "VALIDATION_FAILED",
                "新建促销/活动时不要提供 targetId/baseVersion；更新时两者都必须提供。",
            )
    elif args.targetId is None or args.baseVersion is None:
        raise ToolError(
            "VALIDATION_FAILED", "商品/价格/库存变更必须提供 targetId 和当前 baseVersion。"
        )

    if args.targetId is not None:
        # 强制先读后写：目标必须出现在本轮工具已读取的上下文中，避免凭模型记忆提交旧版本。
        target_seen = str(args.targetId) in ctx.seen_marketing
        if change_type in _PRODUCT_TARGET_TYPES:
            target_seen = str(args.targetId) in ctx.seen_products
        elif change_type in _VARIANT_TARGET_TYPES:
            target_seen = str(args.targetId) in ctx.seen_variants
        if not target_seen:
            raise ToolError(
                "TARGET_NOT_READ",
                "提交变更前必须先读取目标及其当前版本（商品/规格/促销或活动）。",
            )

    # 幂等键、主体和当前版本一并交给 Spring Boot，由业务事实源做最终裁决。
    body = args.model_dump(mode="json")
    idempotency_key = idempotency_key_for(ctx, "create_staged_change", body)
    change = await ctx.backend.create_change(
        ctx.actor,
        _merchant_id(ctx),
        change_type=change_type,
        target_type=target_type,
        proposed_payload=args.proposedPayload,
        rationale=args.rationale.strip(),
        target_id=args.targetId,
        base_version=args.baseVersion,
        idempotency_key=idempotency_key,
    )
    if isinstance(change, dict) and change.get("id") is not None:
        ctx.seen_changes.add(str(change["id"]))
    return ToolOutcome(data=ChangeOut(change=change), change=change)


async def present_change_preview(ctx: ToolContext, args: PresentChangePreviewArgs) -> ToolOutcome:
    if str(args.changeId) not in ctx.seen_changes:
        raise ToolError("CHANGE_NOT_READ", "展示前必须先读取该变更。")
    change = await ctx.backend.get_change(ctx.actor, _merchant_id(ctx), args.changeId)
    return ToolOutcome(
        data=PresentedOut(presented=1),
        ui_blocks=[("change_preview", {"change": change})],
    )


async def present_analytics_summary(
    ctx: ToolContext, args: PresentAnalyticsSummaryArgs
) -> ToolOutcome:
    if not ctx.seen_analytics:
        raise ToolError("ANALYTICS_NOT_READ", "展示经营摘要前必须先读取经营概览。")
    if args.days is not None:
        from_iso, to_iso = _range(ctx, args.days)
    elif ctx.analytics_range is not None:
        from_iso, to_iso = ctx.analytics_range
    else:
        raise ToolError("ANALYTICS_NOT_READ", "还没有可展示的经营指标。")
    overview = await ctx.backend.get_analytics_overview(
        ctx.actor, _merchant_id(ctx), from_iso=from_iso, to_iso=to_iso
    )
    payload = {
        "from": overview.get("from"),
        "to": overview.get("to"),
        "currency": overview.get("currency"),
        "metrics": overview.get("metrics"),
        "definitions": overview.get("definitions"),
    }
    return ToolOutcome(
        data=PresentedOut(presented=1),
        ui_blocks=[("analytics_summary", payload)],
    )


async def present_inventory_summary(ctx: ToolContext, _: EmptyArgs) -> ToolOutcome:
    if not ctx.seen_inventory:
        raise ToolError("INVENTORY_NOT_READ", "展示库存摘要前必须先读取库存。")
    page = await ctx.backend.list_inventory(ctx.actor, _merchant_id(ctx), limit=100)
    items = [item for item in (page.get("items") or []) if isinstance(item, dict)]
    return ToolOutcome(
        data=PresentedOut(presented=len(items)),
        ui_blocks=[("inventory_summary", {"items": items})],
    )


def build_merchant_tools() -> ToolRegistry:
    return ToolRegistry(
        [
            ToolSpec(
                name="get_analytics_overview",
                description="读取经营概览（GMV、订单数、销量、低库存、待审批、活跃促销/活动）与指标定义。",
                args_model=AnalyticsArgs,
                handler=get_analytics_overview,
                output_model=AnalyticsOverviewOut,
            ),
            ToolSpec(
                name="get_product_performance",
                description="读取时间范围内各商品的销量与销售额（来自后端订单快照）。",
                args_model=AnalyticsArgs,
                handler=get_product_performance,
                output_model=ProductPerformanceOut,
            ),
            ToolSpec(
                name="list_products",
                description="列出商品与规格（含非在售状态、版本和库存）。修改前用它读取当前版本。",
                args_model=ListProductsArgs,
                handler=list_products,
                output_model=ProductsOut,
            ),
            ToolSpec(
                name="get_product",
                description="读取单个商品及全部规格的详情与当前版本。",
                args_model=MerchantGetProductArgs,
                handler=get_product,
                output_model=ProductOut,
            ),
            ToolSpec(
                name="list_inventory",
                description="列出规格库存、安全库存和版本。",
                args_model=ListInventoryArgs,
                handler=list_inventory,
                output_model=InventoryOut,
            ),
            ToolSpec(
                name="list_promotions",
                description="列出促销及规则、状态和版本。",
                args_model=ListMarketingArgs,
                handler=list_promotions,
                output_model=MarketingOut,
            ),
            ToolSpec(
                name="list_campaigns",
                description="列出营销活动及文案、状态和版本。",
                args_model=ListMarketingArgs,
                handler=list_campaigns,
                output_model=MarketingOut,
            ),
            ToolSpec(
                name="get_staged_changes",
                description="列出待审批或历史变更（只读，不会批准）。",
                args_model=ListChangesArgs,
                handler=get_staged_changes,
                output_model=ChangesOut,
            ),
            ToolSpec(
                name="get_staged_change",
                description="读取单条变更详情、当前目标快照与 diff。",
                args_model=GetChangeArgs,
                handler=get_staged_change,
                output_model=ChangeOut,
            ),
            ToolSpec(
                name="get_store_policies",
                description="读取店铺政策原文。",
                args_model=EmptyArgs,
                handler=get_store_policies,
                output_model=PoliciesOut,
            ),
            ToolSpec(
                name="create_staged_change",
                description=(
                    "提交一条待审批变更（状态始终为 PENDING，等待商家在审批页人工批准）。"
                    "必须给出理由、准确的 changeType/targetType 语义以及目标当前 baseVersion；"
                    "你无法批准、拒绝或直接改动任何数据。"
                ),
                args_model=CreateChangeArgs,
                handler=create_staged_change,
                output_model=ChangeOut,
                mutating=True,
            ),
            ToolSpec(
                name="present_change_preview",
                description="向商家展示已读取的变更详情卡片（状态、diff、理由）。",
                args_model=PresentChangePreviewArgs,
                handler=present_change_preview,
                output_model=PresentedOut,
            ),
            ToolSpec(
                name="present_analytics_summary",
                description="展示服务端计算的经营指标卡（与 get_analytics_overview 同一时间范围）。",
                args_model=PresentAnalyticsSummaryArgs,
                handler=present_analytics_summary,
                output_model=PresentedOut,
            ),
            ToolSpec(
                name="present_inventory_summary",
                description="展示服务端读取的库存摘要。",
                args_model=EmptyArgs,
                handler=present_inventory_summary,
                output_model=PresentedOut,
            ),
        ]
    )

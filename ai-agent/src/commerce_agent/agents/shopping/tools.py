"""导购 Agent 的工具：业务读取/购物车写入 + 服务端补全的展示工具。"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from commerce_agent.core.guardrails import GuardrailError, sanitize_untrusted_text
from commerce_agent.services.presentation import (
    build_product_card,
    build_product_comparison,
    choose_variant,
    product_image_url,
)
from commerce_agent.services.tooling import (
    ToolContext,
    ToolError,
    ToolOutcome,
    ToolRegistry,
    ToolSpec,
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmptyArgs(_Strict):
    pass


# --- 参数 schema ---------------------------------------------------------


class SearchProductsArgs(_Strict):
    q: str | None = Field(default=None, max_length=200, description="搜索关键词")
    category: str | None = Field(
        default=None, max_length=100, description="分类文本，例如 厨房电器"
    )
    limit: int = Field(default=8, ge=1, le=20)


class GetProductArgs(_Strict):
    productId: UUID


class AddToCartArgs(_Strict):
    variantId: UUID
    quantity: int = Field(default=1, ge=1, le=100000)


class UpdateCartItemArgs(_Strict):
    itemId: UUID
    quantity: int = Field(ge=1, le=100000)


class RemoveCartItemArgs(_Strict):
    itemId: UUID


class ListOrdersArgs(_Strict):
    limit: int = Field(default=5, ge=1, le=20)


class GetOrderArgs(_Strict):
    orderId: UUID


class ProductSelection(_Strict):
    productId: UUID
    variantId: UUID | None = None
    reason: str | None = Field(default=None, max_length=200, description="最多一句推荐理由")


class PresentProductCardsArgs(_Strict):
    items: list[ProductSelection] = Field(min_length=1, max_length=6)


class PresentProductComparisonArgs(_Strict):
    productIds: list[UUID] = Field(min_length=2, max_length=3)


class PresentStorePolicyArgs(_Strict):
    policyType: str | None = Field(
        default=None, max_length=64, description="政策 type；省略则展示全部"
    )


class ShoppingPlanStepArgs(_Strict):
    label: str = Field(min_length=1, max_length=60)
    detail: str | None = Field(default=None, max_length=200)
    productId: UUID
    variantId: UUID | None = None


class PresentShoppingPlanArgs(_Strict):
    title: str = Field(min_length=1, max_length=80)
    intro: str | None = Field(default=None, max_length=300)
    budgetMinor: int | None = Field(default=None, ge=0)
    steps: list[ShoppingPlanStepArgs] = Field(min_length=1, max_length=8)


# --- 输出 schema ---------------------------------------------------------


class ProductSearchItem(BaseModel):
    productId: str
    title: str
    category: str
    description: str = ""
    minPriceMinor: int
    maxPriceMinor: int
    currency: str
    imageUrl: str | None = None


class SearchProductsOutput(BaseModel):
    items: list[ProductSearchItem]
    nextCursor: str | None = None


class ProductVariantOut(BaseModel):
    variantId: str
    sku: str
    title: str
    priceMinor: int
    currency: str
    available: bool
    attributes: dict[str, Any] = Field(default_factory=dict)


class ProductDetailOut(BaseModel):
    productId: str
    title: str
    category: str
    description: str = ""
    attributes: dict[str, Any] = Field(default_factory=dict)
    imageUrl: str | None = None
    variants: list[ProductVariantOut]
    store: dict[str, Any] = Field(default_factory=dict)


class CustomerContextOut(BaseModel):
    customerId: str
    merchantId: str
    displayName: str | None = None
    locale: str | None = None
    timezone: str | None = None
    consent: dict[str, Any] = Field(default_factory=dict)


class CartOut(BaseModel):
    cart: dict[str, Any]


class OrderOut(BaseModel):
    order: dict[str, Any]


class OrdersOut(BaseModel):
    items: list[dict[str, Any]]
    nextCursor: str | None = None


class CheckoutHandoffOut(BaseModel):
    checkoutUrl: str


class PoliciesOut(BaseModel):
    policies: list[dict[str, Any]]


class PresentedOut(BaseModel):
    presented: int


def _text(value: Any, *, max_chars: int = 300) -> str:
    if value is None:
        return ""
    return sanitize_untrusted_text(str(value), max_chars=max_chars).strip()


def _product_detail_out(product: dict[str, Any]) -> ProductDetailOut:
    variants: list[ProductVariantOut] = []
    for variant in product.get("variants") or []:
        if not isinstance(variant, dict):
            continue
        variants.append(
            ProductVariantOut(
                variantId=str(variant.get("id")),
                sku=_text(variant.get("sku"), max_chars=80),
                title=_text(variant.get("title"), max_chars=200),
                priceMinor=int(variant.get("priceMinor", 0)),
                currency=str(variant.get("currency") or ""),
                available=bool(variant.get("available")),
                attributes=variant.get("attributes")
                if isinstance(variant.get("attributes"), dict)
                else {},
            )
        )
    return ProductDetailOut(
        productId=str(product.get("id")),
        title=_text(product.get("title"), max_chars=300),
        category=_text(product.get("category"), max_chars=100),
        description=_text(product.get("description"), max_chars=800),
        attributes=product.get("attributes") if isinstance(product.get("attributes"), dict) else {},
        imageUrl=product_image_url(product),
        variants=variants,
        store=product.get("store") if isinstance(product.get("store"), dict) else {},
    )


# ########################################################################
# 商品查询工具：商品搜索与商品详情
# 调用入口：模型提出工具调用后，由 AgentRuntime 执行本模块中的函数
# 调用关系：AgentRuntime -> 本文件工具 -> BackendClient -> Java 内部接口
# 数据说明：商品名称、价格与库存等字段来自 Java 后端响应，不在工具内自行计算
# ########################################################################
async def search_products(ctx: ToolContext, args: SearchProductsArgs) -> ToolOutcome:
    """搜索当前客户可以购买的商品，并把 Java 返回的数据整理成模型可用的结果。

    调用入口：模型提出工具调用后，由 AgentRuntime 执行本函数。
    数据来源：ctx.backend 通过 HTTP 请求 Java，本函数不直接连接业务数据库。
    返回值：ToolOutcome 中的结构化商品列表，稍后由运行时回传给模型。
    """
    # 1. 把关键词、分类等查询条件交给 Java；当前客户身份来自会话绑定的 ctx.actor。
    page = await ctx.backend.search_products(
        ctx.actor, q=args.q, category=args.category, limit=args.limit
    )
    items: list[ProductSearchItem] = []
    next_cursor: str | None = None
    # 2. 把 Java 的 JSON 结果转换为 Pydantic 结构，顺便清理过长的文本字段。
    if isinstance(page, dict):
        raw_next = page.get("nextCursor")
        next_cursor = raw_next if isinstance(raw_next, str) else None
        for product in page.get("items") or []:
            if not isinstance(product, dict) or product.get("id") is None:
                continue
            # 记录“后端确实返回过这个商品 ID”，供后面的展示防虚构检查使用。
            ctx.seen_products.add(str(product["id"]))
            items.append(
                ProductSearchItem(
                    productId=str(product["id"]),
                    title=_text(product.get("title"), max_chars=200),
                    category=_text(product.get("category"), max_chars=100),
                    description=_text(product.get("description"), max_chars=400),
                    minPriceMinor=int(product.get("minPriceMinor", 0)),
                    maxPriceMinor=int(product.get("maxPriceMinor", 0)),
                    currency=str(product.get("currency") or ""),
                    imageUrl=product_image_url(product),
                )
            )
    # 3. 返回给运行时，由运行时把结果写回模型消息，模型再据此组织回答。
    return ToolOutcome(data=SearchProductsOutput(items=items, nextCursor=next_cursor))


async def get_product(ctx: ToolContext, args: GetProductArgs) -> ToolOutcome:
    """按商品 ID 查询单件商品详情，数据来源同样是 Java 后端。"""
    # ctx.actor 决定以哪个客户身份查询；模型不能通过参数换成其他客户。
    product = await ctx.backend.get_product(ctx.actor, args.productId)
    ctx.remember_product(product)
    return ToolOutcome(data=_product_detail_out(product))


async def get_customer_context(ctx: ToolContext, _: EmptyArgs) -> ToolOutcome:
    context = await ctx.backend.get_customer_context(ctx.actor, ctx.actor.actor_id)
    return ToolOutcome(
        data=CustomerContextOut(
            customerId=str(context.get("customerId") or ctx.actor.actor_id),
            merchantId=str(context.get("merchantId") or ""),
            displayName=_text(context.get("displayName"), max_chars=100) or None,
            locale=context.get("locale") if isinstance(context.get("locale"), str) else None,
            timezone=context.get("timezone") if isinstance(context.get("timezone"), str) else None,
            consent=context.get("consent") if isinstance(context.get("consent"), dict) else {},
        )
    )


async def get_cart(ctx: ToolContext, _: EmptyArgs) -> ToolOutcome:
    cart = await ctx.backend.get_cart(ctx.actor, ctx.actor.actor_id)
    ctx.remember_cart(cart)
    return ToolOutcome(data=CartOut(cart=cart))


async def add_to_cart(ctx: ToolContext, args: AddToCartArgs) -> ToolOutcome:
    cart = await ctx.backend.add_cart_item(
        ctx.actor, ctx.actor.actor_id, variant_id=args.variantId, quantity=args.quantity
    )
    ctx.remember_cart(cart)
    return ToolOutcome(data=CartOut(cart=cart), cart=cart)


async def update_cart_item(ctx: ToolContext, args: UpdateCartItemArgs) -> ToolOutcome:
    cart = await ctx.backend.update_cart_item(
        ctx.actor, ctx.actor.actor_id, item_id=args.itemId, quantity=args.quantity
    )
    ctx.remember_cart(cart)
    return ToolOutcome(data=CartOut(cart=cart), cart=cart)


async def remove_cart_item(ctx: ToolContext, args: RemoveCartItemArgs) -> ToolOutcome:
    cart = await ctx.backend.remove_cart_item(ctx.actor, ctx.actor.actor_id, item_id=args.itemId)
    ctx.remember_cart(cart)
    return ToolOutcome(data=CartOut(cart=cart), cart=cart)


async def request_checkout_handoff(ctx: ToolContext, _: EmptyArgs) -> ToolOutcome:
    cart = await ctx.backend.get_cart(ctx.actor, ctx.actor.actor_id)
    if not cart.get("items"):
        raise ToolError("CART_EMPTY", "购物车是空的，先挑选商品并加入购物车再请求结账。")
    handoff = await ctx.backend.checkout_handoff(ctx.actor, ctx.actor.actor_id)
    url = handoff.get("checkoutUrl") if isinstance(handoff, dict) else None
    if not isinstance(url, str) or not url:
        raise ToolError("CHECKOUT_UNAVAILABLE", "暂时无法获取结账入口，请稍后重试。")
    return ToolOutcome(data=CheckoutHandoffOut(checkoutUrl=url))


async def list_orders(ctx: ToolContext, args: ListOrdersArgs) -> ToolOutcome:
    page = await ctx.backend.list_orders(ctx.actor, ctx.actor.actor_id, limit=args.limit)
    items: list[dict[str, Any]] = []
    next_cursor: str | None = None
    if isinstance(page, dict):
        raw_next = page.get("nextCursor")
        next_cursor = raw_next if isinstance(raw_next, str) else None
        for order in page.get("items") or []:
            if isinstance(order, dict) and order.get("id") is not None:
                ctx.seen_orders.add(str(order["id"]))
                items.append(order)
    return ToolOutcome(data=OrdersOut(items=items, nextCursor=next_cursor))


async def get_order(ctx: ToolContext, args: GetOrderArgs) -> ToolOutcome:
    order = await ctx.backend.get_order(ctx.actor, args.orderId)
    if isinstance(order, dict) and order.get("id") is not None:
        ctx.seen_orders.add(str(order["id"]))
    return ToolOutcome(data=OrderOut(order=order))


async def get_store_policy(ctx: ToolContext, _: EmptyArgs) -> ToolOutcome:
    policies = await ctx.backend.get_store_policies(ctx.actor)
    for policy in policies or []:
        if isinstance(policy, dict) and isinstance(policy.get("type"), str):
            ctx.seen_policies.add(policy["type"])
    return ToolOutcome(
        data=PoliciesOut(policies=[p for p in policies or [] if isinstance(p, dict)])
    )


# --- 展示工具 ------------------------------------------------------------


def _require_product_seen(ctx: ToolContext, product_id: Any) -> None:
    if str(product_id) not in ctx.seen_products:
        raise ToolError("PRODUCT_NOT_READ", "展示前必须先通过搜索或商品详情读取该商品。")


def _require_variant_seen(ctx: ToolContext, variant_id: Any) -> None:
    if str(variant_id) not in ctx.seen_variants:
        raise ToolError("VARIANT_NOT_READ", "展示前必须先读取该规格的商品详情或购物车。")


async def present_product_cards(ctx: ToolContext, args: PresentProductCardsArgs) -> ToolOutcome:
    cards: list[dict[str, Any]] = []
    for selection in args.items:
        _require_product_seen(ctx, selection.productId)
        if selection.variantId is not None:
            _require_variant_seen(ctx, selection.variantId)
        product = await ctx.backend.get_product(ctx.actor, selection.productId)
        ctx.remember_product(product)
        if (
            selection.variantId is not None
            and choose_variant(product, str(selection.variantId)) is None
        ):
            raise ToolError("VARIANT_NOT_FOUND", "所选规格不属于该商品或已不存在。")
        try:
            card = build_product_card(
                product,
                variant_id=str(selection.variantId) if selection.variantId else None,
                reason=selection.reason,
            )
        except (ValueError, GuardrailError):
            raise ToolError("PRODUCT_UNAVAILABLE", "该商品当前没有可展示的规格。") from None
        cards.append(card)
    return ToolOutcome(
        data=PresentedOut(presented=len(cards)),
        ui_blocks=[("product_cards", {"items": cards})],
    )


async def present_product_comparison(
    ctx: ToolContext, args: PresentProductComparisonArgs
) -> ToolOutcome:
    products: list[dict[str, Any]] = []
    for product_id in args.productIds:
        _require_product_seen(ctx, product_id)
        product = await ctx.backend.get_product(ctx.actor, product_id)
        ctx.remember_product(product)
        products.append(product)
    try:
        cards, attributes = build_product_comparison(products)
    except (ValueError, GuardrailError):
        raise ToolError("PRODUCT_UNAVAILABLE", "对比的商品当前没有可展示的规格。") from None
    return ToolOutcome(
        data=PresentedOut(presented=len(cards)),
        ui_blocks=[
            (
                "product_comparison",
                {"items": cards, "attributes": attributes},
            )
        ],
    )


async def present_order_summary(ctx: ToolContext, args: GetOrderArgs) -> ToolOutcome:
    if str(args.orderId) not in ctx.seen_orders:
        raise ToolError("ORDER_NOT_READ", "展示订单前必须先查询该订单。")
    order = await ctx.backend.get_order(ctx.actor, args.orderId)
    return ToolOutcome(
        data=PresentedOut(presented=1),
        ui_blocks=[("order_summary", {"order": order})],
    )


async def present_checkout_handoff(ctx: ToolContext, _: EmptyArgs) -> ToolOutcome:
    cart = await ctx.backend.get_cart(ctx.actor, ctx.actor.actor_id)
    if not cart.get("items"):
        raise ToolError("CART_EMPTY", "购物车是空的，无法展示结账入口。")
    handoff = await ctx.backend.checkout_handoff(ctx.actor, ctx.actor.actor_id)
    url = handoff.get("checkoutUrl") if isinstance(handoff, dict) else None
    if not isinstance(url, str) or not url:
        raise ToolError("CHECKOUT_UNAVAILABLE", "暂时无法获取结账入口。")
    ctx.remember_cart(cart)
    return ToolOutcome(
        data=PresentedOut(presented=1),
        ui_blocks=[("checkout_handoff", {"checkoutUrl": url, "cart": cart})],
    )


async def present_store_policy(ctx: ToolContext, args: PresentStorePolicyArgs) -> ToolOutcome:
    if not ctx.seen_policies:
        raise ToolError("POLICY_NOT_READ", "展示政策前必须先读取店铺政策。")
    policies = await ctx.backend.get_store_policies(ctx.actor)
    valid = [policy for policy in policies or [] if isinstance(policy, dict)]
    if args.policyType:
        selected = [policy for policy in valid if policy.get("type") == args.policyType]
        if not selected:
            raise ToolError("POLICY_NOT_FOUND", "没有找到对应类型的店铺政策。")
    else:
        selected = valid
    blocks: list[tuple[str, dict[str, Any]]] = []
    for policy in selected:
        blocks.append(
            (
                "store_policy",
                {
                    "type": str(policy.get("type") or ""),
                    "title": str(policy.get("title") or ""),
                    "body": str(policy.get("body") or ""),
                },
            )
        )
    return ToolOutcome(data=PresentedOut(presented=len(blocks)), ui_blocks=blocks)


async def present_shopping_plan(ctx: ToolContext, args: PresentShoppingPlanArgs) -> ToolOutcome:
    cache: dict[str, dict[str, Any]] = {}
    steps: list[dict[str, Any]] = []
    currency: str | None = None
    total = 0
    for step in args.steps:
        _require_product_seen(ctx, step.productId)
        if step.variantId is not None:
            _require_variant_seen(ctx, step.variantId)
        key = str(step.productId)
        if key not in cache:
            product = await ctx.backend.get_product(ctx.actor, step.productId)
            ctx.remember_product(product)
            cache[key] = product
        product = cache[key]
        if step.variantId is not None and choose_variant(product, str(step.variantId)) is None:
            raise ToolError("VARIANT_NOT_FOUND", "所选规格不属于该商品或已不存在。")
        try:
            card = build_product_card(
                product,
                variant_id=str(step.variantId) if step.variantId else None,
            )
        except (ValueError, GuardrailError):
            raise ToolError("PRODUCT_UNAVAILABLE", "清单中的商品当前没有可展示的规格。") from None
        if currency is None:
            currency = str(card["currency"])
        elif currency != card["currency"]:
            raise ToolError("CURRENCY_MISMATCH", "清单中的商品币种不一致。")
        total += int(card["priceMinor"])
        steps.append(
            {
                "label": sanitize_untrusted_text(step.label, max_chars=60),
                "detail": (
                    sanitize_untrusted_text(step.detail, max_chars=200) if step.detail else None
                ),
                "item": card,
            }
        )
    if currency is None:
        raise ToolError("PLAN_EMPTY", "清单至少需要一个商品。")
    payload = {
        "title": sanitize_untrusted_text(args.title, max_chars=80),
        "intro": (sanitize_untrusted_text(args.intro, max_chars=300) if args.intro else None),
        "steps": steps,
        "totalMinor": total,
        "budgetMinor": args.budgetMinor,
        "currency": currency,
    }
    return ToolOutcome(
        data=PresentedOut(presented=1),
        ui_blocks=[("shopping_plan", payload)],
    )


def build_shopping_tools() -> ToolRegistry:
    return ToolRegistry(
        [
            ToolSpec(
                name="search_products",
                description=(
                    "按关键词或分类搜索当前店铺在售商品，返回商品摘要。需要规格、库存或加购前先调用 get_product。"
                ),
                args_model=SearchProductsArgs,
                handler=search_products,
                output_model=SearchProductsOutput,
            ),
            ToolSpec(
                name="get_product",
                description="读取单个商品的规格、价格、可售库存、图片与店铺信息。",
                args_model=GetProductArgs,
                handler=get_product,
                output_model=ProductDetailOut,
            ),
            ToolSpec(
                name="get_customer_context",
                description="读取当前用户的资料、时区、所属商家、locale 和主动触达同意状态。",
                args_model=EmptyArgs,
                handler=get_customer_context,
                output_model=CustomerContextOut,
            ),
            ToolSpec(
                name="get_cart",
                description="查看当前用户的购物车、金额与可用性。",
                args_model=EmptyArgs,
                handler=get_cart,
                output_model=CartOut,
            ),
            ToolSpec(
                name="add_to_cart",
                description="把指定规格加入当前用户的购物车，返回最新完整购物车。",
                args_model=AddToCartArgs,
                handler=add_to_cart,
                output_model=CartOut,
                mutating=True,
            ),
            ToolSpec(
                name="update_cart_item",
                description="修改当前用户购物车中某条目的数量（绝对值），返回最新完整购物车。",
                args_model=UpdateCartItemArgs,
                handler=update_cart_item,
                output_model=CartOut,
                mutating=True,
            ),
            ToolSpec(
                name="remove_cart_item",
                description="从当前用户购物车中移除某条目，返回最新完整购物车。",
                args_model=RemoveCartItemArgs,
                handler=remove_cart_item,
                output_model=CartOut,
                mutating=True,
            ),
            ToolSpec(
                name="request_checkout_handoff",
                description="请求结账交接入口。只返回结账 URL，不创建订单、不扣款、不预留库存。",
                args_model=EmptyArgs,
                handler=request_checkout_handoff,
                output_model=CheckoutHandoffOut,
            ),
            ToolSpec(
                name="list_orders",
                description="列出当前用户的订单（按时间倒序）。",
                args_model=ListOrdersArgs,
                handler=list_orders,
                output_model=OrdersOut,
            ),
            ToolSpec(
                name="get_order",
                description="读取当前用户某条订单的详情。",
                args_model=GetOrderArgs,
                handler=get_order,
                output_model=OrderOut,
            ),
            ToolSpec(
                name="get_store_policy",
                description="读取店铺政策原文（退换货、配送等）。回答政策问题必须基于它。",
                args_model=EmptyArgs,
                handler=get_store_policy,
                output_model=PoliciesOut,
            ),
            ToolSpec(
                name="present_product_cards",
                description=(
                    "向用户展示商品卡片。只能选择已读取过的商品/规格；只需给出 ID（和可选推荐理由），"
                    "价格、库存、图片由服务端补全。"
                ),
                args_model=PresentProductCardsArgs,
                handler=present_product_cards,
                output_model=PresentedOut,
            ),
            ToolSpec(
                name="present_product_comparison",
                description=(
                    "向用户展示 2 至 3 件已读取商品的对比表；只需给出商品 ID，属性与价格由服务端补全。"
                ),
                args_model=PresentProductComparisonArgs,
                handler=present_product_comparison,
                output_model=PresentedOut,
            ),
            ToolSpec(
                name="present_order_summary",
                description="展示已查询过的订单摘要卡片。",
                args_model=GetOrderArgs,
                handler=present_order_summary,
                output_model=PresentedOut,
            ),
            ToolSpec(
                name="present_checkout_handoff",
                description="展示结账交接卡片（结账 URL 与最新购物车由服务端生成）。",
                args_model=EmptyArgs,
                handler=present_checkout_handoff,
                output_model=PresentedOut,
            ),
            ToolSpec(
                name="present_store_policy",
                description="展示已读取过的店铺政策原文。",
                args_model=PresentStorePolicyArgs,
                handler=present_store_policy,
                output_model=PresentedOut,
            ),
            ToolSpec(
                name="present_shopping_plan",
                description=(
                    "展示按场景/预算配齐的分步清单。每步选择一个已读取商品/规格，合计由服务端按最新价格计算。"
                ),
                args_model=PresentShoppingPlanArgs,
                handler=present_shopping_plan,
                output_model=PresentedOut,
            ),
        ]
    )

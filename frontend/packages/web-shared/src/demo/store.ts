import type {
  AnalyticsOverview,
  Cart,
  InventoryItem,
  MarketingItem,
  MerchantProduct,
  MerchantVariant,
  Order,
  ProductDetail,
  ProductPerformance,
  ProductSummary,
  PromotionRule,
  StagedChangeDetail,
} from "../types/commerce";
import { CURRENCY, CUSTOMER_ID, MERCHANT_ID, orderLine, seedState, type DemoState } from "./data";

export class Problem extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    detail: string,
  ) {
    super(detail);
  }
}

const DEFINITIONS = [
  { key: "gmvMinor", label: "成交额", unit: "CNY_MINOR", description: "所选时间内已确认订单的实付合计。" },
  { key: "orderCount", label: "订单数", unit: "COUNT", description: "所选时间内已确认的订单数量。" },
  { key: "unitsSold", label: "销量", unit: "COUNT", description: "所选时间内已确认订单中的商品件数。" },
  {
    key: "lowStockVariantCount",
    label: "低库存规格",
    unit: "COUNT",
    description: "当前可售库存不高于安全库存的规格数，不受时间范围影响。",
  },
  {
    key: "pendingChangeCount",
    label: "待审批",
    unit: "COUNT",
    description: "当前等待人工审批的变更数，不受时间范围影响。",
  },
  {
    key: "activePromotionCount",
    label: "进行中的促销",
    unit: "COUNT",
    description: "当前处于有效期内的促销数，不受时间范围影响。",
  },
  {
    key: "activeCampaignCount",
    label: "进行中的活动",
    unit: "COUNT",
    description: "当前处于有效期内的营销活动数，不受时间范围影响。",
  },
];

export type ChangeDraft = Pick<
  StagedChangeDetail,
  "changeType" | "targetType" | "targetId" | "rationale" | "proposedPayload"
>;

/** 演示后端：在内存中重现契约约定的业务规则，并按应用持久化到 localStorage。 */
export class DemoStore {
  state: DemoState;

  constructor(private readonly storageKey: string | null) {
    this.state = this.restore() ?? seedState();
  }

  private restore(): DemoState | null {
    if (!this.storageKey) return null;
    try {
      const raw = localStorage.getItem(this.storageKey);
      return raw ? (JSON.parse(raw) as DemoState) : null;
    } catch {
      return null;
    }
  }

  save() {
    if (this.storageKey) localStorage.setItem(this.storageKey, JSON.stringify(this.state));
  }

  // 商品

  findVariant(variantId: string): { product: MerchantProduct; variant: MerchantVariant } | null {
    for (const product of this.state.products) {
      const variant = product.variants.find((item) => item.id === variantId);
      if (variant) return { product, variant };
    }
    return null;
  }

  sellable(): MerchantProduct[] {
    return this.state.products.filter(
      (product) =>
        product.status === "ACTIVE" &&
        product.variants.some((v) => v.status === "ACTIVE" && v.availableQty > 0),
    );
  }

  summary(product: MerchantProduct): ProductSummary {
    const prices = product.variants.filter((v) => v.status === "ACTIVE").map((v) => v.priceMinor);
    const { id, merchantId, title, category, description, images } = product;
    return {
      id,
      merchantId,
      title,
      category,
      description,
      images,
      minPriceMinor: Math.min(...prices),
      maxPriceMinor: Math.max(...prices),
      currency: CURRENCY,
    };
  }

  detail(productId: string): ProductDetail {
    const product = this.sellable().find((item) => item.id === productId);
    if (!product) throw new Problem(404, "NOT_FOUND", "Product not found.");
    const { id, merchantId, title, category, description, attributes, images } = product;
    return {
      id,
      merchantId,
      title,
      category,
      description,
      attributes,
      images,
      variants: product.variants
        .filter((v) => v.status === "ACTIVE")
        .map((v) => ({
          id: v.id,
          sku: v.sku,
          title: v.title,
          attributes: v.attributes,
          priceMinor: v.priceMinor,
          currency: v.currency,
          available: v.availableQty > 0,
        })),
      store: { id: MERCHANT_ID, name: "拾光优选生活馆", timezone: "Asia/Shanghai", currency: CURRENCY },
    };
  }

  // 购物车与订单

  activePromotions(): MarketingItem[] {
    const now = Date.now();
    return this.state.marketing.filter(
      (item) =>
        item.kind === "PROMOTION" &&
        item.status === "ACTIVE" &&
        (!item.startsAt || Date.parse(item.startsAt) <= now) &&
        (!item.endsAt || Date.parse(item.endsAt) > now),
    );
  }

  private discount(rule: PromotionRule, subtotal: number): number {
    if (subtotal < (rule.minSubtotalMinor ?? 0)) return 0;
    const raw =
      rule.type === "PERCENT_OFF"
        ? Math.min(Math.floor((subtotal * rule.percentOff) / 100), rule.maxDiscountMinor ?? Infinity)
        : rule.amountOffMinor;
    return Math.min(raw, subtotal);
  }

  cart(): Cart {
    const items = this.state.cart.flatMap((line) => {
      const found = this.findVariant(line.variantId);
      if (!found) return [];
      const { product, variant } = found;
      return {
        id: line.id,
        variantId: variant.id,
        productId: product.id,
        productTitle: product.title,
        variantTitle: variant.title,
        sku: variant.sku,
        attributes: variant.attributes,
        imageUrl: product.images[0]?.url ?? null,
        unitPriceMinor: variant.priceMinor,
        currency: CURRENCY,
        quantity: line.quantity,
        lineTotalMinor: variant.priceMinor * line.quantity,
        available: product.status === "ACTIVE" && variant.availableQty >= line.quantity,
        availableQty: variant.availableQty,
      };
    });
    const subtotalMinor = items.reduce((sum, item) => sum + item.lineTotalMinor, 0);
    const best = this.activePromotions()
      .map((item) => ({ item, discountMinor: this.discount(item.rule as PromotionRule, subtotalMinor) }))
      .filter((entry) => entry.discountMinor > 0)
      .sort((a, b) => b.discountMinor - a.discountMinor)[0];
    return {
      customerId: CUSTOMER_ID,
      merchantId: MERCHANT_ID,
      items,
      itemCount: items.length,
      totalQuantity: items.reduce((sum, item) => sum + item.quantity, 0),
      subtotalMinor,
      discountMinor: best?.discountMinor ?? 0,
      totalMinor: subtotalMinor - (best?.discountMinor ?? 0),
      currency: CURRENCY,
      promotion: best
        ? {
            promotionId: best.item.id,
            name: best.item.name,
            type: (best.item.rule as PromotionRule).type,
            discountMinor: best.discountMinor,
          }
        : null,
    };
  }

  addToCart(variantId: string, quantity: number): Cart {
    const found = this.findVariant(variantId);
    if (!found) throw new Problem(404, "NOT_FOUND", "Variant not found.");
    const line = this.state.cart.find((item) => item.variantId === variantId);
    this.checkQuantity(found.variant, (line?.quantity ?? 0) + quantity);
    if (line) line.quantity += quantity;
    else this.state.cart.push({ id: crypto.randomUUID(), variantId, quantity });
    this.save();
    return this.cart();
  }

  updateCartItem(itemId: string, quantity: number): Cart {
    const line = this.state.cart.find((item) => item.id === itemId);
    if (!line) throw new Problem(404, "NOT_FOUND", "Cart item not found.");
    this.checkQuantity(this.findVariant(line.variantId)!.variant, quantity);
    line.quantity = quantity;
    this.save();
    return this.cart();
  }

  removeCartItem(itemId: string): Cart {
    if (!this.state.cart.some((item) => item.id === itemId))
      throw new Problem(404, "NOT_FOUND", "Cart item not found.");
    this.state.cart = this.state.cart.filter((item) => item.id !== itemId);
    this.save();
    return this.cart();
  }

  private checkQuantity(variant: MerchantVariant, quantity: number) {
    if (!Number.isInteger(quantity) || quantity <= 0)
      throw new Problem(400, "VALIDATION_FAILED", "Invalid quantity.");
    if (variant.availableQty < quantity) throw new Problem(409, "CONFLICT", "Insufficient stock.");
  }

  placeOrder(key: string): { order: Order; created: boolean } {
    const existing = this.state.orders.find((order) => order.id === this.state.idempotency[`order:${key}`]);
    if (existing) return { order: existing, created: false };
    const cart = this.cart();
    if (cart.items.length === 0 || cart.items.some((item) => !item.available))
      throw new Problem(409, "CONFLICT", "Cart cannot be ordered.");
    const now = new Date().toISOString();
    const order: Order = {
      id: crypto.randomUUID(),
      customerId: CUSTOMER_ID,
      merchantId: MERCHANT_ID,
      status: "CONFIRMED",
      items: cart.items.map((item) => orderLine(this.state.products, item.variantId, item.quantity)),
      subtotalMinor: cart.subtotalMinor,
      discountMinor: cart.discountMinor,
      totalMinor: cart.totalMinor,
      currency: CURRENCY,
      createdAt: now,
      confirmedAt: now,
    };
    for (const item of cart.items) this.findVariant(item.variantId)!.variant.availableQty -= item.quantity;
    this.state.orders.unshift(order);
    this.state.cart = [];
    this.state.idempotency[`order:${key}`] = order.id;
    this.save();
    return { order, created: true };
  }

  myOrders(): Order[] {
    return this.state.orders.filter((order) => order.customerId === CUSTOMER_ID);
  }

  // 经营分析

  private ordersIn(from: string, to: string): Order[] {
    if (!(Date.parse(from) < Date.parse(to))) throw new Problem(400, "VALIDATION_FAILED", "Invalid range.");
    return this.state.orders.filter(
      (order) =>
        Date.parse(order.createdAt) >= Date.parse(from) && Date.parse(order.createdAt) < Date.parse(to),
    );
  }

  overview(from: string, to: string): AnalyticsOverview {
    const orders = this.ordersIn(from, to);
    const active = this.state.marketing.filter(
      (item) => item.status === "ACTIVE" && (!item.endsAt || Date.parse(item.endsAt) > Date.now()),
    );
    return {
      merchantId: MERCHANT_ID,
      from,
      to,
      timezone: "Asia/Shanghai",
      currency: CURRENCY,
      metrics: {
        gmvMinor: orders.reduce((sum, order) => sum + order.totalMinor, 0),
        orderCount: orders.length,
        unitsSold: orders.flatMap((order) => order.items).reduce((sum, item) => sum + item.quantity, 0),
        lowStockVariantCount: this.inventory().filter((item) => item.availableQty <= item.safetyStock).length,
        pendingChangeCount: this.state.changes.filter((change) => change.status === "PENDING").length,
        activePromotionCount: active.filter((item) => item.kind === "PROMOTION").length,
        activeCampaignCount: active.filter((item) => item.kind === "CAMPAIGN").length,
      },
      definitions: DEFINITIONS,
    };
  }

  performance(from: string, to: string): ProductPerformance {
    const rows = new Map<string, ProductPerformance["items"][number]>();
    for (const item of this.ordersIn(from, to).flatMap((order) => order.items)) {
      const row = rows.get(item.productId) ?? {
        productId: item.productId,
        productTitle: item.productTitle,
        unitsSold: 0,
        salesMinor: 0,
        currency: CURRENCY,
      };
      row.unitsSold += item.quantity;
      row.salesMinor += item.lineTotalMinor;
      rows.set(item.productId, row);
    }
    return {
      merchantId: MERCHANT_ID,
      from,
      to,
      timezone: "Asia/Shanghai",
      currency: CURRENCY,
      items: [...rows.values()].sort((a, b) => b.salesMinor - a.salesMinor || b.unitsSold - a.unitsSold),
      definitions: [
        { key: "unitsSold", label: "销量", unit: "COUNT", description: "所选时间内已确认订单中的件数。" },
        {
          key: "salesMinor",
          label: "销售额",
          unit: "CNY_MINOR",
          description: "订单明细金额合计，未扣除订单级优惠。",
        },
      ],
    };
  }

  inventory(): InventoryItem[] {
    return this.state.products
      .flatMap((product) =>
        product.variants.map((variant) => ({
          variantId: variant.id,
          productId: product.id,
          productTitle: product.title,
          sku: variant.sku,
          variantTitle: variant.title,
          attributes: variant.attributes,
          priceMinor: variant.priceMinor,
          currency: variant.currency,
          availableQty: variant.availableQty,
          safetyStock: variant.safetyStock,
          status: variant.status,
          version: variant.version,
        })),
      )
      .sort((a, b) => a.sku.localeCompare(b.sku));
  }

  // 变更与审批

  private target(change: Pick<StagedChangeDetail, "targetType" | "targetId">) {
    if (!change.targetId) return null;
    if (change.targetType === "PRODUCT")
      return this.state.products.find((item) => item.id === change.targetId) ?? null;
    if (change.targetType === "PRODUCT_VARIANT") return this.findVariant(change.targetId)?.variant ?? null;
    return this.state.marketing.find((item) => item.id === change.targetId) ?? null;
  }

  changeDetail(id: string): StagedChangeDetail {
    const change = this.state.changes.find((item) => item.id === id);
    if (!change) throw new Problem(404, "NOT_FOUND", "Change not found.");
    if (change.status !== "PENDING") return { ...change, currentTarget: null, diff: [] };
    const target = this.target(change) as Record<string, unknown> | null;
    const diff = Object.entries(change.proposedPayload)
      .filter(([field, value]) => JSON.stringify(target?.[field] ?? null) !== JSON.stringify(value))
      .map(([field, proposedValue]) => ({ field, currentValue: target?.[field] ?? null, proposedValue }));
    return { ...change, currentTarget: target, diff };
  }

  createChange(draft: ChangeDraft, requestedByType: "HUMAN" | "AGENT", key: string): StagedChangeDetail {
    const previous = this.state.idempotency[`change:${key}`];
    if (previous) return this.changeDetail(previous);
    const now = new Date().toISOString();
    const change: StagedChangeDetail = {
      ...draft,
      id: crypto.randomUUID(),
      merchantId: MERCHANT_ID,
      status: "PENDING",
      requestedByType,
      requestedById: MERCHANT_ID,
      idempotencyKey: key,
      baseVersion: this.target(draft)?.version ?? null,
      decidedBy: null,
      decidedAt: null,
      appliedAt: null,
      decisionNote: null,
      expiresAt: new Date(Date.now() + 48 * 3_600_000).toISOString(),
      createdAt: now,
      updatedAt: now,
      currentTarget: null,
      diff: [],
    };
    this.state.changes.unshift(change);
    this.state.idempotency[`change:${key}`] = change.id;
    this.save();
    return this.changeDetail(change.id);
  }

  decide(id: string, decision: "APPLIED" | "REJECTED", note: string | null): StagedChangeDetail {
    const change = this.state.changes.find((item) => item.id === id);
    if (!change) throw new Problem(404, "NOT_FOUND", "Change not found.");
    if (change.status === decision) return this.changeDetail(id);
    if (change.status !== "PENDING") throw new Problem(409, "CONFLICT", "Change already decided.");
    const now = new Date().toISOString();
    if (Date.parse(change.expiresAt) <= Date.now()) {
      change.status = "EXPIRED";
      this.save();
      throw new Problem(409, "CONFLICT", "Change expired.");
    }
    if (decision === "APPLIED") {
      const target = this.target(change);
      if (target) {
        if (target.version !== change.baseVersion)
          throw new Problem(409, "STALE_TARGET_VERSION", "Target changed after this proposal was created.");
        Object.assign(target, change.proposedPayload);
        target.version += 1;
      } else if (change.targetType === "MARKETING_ITEM") {
        this.state.marketing.unshift({
          rule: {},
          startsAt: null,
          endsAt: null,
          ...change.proposedPayload,
          id: crypto.randomUUID(),
          merchantId: MERCHANT_ID,
          kind: change.changeType === "PROMOTION_UPSERT" ? "PROMOTION" : "CAMPAIGN",
          version: 1,
          createdAt: now,
          updatedAt: now,
        } as MarketingItem);
      }
      change.appliedAt = now;
    }
    Object.assign(change, {
      status: decision,
      decidedBy: MERCHANT_ID,
      decidedAt: now,
      decisionNote: note,
      updatedAt: now,
    });
    this.save();
    return this.changeDetail(id);
  }
}

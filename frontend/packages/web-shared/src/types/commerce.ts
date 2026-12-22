/** 与 docs/api-and-events.md 第 1、2 节对应的契约类型。金额均为最小货币单位整数。 */

export type Attributes = Record<string, unknown>;

export interface Page<T> {
  items: T[];
  nextCursor: string | null;
}

export interface ProductImage {
  url: string;
  alt: string;
  width: number;
  height: number;
}

export interface ProductSummary {
  id: string;
  merchantId: string;
  title: string;
  category: string;
  description: string;
  images: ProductImage[];
  minPriceMinor: number;
  maxPriceMinor: number;
  currency: string;
}

export interface ProductVariant {
  id: string;
  sku: string;
  title: string;
  attributes: Attributes;
  priceMinor: number;
  currency: string;
  available: boolean;
}

export interface ProductDetail {
  id: string;
  merchantId: string;
  title: string;
  category: string;
  description: string;
  attributes: Attributes;
  images: ProductImage[];
  variants: ProductVariant[];
  store: { id: string; name: string; timezone: string; currency: string };
}

export interface CartItem {
  id: string;
  variantId: string;
  productId: string;
  productTitle: string;
  variantTitle: string;
  sku: string;
  attributes: Attributes;
  imageUrl: string | null;
  unitPriceMinor: number;
  currency: string;
  quantity: number;
  lineTotalMinor: number;
  available: boolean;
  availableQty: number;
}

export interface Cart {
  customerId: string;
  merchantId: string;
  items: CartItem[];
  itemCount: number;
  totalQuantity: number;
  subtotalMinor: number;
  discountMinor: number;
  totalMinor: number;
  currency: string;
  promotion: { promotionId: string; name: string; type: string; discountMinor: number } | null;
}

export interface OrderItem {
  productId: string;
  variantId: string;
  sku: string;
  productTitle: string;
  variantTitle: string;
  imageUrl: string | null;
  unitPriceMinor: number;
  quantity: number;
  lineTotalMinor: number;
  currency: string;
}

export interface Order {
  id: string;
  customerId: string;
  merchantId: string;
  status: string;
  items: OrderItem[];
  subtotalMinor: number;
  discountMinor: number;
  totalMinor: number;
  currency: string;
  createdAt: string;
  confirmedAt: string | null;
}

export interface StorePolicy {
  type: string;
  title: string;
  body: string;
}

export interface Consent {
  purpose: "proactive_outreach";
  channel: "in_app";
  granted: boolean;
  updatedAt: string | null;
}

export type BehaviorEventType =
  | "product_viewed"
  | "search_performed"
  | "category_viewed"
  | "cart_item_added"
  | "cart_item_removed"
  | "checkout_handoff_requested"
  | "assistant_opened";

export interface BehaviorEvent {
  eventType: BehaviorEventType;
  productId?: string;
  variantId?: string;
  properties?: { query?: string; category?: string; quantity?: number };
}

// 商家侧

export type ProductStatus = "DRAFT" | "ACTIVE" | "ARCHIVED";

export interface MerchantVariant {
  id: string;
  sku: string;
  title: string;
  attributes: Attributes;
  priceMinor: number;
  currency: string;
  availableQty: number;
  safetyStock: number;
  status: "ACTIVE" | "INACTIVE";
  version: number;
}

export interface MerchantProduct {
  id: string;
  merchantId: string;
  title: string;
  category: string;
  description: string;
  attributes: Attributes;
  images: ProductImage[];
  status: ProductStatus;
  version: number;
  createdAt: string;
  updatedAt: string;
  variants: MerchantVariant[];
}

export interface InventoryItem {
  variantId: string;
  productId: string;
  productTitle: string;
  sku: string;
  variantTitle: string;
  attributes: Attributes;
  priceMinor: number;
  currency: string;
  availableQty: number;
  safetyStock: number;
  status: "ACTIVE" | "INACTIVE";
  version: number;
}

export type MarketingStatus = "DRAFT" | "ACTIVE" | "ENDED" | "CANCELLED";

export type PromotionRule =
  | { type: "PERCENT_OFF"; percentOff: number; minSubtotalMinor?: number; maxDiscountMinor?: number }
  | { type: "FIXED_AMOUNT_OFF"; amountOffMinor: number; minSubtotalMinor?: number };

export interface MarketingItem {
  id: string;
  merchantId: string;
  kind: "PROMOTION" | "CAMPAIGN";
  name: string;
  status: MarketingStatus;
  startsAt: string | null;
  endsAt: string | null;
  rule: PromotionRule | Record<string, never> | null;
  content: Record<string, unknown>;
  version: number;
  createdAt: string;
  updatedAt: string;
}

export type OverviewMetricKey =
  | "gmvMinor"
  | "orderCount"
  | "unitsSold"
  | "lowStockVariantCount"
  | "pendingChangeCount"
  | "activePromotionCount"
  | "activeCampaignCount";

export interface MetricDefinition {
  key: string;
  label: string;
  unit: string;
  description: string;
}

export interface AnalyticsOverview {
  merchantId: string;
  from: string;
  to: string;
  timezone: string;
  currency: string;
  metrics: Record<OverviewMetricKey, number>;
  definitions: MetricDefinition[];
}

export interface ProductPerformance {
  merchantId: string;
  from: string;
  to: string;
  timezone: string;
  currency: string;
  items: {
    productId: string;
    productTitle: string;
    unitsSold: number;
    salesMinor: number;
    currency: string;
  }[];
  definitions: MetricDefinition[];
}

export type ChangeType =
  "PRODUCT_UPDATE" | "VARIANT_PRICE_UPDATE" | "INVENTORY_ADJUST" | "PROMOTION_UPSERT" | "CAMPAIGN_UPSERT";

export type ChangeStatus = "PENDING" | "APPLIED" | "REJECTED" | "EXPIRED";

export interface StagedChange {
  id: string;
  merchantId: string;
  changeType: ChangeType;
  targetType: "PRODUCT" | "PRODUCT_VARIANT" | "MARKETING_ITEM";
  targetId: string | null;
  rationale: string;
  status: ChangeStatus;
  requestedByType: "HUMAN" | "AGENT";
  requestedById: string;
  idempotencyKey: string;
  baseVersion: number | null;
  decidedBy: string | null;
  decidedAt: string | null;
  appliedAt: string | null;
  decisionNote: string | null;
  expiresAt: string;
  createdAt: string;
  updatedAt: string;
}

export interface ChangeDiffItem {
  field: string;
  currentValue: unknown;
  proposedValue: unknown;
}

export interface StagedChangeDetail extends StagedChange {
  proposedPayload: Record<string, unknown>;
  currentTarget: Record<string, unknown> | null;
  diff: ChangeDiffItem[];
}

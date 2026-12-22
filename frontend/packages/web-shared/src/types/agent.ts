import type {
  AnalyticsOverview,
  Cart,
  InventoryItem,
  Order,
  StagedChange,
  StagedChangeDetail,
  StorePolicy,
} from "./commerce";

/** 与 docs/api-and-events.md 第 3 节对应的契约类型。 */

export type Channel = "shopping" | "merchant";

export interface Conversation {
  id: string;
  channel: Channel;
  title: string | null;
  createdAt: string;
  lastMessageAt?: string | null;
}

export type MessagePart =
  { type: "text"; text: string } | { type: "ui"; blockType: string; payload: unknown };

export interface AgentMessage {
  id: string;
  role: "user" | "assistant";
  createdAt: string;
  parts: MessagePart[];
}

export type AgentEvent =
  | { event: "text_delta"; data: { delta: string } }
  | { event: "tool_call"; data: { toolName: string; phase: "started" | "completed" | "failed" } }
  | { event: "ui"; data: { blockType: string; payload: unknown } }
  | { event: "cart_update"; data: { cart: Cart } }
  | { event: "change_update"; data: { change: StagedChange } }
  | { event: "turn_complete"; data: { messageId: string; finishReason: string } }
  | { event: "error"; data: { code: string; message: string; retryable: boolean } };

export interface ProductCardItem {
  productId: string;
  variantId: string;
  title: string;
  variantTitle: string;
  imageUrl: string | null;
  priceMinor: number;
  currency: string;
  available: boolean;
  reason?: string;
}

export interface ShoppingPlan {
  title: string;
  intro?: string;
  steps: { label: string; detail?: string; item: ProductCardItem }[];
  /** 由服务端按最新价格合计，前端不自行计算。 */
  totalMinor: number;
  budgetMinor?: number | null;
  currency: string;
}

export interface BlockPayloads {
  product_cards: { items: ProductCardItem[] };
  product_comparison: {
    items: ProductCardItem[];
    attributes: { label: string; values: (string | null)[] }[];
  };
  shopping_plan: ShoppingPlan;
  order_summary: { order: Order };
  checkout_handoff: { checkoutUrl: string; cart: Cart };
  store_policy: StorePolicy;
  cart_snapshot: { cart: Cart };
  change_preview: { change: StagedChangeDetail };
  analytics_summary: Pick<AnalyticsOverview, "from" | "to" | "currency" | "metrics" | "definitions">;
  inventory_summary: { items: InventoryItem[] };
}

export interface ProactiveAction {
  id: string;
  triggerType: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  deepLink: string | null;
  expiresAt: string | null;
}

export interface MemoryFact {
  id: string;
  factKey: string;
  value: Record<string, unknown>;
  confidence: number;
  sourceSummary: string | null;
  expiresAt: string | null;
  createdAt: string;
}

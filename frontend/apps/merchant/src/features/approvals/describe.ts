import {
  attributeLabel,
  attributeValue,
  formatDateTime,
  formatMoney,
  type ChangeType,
  type MarketingItem,
  type StagedChange,
} from "web-shared";

export const CHANGE_LABELS: Record<ChangeType, string> = {
  PRODUCT_UPDATE: "修改商品信息",
  VARIANT_PRICE_UPDATE: "调整价格",
  INVENTORY_ADJUST: "调整库存",
  PROMOTION_UPSERT: "促销设置",
  CAMPAIGN_UPSERT: "活动设置",
};

/** 批准后会发生什么。只陈述系统的既定行为，不预测效果。 */
export const CHANGE_EFFECTS: Record<ChangeType, string> = {
  PRODUCT_UPDATE: "商品页会立即显示新内容。已有订单中的商品信息不变。",
  VARIANT_PRICE_UPDATE:
    "新价格立即生效，购物车会按新价格重新计算，已有订单不变。如果是降价，系统会评估是否提醒关注过它的顾客。",
  INVENTORY_ADJUST:
    "可售库存会设为新的数量，不是在原有数量上增加。恢复有货时，系统会评估是否提醒关注过它的顾客。",
  PROMOTION_UPSERT: "状态为进行中且在有效期内时，符合条件的购物车会自动使用。存为草稿则不影响顾客。",
  CAMPAIGN_UPSERT: "活动内容会更新。活动只用于展示，不改变商品价格。",
};

export const MARKETING_STATUS: Record<string, string> = {
  DRAFT: "草稿",
  ACTIVE: "进行中",
  ENDED: "已结束",
  CANCELLED: "已取消",
};
export const PRODUCT_STATUS: Record<string, string> = { DRAFT: "草稿", ACTIVE: "在售", ARCHIVED: "已下架" };

const FIELD_LABELS: Record<string, string> = {
  title: "标题",
  description: "描述",
  category: "分类",
  attributes: "规格参数",
  status: "状态",
  priceMinor: "价格",
  currency: "币种",
  availableQty: "可售库存",
  safetyStock: "安全库存",
  name: "名称",
  startsAt: "开始时间",
  endsAt: "结束时间",
  rule: "优惠规则",
  content: "展示内容",
};
export const fieldLabel = (field: string) => FIELD_LABELS[field] ?? field;

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export function describeRule(rule: MarketingItem["rule"] | unknown, currency: string): string {
  if (!isObject(rule)) return "没有规则";
  const money = (value: unknown) => formatMoney(Number(value), currency);
  const threshold = rule.minSubtotalMinor ? `满 ${money(rule.minSubtotalMinor)}` : "无门槛";
  if (rule.type === "FIXED_AMOUNT_OFF")
    return `${threshold}${rule.minSubtotalMinor ? " " : "，"}减 ${money(rule.amountOffMinor)}`;
  if (rule.type === "PERCENT_OFF")
    return `${threshold}${rule.minSubtotalMinor ? " " : "，"}优惠 ${Number(rule.percentOff)}%${rule.maxDiscountMinor ? `，最多减 ${money(rule.maxDiscountMinor)}` : ""}`;
  return "没有规则";
}

export function describeValue(
  field: string,
  value: unknown,
  change: Pick<StagedChange, "changeType">,
  currency = "CNY",
): string {
  if (value === null || value === undefined || value === "") return "未设置";
  if (field === "priceMinor") return formatMoney(Number(value), currency);
  if (field === "startsAt" || field === "endsAt") return formatDateTime(String(value));
  if (field === "rule") return describeRule(value, currency);
  if (field === "status")
    return (
      (change.changeType === "PRODUCT_UPDATE" ? PRODUCT_STATUS : MARKETING_STATUS)[String(value)] ??
      String(value)
    );
  if (field === "availableQty" || field === "safetyStock") return `${Number(value)} 件`;
  if (isObject(value))
    return Object.entries(value)
      .map(([key, item]) =>
        field === "attributes" ? `${attributeLabel(key)}：${attributeValue(item)}` : attributeValue(item),
      )
      .join("\n");
  return attributeValue(value);
}

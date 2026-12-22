const ATTRIBUTE_LABELS: Record<string, string> = {
  brand: "品牌",
  color: "颜色",
  size: "尺寸",
  material: "材质",
  age: "适用年龄",
  pieces: "片数",
  count: "数量",
  theme: "主题",
  finishedSize: "成品尺寸",
  pressureBar: "泵压（巴）",
  steamWand: "蒸汽棒",
  waterTankMl: "水箱（毫升）",
  resolution: "分辨率",
  autoFraming: "自动追踪",
  microphone: "麦克风",
  wirelessCharging: "无线充电",
  colorTemperature: "色温",
  cri: "显色指数",
  removableCover: "可拆洗外套",
  capacityGallon: "容量（加仑）",
  includes: "包含",
};

export function attributeLabel(key: string): string {
  return ATTRIBUTE_LABELS[key] ?? key;
}

export function attributeValue(value: unknown): string {
  if (typeof value === "boolean") return value ? "有" : "无";
  if (typeof value === "string" || typeof value === "number") return String(value);
  if (value === null || value === undefined) return "未提供";
  return Array.isArray(value) ? value.map(attributeValue).join("、") : JSON.stringify(value);
}

const TOOL_LABELS: Record<string, string> = {
  search_products: "搜索在售商品",
  get_product: "核对商品详情",
  get_customer_context: "读取你的偏好",
  get_cart: "查看购物车",
  add_to_cart: "加入购物车",
  update_cart_item: "更新购物车",
  remove_cart_item: "移出购物车",
  request_checkout_handoff: "准备结算入口",
  list_orders: "查询订单",
  get_order: "查询订单详情",
  get_store_policy: "查阅店铺政策",
  get_store_policies: "查阅店铺政策",
  get_analytics_overview: "读取经营指标",
  get_product_performance: "读取商品销售",
  list_products: "读取商品列表",
  list_inventory: "读取库存",
  list_promotions: "读取促销",
  list_campaigns: "读取活动",
  get_staged_changes: "查看待审批变更",
  get_staged_change: "查看变更详情",
  create_staged_change: "提交审批",
};

/** 展示类工具对用户没有信息量，返回 null 表示不显示。 */
export function toolLabel(name: string): string | null {
  if (name.startsWith("present_")) return null;
  return TOOL_LABELS[name] ?? "查询数据";
}

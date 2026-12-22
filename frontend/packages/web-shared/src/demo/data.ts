import type {
  Consent,
  MarketingItem,
  MerchantProduct,
  MerchantVariant,
  Order,
  OrderItem,
  StagedChangeDetail,
  StorePolicy,
} from "../types/commerce";
import type { AgentMessage, Conversation, MemoryFact, ProactiveAction } from "../types/agent";

/** 与 database/seeds/load_demo_data.py 使用相同的 ID 和商品事实。 */
export const CUSTOMER_ID = "00000000-0000-0000-0000-000000000001";
export const MERCHANT_ID = "00000000-0000-0000-0000-000000000002";
export const CURRENCY = "CNY";

const DAY = 86_400_000;
const HOUR = 3_600_000;
const at = (offset: number) => new Date(Date.now() + offset).toISOString();

type VariantSeed = [
  id: number,
  sku: string,
  title: string,
  price: number,
  qty: number,
  safety: number,
  attributes: Record<string, unknown>,
];

function product(
  n: number,
  title: string,
  category: string,
  description: string,
  attributes: Record<string, unknown>,
  image: [file: string, alt: string],
  variants: VariantSeed[],
): MerchantProduct {
  return {
    id: `10000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    merchantId: MERCHANT_ID,
    title,
    category,
    description,
    attributes: { brand: "拾光", ...attributes },
    images: [{ url: `/media/products/${image[0]}.webp`, alt: image[1], width: 800, height: 600 }],
    status: "ACTIVE",
    version: 1,
    createdAt: at(-60 * DAY),
    updatedAt: at(-5 * DAY),
    variants: variants.map(
      ([
        id,
        sku,
        variantTitle,
        priceMinor,
        availableQty,
        safetyStock,
        variantAttributes,
      ]): MerchantVariant => ({
        id: `20000000-0000-4000-8000-${String(id).padStart(12, "0")}`,
        sku,
        title: variantTitle,
        attributes: variantAttributes,
        priceMinor,
        currency: CURRENCY,
        availableQty,
        safetyStock,
        status: "ACTIVE",
        version: 1,
      }),
    ),
  };
}

function seedProducts(): MerchantProduct[] {
  return [
    product(
      1,
      "拾光 Signature 意式半自动咖啡机",
      "厨房电器",
      "15 巴泵压与蒸汽棒，在家也能做出稳定浓缩和绵密奶泡；1.8L 水箱适合日常家庭使用。",
      { pressureBar: 15, steamWand: true, waterTankMl: 1800, color: "哑光黑" },
      ["coffee-machine", "意式半自动咖啡机"],
      [[1, "SG-COF-001", "哑光黑 · 15 巴", 159900, 4, 5, { color: "哑光黑", pressureBar: 15 }]],
    ),
    product(
      2,
      "拾光 Select 1080P 自动追踪摄像头",
      "数码配件",
      "1080P 高清画质与自动追踪，视频会议和直播都清晰稳定；内置双麦克风。",
      { resolution: "1080P", autoFraming: true, microphone: true, color: "黑色" },
      ["webcam", "1080P 自动追踪摄像头"],
      [[2, "SG-CAM-001", "黑色 · 1080P", 39900, 0, 5, { color: "黑色", resolution: "1080P" }]],
    ),
    product(
      3,
      "拾光 Select 无线充电护眼台灯",
      "家居照明",
      "无频闪护眼照明，支持无线充电，适合书桌与床头使用。",
      { wirelessCharging: true, colorTemperature: "3000K-5000K", cri: "Ra95" },
      ["desk-lamp", "无线充电护眼台灯"],
      [
        [3, "SG-LMP-001-WHT", "暖光白", 26900, 18, 5, { color: "暖光白" }],
        [4, "SG-LMP-001-BLK", "曜石黑", 27900, 2, 5, { color: "曜石黑" }],
      ],
    ),
    product(
      4,
      "拾光 Playroom 原木积木套装（54 片）",
      "儿童玩具",
      "54 片榉木积木，圆角打磨，适合亲子搭建和早期空间启蒙。",
      { pieces: 54, material: "榉木", age: "3 岁以上" },
      ["wooden-blocks", "原木积木套装"],
      [[5, "SG-TOY-001", "54 片原木色", 15900, 35, 8, { color: "原木色", pieces: 54 }]],
    ),
    product(
      5,
      "拾光 Playroom 国家公园拼图（1000 片）",
      "拼图益智",
      "1000 片国家公园主题拼图，适合周末专注放松，成品适合装裱。",
      { pieces: 1000, theme: "国家公园", finishedSize: "68 × 48 cm" },
      ["national-parks-puzzle", "国家公园主题拼图"],
      [[6, "SG-PUZ-001", "1000 片", 12900, 12, 5, { pieces: 1000, theme: "国家公园" }]],
    ),
    product(
      6,
      "拾光 Paws 记忆棉护脊狗床（大号）",
      "宠物用品",
      "高密度记忆棉支撑关节，可拆洗外套方便日常清洁；大号适合中大型犬。",
      { size: "大号", material: "记忆棉", removableCover: true },
      ["dog-bed", "宠物记忆棉狗床"],
      [[7, "SG-PET-001-L", "大号 · 灰色", 29900, 3, 5, { color: "灰色", size: "大号" }]],
    ),
    product(
      7,
      "拾光 Paws 桌面生态鱼缸入门套装",
      "水族用品",
      "包含鱼缸、过滤器和 LED 灯，入门即可布置桌面水景。",
      { capacityGallon: 10, includes: "鱼缸、过滤器、LED 灯" },
      ["aquarium-kit", "桌面生态鱼缸"],
      [[8, "SG-AQU-001", "10 加仑入门套装", 49900, 4, 5, { capacityGallon: 10 }]],
    ),
    product(
      8,
      "拾光 Makers 草原拼图（300 片）",
      "拼图益智",
      "300 片草原主题拼图，难度适中，适合亲子共同完成。",
      { pieces: 300, theme: "草原", finishedSize: "38 × 27 cm" },
      ["meadow-puzzle", "草原主题拼图"],
      [[9, "SG-PUZ-002", "300 片", 7900, 25, 5, { pieces: 300, theme: "草原" }]],
    ),
    product(
      9,
      "拾光 Playroom 太阳系科普海报套装（4 张）",
      "儿童科普",
      "4 张复古风格太阳系海报，适合儿童房和书房装饰，也能做天文启蒙。",
      { count: 4, theme: "太阳系", size: "42 × 30 cm" },
      ["solar-posters", "太阳系科普海报"],
      [[10, "SG-DEC-001", "4 张套装", 6900, 40, 8, { count: 4 }]],
    ),
  ];
}

export interface CartLine {
  id: string;
  variantId: string;
  quantity: number;
}

export interface DemoState {
  products: MerchantProduct[];
  marketing: MarketingItem[];
  policies: StorePolicy[];
  cart: CartLine[];
  orders: Order[];
  consent: Consent;
  changes: StagedChangeDetail[];
  conversations: Conversation[];
  messages: Record<string, (AgentMessage & { clientMessageId?: string })[]>;
  memories: MemoryFact[];
  actions: Record<"customer" | "merchant", ProactiveAction[]>;
  idempotency: Record<string, string>;
}

export function orderLine(products: MerchantProduct[], variantId: string, quantity: number): OrderItem {
  const owner = products.find((p) => p.variants.some((v) => v.id === variantId))!;
  const variant = owner.variants.find((v) => v.id === variantId)!;
  return {
    productId: owner.id,
    variantId,
    sku: variant.sku,
    productTitle: owner.title,
    variantTitle: variant.title,
    imageUrl: owner.images[0]?.url ?? null,
    unitPriceMinor: variant.priceMinor,
    quantity,
    lineTotalMinor: variant.priceMinor * quantity,
    currency: CURRENCY,
  };
}

function seedOrders(products: MerchantProduct[]): Order[] {
  const make = (n: number, customerId: string, daysAgo: number, picks: [number, number][]): Order => {
    const items = picks.map(([variant, quantity]) =>
      orderLine(products, `20000000-0000-4000-8000-${String(variant).padStart(12, "0")}`, quantity),
    );
    const subtotalMinor = items.reduce((sum, item) => sum + item.lineTotalMinor, 0);
    const createdAt = at(-daysAgo * DAY);
    return {
      id: `40000000-0000-4000-8000-${String(n).padStart(12, "0")}`,
      customerId,
      merchantId: MERCHANT_ID,
      status: "CONFIRMED",
      items,
      subtotalMinor,
      discountMinor: 0,
      totalMinor: subtotalMinor,
      currency: CURRENCY,
      createdAt,
      confirmedAt: createdAt,
    };
  };
  const mine = [
    make(1, CUSTOMER_ID, 8, [
      [3, 1],
      [5, 1],
    ]),
    make(2, CUSTOMER_ID, 3, [
      [7, 1],
      [9, 1],
    ]),
  ];
  // 其他客户的订单只用于商家概览，固定分布，便于演示结果可复现。
  const popular = [3, 9, 5, 1, 10, 6, 3, 8, 5, 9, 7, 3];
  const others = Array.from({ length: 26 }, (_, i) =>
    make(100 + i, "00000000-0000-0000-0000-000000000011", 0.4 + i * 1.1, [
      [popular[i % popular.length]!, i % 5 === 0 ? 2 : 1],
      ...(i % 3 === 0 ? ([[popular[(i + 4) % popular.length]!, 1]] as [number, number][]) : []),
    ]),
  );
  return [...mine, ...others].sort((a, b) => b.createdAt.localeCompare(a.createdAt));
}

function seedChanges(products: MerchantProduct[]): StagedChangeDetail[] {
  const base = {
    merchantId: MERCHANT_ID,
    targetType: "PRODUCT_VARIANT" as const,
    currentTarget: null,
    diff: [],
  };
  return [
    {
      ...base,
      id: "50000000-0000-4000-8000-000000000001",
      changeType: "INVENTORY_ADJUST",
      targetId: products[0]!.variants[0]!.id,
      rationale: "近 7 天咖啡机销量增长，当前库存低于安全库存，建议补货至 20 件。",
      status: "PENDING",
      requestedByType: "AGENT",
      requestedById: MERCHANT_ID,
      idempotencyKey: "seed-change-restock-coffee",
      baseVersion: 1,
      decidedBy: null,
      decidedAt: null,
      appliedAt: null,
      decisionNote: null,
      expiresAt: at(2 * DAY),
      createdAt: at(-45 * 60_000),
      updatedAt: at(-45 * 60_000),
      proposedPayload: { availableQty: 20 },
    },
    {
      ...base,
      id: "50000000-0000-4000-8000-000000000002",
      changeType: "VARIANT_PRICE_UPDATE",
      targetId: products[2]!.variants[0]!.id,
      rationale: "台灯参与本周家居焕新活动，建议调整到 269 元。",
      status: "APPLIED",
      requestedByType: "HUMAN",
      requestedById: MERCHANT_ID,
      idempotencyKey: "seed-change-lamp-price",
      baseVersion: 1,
      decidedBy: MERCHANT_ID,
      decidedAt: at(-9 * DAY),
      appliedAt: at(-9 * DAY),
      decisionNote: "同意，按活动价执行。",
      expiresAt: at(-8 * DAY),
      createdAt: at(-10 * DAY),
      updatedAt: at(-9 * DAY),
      proposedPayload: { priceMinor: 26900, currency: CURRENCY },
    },
  ];
}

export function seedState(): DemoState {
  const products = seedProducts();
  const coffee = products[0]!;
  return {
    products,
    marketing: [
      {
        id: "80000000-0000-4000-8000-000000000001",
        merchantId: MERCHANT_ID,
        kind: "PROMOTION",
        name: "周末满 300 减 30",
        status: "ACTIVE",
        startsAt: at(-12 * HOUR),
        endsAt: at(5 * DAY),
        rule: { type: "FIXED_AMOUNT_OFF", amountOffMinor: 3000, minSubtotalMinor: 30000 },
        content: { title: "周末满 300 减 30", description: "活动期间，单笔订单满 300 元立减 30 元。" },
        version: 1,
        createdAt: at(-DAY),
        updatedAt: at(-12 * HOUR),
      },
      {
        id: "80000000-0000-4000-8000-000000000002",
        merchantId: MERCHANT_ID,
        kind: "CAMPAIGN",
        name: "冬日焕新季",
        status: "ACTIVE",
        startsAt: at(-12 * HOUR),
        endsAt: at(14 * DAY),
        rule: {},
        content: {
          headline: "冬日焕新季",
          body: "精选家居与厨房好物，陪你过一个温暖的冬天。",
          ctaLabel: "去逛逛",
        },
        version: 1,
        createdAt: at(-DAY),
        updatedAt: at(-12 * HOUR),
      },
    ],
    policies: [
      { type: "shipping", title: "配送说明", body: "标准配送 3-5 个工作日送达；订单满 199 元免运费。" },
      { type: "returns", title: "退换货政策", body: "签收后 7 天内可申请无理由退换，商品需保持完好。" },
      { type: "price_match", title: "价格说明", body: "商品价格和优惠以结算页为准。" },
    ],
    cart: [
      { id: "30000000-0000-4000-8000-000000000001", variantId: products[3]!.variants[0]!.id, quantity: 1 },
    ],
    orders: seedOrders(products),
    consent: { purpose: "proactive_outreach", channel: "in_app", granted: true, updatedAt: at(-11 * DAY) },
    changes: seedChanges(products),
    conversations: [],
    messages: {},
    memories: [
      {
        id: "72000000-0000-4000-8000-000000000001",
        factKey: "budget_max_minor",
        value: { amountMinor: 200000, currency: CURRENCY },
        confidence: 0.95,
        sourceSummary: "你说过“预算 2000 元以内”",
        expiresAt: null,
        createdAt: at(-3 * HOUR),
      },
      {
        id: "72000000-0000-4000-8000-000000000002",
        factKey: "preferred_category",
        value: { category: "厨房电器" },
        confidence: 0.9,
        sourceSummary: "你说过“想给家里添一台意式咖啡机”",
        expiresAt: null,
        createdAt: at(-3 * HOUR),
      },
    ],
    actions: {
      customer: [
        {
          id: "73000000-0000-4000-8000-000000000001",
          triggerType: "PRICE_DROP",
          title: "你关注的咖啡机降价了",
          body: "意式半自动咖啡机降价 100 元，现价 1,599 元。",
          payload: {
            productId: coffee.id,
            variantId: coffee.variants[0]!.id,
            oldPriceMinor: 169900,
            newPriceMinor: 159900,
            currency: CURRENCY,
          },
          deepLink: `/products/${coffee.id}`,
          expiresAt: at(7 * DAY),
        },
      ],
      merchant: [
        {
          id: "73000000-0000-4000-8000-000000000002",
          triggerType: "LOW_STOCK",
          title: "狗床库存低于安全库存",
          body: "记忆棉护脊狗床（大号 · 灰色）剩 3 件，安全库存是 5 件。",
          payload: {
            productId: products[5]!.id,
            variantId: products[5]!.variants[0]!.id,
            availableQty: 3,
            safetyStock: 5,
          },
          deepLink: "/merchant/inventory",
          expiresAt: at(2 * DAY),
        },
      ],
    },
    idempotency: {},
  };
}

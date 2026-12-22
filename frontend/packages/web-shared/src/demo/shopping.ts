import { formatMoney } from "../lib/format";
import { attributeLabel, attributeValue } from "../lib/labels";
import type { AgentEvent, ProductCardItem } from "../types/agent";
import type { MerchantProduct } from "../types/commerce";
import { CURRENCY } from "./data";
import type { DemoStore } from "./store";

export type Script = Generator<AgentEvent, void>;

export const say = (delta: string): AgentEvent => ({ event: "text_delta", data: { delta } });
export function* tool(name: string): Script {
  yield { event: "tool_call", data: { toolName: name, phase: "started" } };
  yield { event: "tool_call", data: { toolName: name, phase: "completed" } };
}
export const block = (blockType: string, payload: unknown): AgentEvent => ({
  event: "ui",
  data: { blockType, payload },
});

/** 找出文本中用「」点名或直接写出的商品。 */
export function mentioned(store: DemoStore, text: string): MerchantProduct[] {
  return store.state.products
    .filter((product) => text.includes(product.title))
    .sort((a, b) => text.indexOf(a.title) - text.indexOf(b.title));
}

function card(product: MerchantProduct, reason?: string): ProductCardItem {
  const variant = product.variants.find((v) => v.availableQty > 0) ?? product.variants[0]!;
  return {
    productId: product.id,
    variantId: variant.id,
    title: product.title,
    variantTitle: variant.title,
    imageUrl: product.images[0]?.url ?? null,
    priceMinor: variant.priceMinor,
    currency: CURRENCY,
    available: variant.availableQty > 0,
    reason,
  };
}

const NEEDS: { match: RegExp; products: [n: number, reason: string][] }[] = [
  {
    match: /咖啡|奶泡|拿铁|浓缩/,
    products: [[1, "15 巴泵压，带蒸汽棒，可以自己打奶泡"]],
  },
  {
    match: /孩子|儿童|小朋友|宝宝|岁|亲子|幼儿/,
    products: [
      [4, "榉木材质、圆角打磨，标注 3 岁以上可用"],
      [8, "300 片难度适中，适合大人陪着一起拼"],
      [9, "可以贴在儿童房，顺便认识太阳系"],
    ],
  },
  {
    match: /狗|犬|宠物/,
    products: [[6, "记忆棉支撑关节，外套可拆洗，适合中大型犬"]],
  },
  { match: /鱼|水族|水景/, products: [[7, "鱼缸、过滤器和灯都配好了，不用另外买"]] },
  {
    match: /灯|书桌|阅读|看书|学习|办公|床头/,
    products: [[3, "无频闪，色温 3000K-5000K，底座还能给手机无线充电"]],
  },
  {
    match: /拼图|放松|周末|解压/,
    products: [
      [5, "1000 片，适合慢慢拼，成品可以装裱"],
      [8, "300 片，一个下午能完成"],
    ],
  },
  {
    match: /礼物|送人|乔迁|装饰|朋友|生日/,
    products: [
      [3, "实用，书桌和床头都用得上"],
      [5, "适合喜欢安静活动的人，成品能装裱"],
      [9, "4 张一套，适合布置房间"],
    ],
  },
];

function budgetOf(text: string): number | null {
  const match = /(\d+)\s*(?:元|块)?\s*(?:以内|以下|之内|内)|预算\D{0,3}(\d+)/.exec(text);
  const value = match?.[1] ?? match?.[2];
  return value ? Number(value) * 100 : null;
}

const PLANS: { match: RegExp; title: string; steps: [n: number, label: string, detail: string][] }[] = [
  {
    match: /孩子|儿童|小朋友|宝宝|亲子/,
    title: "给孩子布置一个玩耍和阅读的角落",
    steps: [
      [4, "先放一件耐玩的", "54 片榉木积木，标注 3 岁以上可用"],
      [3, "再把光线补上", "无频闪台灯，看绘本时用"],
      [9, "最后布置墙面", "4 张太阳系海报，尺寸 42 × 30 cm"],
      [8, "可以一起完成的", "300 片拼图，难度适中"],
    ],
  },
  {
    match: /./,
    title: "布置一张舒服的书桌",
    steps: [
      [3, "先解决照明", "无频闪，色温 3000K-5000K，底座可无线充电"],
      [9, "给墙面一点内容", "4 张一套，尺寸 42 × 30 cm"],
      [5, "留一件休息时做的事", "1000 片拼图，成品可以装裱"],
    ],
  },
];

/** 多件搭配：按顺序放进预算，放不下的说明原因，不硬凑。 */
function* plan(store: DemoStore, text: string): Script {
  const budget = budgetOf(text);
  yield* tool("search_products");
  const template = PLANS.find((item) => item.match.test(text))!;
  const sellable = new Set(store.sellable().map((product) => product.id));
  let totalMinor = 0;
  const skipped: string[] = [];
  const steps = template.steps.flatMap(([n, label, detail]) => {
    const product = store.state.products[n - 1]!;
    if (!sellable.has(product.id)) return [];
    const item = card(product);
    if (budget !== null && totalMinor + item.priceMinor > budget) {
      skipped.push(`${product.title}（${formatMoney(item.priceMinor, CURRENCY)}）`);
      return [];
    }
    totalMinor += item.priceMinor;
    return [{ label, detail, item }];
  });
  if (steps.length === 0) {
    yield say("这个预算放不下任何一件合适的商品。可以调高预算，或者告诉我最想先解决哪一步。");
    return;
  }
  yield say(
    budget === null
      ? "按先用到的顺序排了一份清单，可以只挑其中几件："
      : `在 ${formatMoney(budget, CURRENCY)} 以内，按先用到的顺序排了一份清单：`,
  );
  yield block("shopping_plan", {
    title: template.title,
    steps,
    totalMinor,
    budgetMinor: budget,
    currency: CURRENCY,
  });
  if (skipped.length > 0) yield say(`为了不超预算，没有放进${skipped.join("、")}。`);
}

function* recommend(store: DemoStore, text: string): Script {
  const budget = budgetOf(text);
  yield* tool("search_products");
  const picks = new Map<string, string>();
  for (const need of NEEDS) {
    if (!need.match.test(text)) continue;
    for (const [n, reason] of need.products) {
      const id = store.state.products[n - 1]!.id;
      if (!picks.has(id)) picks.set(id, reason);
    }
  }
  if (picks.size === 0 && budget !== null) {
    for (const product of store.sellable()) picks.set(product.id, product.description.split(/[；，。]/)[0]!);
  }
  const sellable = store.sellable();
  const matches = [...picks].flatMap(([id, reason]) => {
    const product = sellable.find((item) => item.id === id);
    return product ? [{ product, reason }] : [];
  });
  const fits = matches
    .filter(({ product }) => budget === null || store.summary(product).minPriceMinor <= budget)
    .slice(0, 3);

  if (/摄像头|会议|直播/.test(text)) {
    yield say("店里有一款 1080P 自动追踪摄像头适合视频会议，但**目前没有库存**，所以没有放进推荐。");
    return;
  }
  if (fits.length === 0) {
    yield say(
      matches.length > 0 && budget !== null
        ? `${formatMoney(budget, CURRENCY)} 以内没有合适的在售商品。最接近的是下面这款，你可以看看是否愿意放宽预算。`
        : "在售商品里没有找到符合的。可以换个说法，告诉我用途、给谁用和大概预算。",
    );
    const nearest = matches.sort(
      (a, b) => store.summary(a.product).minPriceMinor - store.summary(b.product).minPriceMinor,
    )[0];
    if (nearest) yield block("product_cards", { items: [card(nearest.product, nearest.reason)] });
    return;
  }
  const scope = budget === null ? "" : `，都在 ${formatMoney(budget, CURRENCY)} 以内`;
  yield say(
    fits.length === 1
      ? `在售商品里最符合的是这一款${budget === null ? "" : "，价格在预算内"}：`
      : `挑了 ${fits.length} 款${scope}，**第一款最贴合你说的情况**：`,
  );
  yield block("product_cards", { items: fits.map(({ product, reason }) => card(product, reason)) });
}

function* compare(products: MerchantProduct[]): Script {
  for (let i = 0; i < products.length; i++) yield* tool("get_product");
  const keys = [...new Set(products.flatMap((p) => Object.keys(p.attributes)))].filter(
    (key) => key !== "brand",
  );
  const cheapest = [...products].sort((a, b) => a.variants[0]!.priceMinor - b.variants[0]!.priceMinor)[0]!;
  const sameCategory = new Set(products.map((p) => p.category)).size === 1;
  yield say(
    `${sameCategory ? "这几款是同类商品，主要差别在规格。" : "这几款用途不同，先看你更需要哪一种。"}价格最低的是**${cheapest.title}**。`,
  );
  yield block("product_comparison", {
    items: products.map((product) => card(product)),
    attributes: keys.map((key) => ({
      label: attributeLabel(key),
      values: products.map((p) => (key in p.attributes ? attributeValue(p.attributes[key]) : null)),
    })),
  });
  yield say(products.map((p) => `- **${p.title}**：${p.description}`).join("\n"));
}

function* aboutProduct(store: DemoStore, product: MerchantProduct, text: string): Script {
  yield* tool("get_product");
  if (/退|换|配送|运费/.test(text)) {
    yield* policies(store, text);
    return;
  }
  if (/规格|尺寸|注意|参数|材质/.test(text)) {
    yield say("商品资料里写明的规格如下：\n");
    yield say(
      Object.entries(product.attributes)
        .filter(([key]) => key !== "brand")
        .map(([key, value]) => `- ${attributeLabel(key)}：${attributeValue(value)}`)
        .join("\n"),
    );
    if (product.variants.length > 1)
      yield say(
        `\n\n另外有 ${product.variants.length} 个款式可选：${product.variants.map((v) => v.title).join("、")}。`,
      );
    return;
  }
  if (/同类|怎么选|对比|其他/.test(text)) {
    const peers = store.sellable().filter((p) => p.category === product.category && p.id !== product.id);
    if (peers.length > 0) yield* compare([product, ...peers.slice(0, 2)]);
    else
      yield say(
        `店里目前只有这一款${product.category}，没有同类可以比较。可以告诉我你最在意什么，我帮你判断它合不合适。`,
      );
    return;
  }
  yield say(
    `${product.description}\n\n以上来自商品资料。如果你有具体的使用场景，比如放在哪里、给谁用，告诉我可以判断得更准。`,
  );
}

function* policies(store: DemoStore, text: string): Script {
  yield* tool("get_store_policy");
  const type = /配送|运费|送达|发货|多久到/.test(text)
    ? "shipping"
    : /退|换/.test(text)
      ? "returns"
      : "price_match";
  yield say("店铺的规定是这样的：");
  yield block(
    "store_policy",
    store.state.policies.find((policy) => policy.type === type),
  );
}

function* reviewCart(store: DemoStore): Script {
  yield* tool("get_cart");
  const cart = store.cart();
  if (cart.items.length === 0) {
    yield say("购物车还是空的。告诉我想买什么，我先帮你挑几款。");
    return;
  }
  const short = cart.items.filter((item) => !item.available);
  if (short.length > 0)
    yield say(
      `**${short.map((item) => item.productTitle).join("、")}** 库存不足，需要调整数量后才能结算。\n\n`,
    );
  if (cart.promotion) {
    yield say(
      `已经用上了「${cart.promotion.name}」，减 ${formatMoney(cart.promotion.discountMinor, CURRENCY)}，应付 ${formatMoney(cart.totalMinor, CURRENCY)}。不需要为了优惠再加东西。`,
    );
    return;
  }
  yield* tool("search_products");
  const promotion = store.activePromotions()[0];
  const threshold =
    promotion?.rule && "minSubtotalMinor" in promotion.rule ? promotion.rule.minSubtotalMinor : undefined;
  if (!promotion || !threshold) {
    yield say("目前没有可用的促销，按现在的内容结算就可以。");
    return;
  }
  const gap = threshold - cart.subtotalMinor;
  const inCart = new Set(cart.items.map((item) => item.productId));
  const extra = store
    .sellable()
    .filter((p) => !inCart.has(p.id) && store.summary(p).minPriceMinor >= gap)
    .sort((a, b) => store.summary(a).minPriceMinor - store.summary(b).minPriceMinor)[0];
  yield say(`还差 ${formatMoney(gap, CURRENCY)} 可以参加「${promotion.name}」。`);
  if (extra) {
    yield say("如果本来就想添点什么，下面这款加上就够门槛；不需要的话，直接结算更省。");
    yield block("product_cards", { items: [card(extra, "加上后达到优惠门槛")] });
  }
}

export function* shoppingScript(store: DemoStore, text: string): Script {
  const products = mentioned(store, text);
  if (products.length > 1) {
    yield* compare(products.slice(0, 3));
  } else if (/加入购物车|加购|放进购物车/.test(text)) {
    const target = products[0] ?? lastRecommended(store);
    if (!target) {
      yield say("想加哪一款？可以告诉我商品名，或者先让我推荐几款。");
      return;
    }
    yield* tool("add_to_cart");
    const item = card(target);
    if (!item.available) {
      yield say(`${target.title} 目前没有库存，没有加入购物车。`);
      return;
    }
    const cart = store.addToCart(item.variantId, 1);
    yield { event: "cart_update", data: { cart } };
    yield say(`已把 **${target.title}**（${item.variantTitle}）加入购物车。`);
    yield block("cart_snapshot", { cart });
  } else if (products[0]) {
    yield* aboutProduct(store, products[0], text);
  } else if (/布置|一套|搭一|清单/.test(text)) {
    yield* plan(store, text);
  } else if (/结算|结账|付款|下单/.test(text)) {
    yield* tool("request_checkout_handoff");
    const cart = store.cart();
    if (cart.items.length === 0) {
      yield say("购物车是空的，还不能结算。");
      return;
    }
    yield say("请在结算页核对后自己确认，我不会替你下单。");
    yield block("checkout_handoff", { checkoutUrl: `${window.location.origin}/checkout`, cart });
  } else if (/购物车|凑单|优惠|满减|划算/.test(text)) {
    yield* reviewCart(store);
  } else if (/订单|买过/.test(text)) {
    yield* tool("list_orders");
    const order = store.myOrders()[0];
    if (order) {
      yield say("这是你最近的一笔订单：");
      yield block("order_summary", { order });
      if (/退|换/.test(text)) yield* policies(store, text);
    } else yield say("你还没有订单。");
  } else if (/退|换货|配送|运费|发货|保价|政策|多久到/.test(text)) {
    yield* policies(store, text);
  } else {
    yield* recommend(store, text);
  }
}

function lastRecommended(store: DemoStore): MerchantProduct | undefined {
  const messages = Object.values(store.state.messages).flat();
  for (const message of messages.reverse()) {
    for (const part of message.parts) {
      if (part.type === "ui" && part.blockType === "product_cards") {
        const id = (part.payload as { items: ProductCardItem[] }).items[0]?.productId;
        return store.state.products.find((product) => product.id === id);
      }
    }
  }
  return undefined;
}

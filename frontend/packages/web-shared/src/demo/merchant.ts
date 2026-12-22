import { formatMoney } from "../lib/format";
import type { MarketingItem, MerchantProduct, MerchantVariant, StagedChangeDetail } from "../types/commerce";
import { CURRENCY } from "./data";
import { block, mentioned, say, tool, type Script } from "./shopping";
import type { ChangeDraft, DemoStore } from "./store";

function lastDays(days: number): [string, string] {
  return [new Date(Date.now() - days * 86_400_000).toISOString(), new Date().toISOString()];
}

function pickVariant(product: MerchantProduct, text: string): MerchantVariant {
  return (
    product.variants.find((v) => text.includes(v.title)) ??
    [...product.variants].sort((a, b) => a.availableQty - b.availableQty)[0]!
  );
}

function* propose(store: DemoStore, draft: ChangeDraft, lead: string): Script {
  yield* tool("get_staged_changes");
  const existing = store.state.changes.find(
    (change) =>
      change.status === "PENDING" &&
      change.changeType === draft.changeType &&
      change.targetId !== null &&
      change.targetId === draft.targetId,
  );
  if (existing) {
    yield say("这个对象已经有一条同类变更在等待审批，所以没有重复提交：");
    yield block("change_preview", { change: store.changeDetail(existing.id) });
    return;
  }
  yield* tool("create_staged_change");
  const change: StagedChangeDetail = store.createChange(draft, "AGENT", crypto.randomUUID());
  yield { event: "change_update", data: { change } };
  yield say(lead);
  yield block("change_preview", { change });
  yield say("现在是待审批状态，你批准之后才会生效。");
}

function* restock(store: DemoStore, product: MerchantProduct, text: string): Script {
  yield* tool("list_inventory");
  yield* tool("get_product_performance");
  const variant = pickVariant(product, text);
  const sold =
    store.performance(...lastDays(30)).items.find((item) => item.productId === product.id)?.unitsSold ?? 0;
  const asked = /(\d+)\s*件/.exec(text.replace(product.title, "").replace(variant.title, ""));
  const availableQty = asked
    ? Number(asked[1])
    : Math.max(variant.safetyStock * 3, sold + variant.safetyStock);
  if (availableQty <= variant.availableQty) {
    yield say(
      `现有 ${variant.availableQty} 件，高于安全库存 ${variant.safetyStock} 件，近 30 天卖出 ${sold} 件，暂时不需要补货。`,
    );
    return;
  }
  yield* propose(
    store,
    {
      changeType: "INVENTORY_ADJUST",
      targetType: "PRODUCT_VARIANT",
      targetId: variant.id,
      proposedPayload: { availableQty },
      rationale: `当前 ${variant.availableQty} 件，安全库存 ${variant.safetyStock} 件；该商品近 30 天卖出 ${sold} 件。建议补到 ${availableQty} 件。`,
    },
    `近 30 天卖出 ${sold} 件，现有 ${variant.availableQty} 件。建议补到 **${availableQty} 件**：`,
  );
}

function* reprice(store: DemoStore, product: MerchantProduct, text: string): Script {
  yield* tool("get_product");
  yield* tool("get_product_performance");
  const variant = pickVariant(product, text);
  const rest = text.replace(product.title, "").replace(variant.title, "");
  const exact = /(?:到|为|成)\s*(\d+(?:\.\d{1,2})?)\s*元/.exec(rest);
  const percent = /(?:降|优惠|打折)\D{0,3}(\d{1,2})\s*%/.exec(rest);
  const priceMinor = exact
    ? Math.round(Number(exact[1]) * 100)
    : Math.round((variant.priceMinor * (100 - Number(percent?.[1] ?? 5))) / 1000) * 10;
  const performance = store.performance(...lastDays(30)).items.find((item) => item.productId === product.id);
  yield* propose(
    store,
    {
      changeType: "VARIANT_PRICE_UPDATE",
      targetType: "PRODUCT_VARIANT",
      targetId: variant.id,
      proposedPayload: { priceMinor, currency: CURRENCY },
      rationale: `近 30 天卖出 ${performance?.unitsSold ?? 0} 件，库存 ${variant.availableQty} 件。${exact ? "按你指定的价格调整。" : "建议小幅降价，观察一周销量后再决定。"}`,
    },
    `现价 ${formatMoney(variant.priceMinor, CURRENCY)}，拟调整为 **${formatMoney(priceMinor, CURRENCY)}**。系统没有成本数据，**请你确认毛利是否可以接受**：`,
  );
}

function* rewrite(store: DemoStore, product: MerchantProduct): Script {
  yield* tool("get_product");
  const facts = product.description.split(/[；。]/).filter(Boolean);
  const description = `${[...facts].reverse().join("。")}。`;
  yield* propose(
    store,
    {
      changeType: "PRODUCT_UPDATE",
      targetType: "PRODUCT",
      targetId: product.id,
      proposedPayload: {
        description: facts.length > 1 ? description : `${product.description}签收后 7 天内可申请无理由退换。`,
      },
      rationale: "把使用场景放到最前面，方便顾客先判断是否适合自己；没有新增商品资料之外的说法。",
    },
    "我只调整了表达顺序，没有添加商品资料里没有的卖点：",
  );
}

function* marketing(store: DemoStore, item: MarketingItem): Script {
  yield* tool(item.kind === "PROMOTION" ? "list_promotions" : "list_campaigns");
  const end = Date.parse(item.endsAt ?? new Date().toISOString());
  const endsAt = new Date(end + 3 * 86_400_000).toISOString();
  yield* propose(
    store,
    {
      changeType: item.kind === "PROMOTION" ? "PROMOTION_UPSERT" : "CAMPAIGN_UPSERT",
      targetType: "MARKETING_ITEM",
      targetId: item.id,
      proposedPayload: {
        name: item.name,
        status: item.status,
        startsAt: item.startsAt,
        endsAt,
        rule: item.rule ?? {},
        content: item.content,
      },
      rationale: "延长 3 天以覆盖下一个周末，规则和文案保持不变。",
    },
    `建议把「${item.name}」延长 3 天，其他内容不变：`,
  );
}

function* newPromotion(store: DemoStore): Script {
  yield* tool("get_product_performance");
  yield* propose(
    store,
    {
      changeType: "PROMOTION_UPSERT",
      targetType: "MARKETING_ITEM",
      targetId: null,
      proposedPayload: {
        name: "拼图与积木 9 折",
        status: "DRAFT",
        rule: { type: "PERCENT_OFF", percentOff: 10, minSubtotalMinor: 15000, maxDiscountMinor: 5000 },
        content: { title: "满 150 元享 9 折", description: "单笔订单满 150 元享 9 折，最多减 50 元。" },
      },
      rationale: "积木和拼图库存充足、客单价低，用较低门槛带动多件购买。先存为草稿，不会立即对顾客生效。",
    },
    "库存充足的多是低客单价商品，所以拟了一个低门槛折扣，**先存为草稿**：",
  );
}

function* briefing(store: DemoStore): Script {
  yield* tool("get_staged_changes");
  yield* tool("list_inventory");
  const pending = store.state.changes.filter((change) => change.status === "PENDING");
  const low = store
    .inventory()
    .filter((item) => item.availableQty <= item.safetyStock)
    .sort((a, b) => a.availableQty - b.availableQty);
  if (pending.length + low.length === 0) {
    yield say("今天没有需要你处理的事。");
    return;
  }
  if (pending[0]) {
    yield say(`有 ${pending.length} 条变更在等你审批，先看**最近的一条**：`);
    yield block("change_preview", { change: store.changeDetail(pending[0].id) });
  }
  if (low.length > 0) {
    yield say(`另外有 ${low.length} 个规格不高于安全库存，按剩余数量排列：`);
    yield block("inventory_summary", { items: low });
  }
}

function* insights(store: DemoStore, text: string): Script {
  const days = /30|月/.test(text) ? 30 : 7;
  yield* tool("get_analytics_overview");
  yield* tool("get_product_performance");
  const overview = store.overview(...lastDays(days));
  const top = store.performance(...lastDays(days)).items;
  yield say(
    top[0]
      ? `近 ${days} 天成交 ${formatMoney(overview.metrics.gmvMinor, CURRENCY)}，共 ${overview.metrics.orderCount} 单。销售额最高的是**${top[0].productTitle}**，卖出 ${top[0].unitsSold} 件。`
      : `近 ${days} 天没有已确认的订单。`,
  );
  yield block("analytics_summary", overview);
  const low = store.inventory().filter((item) => item.availableQty <= item.safetyStock);
  const risk = low.find((item) => top.slice(0, 3).some((row) => row.productId === item.productId));
  if (risk)
    yield say(
      `需要留意：**${risk.productTitle}** 卖得好，但${risk.variantTitle}只剩 ${risk.availableQty} 件，低于安全库存。建议先处理补货。`,
    );
}

export function* merchantScript(store: DemoStore, text: string): Script {
  const product = mentioned(store, text)[0];
  const item = store.state.marketing.find((entry) => text.includes(entry.name));
  if (item) yield* marketing(store, item);
  else if (product && /补|库存/.test(text)) yield* restock(store, product, text);
  else if (product && /价|降|元|%/.test(text)) yield* reprice(store, product, text);
  else if (product && /文案|描述|标题|介绍/.test(text)) yield* rewrite(store, product);
  else if (product) {
    yield* tool("get_product_performance");
    const row = store.performance(...lastDays(30)).items.find((entry) => entry.productId === product.id);
    yield say(
      `**${product.title}** 近 30 天卖出 ${row?.unitsSold ?? 0} 件，销售额 ${formatMoney(row?.salesMinor ?? 0, CURRENCY)}。需要的话我可以拟补货、调价或文案方案。`,
    );
  } else if (/先处理|今天.*(事|处理)|早上/.test(text)) {
    yield* briefing(store);
  } else if (/审批|待处理/.test(text)) {
    yield* tool("get_staged_changes");
    const pending = store.state.changes.filter((change) => change.status === "PENDING");
    yield say(
      pending.length ? `有 ${pending.length} 条变更等待审批，最近的一条是：` : "没有等待审批的变更。",
    );
    if (pending[0]) yield block("change_preview", { change: store.changeDetail(pending[0].id) });
  } else if (/促销|优惠|活动|折/.test(text)) {
    yield* newPromotion(store);
  } else if (/库存|补货|缺货/.test(text)) {
    yield* tool("list_inventory");
    const low = store.inventory().filter((entry) => entry.availableQty <= entry.safetyStock);
    yield say(
      low.length ? `有 ${low.length} 个规格不高于安全库存，按剩余数量排列：` : "所有规格都高于安全库存。",
    );
    if (low.length)
      yield block("inventory_summary", { items: low.sort((a, b) => a.availableQty - b.availableQty) });
  } else if (/成交|销售|卖|经营|数据|指标|表现|订单|怎么样/.test(text)) yield* insights(store, text);
  else
    yield say(
      "我可以解读经营数据，也可以拟补货、调价、商品文案和促销方案。说清楚商品和想要的结果就行，例如“给狗床补货”。所有方案都要你批准后才生效。",
    );
}

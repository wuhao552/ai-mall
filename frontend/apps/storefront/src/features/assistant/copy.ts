import { Gift, Lamp, Package, PawPrint } from "lucide-react";
import type { AssistantCopy, Starter, Suggestion, TurnBlock } from "web-shared";

/** 首页和空对话共用的四个开场：单品、整套方案、按对象挑、查订单。 */
export const STARTERS: Starter[] = [
  { icon: Gift, label: "300 元以内送 6 岁孩子的礼物" },
  { icon: Lamp, label: "布置一张书桌，预算 500 元以内" },
  { icon: PawPrint, label: "家里有中大型犬，想换一个狗床" },
  { icon: Package, label: "我最近的订单，还能退换吗？" },
];

function followUps(block: TurnBlock): Suggestion[] {
  switch (block.blockType) {
    case "product_cards": {
      const titles = block.payload.items.flatMap((item) => (item.title ? [item.title] : []));
      const [first, second] = titles;
      if (!first) return [];
      return [
        ...(second
          ? [{ label: "对比前两款", question: `帮我对比「${first}」和「${second}」` }]
          : [{ label: "和同类比怎么选？", question: `关于「${first}」：和同类比怎么选？` }]),
        { label: "规格上要注意什么？", question: `关于「${first}」：规格上要注意什么？` },
        { label: "不合适能退吗？", question: "退换货怎么算？" },
      ];
    }
    case "product_comparison":
      return [{ label: "不合适能退吗？", question: "退换货怎么算？" }, { label: "配送要多久？" }];
    case "shopping_plan":
      return [
        { label: "怎么买更划算？", question: "帮我看看购物车，怎么买更划算？" },
        { label: "配送要多久？" },
      ];
    case "cart_snapshot":
      return [{ label: "怎么买更划算？", question: "帮我看看购物车，怎么买更划算？" }, { label: "准备结算" }];
    case "order_summary":
      return [{ label: "退换货怎么算？" }];
    default:
      return [];
  }
}

export const assistantCopy: AssistantCopy = {
  name: "导购助手",
  tagline: "价格和库存来自店铺，下单由你确认",
  intro: "说说你想买什么、给谁用、大概预算。我可以挑单品、排一套清单、做对比，也能查订单和退换规则。",
  placeholder: "例如：适合书桌的台灯",
  suggestions: STARTERS,
  followUps,
};

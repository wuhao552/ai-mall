import { ListChecks, PackagePlus, TicketPercent, TrendingUp } from "lucide-react";
import type { AssistantCopy, Suggestion, TurnBlock } from "web-shared";

function followUps(block: TurnBlock): Suggestion[] {
  switch (block.blockType) {
    case "analytics_summary":
      return [{ label: "哪些商品需要补货？" }, { label: "拟一个新促销", question: "拟一个新的促销方案" }];
    case "inventory_summary": {
      const first = block.payload.items[0];
      return first?.productTitle
        ? [
            {
              label: "先补第一个",
              question: `给「${first.productTitle}」（${first.variantTitle}）拟补货方案`,
            },
            { label: "近 7 天经营怎么样？" },
          ]
        : [];
    }
    // 审批只能点卡片上的按钮，不提供“帮我批准”这类建议。
    case "change_preview":
      return [{ label: "还有哪些商品需要补货？" }, { label: "近 7 天经营怎么样？" }];
    default:
      return [];
  }
}

export const assistantCopy: AssistantCopy = {
  name: "运营助手",
  tagline: "方案都要你批准后才生效",
  intro: "我可以整理今天的待办、解读经营数据，也可以拟补货、调价、文案和促销方案。",
  placeholder: "例如：给狗床补货到 20 件",
  suggestions: [
    { icon: ListChecks, label: "今天先处理什么？" },
    { icon: TrendingUp, label: "近 7 天经营怎么样？" },
    { icon: PackagePlus, label: "哪些商品需要补货？" },
    { icon: TicketPercent, label: "拟一个新的促销方案" },
  ],
  followUps,
};

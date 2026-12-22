import { useCallback } from "react";
import type { StagedChange } from "web-shared";
import { useMarketing, useProducts } from "../../app/queries";

/** 变更只带目标 ID，这里换成商家认识的名称。 */
export function useTargetName() {
  const products = useProducts().data?.items;
  const promotions = useMarketing("promotions").data?.items;
  const campaigns = useMarketing("campaigns").data?.items;
  return useCallback(
    (change: Pick<StagedChange, "targetId" | "changeType">): string => {
      const { targetId, changeType } = change;
      if (!targetId) return changeType === "CAMPAIGN_UPSERT" ? "新建活动" : "新建促销";
      for (const product of products ?? []) {
        if (product.id === targetId) return product.title;
        const variant = product.variants.find((item) => item.id === targetId);
        if (variant) return `${product.title}（${variant.title}）`;
      }
      return (
        [...(promotions ?? []), ...(campaigns ?? [])].find((item) => item.id === targetId)?.name ?? "目标对象"
      );
    },
    [products, promotions, campaigns],
  );
}

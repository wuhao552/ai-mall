import { useQuery } from "@tanstack/react-query";
import {
  api,
  type AnalyticsOverview,
  type ChangeStatus,
  type InventoryItem,
  type MarketingItem,
  type MerchantProduct,
  type Page,
  type ProductPerformance,
  type StagedChange,
  type StagedChangeDetail,
} from "web-shared";

/** 首版单商家数据量小，一次取契约允许的最大条数；页面据 nextCursor 提示是否还有更多。 */
const LIMIT = 100;

export const useInventory = () =>
  useQuery({
    queryKey: ["inventory"],
    queryFn: ({ signal }) =>
      api<Page<InventoryItem>>("/merchant/inventory", { query: { limit: LIMIT }, signal }),
  });

export const useProducts = () =>
  useQuery({
    queryKey: ["products"],
    queryFn: ({ signal }) =>
      api<Page<MerchantProduct>>("/merchant/catalog/products", { query: { limit: LIMIT }, signal }),
  });

export const useMarketing = (kind: "promotions" | "campaigns") =>
  useQuery({
    queryKey: ["marketing", kind],
    queryFn: ({ signal }) =>
      api<Page<MarketingItem>>(`/merchant/${kind}`, { query: { limit: LIMIT }, signal }),
  });

export const useChanges = (status: ChangeStatus) =>
  useQuery({
    queryKey: ["changes", status],
    queryFn: ({ signal }) =>
      api<Page<StagedChange>>("/merchant/changes", { query: { status, limit: LIMIT }, signal }),
  });

export const useChange = (id: string | undefined, placeholder?: StagedChangeDetail) =>
  useQuery({
    queryKey: ["change", id],
    queryFn: ({ signal }) =>
      api<StagedChangeDetail>(`/merchant/changes/${encodeURIComponent(id!)}`, { signal }),
    enabled: Boolean(id),
    placeholderData: placeholder,
  });

export interface Range {
  from: string;
  to: string;
}

export const useOverview = (range: Range) =>
  useQuery({
    queryKey: ["analytics", "overview", range],
    queryFn: ({ signal }) =>
      api<AnalyticsOverview>("/merchant/analytics/overview", { query: { ...range }, signal }),
  });

export const usePerformance = (range: Range) =>
  useQuery({
    queryKey: ["analytics", "products", range],
    queryFn: ({ signal }) =>
      api<ProductPerformance>("/merchant/analytics/products", { query: { ...range }, signal }),
  });

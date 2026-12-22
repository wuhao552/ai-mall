import { useQuery } from "@tanstack/react-query";
import { api, type ProductDetail } from "web-shared";

export const useProduct = (productId: string | undefined) =>
  useQuery({
    queryKey: ["product", productId],
    queryFn: ({ signal }) =>
      api<ProductDetail>(`/catalog/products/${encodeURIComponent(productId!)}`, { signal }),
    enabled: Boolean(productId),
  });

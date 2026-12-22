import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { api, ApiError, describeError, toast, toInternalPath, type Cart } from "web-shared";
import { track } from "../../app/track";

export const CART_KEY = ["cart"];

export function useCart() {
  return useQuery({ queryKey: CART_KEY, queryFn: ({ signal }) => api<Cart>("/cart", { signal }) });
}

function cartError(error: unknown): string {
  return error instanceof ApiError && error.code === "CONFLICT"
    ? "库存不足或商品已下架，购物车没有改动。"
    : describeError(error);
}

export function useCheckoutHandoff() {
  const navigate = useNavigate();
  return useMutation({
    mutationFn: () => api<{ checkoutUrl: string }>("/cart/checkout-handoff", { method: "POST" }),
    onSuccess: ({ checkoutUrl }) => {
      track({ eventType: "checkout_handoff_requested" });
      const path = toInternalPath(checkoutUrl);
      if (path) void navigate(path);
      else toast.error("结算地址不属于本站，已停止跳转。请联系店铺检查配置。");
    },
    onError: (error) => toast.error(describeError(error)),
  });
}

/** 购物车写操作。每次都以服务端返回的完整购物车为准。 */
export function useCartActions() {
  const client = useQueryClient();
  const store = (cart: Cart) => client.setQueryData(CART_KEY, cart);
  const onError = (error: unknown) => {
    toast.error(cartError(error));
    void client.invalidateQueries({ queryKey: CART_KEY });
  };

  const add = useMutation({
    mutationFn: (input: { productId: string; variantId: string; quantity: number }) =>
      api<Cart>("/cart/items", {
        method: "POST",
        body: { variantId: input.variantId, quantity: input.quantity },
      }),
    onSuccess: (cart, input) => {
      store(cart);
      track({
        eventType: "cart_item_added",
        productId: input.productId,
        variantId: input.variantId,
        properties: { quantity: input.quantity },
      });
      toast.success("已加入购物车");
    },
    onError,
  });

  const update = useMutation({
    mutationFn: (input: { itemId: string; quantity: number }) =>
      api<Cart>(`/cart/items/${input.itemId}`, { method: "PATCH", body: { quantity: input.quantity } }),
    onSuccess: store,
    onError,
  });

  const remove = useMutation({
    mutationFn: (input: { itemId: string; productId: string; variantId: string }) =>
      api<Cart>(`/cart/items/${input.itemId}`, { method: "DELETE" }),
    onSuccess: (cart, input) => {
      store(cart);
      track({ eventType: "cart_item_removed", productId: input.productId, variantId: input.variantId });
    },
    onError,
  });

  return { add, update, remove };
}

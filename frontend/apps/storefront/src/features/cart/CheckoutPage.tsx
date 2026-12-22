import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import {
  api,
  ApiError,
  Button,
  describeError,
  EmptyState,
  ErrorState,
  formatMoney,
  MediaImage,
  PageHeader,
  Panel,
  Skeleton,
  toast,
  type Order,
} from "web-shared";
import { Totals } from "./Totals";
import { CART_KEY, useCart } from "./useCart";

export function CheckoutPage() {
  const cart = useCart();
  const client = useQueryClient();
  const navigate = useNavigate();
  // 同一次结算的重试使用同一个键，避免网络抖动造成重复下单。
  const [idempotencyKey] = useState(() => crypto.randomUUID());
  const place = useMutation({
    mutationFn: () => api<Order>("/orders", { method: "POST", idempotencyKey }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: CART_KEY });
      void client.invalidateQueries({ queryKey: ["orders"] });
      void client.invalidateQueries({ queryKey: ["products"] });
      toast.success("订单已确认");
      void navigate("/orders", { replace: true });
    },
    onError: () => void client.invalidateQueries({ queryKey: CART_KEY }),
  });

  if (cart.isPending) return <Skeleton className="h-72" aria-label="正在读取结算信息" />;
  if (cart.isError)
    return <ErrorState title="结算信息没有加载出来" error={cart.error} onRetry={() => void cart.refetch()} />;
  if (cart.data.items.length === 0 && !place.isSuccess)
    return (
      <EmptyState
        title="没有需要结算的商品"
        action={
          <Button asChild>
            <Link to="/">去挑商品</Link>
          </Button>
        }
      />
    );

  return (
    <div className="mx-auto max-w-xl">
      <PageHeader title="确认订单" description="这是演示流程，确认后会生成订单，但不会扣款。" />
      <Panel className="p-5">
        <ul className="mb-4 divide-y">
          {cart.data.items.map((item) => (
            <li key={item.id} className="flex items-center gap-3 py-3 first:pt-0">
              <MediaImage src={item.imageUrl} alt="" className="size-14 shrink-0 rounded-md" />
              <span className="min-w-0 flex-1">
                {item.productTitle}
                <span className="block text-sm text-muted-foreground">
                  {item.variantTitle}，{item.quantity} 件
                </span>
              </span>
              <span className="shrink-0 tabular-nums">{formatMoney(item.lineTotalMinor, item.currency)}</span>
            </li>
          ))}
        </ul>
        <Totals amounts={cart.data} />
        {place.isError && (
          <p role="alert" className="mt-4 text-destructive">
            订单没有生成。
            {place.error instanceof ApiError && place.error.code === "CONFLICT"
              ? "库存或价格刚刚发生变化，请核对后再试。"
              : describeError(place.error)}
          </p>
        )}
        <Button size="lg" className="mt-6 w-full" disabled={place.isPending} onClick={() => place.mutate()}>
          {place.isPending ? "正在确认…" : "确认订单"}
        </Button>
      </Panel>
    </div>
  );
}

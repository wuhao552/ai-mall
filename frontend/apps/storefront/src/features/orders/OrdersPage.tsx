import { useInfiniteQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import {
  api,
  AskChips,
  Button,
  EmptyState,
  ErrorState,
  formatDate,
  formatMoney,
  InlineAnswer,
  MediaImage,
  PageHeader,
  Panel,
  Pill,
  Skeleton,
  type Order,
  type Page,
} from "web-shared";
import { orderStatusLabel } from "./status";

export function OrdersPage() {
  const orders = useInfiniteQuery({
    queryKey: ["orders"],
    queryFn: ({ pageParam, signal }) => api<Page<Order>>("/orders", { query: { cursor: pageParam }, signal }),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.nextCursor,
  });
  const items = orders.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <>
      <PageHeader title="订单" />
      {orders.isPending && <Skeleton className="h-48" aria-label="正在读取订单" />}
      {orders.isError && (
        <ErrorState title="订单没有加载出来" error={orders.error} onRetry={() => void orders.refetch()} />
      )}
      {orders.isSuccess && items.length === 0 && (
        <EmptyState
          title="还没有订单"
          action={
            <Button asChild>
              <Link to="/">去挑商品</Link>
            </Button>
          }
        />
      )}
      {items.length > 0 && (
        <div className="space-y-4">
          <AskChips
            surface="orders"
            suggestions={[{ label: "退换货怎么算？" }, { label: "配送要多久？", question: "配送需要多久？" }]}
          />
          <InlineAnswer surface="orders" />
          <ul className="space-y-3">
            {items.map((order) => (
              <li key={order.id}>
                <Panel className="grid gap-4 p-5 sm:grid-cols-[150px_minmax(0,1fr)_auto]">
                  <div>
                    <p className="font-medium">{formatDate(order.createdAt)}</p>
                    <Pill tone="ok" dot className="mt-1.5">
                      {orderStatusLabel(order.status)}
                    </Pill>
                  </div>
                  <ul className="space-y-3">
                    {order.items.map((item) => (
                      <li key={item.variantId} className="flex items-center gap-3">
                        <MediaImage src={item.imageUrl} alt="" className="size-12 shrink-0 rounded-md" />
                        <span className="min-w-0">
                          <Link to={`/products/${item.productId}`} className="line-clamp-1 hover:underline">
                            {item.productTitle}
                          </Link>
                          <span className="block text-sm text-muted-foreground">
                            {item.variantTitle}，{item.quantity} 件
                          </span>
                        </span>
                      </li>
                    ))}
                  </ul>
                  <p className="text-lg font-semibold tabular-nums sm:text-right">
                    {formatMoney(order.totalMinor, order.currency)}
                  </p>
                </Panel>
              </li>
            ))}
          </ul>
          {orders.hasNextPage && (
            <Button
              variant="outline"
              disabled={orders.isFetchingNextPage}
              onClick={() => void orders.fetchNextPage()}
            >
              更早的订单
            </Button>
          )}
        </div>
      )}
    </>
  );
}

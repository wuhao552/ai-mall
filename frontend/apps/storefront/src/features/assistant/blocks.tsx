import { Plus } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import {
  Button,
  cn,
  formatDate,
  formatMoney,
  MediaImage,
  MiniBar,
  Pill,
  toInternalPath,
  type BlockPayloads,
  type BlockRegistry,
  type Cart,
  type ProductCardItem,
} from "web-shared";
import { useCartActions } from "../cart/useCart";
import { orderStatusLabel } from "../orders/status";

function Card({ title, aside, children }: { title: ReactNode; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-xl border bg-background p-4 shadow-card">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h3 className="text-[15px]">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

function useAdd(item: ProductCardItem) {
  const { add } = useCartActions();
  return {
    pending: add.isPending,
    label: `把${item.title}加入购物车`,
    run: () => add.mutate({ productId: item.productId, variantId: item.variantId, quantity: 1 }),
  };
}

function AddButton({ item }: { item: ProductCardItem }) {
  const { pending, label, run } = useAdd(item);
  if (!item.available) return <span className="text-sm text-muted-foreground">暂时无货</span>;
  return (
    <Button size="sm" variant="outline" disabled={pending} aria-label={label} onClick={run}>
      加入购物车
    </Button>
  );
}

/** 图片右下角的圆形加购按钮。 */
function QuickAdd({ item, className }: { item: ProductCardItem; className?: string }) {
  const { pending, label, run } = useAdd(item);
  if (!item.available) return <Pill className={cn("absolute", className)}>暂时无货</Pill>;
  return (
    <Button
      size="icon-sm"
      className={cn("absolute rounded-full shadow-float", className)}
      disabled={pending}
      aria-label={label}
      title="加入购物车"
      onClick={run}
    >
      <Plus />
    </Button>
  );
}

function ProductCards({ payload }: { payload: BlockPayloads["product_cards"] }) {
  return (
    <ul className="-mx-1 flex snap-x gap-3 overflow-x-auto px-1 pb-2">
      {payload.items.map((item) => (
        <li
          key={item.variantId}
          className="flex w-52 shrink-0 snap-start flex-col overflow-hidden rounded-xl border bg-background shadow-card"
        >
          <div className="relative">
            <Link to={`/products/${item.productId}`} tabIndex={-1} aria-hidden>
              <MediaImage src={item.imageUrl} alt="" className="aspect-4/3 w-full" />
            </Link>
            <QuickAdd item={item} className="right-2 bottom-2" />
          </div>
          <div className="flex flex-1 flex-col gap-1.5 p-3">
            <Link
              to={`/products/${item.productId}`}
              className="line-clamp-2 text-sm leading-snug font-medium hover:underline"
            >
              {item.title}
            </Link>
            {item.reason && <p className="text-[13px] leading-snug text-muted-foreground">{item.reason}</p>}
            <p className="mt-auto pt-1 text-base font-semibold tabular-nums">
              {formatMoney(item.priceMinor, item.currency)}
            </p>
          </div>
        </li>
      ))}
    </ul>
  );
}

function ProductComparison({ payload }: { payload: BlockPayloads["product_comparison"] }) {
  return (
    <div
      className="overflow-x-auto rounded-xl border bg-background shadow-card"
      tabIndex={0}
      role="group"
      aria-label="商品对比"
    >
      <table className="w-full min-w-max table-fixed border-collapse text-left text-sm">
        <thead>
          <tr className="align-top">
            <th className="w-20 p-3 font-normal text-muted-foreground sm:w-24">
              <span className="sr-only">项目</span>
            </th>
            {payload.items.map((item) => (
              <th key={item.variantId} scope="col" className="w-32 p-3 font-medium sm:w-44">
                <MediaImage src={item.imageUrl} alt="" className="mb-2 aspect-4/3 w-full rounded-md" />
                <Link
                  to={`/products/${item.productId}`}
                  className="line-clamp-3 leading-snug hover:underline"
                >
                  {item.title}
                </Link>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="[&_tr:nth-child(odd)]:bg-ground">
          <tr>
            <th scope="row" className="p-3 font-normal text-muted-foreground">
              价格
            </th>
            {payload.items.map((item) => (
              <td key={item.variantId} className="p-3 text-base font-semibold tabular-nums">
                {formatMoney(item.priceMinor, item.currency)}
              </td>
            ))}
          </tr>
          {payload.attributes.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="p-3 font-normal text-muted-foreground">
                {row.label}
              </th>
              {payload.items.map((item, index) => (
                <td key={item.variantId} className="p-3 wrap-anywhere">
                  {row.values[index] ?? <span className="text-muted-foreground">未提供</span>}
                </td>
              ))}
            </tr>
          ))}
          <tr>
            <td />
            {payload.items.map((item) => (
              <td key={item.variantId} className="p-3">
                <AddButton item={item} />
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

function ShoppingPlanCard({ payload }: { payload: BlockPayloads["shopping_plan"] }) {
  const { currency, budgetMinor, totalMinor } = payload;
  return (
    <Card title={payload.title}>
      {payload.intro && <p className="-mt-1 mb-3 text-muted-foreground">{payload.intro}</p>}
      <div className="mb-4 space-y-1.5 text-sm">
        {budgetMinor ? (
          <MiniBar value={totalMinor / budgetMinor} tone={totalMinor > budgetMinor ? "danger" : "ok"} />
        ) : null}
        <p className="flex justify-between tabular-nums">
          <span>
            合计 <b className="font-semibold">{formatMoney(totalMinor, currency)}</b>
          </span>
          {budgetMinor ? (
            <span className="text-muted-foreground">预算 {formatMoney(budgetMinor, currency)}</span>
          ) : null}
        </p>
      </div>
      <ol className="space-y-4">
        {payload.steps.map(({ label, detail, item }, index) => (
          <li key={item.variantId} className="flex gap-3">
            <span className="grid size-6 shrink-0 place-items-center rounded-full bg-ai-soft text-[13px] font-bold text-ai">
              {index + 1}
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-medium">{label}</p>
              {detail && <p className="text-[13px] text-muted-foreground">{detail}</p>}
              <div className="mt-2 flex items-center gap-3 rounded-lg border p-2">
                <div className="relative shrink-0">
                  <MediaImage src={item.imageUrl} alt="" className="h-14 w-18 rounded-md" />
                </div>
                <div className="min-w-0 flex-1">
                  <Link
                    to={`/products/${item.productId}`}
                    className="line-clamp-2 text-sm leading-snug font-medium hover:underline"
                  >
                    {item.title}
                  </Link>
                  <p className="text-sm font-semibold tabular-nums">
                    {formatMoney(item.priceMinor, item.currency)}
                  </p>
                </div>
                <AddButton item={item} />
              </div>
            </div>
          </li>
        ))}
      </ol>
    </Card>
  );
}

function CartLines({ cart }: { cart: Cart }) {
  return (
    <div className="text-sm">
      <ul className="space-y-2">
        {cart.items.map((item) => (
          <li key={item.id} className="flex items-center gap-3">
            <MediaImage src={item.imageUrl} alt="" className="size-10 shrink-0 rounded-md" />
            <span className="line-clamp-2 min-w-0 flex-1 leading-snug">
              {item.productTitle} × {item.quantity}
            </span>
            <span className="shrink-0 tabular-nums">{formatMoney(item.lineTotalMinor, item.currency)}</span>
          </li>
        ))}
      </ul>
      <p className="mt-3 flex justify-between border-t pt-3 text-[15px] font-semibold">
        <span>
          {cart.promotion ? `合计（已减 ${formatMoney(cart.discountMinor, cart.currency)}）` : "合计"}
        </span>
        <span className="tabular-nums">{formatMoney(cart.totalMinor, cart.currency)}</span>
      </p>
    </div>
  );
}

function CartSnapshot({ payload }: { payload: BlockPayloads["cart_snapshot"] }) {
  return (
    <Card
      title="购物车"
      aside={
        <Button asChild variant="link" size="sm" className="h-auto p-0">
          <Link to="/cart">查看购物车</Link>
        </Button>
      }
    >
      <CartLines cart={payload.cart} />
    </Card>
  );
}

function CheckoutHandoff({ payload }: { payload: BlockPayloads["checkout_handoff"] }) {
  const path = toInternalPath(payload.checkoutUrl);
  return (
    <Card title="可以结算了" aside={<Pill tone="ai">等你确认</Pill>}>
      <CartLines cart={payload.cart} />
      {path ? (
        <Button asChild size="lg" className="mt-4 w-full">
          <Link to={path}>去结算页核对</Link>
        </Button>
      ) : (
        <p className="mt-3 text-sm text-muted-foreground">结算链接不可用，请从购物车进入结算。</p>
      )}
    </Card>
  );
}

function OrderSummary({ payload: { order } }: { payload: BlockPayloads["order_summary"] }) {
  return (
    <Card
      title={`${formatDate(order.createdAt)}的订单`}
      aside={
        <Pill tone="ok" dot>
          {orderStatusLabel(order.status)}
        </Pill>
      }
    >
      <ul className="space-y-2 text-sm">
        {order.items.map((item) => (
          <li key={item.variantId} className="flex items-center gap-3">
            <MediaImage src={item.imageUrl} alt="" className="size-10 shrink-0 rounded-md" />
            <span className="line-clamp-2 min-w-0 flex-1 leading-snug">
              {item.productTitle} × {item.quantity}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-3 flex items-center justify-between border-t pt-3">
        <span className="font-semibold tabular-nums">
          实付 {formatMoney(order.totalMinor, order.currency)}
        </span>
        <Link to="/orders" className="text-sm font-medium underline-offset-4 hover:underline">
          查看全部订单
        </Link>
      </p>
    </Card>
  );
}

function Policy({ payload }: { payload: BlockPayloads["store_policy"] }) {
  return (
    <figure className="rounded-xl border bg-background p-4 shadow-card">
      <figcaption className="mb-1 text-[13px] text-muted-foreground">店铺原文：{payload.title}</figcaption>
      <blockquote className="font-medium">{payload.body}</blockquote>
    </figure>
  );
}

export const shoppingBlocks: BlockRegistry = {
  product_cards: ProductCards,
  product_comparison: ProductComparison,
  shopping_plan: ShoppingPlanCard,
  cart_snapshot: CartSnapshot,
  checkout_handoff: CheckoutHandoff,
  order_summary: OrderSummary,
  store_policy: Policy,
};

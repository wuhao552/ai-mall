import { Link } from "react-router";
import {
  AskChips,
  Button,
  EmptyState,
  ErrorState,
  InlineAnswer,
  PageHeader,
  Panel,
  Skeleton,
} from "web-shared";
import { CartLine } from "./CartLine";
import { Totals } from "./Totals";
import { useCart, useCheckoutHandoff } from "./useCart";

export function CartPage() {
  const cart = useCart();
  const handoff = useCheckoutHandoff();

  if (cart.isPending) return <Skeleton className="h-72" aria-label="正在读取购物车" />;
  if (cart.isError)
    return <ErrorState title="购物车没有加载出来" error={cart.error} onRetry={() => void cart.refetch()} />;
  const data = cart.data;

  return (
    <>
      <PageHeader title="购物车" />
      {data.items.length === 0 ? (
        <EmptyState
          title="购物车还是空的"
          action={
            <Button asChild>
              <Link to="/">去挑商品</Link>
            </Button>
          }
        >
          不确定买什么，可以在下方用一句话告诉导购。
        </EmptyState>
      ) : (
        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="space-y-4">
            <Panel>
              <ul className="divide-y px-4 sm:px-5">
                {data.items.map((item) => (
                  <CartLine key={item.id} item={item} />
                ))}
              </ul>
            </Panel>
            <AskChips
              surface="cart"
              suggestions={[
                { label: "怎么买更划算？", question: "帮我看看购物车，怎么买更划算？" },
                { label: "多久能送到？", question: "购物车里的商品配送需要多久到？" },
              ]}
            />
            <InlineAnswer surface="cart" />
          </div>
          <Panel aria-label="金额" className="space-y-4 p-5 lg:sticky lg:top-28">
            <Totals amounts={data} />
            <Button
              size="lg"
              className="w-full"
              disabled={handoff.isPending || data.items.some((item) => !item.available)}
              onClick={() => handoff.mutate()}
            >
              去结算
            </Button>
          </Panel>
        </div>
      )}
    </>
  );
}

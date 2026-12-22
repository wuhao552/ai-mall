import { AskButton, Button, ErrorState, Skeleton, useAssistant } from "web-shared";
import { useAskInChat } from "../../app/useAskInChat";
import { CartLine } from "./CartLine";
import { Totals } from "./Totals";
import { useCart, useCheckoutHandoff } from "./useCart";

/** 宽屏时常驻右侧：导购加购后立刻能看到变化。 */
export function CartPanel() {
  const cart = useCart();
  const handoff = useCheckoutHandoff();
  const askInChat = useAskInChat();
  const { busy } = useAssistant();
  const data = cart.data;
  return (
    <aside
      aria-label="购物车"
      className="sticky top-[calc(var(--notice)+3.75rem)] flex h-[calc(100dvh-var(--notice)-3.75rem)] w-[340px] shrink-0 flex-col border-l bg-background"
    >
      <div className="flex items-baseline justify-between px-5 pt-5 pb-3">
        <h2 className="text-base">购物车</h2>
        {data && <span className="text-[13px] text-muted-foreground">{data.totalQuantity} 件商品</span>}
      </div>
      <div className="relative min-h-0 flex-1 overflow-y-auto px-5 [scrollbar-width:thin]">
        {cart.isPending && <Skeleton className="h-28" aria-label="正在读取购物车" />}
        {cart.isError && (
          <ErrorState
            className="border-0 p-0 shadow-none"
            title="购物车没有加载出来"
            error={cart.error}
            onRetry={() => void cart.refetch()}
          />
        )}
        {data?.items.length === 0 && (
          <div className="grid h-full place-content-center gap-1 pb-16 text-center">
            <p className="font-medium">还没有商品</p>
            <p className="text-sm text-muted-foreground">
              店里的任何商品都可以先问导购，
              <br />
              合适了再加进来。
            </p>
          </div>
        )}
        <ul className="divide-y">
          {data?.items.map((item) => (
            <CartLine key={item.id} item={item} compact />
          ))}
        </ul>
      </div>
      {data && data.items.length > 0 && (
        <div className="space-y-3 border-t px-5 py-4">
          <Totals amounts={data} />
          <Button
            size="lg"
            className="w-full"
            disabled={handoff.isPending || data.items.some((item) => !item.available)}
            onClick={() => handoff.mutate()}
          >
            去结算
          </Button>
          <AskButton
            disabled={busy}
            className="w-full justify-center"
            onClick={() => askInChat("帮我看看购物车，怎么买更划算？")}
          >
            让导购看看怎么买更划算
          </AskButton>
        </div>
      )}
    </aside>
  );
}

import { Minus, Plus, Trash2 } from "lucide-react";
import { Link } from "react-router";
import { Button, cn, formatMoney, MediaImage, type CartItem } from "web-shared";
import { useCartActions } from "./useCart";

export function CartLine({ item, compact = false }: { item: CartItem; compact?: boolean }) {
  const { update, remove } = useCartActions();
  const busy = update.isPending || remove.isPending;
  const change = (quantity: number) => update.mutate({ itemId: item.id, quantity });
  return (
    <li className={cn("flex", compact ? "gap-3 py-3" : "gap-4 py-4")}>
      <MediaImage
        src={item.imageUrl}
        alt=""
        className={cn("shrink-0 rounded-lg", compact ? "size-16" : "size-24")}
      />
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <div className="flex justify-between gap-3">
          <Link
            to={`/products/${item.productId}`}
            className={cn("line-clamp-2 leading-snug font-medium hover:underline", compact && "text-[13px]")}
          >
            {item.productTitle}
          </Link>
          <span className={cn("shrink-0 font-semibold tabular-nums", compact && "text-sm")}>
            {formatMoney(item.lineTotalMinor, item.currency)}
          </span>
        </div>
        <p className="text-[13px] text-muted-foreground">{item.variantTitle}</p>
        {!item.available && (
          <p className="text-[13px] text-destructive">
            {item.availableQty > 0 ? `只剩 ${item.availableQty} 件，请减少数量` : "已经无货，请移除后再结算"}
          </p>
        )}
        <div className="mt-auto flex items-center justify-between pt-1.5">
          <div className="flex items-center rounded-md border" role="group" aria-label="数量">
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label="减少一件"
              disabled={busy || item.quantity <= 1}
              onClick={() => change(item.quantity - 1)}
            >
              <Minus />
            </Button>
            <span className="min-w-7 text-center text-sm tabular-nums" aria-live="polite">
              {item.quantity}
            </span>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label="增加一件"
              disabled={busy || item.quantity >= item.availableQty}
              onClick={() => change(item.quantity + 1)}
            >
              <Plus />
            </Button>
          </div>
          <Button
            variant="ghost"
            size={compact ? "icon-sm" : "sm"}
            className="text-muted-foreground"
            disabled={busy}
            aria-label={`移除${item.productTitle}`}
            onClick={() =>
              remove.mutate({ itemId: item.id, productId: item.productId, variantId: item.variantId })
            }
          >
            <Trash2 /> {!compact && "移除"}
          </Button>
        </div>
      </div>
    </li>
  );
}

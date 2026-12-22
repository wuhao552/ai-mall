import { formatMoney } from "web-shared";

interface Amounts {
  subtotalMinor: number;
  discountMinor: number;
  totalMinor: number;
  currency: string;
  promotion?: { name: string } | null;
}

/** 全部金额由服务端计算，这里只负责显示。 */
export function Totals({ amounts, totalLabel = "应付" }: { amounts: Amounts; totalLabel?: string }) {
  const { currency } = amounts;
  return (
    <dl className="space-y-2 tabular-nums">
      <div className="flex justify-between">
        <dt className="text-muted-foreground">商品小计</dt>
        <dd>{formatMoney(amounts.subtotalMinor, currency)}</dd>
      </div>
      {amounts.discountMinor > 0 && (
        <div className="flex justify-between">
          <dt className="text-muted-foreground">{amounts.promotion?.name ?? "优惠"}</dt>
          <dd>-{formatMoney(amounts.discountMinor, currency)}</dd>
        </div>
      )}
      <div className="flex items-baseline justify-between border-t pt-3">
        <dt>{totalLabel}</dt>
        <dd className="text-2xl font-semibold tracking-tight">{formatMoney(amounts.totalMinor, currency)}</dd>
      </div>
    </dl>
  );
}

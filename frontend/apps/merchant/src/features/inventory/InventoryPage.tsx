import { Fragment, useState } from "react";
import {
  Button,
  cn,
  EmptyState,
  ErrorState,
  formatMoney,
  MediaImage,
  MiniBar,
  PageHeader,
  Panel,
  Pill,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  type InventoryItem,
} from "web-shared";
import { useChanges, useInventory, useProducts } from "../../app/queries";
import { AssistButton, RowAssist } from "../assistant/RowAssist";

export const isLow = (item: InventoryItem) => item.availableQty <= item.safetyStock;

export const inventorySubject = (item: InventoryItem) => `「${item.productTitle}」（${item.variantTitle}）`;

export function InventoryPage() {
  const inventory = useInventory();
  const pending = useChanges("PENDING").data?.items ?? [];
  const products = useProducts().data?.items;
  const imageOf = (item: InventoryItem) =>
    products?.find((product) => product.id === item.productId)?.images[0]?.url;
  const [onlyLow, setOnlyLow] = useState(false);
  const [openId, setOpenId] = useState<string | null>(null);
  const all = inventory.data?.items ?? [];
  const lowCount = all.filter(isLow).length;
  const items = onlyLow ? all.filter(isLow) : all;

  return (
    <>
      <PageHeader
        title="库存"
        description="库存以系统记录为准。需要调整时让助手拟方案，批准后生效。"
        actions={
          lowCount > 0 && (
            <Button
              variant={onlyLow ? "default" : "outline"}
              aria-pressed={onlyLow}
              onClick={() => setOnlyLow(!onlyLow)}
            >
              只看低库存 {lowCount}
            </Button>
          )
        }
      />
      {inventory.isPending && <Skeleton className="h-96" aria-label="正在读取库存" />}
      {inventory.isError && (
        <ErrorState
          title="库存没有加载出来"
          error={inventory.error}
          onRetry={() => void inventory.refetch()}
        />
      )}
      {inventory.isSuccess && items.length === 0 && (
        <EmptyState title={onlyLow ? "所有规格都高于安全库存" : "还没有商品规格"} />
      )}
      {items.length > 0 && (
        <Panel className="overflow-hidden px-2 sm:px-3">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>商品</TableHead>
                <TableHead className="text-right">可售</TableHead>
                <TableHead className="text-right max-sm:hidden">安全库存</TableHead>
                <TableHead className="text-right max-md:hidden">售价</TableHead>
                <TableHead>
                  <span className="sr-only">操作</span>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {items.map((item) => {
                const open = openId === item.variantId;
                const waiting = pending.some((change) => change.targetId === item.variantId);
                return (
                  <Fragment key={item.variantId}>
                    <TableRow className={cn(open && "border-b-0")}>
                      <TableCell className="py-3 whitespace-normal">
                        <div className="flex items-center gap-3">
                          <MediaImage
                            src={imageOf(item)}
                            alt=""
                            className="size-11 shrink-0 rounded-md max-sm:hidden"
                          />
                          <div className="min-w-0">
                            <span className="line-clamp-2 leading-snug font-medium">{item.productTitle}</span>
                            <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted-foreground">
                              {item.variantTitle}
                              {waiting && (
                                <Pill tone="violet" dot>
                                  变更待审批
                                </Pill>
                              )}
                            </span>
                          </div>
                        </div>
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="ml-auto w-22 space-y-1.5">
                          <span className="flex items-center justify-end gap-2">
                            {isLow(item) && (
                              <Pill tone={item.availableQty === 0 ? "danger" : "warn"}>
                                {item.availableQty === 0 ? "已售罄" : "偏低"}
                              </Pill>
                            )}
                            <span className="text-base font-semibold tabular-nums">{item.availableQty}</span>
                          </span>
                          <MiniBar
                            value={item.availableQty / Math.max(item.safetyStock * 2, 1)}
                            tone={item.availableQty === 0 ? "danger" : isLow(item) ? "warn" : "ok"}
                          />
                        </div>
                      </TableCell>
                      <TableCell className="text-right tabular-nums max-sm:hidden">
                        {item.safetyStock}
                      </TableCell>
                      <TableCell className="text-right tabular-nums max-md:hidden">
                        {formatMoney(item.priceMinor, item.currency)}
                      </TableCell>
                      <TableCell className="text-right">
                        <AssistButton
                          open={open}
                          subject={`${item.productTitle} ${item.variantTitle}`}
                          onClick={() => setOpenId(open ? null : item.variantId)}
                        />
                      </TableCell>
                    </TableRow>
                    {open && (
                      <TableRow className="hover:bg-transparent">
                        <TableCell colSpan={5} className="pb-4 whitespace-normal">
                          <RowAssist
                            surface={`inventory:${item.variantId}`}
                            subject={inventorySubject(item)}
                            placeholder="例如：补货到 30 件"
                            suggestions={[
                              { label: "按销量拟补货", question: `给${inventorySubject(item)}拟补货方案` },
                              {
                                label: "拟清库存调价",
                                question: `给${inventorySubject(item)}拟一个降价 10% 的方案`,
                              },
                            ]}
                          />
                        </TableCell>
                      </TableRow>
                    )}
                  </Fragment>
                );
              })}
            </TableBody>
          </Table>
        </Panel>
      )}
      {inventory.data?.nextCursor && (
        <p className="mt-4 text-sm text-muted-foreground">只显示前 100 个规格。</p>
      )}
    </>
  );
}

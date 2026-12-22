import { BellRing, PackageMinus, PackageX, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import {
  AskButton,
  Button,
  cn,
  ErrorState,
  InlineAnswer,
  KindIcon,
  Panel,
  Skeleton,
  toInternalPath,
  useAssistant,
  useProactiveActions,
  type IconType,
  type Tone,
} from "web-shared";
import { useChanges, useInventory } from "../../app/queries";
import { inventorySubject, isLow } from "../inventory/InventoryPage";

const MAX_LOW_STOCK = 5;
type Filter = "all" | "notice" | "stock";

function Row({
  icon,
  tone,
  title,
  detail,
  actions,
  children,
}: {
  icon: IconType;
  tone: Tone;
  title: string;
  detail: ReactNode;
  actions: ReactNode;
  children?: ReactNode;
}) {
  return (
    <li className="space-y-3 px-4 py-3 sm:px-5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <KindIcon icon={icon} tone={tone} />
        <div className="min-w-0 flex-1 basis-48">
          <p className="leading-snug font-medium">{title}</p>
          <p className="text-[13px] text-muted-foreground tabular-nums">{detail}</p>
        </div>
        <div className="ml-auto flex items-center gap-1.5">{actions}</div>
      </div>
      {children}
    </li>
  );
}

/** 需要商家动手的事：先是助手发现的问题，再是其余低库存。审批在页面顶部单独提示。 */
export function TodoList() {
  const changes = useChanges("PENDING");
  const inventory = useInventory();
  const { actions: delivered, ack, dismiss } = useProactiveActions();
  const { ask, busy, turnFor } = useAssistant();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<Filter>("all");

  if (changes.isPending || inventory.isPending)
    return <Skeleton className="h-72" aria-label="正在整理待办" />;
  if (changes.isError || inventory.isError)
    return (
      <ErrorState
        title="待办没有加载出来"
        error={changes.error ?? inventory.error}
        onRetry={() => {
          void changes.refetch();
          void inventory.refetch();
        }}
      />
    );

  // 提醒是生成时的快照；库存已经补上的低库存提醒不再是待办。
  const actions = delivered.filter((action) => {
    const item = inventory.data.items.find((entry) => entry.variantId === action.payload.variantId);
    return action.triggerType !== "LOW_STOCK" || !item || isLow(item);
  });
  const surfaceFor = (variantId: string) => `restock:${variantId}`;
  const restockPending = new Set(
    changes.data.items
      .filter((change) => change.changeType === "INVENTORY_ADJUST")
      .map((change) => change.targetId),
  );
  const covered = new Set(actions.map((action) => action.payload.variantId));
  const low = inventory.data.items
    .filter((item) => isLow(item) && !covered.has(item.variantId))
    // 刚拟好方案的行先留在原处，让人看到结果。
    .filter((item) => !restockPending.has(item.variantId) || turnFor(surfaceFor(item.variantId)))
    .sort((a, b) => a.availableQty - b.availableQty);

  const filters: { id: Filter; label: string; count: number }[] = [
    { id: "all", label: "全部", count: actions.length + low.length },
    { id: "notice", label: "助手提醒", count: actions.length },
    { id: "stock", label: "低库存", count: low.length },
  ];
  const shownActions = filter === "stock" ? [] : actions;
  const shownLow = filter === "notice" ? [] : low;

  const restockButton = (variantId: string) => {
    const item = inventory.data.items.find((entry) => entry.variantId === variantId);
    if (!item) return null;
    if (restockPending.has(variantId))
      return <span className="text-[13px] text-muted-foreground">补货方案待审批</span>;
    return (
      <AskButton
        disabled={busy}
        aria-label={`为${item.productTitle} ${item.variantTitle}拟补货方案`}
        onClick={() => ask(`给${inventorySubject(item)}拟补货方案`, surfaceFor(variantId))}
      >
        拟补货
      </AskButton>
    );
  };

  return (
    <Panel
      title="今天要处理的事"
      action={
        <div
          role="group"
          aria-label="筛选待办"
          className="flex gap-0.5 rounded-md bg-muted p-0.5 text-[13px]"
        >
          {filters.map((item) => (
            <button
              key={item.id}
              type="button"
              aria-pressed={filter === item.id}
              onClick={() => setFilter(item.id)}
              className={cn(
                "rounded-sm px-2.5 py-1 whitespace-nowrap transition-colors",
                filter === item.id
                  ? "bg-background font-semibold shadow-card"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {item.label} <span className="tabular-nums">{item.count}</span>
            </button>
          ))}
        </div>
      }
    >
      {shownActions.length + shownLow.length === 0 && (
        <p className="px-5 pt-1 pb-5 text-muted-foreground">没有需要你处理的事。</p>
      )}
      <ul className="divide-y pb-1">
        {shownActions.map((action) => {
          const variantId =
            action.triggerType === "LOW_STOCK" && typeof action.payload.variantId === "string"
              ? action.payload.variantId
              : null;
          const path = toInternalPath(action.deepLink, "/merchant");
          return (
            <Row
              key={action.id}
              icon={variantId ? PackageMinus : BellRing}
              tone="ai"
              title={action.title}
              detail={action.body}
              actions={
                <>
                  {variantId && restockButton(variantId)}
                  {path && (
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        ack(action.id);
                        void navigate(path);
                      }}
                    >
                      查看
                    </Button>
                  )}
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    className="text-muted-foreground"
                    aria-label={`忽略：${action.title}`}
                    onClick={() => dismiss(action.id)}
                  >
                    <X />
                  </Button>
                </>
              }
            >
              {variantId && <InlineAnswer surface={surfaceFor(variantId)} />}
            </Row>
          );
        })}
        {shownLow.slice(0, MAX_LOW_STOCK).map((item) => {
          const soldOut = item.availableQty === 0;
          return (
            <Row
              key={item.variantId}
              icon={soldOut ? PackageX : PackageMinus}
              tone={soldOut ? "danger" : "warn"}
              title={item.productTitle}
              detail={
                <>
                  <b className={cn("font-semibold", soldOut ? "text-destructive" : "text-warn")}>
                    {soldOut ? "已售罄" : `剩 ${item.availableQty} 件`}
                  </b>
                  {`，安全库存 ${item.safetyStock} 件，${item.variantTitle}`}
                </>
              }
              actions={restockButton(item.variantId)}
            >
              <InlineAnswer surface={surfaceFor(item.variantId)} />
            </Row>
          );
        })}
        {shownLow.length > MAX_LOW_STOCK && (
          <li className="px-5 py-3 text-sm">
            <Link to="/inventory" className="underline underline-offset-4">
              还有 {shownLow.length - MAX_LOW_STOCK} 个低库存规格
            </Link>
          </li>
        )}
      </ul>
    </Panel>
  );
}

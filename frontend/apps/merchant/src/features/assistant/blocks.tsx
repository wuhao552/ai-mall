import { useState } from "react";
import { Link } from "react-router";
import {
  AskButton,
  Button,
  formatDate,
  formatMoney,
  formatNumber,
  KindIcon,
  MiniBar,
  useAssistant,
  type BlockPayloads,
  type BlockRegistry,
  type OverviewMetricKey,
} from "web-shared";
import { useChange } from "../../app/queries";
import { ChangeStatusBadge, DiffList } from "../approvals/ChangeParts";
import { DecisionDialog, type Decision } from "../approvals/DecisionDialog";
import { CHANGE_LABELS } from "../approvals/describe";
import { CHANGE_KINDS } from "../approvals/kinds";
import { useTargetName } from "../approvals/useTargetName";

/** 变更卡片。按钮只打开与审批页相同的确认框，仍由人确认后提交。 */
function ChangePreview({ payload }: { payload: BlockPayloads["change_preview"] }) {
  // 对话里的快照会过时，状态以服务端当前结果为准；读到最新状态之前不能审批。
  const {
    data: change = payload.change,
    isPlaceholderData,
    isError,
  } = useChange(payload.change.id, payload.change);
  const targetName = useTargetName();
  const [decision, setDecision] = useState<Decision | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const pending = change.status === "PENDING";
  const fresh = !isPlaceholderData && !isError;
  const kind = CHANGE_KINDS[change.changeType];
  const name = targetName(change);
  return (
    <section
      aria-label={`变更：${name}`}
      className="overflow-hidden rounded-xl border bg-background shadow-card"
    >
      <div className="flex items-start gap-3 p-3.5 pb-0">
        {kind && <KindIcon {...kind} className="size-8" />}
        <div className="min-w-0 flex-1">
          <p className="text-[15px] font-semibold">{CHANGE_LABELS[change.changeType] ?? "变更"}</p>
          <p className="line-clamp-2 text-[13px] text-muted-foreground">{name}</p>
        </div>
        <ChangeStatusBadge status={change.status} />
      </div>
      <div className="space-y-3 p-3.5">
        <DiffList change={pending ? change : { ...payload.change, status: change.status }} />
        {change.rationale && <p className="text-[13px] text-muted-foreground">{change.rationale}</p>}
        {failure && (
          <p role="alert" className="text-[13px] text-destructive">
            {failure}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-2 border-t pt-3">
          {pending && (
            <>
              <Button
                size="sm"
                className="bg-ai hover:bg-ai/90"
                disabled={!fresh}
                onClick={() => setDecision("approve")}
              >
                批准
              </Button>
              <Button size="sm" variant="outline" disabled={!fresh} onClick={() => setDecision("reject")}>
                拒绝
              </Button>
            </>
          )}
          <Button asChild size="sm" variant="link" className="ml-auto px-1">
            <Link to={`/approvals/${change.id}`}>{pending ? "看完整说明" : "查看结果"}</Link>
          </Button>
        </div>
      </div>
      {decision && (
        <DecisionDialog
          change={change}
          decision={decision}
          targetName={name}
          onClose={() => setDecision(null)}
          onDecided={() => setFailure(null)}
          onFailed={setFailure}
        />
      )}
    </section>
  );
}

const SUMMARY_KEYS: OverviewMetricKey[] = [
  "gmvMinor",
  "orderCount",
  "unitsSold",
  "lowStockVariantCount",
  "pendingChangeCount",
];

function AnalyticsSummary({ payload }: { payload: BlockPayloads["analytics_summary"] }) {
  return (
    <section className="overflow-hidden rounded-xl border bg-background shadow-card">
      <p className="px-3.5 pt-3 text-[13px] text-muted-foreground">
        {formatDate(payload.from)}至{formatDate(payload.to)}
      </p>
      <dl className="grid grid-cols-2 gap-px bg-border pt-px [&>*]:bg-background">
        {SUMMARY_KEYS.map((key) => {
          const definition = payload.definitions.find((item) => item.key === key);
          return (
            <div key={key} className="px-3.5 py-2.5 first:col-span-2" title={definition?.description}>
              <dt className="text-[13px] text-muted-foreground">{definition?.label ?? key}</dt>
              <dd className="text-xl font-semibold tracking-tight tabular-nums">
                {key === "gmvMinor"
                  ? formatMoney(payload.metrics[key], payload.currency)
                  : formatNumber(payload.metrics[key])}
              </dd>
            </div>
          );
        })}
      </dl>
    </section>
  );
}

function InventorySummary({ payload }: { payload: BlockPayloads["inventory_summary"] }) {
  const { ask, busy } = useAssistant();
  return (
    <ul className="divide-y rounded-xl border bg-background px-3.5 text-sm shadow-card">
      {payload.items.map((item) => (
        <li key={item.variantId} className="flex items-center gap-3 py-3">
          <span className="min-w-0 flex-1">
            <span className="line-clamp-1 font-medium">{item.productTitle}</span>
            <span className="text-[13px] text-muted-foreground tabular-nums">
              {item.variantTitle}，剩 {item.availableQty} 件，安全库存 {item.safetyStock} 件
            </span>
            <MiniBar
              value={item.availableQty / Math.max(item.safetyStock * 2, 1)}
              tone={item.availableQty === 0 ? "danger" : "warn"}
              className="mt-1.5"
            />
          </span>
          <AskButton
            disabled={busy}
            aria-label={`为${item.productTitle} ${item.variantTitle}拟补货`}
            onClick={() => ask(`给「${item.productTitle}」（${item.variantTitle}）拟补货方案`)}
          >
            拟补货
          </AskButton>
        </li>
      ))}
    </ul>
  );
}

export const merchantBlocks: BlockRegistry = {
  change_preview: ChangePreview,
  analytics_summary: AnalyticsSummary,
  inventory_summary: InventorySummary,
};

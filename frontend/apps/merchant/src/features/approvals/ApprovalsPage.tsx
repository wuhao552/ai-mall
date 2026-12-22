import { ArrowLeft } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import {
  AiMark,
  Button,
  cn,
  EmptyState,
  ErrorState,
  formatDateTime,
  formatRelative,
  KindIcon,
  PageHeader,
  Panel,
  Skeleton,
  Tabs,
  TabsList,
  TabsTrigger,
  type ChangeStatus,
  type StagedChange,
} from "web-shared";
import { useChange, useChanges } from "../../app/queries";
import { ChangeStatusBadge, DiffList } from "./ChangeParts";
import { DecisionDialog, type Decision } from "./DecisionDialog";
import { CHANGE_EFFECTS, CHANGE_LABELS } from "./describe";
import { CHANGE_KINDS } from "./kinds";
import { useTargetName } from "./useTargetName";

const FILTERS: { status: ChangeStatus; label: string; empty: string }[] = [
  { status: "PENDING", label: "待审批", empty: "没有等你审批的变更" },
  { status: "APPLIED", label: "已生效", empty: "还没有生效的变更" },
  { status: "REJECTED", label: "已拒绝", empty: "没有被拒绝的变更" },
  { status: "EXPIRED", label: "已过期", empty: "没有过期的变更" },
];

function Source({ change }: { change: StagedChange }) {
  return change.requestedByType === "AGENT" ? (
    <span className="inline-flex items-center gap-1 text-ai">
      <AiMark className="size-3.5" /> 助手拟定
    </span>
  ) : (
    <span>人工提交</span>
  );
}

function Detail({ id, nextId, search }: { id: string; nextId: string | undefined; search: string }) {
  const change = useChange(id);
  const targetName = useTargetName();
  const navigate = useNavigate();
  const [decision, setDecision] = useState<Decision | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  if (change.isPending) return <Skeleton className="h-72" aria-label="正在读取变更" />;
  if (change.isError)
    return <ErrorState title="变更没有加载出来" error={change.error} onRetry={() => void change.refetch()} />;
  const data = change.data;
  const name = targetName(data);
  const pending = data.status === "PENDING";

  return (
    <article
      className="space-y-5 rounded-2xl border bg-background p-5 shadow-card sm:p-6"
      aria-label={`变更详情：${name}`}
    >
      <Button asChild variant="ghost" size="sm" className="-ml-2.5 md:hidden">
        <Link to={{ pathname: "/approvals", search }}>
          <ArrowLeft /> 返回列表
        </Link>
      </Button>
      <header className="space-y-2">
        <div className="flex items-center gap-3">
          <KindIcon {...CHANGE_KINDS[data.changeType]} />
          <h2 className="mr-auto text-xl">{CHANGE_LABELS[data.changeType] ?? "变更"}</h2>
          <ChangeStatusBadge status={data.status} />
        </div>
        <p>{name}</p>
        <p className="flex flex-wrap gap-x-4 text-sm text-muted-foreground">
          <Source change={data} />
          <span>{formatRelative(data.createdAt)}提交</span>
          {pending && <span>{formatRelative(data.expiresAt)}过期</span>}
        </p>
      </header>

      {failure && (
        <p role="alert" className="rounded-md border border-destructive p-3 text-destructive">
          {failure}
        </p>
      )}

      <section>
        <h3 className="mb-2 text-sm">{pending ? "改动内容" : "提交的内容"}</h3>
        <DiffList change={data} />
      </section>
      <section>
        <h3 className="mb-2 text-sm">理由</h3>
        <p className={cn("max-w-prose", data.requestedByType === "AGENT" && "rounded-lg bg-ai-soft p-3.5")}>
          {data.rationale}
        </p>
      </section>
      {pending ? (
        <>
          <section>
            <h3 className="mb-2 text-sm">批准后会发生什么</h3>
            <p className="max-w-prose">{CHANGE_EFFECTS[data.changeType]}</p>
          </section>
          <div className="sticky bottom-0 -mb-5 flex gap-2 border-t bg-background py-4 sm:-mb-6">
            <Button className="min-w-28 bg-ai hover:bg-ai/90" onClick={() => setDecision("approve")}>
              批准
            </Button>
            <Button variant="outline" onClick={() => setDecision("reject")}>
              拒绝
            </Button>
          </div>
        </>
      ) : (
        <section className="space-y-3">
          <p className="text-muted-foreground">
            {data.decidedAt ? `${formatDateTime(data.decidedAt)} 处理` : "这条变更没有生效"}
            {data.decisionNote && `，备注：${data.decisionNote}`}
          </p>
          {nextId && (
            <Button asChild>
              <Link to={{ pathname: `/approvals/${nextId}`, search }}>处理下一条</Link>
            </Button>
          )}
        </section>
      )}
      {decision && (
        <DecisionDialog
          change={data}
          decision={decision}
          targetName={name}
          onClose={() => setDecision(null)}
          // 停在刚处理的这条，不自动换成下一条，避免连点误批。
          onDecided={() => void navigate({ pathname: `/approvals/${id}`, search }, { replace: true })}
          onFailed={setFailure}
        />
      )}
    </article>
  );
}

export function ApprovalsPage() {
  const { changeId } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const filter = FILTERS.find((item) => item.status === params.get("status")) ?? FILTERS[0]!;
  const changes = useChanges(filter.status);
  const targetName = useTargetName();
  const items = changes.data?.items ?? [];
  const search = filter.status === "PENDING" ? "" : `?status=${filter.status}`;
  // 宽屏默认展开第一条，减少一次点击；窄屏先看列表。
  const activeId = changeId ?? items[0]?.id;

  return (
    <>
      <PageHeader title="审批" description="所有改动都要由你确认后才会生效。" />
      <Tabs
        value={filter.status}
        onValueChange={(status) =>
          void navigate({ pathname: "/approvals", search: status === "PENDING" ? "" : `?status=${status}` })
        }
        className={cn("mb-4", changeId && "max-md:hidden")}
      >
        <TabsList aria-label="按状态筛选">
          {FILTERS.map((item) => (
            <TabsTrigger key={item.status} value={item.status} className="px-3">
              {item.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      <div className="grid items-start gap-4 md:grid-cols-[250px_minmax(0,1fr)]">
        <div className={cn(changeId && "max-md:hidden")}>
          {changes.isPending && <Skeleton className="h-40" aria-label="正在读取变更列表" />}
          {changes.isError && (
            <ErrorState
              title="变更列表没有加载出来"
              error={changes.error}
              onRetry={() => void changes.refetch()}
            />
          )}
          {changes.isSuccess && items.length === 0 && (
            <EmptyState title={filter.empty}>
              {filter.status === "PENDING" && "在库存、商品或促销页点“拟方案”，结果会出现在这里。"}
            </EmptyState>
          )}
          {items.length > 0 && (
            <Panel className="overflow-hidden">
              <ul className="divide-y">
                {items.map((change) => (
                  <li key={change.id}>
                    <Link
                      to={{ pathname: `/approvals/${change.id}`, search }}
                      aria-current={change.id === activeId ? "true" : undefined}
                      className={cn(
                        "flex gap-3 px-3.5 py-3.5 -outline-offset-2 transition-colors",
                        change.id === activeId ? "md:bg-muted" : "hover:bg-ground",
                      )}
                    >
                      <KindIcon {...CHANGE_KINDS[change.changeType]} className="size-8" />
                      <span className="min-w-0 flex-1">
                        <span className="block font-medium">
                          {CHANGE_LABELS[change.changeType] ?? "变更"}
                        </span>
                        <span className="line-clamp-2 text-sm">{targetName(change)}</span>
                        <span className="mt-1 flex justify-between text-[13px] text-muted-foreground">
                          <Source change={change} />
                          {formatRelative(change.createdAt)}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </Panel>
          )}
          {changes.data?.nextCursor && (
            <p className="mt-3 text-sm text-muted-foreground">只显示最近 100 条。</p>
          )}
        </div>
        {activeId && (
          <div className={cn("min-w-0", !changeId && "max-md:hidden")}>
            <Detail
              key={activeId}
              id={activeId}
              search={search}
              nextId={
                filter.status === "PENDING" ? items.find((item) => item.id !== activeId)?.id : undefined
              }
            />
          </div>
        )}
      </div>
    </>
  );
}

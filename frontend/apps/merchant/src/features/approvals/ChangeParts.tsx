import { ArrowRight } from "lucide-react";
import { Pill, type ChangeStatus, type StagedChangeDetail, type Tone } from "web-shared";
import { describeValue, fieldLabel } from "./describe";

const STATUS: Record<ChangeStatus, { label: string; tone: Tone }> = {
  PENDING: { label: "待审批", tone: "violet" },
  APPLIED: { label: "已生效", tone: "ok" },
  REJECTED: { label: "已拒绝", tone: "muted" },
  EXPIRED: { label: "已过期", tone: "muted" },
};

export function ChangeStatusBadge({ status }: { status: ChangeStatus }) {
  const { label, tone } = STATUS[status] ?? { label: "未知状态", tone: "muted" as const };
  return (
    <Pill tone={tone} dot>
      {label}
    </Pill>
  );
}

/** 改动前后对比。待审批时使用服务端计算的 diff；已决定的变更只剩拟议内容。 */
export function DiffList({ change }: { change: StagedChangeDetail }) {
  const currency =
    typeof change.proposedPayload?.currency === "string" ? change.proposedPayload.currency : "CNY";
  const hasDiff = change.diff.length > 0;
  const rows = hasDiff
    ? change.diff
    : Object.entries(change.proposedPayload ?? {})
        .filter(([field]) => field !== "currency")
        .map(([field, proposedValue]) => ({ field, currentValue: undefined, proposedValue }));
  if (rows.length === 0) return <p className="text-muted-foreground">没有实际改动。</p>;
  const compare = hasDiff && change.currentTarget !== null;
  return (
    <dl className="divide-y rounded-lg bg-ground px-3.5">
      {rows.map((row) => {
        const next = describeValue(row.field, row.proposedValue, change, currency);
        const current = describeValue(row.field, row.currentValue, change, currency);
        const long = next.length > 24 || current.length > 24;
        return (
          <div
            key={row.field}
            className={
              long ? "space-y-1.5 py-3" : "flex flex-wrap items-baseline justify-between gap-x-4 py-2.5"
            }
          >
            <dt className="text-sm text-muted-foreground">{fieldLabel(row.field)}</dt>
            <dd
              className={
                compare && !long
                  ? "flex flex-wrap items-center gap-2"
                  : "space-y-1.5 whitespace-pre-line wrap-anywhere"
              }
            >
              {compare && (
                <>
                  <del className={`text-muted-foreground ${long ? "block" : ""}`}>
                    <span className="sr-only">改前：</span>
                    {current}
                  </del>
                  {!long && <ArrowRight aria-hidden className="size-4 text-muted-foreground" />}
                </>
              )}
              <ins
                className={`no-underline ${long ? "block font-medium" : "text-base font-semibold tabular-nums"}`}
              >
                {compare && <span className="sr-only">改后：</span>}
                {next}
              </ins>
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

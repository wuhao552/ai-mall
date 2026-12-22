import { ClipboardCheck, Info } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import {
  AiMark,
  AskButton,
  Button,
  ChangePill,
  ErrorState,
  formatMoney,
  formatNumber,
  InlineAnswer,
  KindIcon,
  MiniBar,
  PageHeader,
  Panel,
  Skeleton,
  Sparkline,
  Tabs,
  TabsList,
  TabsTrigger,
  Tooltip,
  TooltipContent,
  TooltipTrigger,
  useAssistant,
  type OverviewMetricKey,
} from "web-shared";
import { useChanges, useOverview, usePerformance, type Range } from "../../app/queries";
import { lastDays, previousRange, useTrend } from "../../app/useRange";
import { CHANGE_LABELS } from "../approvals/describe";
import { useTargetName } from "../approvals/useTargetName";
import { TodoList } from "./TodoList";

const TRENDS = ["gmvMinor", "orderCount", "unitsSold"] as const;
const COUNTS: { key: OverviewMetricKey; to: string }[] = [
  { key: "lowStockVariantCount", to: "/inventory" },
  { key: "pendingChangeCount", to: "/approvals" },
  { key: "activePromotionCount", to: "/promotions" },
  { key: "activeCampaignCount", to: "/promotions" },
];

function Metrics({ range, days }: { range: Range; days: number }) {
  const overview = useOverview(range);
  const previous = useOverview(previousRange(range)).data?.metrics;
  const trend = useTrend(range, days === 7 ? 7 : 10);
  const { suggest } = useAssistant();
  if (overview.isPending)
    return (
      <div className="p-5 pt-2">
        <Skeleton className="h-36" aria-label="正在读取经营指标" />
      </div>
    );
  if (overview.isError)
    return (
      <ErrorState
        className="border-0 shadow-none"
        title="经营指标没有加载出来"
        error={overview.error}
        onRetry={() => void overview.refetch()}
      />
    );
  const { metrics, definitions, currency } = overview.data;
  const define = (key: OverviewMetricKey) => definitions.find((item) => item.key === key);
  return (
    <>
      <dl className="grid divide-y border-t @xl:grid-cols-3 @xl:divide-x @xl:divide-y-0">
        {TRENDS.map((key) => {
          const label = define(key)?.label ?? key;
          const description = define(key)?.description;
          return (
            <div key={key} className="group relative px-5 pt-4 pb-3 transition-colors hover:bg-ground">
              <dt className="flex items-center gap-1 text-[13px] text-muted-foreground">
                {label}
                {description && (
                  <Tooltip>
                    <TooltipTrigger aria-label={`${label}的定义`} className="relative z-10 p-1">
                      <Info className="size-3.5" />
                    </TooltipTrigger>
                    <TooltipContent className="max-w-64">{description}</TooltipContent>
                  </Tooltip>
                )}
              </dt>
              <dd>
                <span className="flex items-center gap-2">
                  <span className="text-[28px] leading-9 font-semibold tracking-tight tabular-nums">
                    {key === "gmvMinor" ? formatMoney(metrics[key], currency) : formatNumber(metrics[key])}
                  </span>
                  <ChangePill current={metrics[key]} previous={previous?.[key]} />
                </span>
                {trend ? (
                  <Sparkline
                    className="mt-2"
                    points={trend.map((item) => item[key])}
                    label={`${label}近 ${days} 天走势`}
                  />
                ) : (
                  <span className="mt-2 block h-12" />
                )}
              </dd>
              {/* 整块可点：把问题填进助手，由商家决定是否发送。 */}
              <button
                type="button"
                aria-label={`问助手：${label}的变化`}
                className="absolute inset-0 -outline-offset-4"
                onClick={() =>
                  suggest(`近 ${days} 天的${label}和上一个 ${days} 天相比有什么变化？主要来自哪些商品？`)
                }
              />
              <span
                aria-hidden
                className="absolute top-4 right-4 flex items-center gap-1 text-xs font-medium text-ai opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100"
              >
                <AiMark className="size-3.5" /> 问助手
              </span>
            </div>
          );
        })}
      </dl>
      <ul className="flex flex-wrap gap-x-6 gap-y-1 border-t px-5 py-3 text-sm">
        {COUNTS.map(({ key, to }) => (
          <li key={key}>
            <Link to={to} className="text-muted-foreground underline-offset-4 hover:underline">
              {define(key)?.label ?? key}{" "}
              <b className="font-semibold text-foreground tabular-nums">{formatNumber(metrics[key])}</b>
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}

function Performance({ range, days }: { range: Range; days: number }) {
  const performance = usePerformance(range);
  const items = performance.data?.items ?? [];
  const max = Math.max(...items.map((item) => item.salesMinor), 1);
  return (
    <Panel title="商品销售" detail={`近 ${days} 天，按销售额`}>
      <div className="px-4 pb-4 sm:px-5">
        {performance.isPending && <Skeleton className="h-64" aria-label="正在读取商品销售" />}
        {performance.isError && (
          <ErrorState
            className="border-0 p-0 shadow-none"
            title="商品销售没有加载出来"
            error={performance.error}
            onRetry={() => void performance.refetch()}
          />
        )}
        {performance.isSuccess && items.length === 0 && (
          <p className="text-muted-foreground">这段时间没有已确认的订单。</p>
        )}
        <ol className="space-y-3.5 pt-1">
          {items.map((item) => (
            <li key={item.productId} className="text-sm">
              <div className="flex justify-between gap-3">
                <span className="line-clamp-1">{item.productTitle}</span>
                <span className="shrink-0 font-semibold tabular-nums">
                  {formatMoney(item.salesMinor, item.currency)}
                </span>
              </div>
              <div className="mt-1.5 flex items-center gap-3">
                <MiniBar value={item.salesMinor / max} tone="info" className="flex-1" />
                <span className="w-12 text-right text-[13px] text-muted-foreground tabular-nums">
                  {formatNumber(item.unitsSold)} 件
                </span>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </Panel>
  );
}

function ApprovalsBanner() {
  const items = useChanges("PENDING").data?.items ?? [];
  const targetName = useTargetName();
  const first = items[0];
  if (!first) return null;
  return (
    <section
      aria-label="待审批"
      className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl border border-violet/25 bg-violet-soft px-4 py-3.5 sm:px-5"
    >
      <KindIcon icon={ClipboardCheck} tone="violet" className="bg-background" />
      <div className="min-w-0 flex-1 basis-52">
        <p className="font-semibold">{items.length} 条变更等你审批</p>
        <p className="truncate text-[13px] text-muted-foreground">
          {items
            .map((change) => `${CHANGE_LABELS[change.changeType] ?? "变更"}：${targetName(change)}`)
            .join("；")}
        </p>
      </div>
      <Button asChild>
        <Link to={`/approvals/${first.id}`}>去审批</Link>
      </Button>
    </section>
  );
}

function greeting(now: Date): string {
  const hour = now.getHours();
  if (hour < 5) return "夜深了";
  if (hour < 11) return "早上好";
  if (hour < 13) return "中午好";
  return hour < 18 ? "下午好" : "晚上好";
}

export function OverviewPage() {
  const [days, setDays] = useState(7);
  const [range, setRange] = useState(() => lastDays(7));
  const { ask, busy, openConversation } = useAssistant();
  const now = new Date();
  return (
    <div className="space-y-4">
      <PageHeader
        title={`${greeting(now)}，今天先看这几件事`}
        description={now.toLocaleDateString("zh-CN", { month: "long", day: "numeric", weekday: "long" })}
        actions={
          <AskButton
            className="min-h-9 px-3 text-sm"
            disabled={busy}
            onClick={() => {
              if (ask("今天先处理什么？")) openConversation();
            }}
          >
            帮我排个先后
          </AskButton>
        }
      />
      <ApprovalsBanner />
      <Panel
        className="overflow-hidden"
        title="经营数据"
        detail={`与上一个 ${days} 天对比`}
        action={
          <Tabs
            value={String(days)}
            onValueChange={(value) => {
              setDays(Number(value));
              setRange(lastDays(Number(value)));
            }}
          >
            <TabsList aria-label="时间范围" className="h-8!">
              <TabsTrigger value="7" className="px-3 text-[13px]">
                近 7 天
              </TabsTrigger>
              <TabsTrigger value="30" className="px-3 text-[13px]">
                近 30 天
              </TabsTrigger>
            </TabsList>
          </Tabs>
        }
      >
        <Metrics range={range} days={days} />
      </Panel>
      <InlineAnswer surface="overview" />
      <div className="grid items-start gap-4 @4xl:grid-cols-[minmax(0,1fr)_340px]">
        <TodoList />
        <Performance range={range} days={days} />
      </div>
    </div>
  );
}

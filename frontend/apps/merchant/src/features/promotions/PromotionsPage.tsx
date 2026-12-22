import { Megaphone, TicketPercent } from "lucide-react";
import { useState } from "react";
import {
  AskChips,
  EmptyState,
  ErrorState,
  formatDateTime,
  KindIcon,
  InlineAnswer,
  PageHeader,
  Panel,
  Pill,
  Skeleton,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  type MarketingItem,
} from "web-shared";
import { useMarketing } from "../../app/queries";
import { describeRule, MARKETING_STATUS } from "../approvals/describe";
import { AssistButton, RowAssist } from "../assistant/RowAssist";

function MarketingRow({ item }: { item: MarketingItem }) {
  const [open, setOpen] = useState(false);
  const promotion = item.kind === "PROMOTION";
  const text = [item.content.description, item.content.body].find((value) => typeof value === "string");
  const subject = `「${item.name}」`;
  return (
    <li>
      <Panel className="p-4 sm:p-5">
        <div className="flex items-start gap-3">
          <KindIcon icon={promotion ? TicketPercent : Megaphone} tone="violet" />
          <div className="min-w-0 flex-1 space-y-1">
            <h2 className="flex flex-wrap items-center gap-2 text-base">
              {item.name}
              <Pill tone={item.status === "ACTIVE" ? "ok" : "muted"} dot>
                {MARKETING_STATUS[item.status] ?? "未知状态"}
              </Pill>
            </h2>
            {promotion && <p className="text-lg font-semibold">{describeRule(item.rule, "CNY")}</p>}
            {text && <p className="max-w-prose text-muted-foreground">{text}</p>}
            <p className="text-sm text-muted-foreground">
              {item.startsAt ? formatDateTime(item.startsAt) : "未设开始时间"} 至{" "}
              {item.endsAt ? formatDateTime(item.endsAt) : "未设结束时间"}
            </p>
          </div>
          <AssistButton open={open} subject={item.name} onClick={() => setOpen(!open)} />
        </div>
        {open && (
          <div className="mt-3">
            <RowAssist
              surface={`marketing:${item.id}`}
              subject={subject}
              placeholder="例如：延长到下周日"
              suggestions={[
                { label: "延长 3 天", question: `把${promotion ? "促销" : "活动"}${subject}延长 3 天` },
              ]}
            />
          </div>
        )}
      </Panel>
    </li>
  );
}

function MarketingList({ kind }: { kind: "promotions" | "campaigns" }) {
  const list = useMarketing(kind);
  const noun = kind === "promotions" ? "促销" : "活动";
  if (list.isPending) return <Skeleton className="h-48" aria-label={`正在读取${noun}`} />;
  if (list.isError)
    return (
      <ErrorState title={`${noun}没有加载出来`} error={list.error} onRetry={() => void list.refetch()} />
    );
  if (list.data.items.length === 0) return <EmptyState title={`还没有${noun}`} />;
  return (
    <ul className="space-y-3">
      {list.data.items.map((item) => (
        <MarketingRow key={item.id} item={item} />
      ))}
    </ul>
  );
}

export function PromotionsPage() {
  return (
    <>
      <PageHeader title="促销与活动" description="促销会影响成交价格；活动只用于展示。" />
      <div className="mb-6 space-y-4">
        <AskChips
          surface="promotions"
          suggestions={[{ label: "结合近期销售拟一个新促销", question: "结合近期销售拟一个新的促销方案" }]}
        />
        <InlineAnswer surface="promotions" />
      </div>
      <Tabs defaultValue="promotions">
        <TabsList className="mb-4">
          <TabsTrigger value="promotions" className="px-4">
            促销
          </TabsTrigger>
          <TabsTrigger value="campaigns" className="px-4">
            活动
          </TabsTrigger>
        </TabsList>
        <TabsContent value="promotions">
          <MarketingList kind="promotions" />
        </TabsContent>
        <TabsContent value="campaigns">
          <MarketingList kind="campaigns" />
        </TabsContent>
      </Tabs>
    </>
  );
}

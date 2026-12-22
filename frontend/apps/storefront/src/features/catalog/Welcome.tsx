import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { Link } from "react-router";
import {
  AiMark,
  api,
  AskButton,
  formatDate,
  formatMoney,
  MediaImage,
  Panel,
  Pill,
  Starters,
  useAssistant,
  type Order,
  type Page,
} from "web-shared";
import { useAskInChat } from "../../app/useAskInChat";
import { describeFact } from "../account/describeFact";
import { useMemories } from "../account/useMemories";
import { STARTERS } from "../assistant/copy";
import { orderStatusLabel } from "../orders/status";

function greeting(hour: number): string {
  if (hour < 5) return "夜深了";
  if (hour < 11) return "早上好";
  if (hour < 13) return "中午好";
  return hour < 18 ? "下午好" : "晚上好";
}

/** 导购会参考哪些记忆，直接摆出来；读取失败时不显示。 */
function Remembered() {
  const facts = useMemories().data?.items ?? [];
  if (facts.length === 0) return null;
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
      <span>导购记得你</span>
      {facts.slice(0, 3).map((fact) => (
        <Pill key={fact.id} tone="ai">
          {describeFact(fact)}
        </Pill>
      ))}
      <Link to="/account/preferences" className="underline underline-offset-4 hover:text-foreground">
        管理
      </Link>
    </p>
  );
}

function RecentOrder() {
  const askInChat = useAskInChat();
  const { busy } = useAssistant();
  const order = useQuery({
    queryKey: ["orders", "latest"],
    queryFn: ({ signal }) => api<Page<Order>>("/orders", { query: { limit: 1 }, signal }),
  }).data?.items[0];
  if (!order) return null;
  return (
    <Panel
      title="最近的订单"
      action={
        <Link
          to="/orders"
          className="flex items-center gap-1 text-[13px] font-medium underline-offset-4 hover:underline"
        >
          全部订单 <ArrowRight aria-hidden className="size-3.5" />
        </Link>
      }
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 px-4 pt-1 pb-4 sm:px-5">
        <div className="flex -space-x-3">
          {order.items.slice(0, 3).map((item) => (
            <MediaImage
              key={item.variantId}
              src={item.imageUrl}
              alt=""
              className="size-12 rounded-lg ring-2 ring-background"
            />
          ))}
        </div>
        <div className="min-w-0 flex-1 basis-40">
          <p className="truncate font-medium">{order.items.map((item) => item.productTitle).join("、")}</p>
          <p className="text-[13px] text-muted-foreground tabular-nums">
            {formatDate(order.createdAt)}，{formatMoney(order.totalMinor, order.currency)}
          </p>
        </div>
        <Pill tone="ok" dot>
          {orderStatusLabel(order.status)}
        </Pill>
        <AskButton disabled={busy} onClick={() => askInChat("我最近的订单，还能退换吗？")}>
          问问这一单
        </AskButton>
      </div>
    </Panel>
  );
}

export function Welcome() {
  const askInChat = useAskInChat();
  return (
    <>
      <section className="space-y-3">
        <h1 className="text-3xl tracking-tight sm:text-[34px]">
          {greeting(new Date().getHours())}，今天想找什么？
        </h1>
        <p className="flex items-center gap-2 text-base text-muted-foreground">
          <AiMark /> 说出用途和预算，导购从在售商品里替你挑。
        </p>
        <Remembered />
      </section>
      <Starters items={STARTERS} onAsk={askInChat} className="sm:grid-cols-2" />
    </>
  );
}

export { RecentOrder };

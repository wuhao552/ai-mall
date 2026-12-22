import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  agent,
  api,
  Button,
  describeError,
  ErrorState,
  formatDate,
  PageHeader,
  Panel,
  Skeleton,
  Switch,
  toast,
  type Consent,
} from "web-shared";
import { describeFact } from "./describeFact";
import { MEMORY_KEY, useMemories } from "./useMemories";

const CONSENT_KEY = ["consent"];

function ConsentSection() {
  const client = useQueryClient();
  const consent = useQuery({
    queryKey: CONSENT_KEY,
    queryFn: ({ signal }) => api<Consent>("/me/consents", { signal }),
  });
  const update = useMutation({
    mutationFn: (granted: boolean) =>
      api<Consent>("/me/consents", {
        method: "PUT",
        body: { purpose: "proactive_outreach", channel: "in_app", granted },
      }),
    onSuccess: (next) => {
      client.setQueryData(CONSENT_KEY, next);
      void client.invalidateQueries({ queryKey: ["proactive-actions"] });
      toast.success(next.granted ? "已开启主动提醒" : "已关闭主动提醒");
    },
    onError: (error) => toast.error(`设置没有改动。${describeError(error)}`),
  });

  return (
    <Panel className="p-5">
      <div className="flex items-start justify-between gap-6">
        <div>
          <h2 id="consent-title" className="text-base">
            主动提醒
          </h2>
          <p id="consent-detail" className="mt-1 max-w-prose text-muted-foreground">
            你关注的商品降价或到货时，在首页告诉你。只在站内显示，不发短信或邮件。
          </p>
        </div>
        {consent.isPending ? (
          <Skeleton className="h-5 w-9" />
        ) : (
          consent.isSuccess && (
            <Switch
              aria-labelledby="consent-title"
              aria-describedby="consent-detail"
              checked={consent.data.granted}
              disabled={update.isPending}
              onCheckedChange={(granted) => update.mutate(granted)}
            />
          )
        )}
      </div>
      {consent.isError && (
        <ErrorState
          className="mt-4 border-0 p-0 shadow-none"
          title="提醒设置没有加载出来"
          error={consent.error}
          onRetry={() => void consent.refetch()}
        />
      )}
    </Panel>
  );
}

function MemorySection() {
  const client = useQueryClient();
  const memories = useMemories();
  const remove = useMutation({
    mutationFn: (id: string) => agent<unknown>(`/memories/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: MEMORY_KEY });
      toast.success("已删除，导购不会再参考它");
    },
    onError: (error) => toast.error(`没有删除成功。${describeError(error)}`),
  });

  return (
    <Panel className="p-5">
      <h2 className="text-base">导购记住的偏好</h2>
      <p className="mt-1 max-w-prose text-muted-foreground">
        只来自你在对话里明确说过的话，用来让推荐更贴近你。随时可以删除。
      </p>
      {memories.isPending && <Skeleton className="mt-4 h-24" aria-label="正在读取偏好" />}
      {memories.isError && (
        <ErrorState
          className="mt-4 border-0 p-0 shadow-none"
          title="偏好没有加载出来"
          error={memories.error}
          onRetry={() => void memories.refetch()}
        />
      )}
      {memories.isSuccess && memories.data.items.length === 0 && (
        <p className="mt-4">目前没有记住任何偏好。</p>
      )}
      {memories.isSuccess && memories.data.items.length > 0 && (
        <ul className="mt-4 divide-y">
          {memories.data.items.map((fact) => {
            const label = describeFact(fact);
            return (
              <li key={fact.id} className="flex items-center justify-between gap-4 py-3">
                <div className="min-w-0">
                  <p className="font-medium wrap-anywhere">{label}</p>
                  <p className="text-sm text-muted-foreground">
                    {fact.sourceSummary ?? "来自你的对话"}
                    {fact.expiresAt && `，保留到 ${formatDate(fact.expiresAt)}`}
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  aria-label={`删除偏好：${label}`}
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(fact.id)}
                >
                  删除
                </Button>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}

export function PreferencesPage() {
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <PageHeader title="偏好" description="由你决定导购知道什么、什么时候可以提醒你。" />
      <ConsentSection />
      <MemorySection />
    </div>
  );
}

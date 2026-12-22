import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { agent } from "../lib/http";
import type { ProactiveAction } from "../types/agent";
import type { Page } from "../types/commerce";

const KEY = ["proactive-actions"];

/** 打开页面、窗口重新获得焦点以及前台每分钟读取一次主动提醒。 */
export function useProactiveActions() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: KEY,
    queryFn: ({ signal }) =>
      agent<Page<ProactiveAction>>("/proactive-actions", { query: { limit: 10 }, signal }),
    refetchInterval: 60_000,
    refetchOnWindowFocus: "always",
    select: (page) =>
      page.items.filter((action) => !action.expiresAt || Date.parse(action.expiresAt) > Date.now()),
  });

  const settle = useMutation({
    mutationFn: ({ id, as }: { id: string; as: "ack" | "dismiss" }) =>
      agent<unknown>(`/proactive-actions/${id}/${as}`, { method: "POST" }),
    onMutate: async ({ id }) => {
      await client.cancelQueries({ queryKey: KEY });
      const previous = client.getQueryData<Page<ProactiveAction>>(KEY);
      client.setQueryData<Page<ProactiveAction>>(
        KEY,
        (page) => page && { ...page, items: page.items.filter((action) => action.id !== id) },
      );
      return { previous };
    },
    onError: (_error, _input, context) => {
      if (context?.previous) client.setQueryData(KEY, context.previous);
    },
  });

  return {
    // 提醒是附加信息：读取失败时不显示，也不打断页面。
    actions: query.data ?? [],
    ack: (id: string) => settle.mutate({ id, as: "ack" }),
    dismiss: (id: string) => settle.mutate({ id, as: "dismiss" }),
  };
}

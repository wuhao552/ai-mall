import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { TooltipProvider } from "../components/ui/tooltip";
import { createDemoBackend } from "../demo";
import { configureClient } from "../lib/config";
import type { Channel } from "../types/agent";

export interface RecordedCall {
  method: string;
  path: string;
  headers: Headers;
  body: unknown;
}

/** 用契约替身接管 fetch，并记录请求。`override` 返回 Response 时优先生效。 */
export function installTestBackend(
  channel: Channel,
  override?: (call: RecordedCall) => Response | Promise<Response> | undefined,
) {
  const backend = createDemoBackend({ channel, latencyMs: 0, storageKey: null });
  const calls: RecordedCall[] = [];
  configureClient({
    fetch: async (input, init) => {
      const call: RecordedCall = {
        method: init?.method ?? "GET",
        path: String(input),
        headers: new Headers(init?.headers),
        body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
      };
      calls.push(call);
      return (await override?.(call)) ?? backend.fetch(input, init);
    },
  });
  return { store: backend.store, calls };
}

export function TestProviders({ children }: { children: ReactNode }) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={client}>
      <TooltipProvider>{children}</TooltipProvider>
    </QueryClientProvider>
  );
}

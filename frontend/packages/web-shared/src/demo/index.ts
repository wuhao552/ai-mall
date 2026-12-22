import { DEMO_STORAGE_PREFIX } from "../lib/demo-flag";
import type { AgentEvent, AgentMessage, Channel, MessagePart } from "../types/agent";
import type { BehaviorEvent } from "../types/commerce";
import { merchantScript } from "./merchant";
import { shoppingScript } from "./shopping";
import { DemoStore, Problem, type ChangeDraft } from "./store";

interface DemoRequest {
  method: string;
  path: string;
  query: URLSearchParams;
  headers: Headers;
  body: Record<string, unknown>;
}

type Handler = (request: DemoRequest, params: string[]) => Response | Promise<Response>;

export interface DemoOptions {
  channel: Channel;
  /** 每次请求的模拟延迟；测试中设为 0。 */
  latencyMs?: number;
  /** 不传则不持久化。 */
  storageKey?: string | null;
}

export interface DemoBackend {
  fetch: typeof fetch;
  store: DemoStore;
}

const wait = (ms: number) => (ms > 0 ? new Promise((resolve) => setTimeout(resolve, ms)) : Promise.resolve());

/** 演示用的后端替身，按 docs/api-and-events.md 返回 JSON 与 SSE。只在 demo 模式和测试中使用。 */
export function createDemoBackend(options: DemoOptions): DemoBackend {
  const latency = options.latencyMs ?? 220;
  const store = new DemoStore(
    options.storageKey === undefined ? `${DEMO_STORAGE_PREFIX}${options.channel}` : options.storageKey,
  );
  const role = options.channel === "shopping" ? "customer" : "merchant";
  const ok = (body: unknown, status = 200) => Response.json(body, { status });
  const page = <T>(all: T[], query: URLSearchParams) => {
    const start = Number(query.get("cursor") ?? 0);
    const end = start + Number(query.get("limit") ?? 20);
    return ok({ items: all.slice(start, end), nextCursor: end < all.length ? String(end) : null });
  };
  const requireKey = (headers: Headers) => {
    const key = headers.get("Idempotency-Key");
    if (!key) throw new Problem(400, "VALIDATION_FAILED", "Idempotency-Key is required.");
    return key;
  };

  const routes: [method: string, pattern: string, handler: Handler][] = [
    [
      "GET",
      "/api/v1/catalog/products",
      ({ query }) => {
        const q = (query.get("q") ?? "").toLowerCase();
        const category = query.get("category");
        const items = store
          .sellable()
          .filter((p) => !category || p.category === category)
          .filter((p) => !q || `${p.title}${p.description}`.toLowerCase().includes(q));
        return page(
          items.map((p) => store.summary(p)),
          query,
        );
      },
    ],
    ["GET", "/api/v1/catalog/categories", () => ok([...new Set(store.sellable().map((p) => p.category))])],
    ["GET", "/api/v1/catalog/products/:id", (_r, [id]) => ok(store.detail(id!))],
    ["GET", "/api/v1/store-policies", () => ok(store.state.policies)],
    ["GET", "/api/v1/cart", () => ok(store.cart())],
    [
      "POST",
      "/api/v1/cart/items",
      ({ body }) => ok(store.addToCart(String(body.variantId), Number(body.quantity))),
    ],
    [
      "PATCH",
      "/api/v1/cart/items/:id",
      ({ body }, [id]) => ok(store.updateCartItem(id!, Number(body.quantity))),
    ],
    ["DELETE", "/api/v1/cart/items/:id", (_r, [id]) => ok(store.removeCartItem(id!))],
    [
      "POST",
      "/api/v1/cart/checkout-handoff",
      () => ok({ checkoutUrl: `${window.location.origin}/checkout` }),
    ],
    [
      "POST",
      "/api/v1/orders",
      ({ headers }) => {
        const { order, created } = store.placeOrder(requireKey(headers));
        return ok(order, created ? 201 : 200);
      },
    ],
    ["GET", "/api/v1/orders", ({ query }) => page(store.myOrders(), query)],
    [
      "GET",
      "/api/v1/orders/:id",
      (_r, [id]) => {
        const order = store.myOrders().find((item) => item.id === id);
        if (!order) throw new Problem(404, "NOT_FOUND", "Order not found.");
        return ok(order);
      },
    ],
    [
      "POST",
      "/api/v1/events",
      ({ body }) =>
        ok(
          { accepted: true, eventId: (body as unknown as BehaviorEvent & { eventId: string }).eventId },
          202,
        ),
    ],
    ["GET", "/api/v1/me/consents", () => ok(store.state.consent)],
    [
      "PUT",
      "/api/v1/me/consents",
      ({ body }) => {
        store.state.consent = {
          ...store.state.consent,
          granted: body.granted === true,
          updatedAt: new Date().toISOString(),
        };
        store.save();
        return ok(store.state.consent);
      },
    ],
    [
      "GET",
      "/api/v1/merchant/analytics/overview",
      ({ query }) => ok(store.overview(query.get("from") ?? "", query.get("to") ?? "")),
    ],
    [
      "GET",
      "/api/v1/merchant/analytics/products",
      ({ query }) => ok(store.performance(query.get("from") ?? "", query.get("to") ?? "")),
    ],
    [
      "GET",
      "/api/v1/merchant/catalog/products",
      ({ query }) => {
        const q = (query.get("q") ?? "").toLowerCase();
        const status = query.get("status");
        return page(
          store.state.products.filter(
            (p) =>
              (!status || p.status === status) &&
              (!q || `${p.title}${p.description}`.toLowerCase().includes(q)),
          ),
          query,
        );
      },
    ],
    ["GET", "/api/v1/merchant/inventory", ({ query }) => page(store.inventory(), query)],
    [
      "GET",
      "/api/v1/merchant/promotions",
      ({ query }) =>
        page(
          store.state.marketing.filter((m) => m.kind === "PROMOTION"),
          query,
        ),
    ],
    [
      "GET",
      "/api/v1/merchant/campaigns",
      ({ query }) =>
        page(
          store.state.marketing.filter((m) => m.kind === "CAMPAIGN"),
          query,
        ),
    ],
    [
      "GET",
      "/api/v1/merchant/changes",
      ({ query }) => {
        const status = query.get("status");
        return page(
          store.state.changes.filter((c) => !status || c.status === status),
          query,
        );
      },
    ],
    [
      "POST",
      "/api/v1/merchant/changes",
      ({ body, headers }) =>
        ok(store.createChange(body as unknown as ChangeDraft, "HUMAN", requireKey(headers)), 201),
    ],
    ["GET", "/api/v1/merchant/changes/:id", (_r, [id]) => ok(store.changeDetail(id!))],
    [
      "POST",
      "/api/v1/merchant/changes/:id/approve",
      ({ headers, body }, [id]) => {
        requireKey(headers);
        return ok(store.decide(id!, "APPLIED", typeof body.note === "string" ? body.note : null));
      },
    ],
    [
      "POST",
      "/api/v1/merchant/changes/:id/reject",
      ({ headers, body }, [id]) => {
        requireKey(headers);
        return ok(store.decide(id!, "REJECTED", typeof body.note === "string" ? body.note : null));
      },
    ],
    [
      "GET",
      "/agent/v1/proactive-actions",
      ({ query }) =>
        page(role === "customer" && !store.state.consent.granted ? [] : store.state.actions[role], query),
    ],
    [
      "POST",
      "/agent/v1/proactive-actions/:id/:decision",
      (_r, [id]) => {
        store.state.actions[role] = store.state.actions[role].filter((action) => action.id !== id);
        store.save();
        return ok({ id });
      },
    ],
    ["GET", "/agent/v1/memories", ({ query }) => page(store.state.memories, query)],
    [
      "DELETE",
      "/agent/v1/memories/:id",
      (_r, [id]) => {
        store.state.memories = store.state.memories.filter((fact) => fact.id !== id);
        store.save();
        return new Response(null, { status: 204 });
      },
    ],
    ["GET", "/agent/v1/conversations", ({ query }) => page(store.state.conversations, query)],
    [
      "POST",
      "/agent/v1/conversations",
      () => {
        const conversation = {
          id: crypto.randomUUID(),
          channel: options.channel,
          title: null,
          createdAt: new Date().toISOString(),
        };
        store.state.conversations.unshift(conversation);
        store.state.messages[conversation.id] = [];
        store.save();
        return ok(conversation, 201);
      },
    ],
    [
      "GET",
      "/agent/v1/conversations/:id/messages",
      ({ query }, [id]) => page([...(store.state.messages[id!] ?? [])].reverse(), query),
    ],
    ["POST", "/agent/v1/conversations/:id/messages", ({ body }, [id]) => reply(id!, body)],
  ];

  function reply(conversationId: string, body: Record<string, unknown>): Response {
    const messages = store.state.messages[conversationId];
    if (!messages) throw new Problem(404, "NOT_FOUND", "Conversation not found.");
    const text = String(body.content ?? "");
    const clientMessageId = String(body.clientMessageId);
    if (messages.some((message) => message.clientMessageId === clientMessageId))
      throw new Problem(409, "DUPLICATE_CLIENT_MESSAGE", "Message already accepted.");
    // 时间戳逐条递增，保证同一毫秒内的问答顺序稳定。
    const stamp = () => new Date(Date.now() + messages.length).toISOString();
    messages.push({
      id: crypto.randomUUID(),
      clientMessageId,
      role: "user",
      createdAt: stamp(),
      parts: [{ type: "text", text }],
    });
    const parts: MessagePart[] = [];
    const encoder = new TextEncoder();
    let cancelled = false;
    const stream = new ReadableStream<Uint8Array>({
      async start(controller) {
        const send = (message: AgentEvent) => {
          if (!cancelled)
            controller.enqueue(
              encoder.encode(`event: ${message.event}\ndata: ${JSON.stringify(message.data)}\n\n`),
            );
        };
        await wait(latency);
        const script =
          options.channel === "shopping" ? shoppingScript(store, text) : merchantScript(store, text);
        for (const message of script) {
          if (cancelled) break;
          if (message.event === "text_delta") {
            const last = parts.at(-1);
            if (last?.type === "text") last.text += message.data.delta;
            else parts.push({ type: "text", text: message.data.delta });
            for (const piece of message.data.delta.match(/[\s\S]{1,3}/g) ?? []) {
              send({ event: "text_delta", data: { delta: piece } });
              await wait(latency / 9);
            }
          } else {
            if (message.event === "ui") parts.push({ type: "ui", ...message.data });
            send(message);
            await wait(message.event === "tool_call" ? latency * 1.6 : latency / 2);
          }
        }
        const answer: AgentMessage = {
          id: crypto.randomUUID(),
          role: "assistant",
          createdAt: stamp(),
          parts,
        };
        if (parts.length > 0) messages.push(answer);
        store.save();
        send({ event: "turn_complete", data: { messageId: answer.id, finishReason: "stop" } });
        if (!cancelled) controller.close();
      },
      cancel() {
        cancelled = true;
      },
    });
    return new Response(stream, { headers: { "Content-Type": "text/event-stream" } });
  }

  const compiled = routes.map(([method, pattern, handler]) => ({
    method,
    matcher: new RegExp(`^${pattern.replace(/:\w+/g, "([^/]+)")}$`),
    handler,
  }));

  const demoFetch: typeof fetch = async (input, init) => {
    const url = new URL(String(input), window.location.origin);
    const method = init?.method ?? "GET";
    await wait(latency);
    init?.signal?.throwIfAborted();
    for (const route of compiled) {
      const match = route.method === method ? route.matcher.exec(url.pathname) : null;
      if (!match) continue;
      try {
        const body = typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : {};
        return await route.handler(
          { method, path: url.pathname, query: url.searchParams, headers: new Headers(init?.headers), body },
          match.slice(1),
        );
      } catch (error) {
        if (!(error instanceof Problem)) throw error;
        return ok({ code: error.code, detail: error.message, status: error.status }, error.status);
      }
    }
    return ok({ code: "NOT_FOUND", detail: "No such route.", status: 404 }, 404);
  };
  return { fetch: demoFetch, store };
}

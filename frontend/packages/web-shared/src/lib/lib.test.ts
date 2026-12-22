import { describe, expect, it } from "vitest";
import { configureClient, identityFor } from "./config";
import { formatMoney, formatRelative } from "./format";
import { api, ApiError, describeError } from "./http";
import { parseSse, type SseMessage } from "./sse";
import { toInternalPath, toMediaUrl } from "./url";

function streamOf(text: string, chunkSize: number) {
  const bytes = new TextEncoder().encode(text);
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (let i = 0; i < bytes.length; i += chunkSize) controller.enqueue(bytes.slice(i, i + chunkSize));
      controller.close();
    },
  });
}

async function collect(text: string, chunkSize = 1000) {
  const out: SseMessage[] = [];
  for await (const message of parseSse(streamOf(text, chunkSize))) out.push(message);
  return out;
}

describe("parseSse", () => {
  const text = 'event: text_delta\r\ndata: {"delta":"咖啡机"}\r\n\r\n: keep-alive\n\ndata: 一\ndata: 二\n\n';
  const expected = [
    { event: "text_delta", data: '{"delta":"咖啡机"}' },
    { event: "message", data: "一\n二" },
  ];

  it.each([1, 2, 5, 1000])("分块大小为 %i 字节时结果一致", async (size) => {
    expect(await collect(text, size)).toEqual(expected);
  });

  it("不派发没有以空行结束的事件", async () => {
    expect(await collect("event: ui\ndata: {}")).toEqual([]);
  });
});

describe("api", () => {
  it("附带主体头和幂等键", async () => {
    let seen: RequestInit | undefined;
    configureClient({
      identityHeaders: identityFor("merchant", "m-1"),
      fetch: async (_url, init) => {
        seen = init;
        return Response.json({ ok: true });
      },
    });
    await api("/orders", { method: "POST", idempotencyKey: "k-1" });
    expect(seen?.headers).toMatchObject({ "X-Demo-Merchant-Id": "m-1", "Idempotency-Key": "k-1" });
  });

  it("解析 Problem Details，且不把服务端详情展示给用户", async () => {
    configureClient({
      fetch: async () =>
        Response.json(
          { code: "STALE_TARGET_VERSION", detail: "Target changed", requestId: "r-1" },
          { status: 409 },
        ),
    });
    const error = await api("/x").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 409, code: "STALE_TARGET_VERSION", requestId: "r-1" });
    expect(describeError(error)).toContain("目标数据已经变化");
  });

  it("网络失败和非 JSON 错误页也有可读说明", async () => {
    configureClient({
      fetch: async () => {
        throw new TypeError("failed");
      },
    });
    expect(describeError(await api("/x").catch((e: unknown) => e))).toContain("连接不上服务");
    configureClient({ fetch: async () => new Response("<html>", { status: 502 }) });
    expect(await api("/x").catch((e: unknown) => e)).toMatchObject({ code: "SERVICE_UNAVAILABLE" });
  });
});

describe("format", () => {
  it("按币种显示最小货币单位", () => {
    expect(formatMoney(159900, "CNY")).toBe("¥1,599");
    expect(formatMoney(1590, "CNY")).toBe("¥15.90");
  });
  it("相对时间区分过去与将来", () => {
    const now = Date.parse("2026-12-22T08:00:00Z");
    expect(formatRelative("2026-12-22T07:15:00Z", now)).toBe("45 分钟前");
    expect(formatRelative("2026-12-24T08:00:00Z", now)).toBe("2 天后");
  });
});

describe("toInternalPath", () => {
  it("接受站内路径与同源地址", () => {
    expect(toInternalPath("/products/1?a=2")).toBe("/products/1?a=2");
    expect(toInternalPath(`${window.location.origin}/checkout`)).toBe("/checkout");
    expect(toInternalPath("/merchant/inventory", "/merchant")).toBe("/inventory");
  });
  it.each(["https://evil.example/a", "//evil.example", "javascript:alert(1)", "/\\evil.example", "", null])(
    "拒绝 %s",
    (url) => expect(toInternalPath(url)).toBeNull(),
  );
  it("图片只来自 /media/", () => {
    expect(toMediaUrl("/media/products/a.webp")).toBe("/media/products/a.webp");
    expect(toMediaUrl("/api/v1/me")).toBeNull();
  });
});

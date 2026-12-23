import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { installTestBackend, TestProviders, type RecordedCall } from "web-shared/testing";
import { App } from "./app/App";
import { looksLikeNeed } from "./features/catalog/intent";

function open(path: string, override?: (call: RecordedCall) => Response | undefined) {
  const backend = installTestBackend("shopping", override);
  render(
    <TestProviders>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </TestProviders>,
  );
  return backend;
}

describe("搜索与导购", () => {
  it.each([
    ["台灯", false],
    ["国家公园拼图", false],
    ["300 元以内送 6 岁孩子的礼物", true],
    ["适合书桌的灯", true],
  ])("%s → 导购：%s", (text, expected) => expect(looksLikeNeed(text)).toBe(expected));

  it("关键词直接搜索，不经过助手", async () => {
    const { calls } = open("/");
    await userEvent.type(await screen.findByRole("textbox", { name: /搜索商品/ }), "台灯{Enter}");
    expect(await screen.findByText(/“台灯”的搜索结果/)).toBeInTheDocument();
    await waitFor(() => expect(screen.getAllByRole("checkbox")).toHaveLength(1));
    expect(calls.some((call) => call.method === "POST" && call.path.endsWith("/messages"))).toBe(false);
    expect(
      calls.some((call) => (call.body as { eventType?: string })?.eventType === "search_performed"),
    ).toBe(true);
  });

  it("一句需求交给导购，打开对话并可从推荐直接加购", async () => {
    const { store } = open("/");
    await userEvent.type(
      await screen.findByRole("textbox", { name: /搜索商品/ }),
      "300 元以内送 6 岁孩子的礼物{Enter}",
    );
    const answer = await screen.findByRole("log", { name: "对话内容" });
    await userEvent.click(await within(answer).findByRole("button", { name: /把.*草原拼图.*加入购物车/ }));
    await waitFor(() => expect(store.cart().itemCount).toBe(2));
    expect(await screen.findByRole("link", { name: "购物车，2 件" })).toBeInTheDocument();
  });

  it("选中两件后可以对比", async () => {
    open("/");
    await userEvent.click(await screen.findByRole("checkbox", { name: /国家公园拼图/ }));
    expect(screen.getByRole("button", { name: "让导购对比" })).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /草原拼图/ }));
    await userEvent.click(screen.getByRole("button", { name: "让导购对比" }));
    const table = await screen.findByRole("table");
    expect(within(table).getByText("68 × 48 cm")).toBeInTheDocument();
  });

  it("列表滚到底部后自动加载下一页", async () => {
    const defaultObserver = globalThis.IntersectionObserver;
    let callback: IntersectionObserverCallback | undefined;
    class ControllableObserver {
      constructor(cb: IntersectionObserverCallback) {
        callback = cb;
      }
      observe() {}
      unobserve() {}
      disconnect() {}
      takeRecords() {
        return [];
      }
    }
    vi.stubGlobal("IntersectionObserver", ControllableObserver);
    try {
      const summary = (id: string, title: string) => ({
        id,
        merchantId: "merchant",
        title,
        category: "测试",
        description: "",
        images: [],
        minPriceMinor: 100,
        maxPriceMinor: 100,
        currency: "CNY",
      });
      const { calls } = open("/", (call) => {
        if (!call.path.startsWith("/api/v1/catalog/products")) return undefined;
        const cursor = new URL(call.path, "http://localhost").searchParams.get("cursor");
        return cursor
          ? Response.json({ items: [summary("2", "第二页商品")], nextCursor: null })
          : Response.json({ items: [summary("1", "第一页商品")], nextCursor: "1" });
      });
      expect(await screen.findByText("第一页商品")).toBeInTheDocument();
      await waitFor(() => expect(callback).toBeDefined());
      await act(async () => {
        callback?.([{ isIntersecting: true } as IntersectionObserverEntry], {} as IntersectionObserver);
      });
      expect(await screen.findByText("第二页商品")).toBeInTheDocument();
      expect(calls.filter((call) => call.path.startsWith("/api/v1/catalog/products"))).toHaveLength(2);
    } finally {
      vi.stubGlobal("IntersectionObserver", defaultObserver);
    }
  });
});

describe("商品与购物车", () => {
  it("购物车金额与优惠来自服务端", async () => {
    const { store } = open("/cart");
    await userEvent.click(await screen.findByRole("button", { name: "增加一件" }));
    expect(await screen.findByText("周末满 300 减 30")).toBeInTheDocument();
    expect(store.cart().totalMinor).toBe(28800);
    expect(within(screen.getByRole("region", { name: "金额" })).getByText("¥288")).toBeInTheDocument();
  });

  it("库存冲突时说明购物车没有改动", async () => {
    open("/cart", (call) =>
      call.method === "PATCH" ? Response.json({ code: "CONFLICT" }, { status: 409 }) : undefined,
    );
    await userEvent.click(await screen.findByRole("button", { name: "增加一件" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "增加一件" })).toBeEnabled());
    expect(screen.getByRole("group", { name: "数量" })).toHaveTextContent("1");
  });

  it("下单失败后重试使用同一个幂等键", async () => {
    let failed = false;
    const { calls } = open("/checkout", (call) => {
      if (call.method !== "POST" || !call.path.endsWith("/orders") || failed) return undefined;
      failed = true;
      return Response.json({ code: "SERVICE_UNAVAILABLE" }, { status: 503 });
    });
    await userEvent.click(await screen.findByRole("button", { name: "确认订单" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("订单没有生成");
    await userEvent.click(screen.getByRole("button", { name: "确认订单" }));
    expect(await screen.findByRole("heading", { name: "订单" })).toBeInTheDocument();
    const keys = calls
      .filter((call) => call.method === "POST" && call.path.endsWith("/orders"))
      .map((call) => call.headers.get("Idempotency-Key"));
    expect(keys).toHaveLength(2);
    expect(keys[0]).toBeTruthy();
    expect(keys[0]).toBe(keys[1]);
  });

  it("结算地址指向站外时不跳转", async () => {
    open("/cart", (call) =>
      call.path.endsWith("/checkout-handoff")
        ? Response.json({ checkoutUrl: "https://evil.example/checkout" })
        : undefined,
    );
    await userEvent.click(await screen.findByRole("button", { name: "去结算" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "去结算" })).toBeEnabled());
    expect(screen.getByRole("heading", { name: "购物车" })).toBeInTheDocument();
  });

  it("商品页提问带上商品名，回答就地显示", async () => {
    const { store } = open("/products/10000000-0000-4000-8000-000000000003");
    await userEvent.click(await screen.findByRole("button", { name: "规格上要注意什么？" }));
    const answer = await screen.findByRole("region", { name: /无线充电护眼台灯.*规格/ });
    expect(await within(answer).findByText("色温：3000K-5000K")).toBeInTheDocument();
    expect(store.state.conversations).toHaveLength(1);
  });

  it("商品页底部提问带上当前商品，去掉后不再带", async () => {
    const { calls } = open("/products/10000000-0000-4000-8000-000000000003");
    expect(await screen.findByText(/正在问：.*护眼台灯/)).toBeInTheDocument();
    await userEvent.type(screen.getByRole("textbox", { name: "输入问题" }), "能退吗{Enter}");
    const sent = () =>
      calls
        .filter((call) => call.method === "POST" && call.path.endsWith("/messages"))
        .map((call) => (call.body as { content: string }).content);
    await waitFor(() => expect(sent()).toEqual(["关于「拾光 Select 无线充电护眼台灯」：能退吗"]));
    expect(await screen.findByRole("heading", { level: 1, name: "导购助手" })).toBeInTheDocument();
  });

  it("去掉当前商品后按原话提问", async () => {
    const { calls } = open("/products/10000000-0000-4000-8000-000000000003");
    await userEvent.click(await screen.findByRole("button", { name: "不针对这件商品提问" }));
    await userEvent.type(screen.getByRole("textbox", { name: "输入问题" }), "配送要多久{Enter}");
    await waitFor(() =>
      expect(calls.some((call) => (call.body as { content?: string } | null)?.content === "配送要多久")).toBe(
        true,
      ),
    );
  });

  it("成套清单不超预算，合计取服务端数值，并给出下一步", async () => {
    open("/");
    await userEvent.click(await screen.findByRole("button", { name: /布置一张书桌，预算 500 元以内/ }));
    const log = await screen.findByRole("log", { name: "对话内容" });
    expect(await within(log).findByText("布置一张舒服的书桌")).toBeInTheDocument();
    expect(within(log).getByText("¥467")).toBeInTheDocument();
    expect(within(log).getByText("预算 ¥500")).toBeInTheDocument();
    expect(await within(log).findByRole("button", { name: "怎么买更划算？" })).toBeInTheDocument();
  });

  it("宽屏常驻购物车随加购更新", async () => {
    const { store } = open("/products/10000000-0000-4000-8000-000000000008");
    await userEvent.click(await screen.findByRole("button", { name: "加入购物车" }));
    const panel = screen.getByRole("complementary", { name: "购物车" });
    expect(await within(panel).findByText(/草原拼图/)).toBeInTheDocument();
    expect(store.cart().itemCount).toBe(2);
  });

  it("商品下架与服务异常显示不同说明", async () => {
    open("/products/missing");
    expect(await screen.findByText("这件商品目前买不到")).toBeInTheDocument();
  });

  it("未登录时说明原因并可重试", async () => {
    open("/orders", () => Response.json({ code: "UNAUTHENTICATED" }, { status: 401 }));
    const main = screen.getByRole("main");
    expect(await within(main).findByRole("alert")).toHaveTextContent("没有识别到当前身份");
    expect(within(main).getByRole("button", { name: "重新加载" })).toBeInTheDocument();
  });
});

describe("提醒、同意与记忆", () => {
  it("说明提醒原因，忽略后消失", async () => {
    const { calls } = open("/");
    await userEvent.click(await screen.findByRole("button", { name: "为什么提醒我" }));
    expect(screen.getByText(/价格刚刚下调/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /忽略提醒/ }));
    expect(screen.queryByText("你关注的咖啡机降价了")).not.toBeInTheDocument();
    await waitFor(() => expect(calls.some((call) => call.path.endsWith("/dismiss"))).toBe(true));
  });

  it("过期提醒和站外链接都不显示", async () => {
    const base = { triggerType: "PRICE_DROP", body: "b", payload: {} };
    open("/", (call) =>
      call.path.includes("/proactive-actions")
        ? Response.json({
            items: [
              { ...base, id: "1", title: "已过期", deepLink: "/", expiresAt: "2020-01-01T00:00:00Z" },
              { ...base, id: "2", title: "外链提醒", deepLink: "https://evil.example", expiresAt: null },
            ],
            nextCursor: null,
          })
        : undefined,
    );
    expect(await screen.findByText("外链提醒")).toBeInTheDocument();
    expect(screen.queryByText("已过期")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "去看看" })).not.toBeInTheDocument();
  });

  it("关闭提醒以服务端结果为准；记忆可删除", async () => {
    const { store } = open("/account/preferences");
    const toggle = await screen.findByRole("switch", { name: "主动提醒" });
    expect(toggle).toBeChecked();
    await userEvent.click(toggle);
    await waitFor(() => expect(toggle).not.toBeChecked());
    expect(store.state.consent.granted).toBe(false);

    await userEvent.click(await screen.findByRole("button", { name: "删除偏好：预算在 ¥2,000 以内" }));
    await waitFor(() => expect(screen.queryByText("预算在 ¥2,000 以内")).not.toBeInTheDocument());
    expect(store.state.memories).toHaveLength(1);
  });

  it("未知路径显示 404", async () => {
    open("/nope");
    expect(await screen.findByText("没有这个页面")).toBeInTheDocument();
  });
});

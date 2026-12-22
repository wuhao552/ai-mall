import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { installTestBackend, TestProviders, type RecordedCall } from "web-shared/testing";
import { App } from "./app/App";

const COFFEE_CHANGE = "50000000-0000-4000-8000-000000000001";
const COFFEE_VARIANT = "20000000-0000-4000-8000-000000000001";

function open(path: string, override?: (call: RecordedCall) => Response | Promise<Response> | undefined) {
  const backend = installTestBackend("merchant", override);
  render(
    <TestProviders>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </TestProviders>,
  );
  const decisions = () => backend.calls.filter((call) => /\/(approve|reject)$/.test(call.path));
  const quantity = () => backend.store.findVariant(COFFEE_VARIANT)!.variant.availableQty;
  return { ...backend, decisions, quantity };
}

const assistantPanel = () => screen.findByRole("complementary", { name: "运营助手" });
const approveButton = () => screen.findByRole("button", { name: "批准" });

describe("审批", () => {
  it("展示服务端 diff、理由和后果；确认前不提交", async () => {
    const { decisions, quantity } = open("/approvals");
    const detail = await screen.findByRole("article");
    expect(await within(detail).findByText("20 件")).toBeInTheDocument();
    expect(within(detail).getByText("4 件")).toBeInTheDocument();
    expect(within(detail).getByText(/不是在原有数量上增加/)).toBeInTheDocument();

    await userEvent.click(await approveButton());
    await userEvent.click(await screen.findByRole("button", { name: "再想想" }));
    expect(decisions()).toHaveLength(0);
    expect(quantity()).toBe(4);
  });

  it("确认后带幂等键提交一次，并显示已生效", async () => {
    let release = () => {};
    const gate = new Promise<void>((resolve) => (release = resolve));
    const { decisions, quantity } = open("/approvals", async (call) => {
      if (call.path.endsWith("/approve")) await gate;
      return undefined as unknown as Response;
    });
    await userEvent.click(await approveButton());
    await userEvent.type(await screen.findByRole("textbox"), "同意补货");
    await userEvent.click(screen.getByRole("button", { name: "确认批准" }));
    expect(await screen.findByRole("button", { name: "正在提交…" })).toBeDisabled();
    release();
    await waitFor(() => expect(quantity()).toBe(20));
    expect(decisions()).toHaveLength(1);
    expect(decisions()[0]!.headers.get("Idempotency-Key")).toBeTruthy();
    expect(decisions()[0]!.body).toEqual({ note: "同意补货" });
    // 页面停在已处理的这条，不会把下一条的“批准”换到原位。
    expect(await within(await screen.findByRole("article")).findByText("已生效")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "批准" })).not.toBeInTheDocument();
  });

  it("目标已变化时说明没有生效，且保持待审批", async () => {
    const { store, quantity } = open(`/approvals/${COFFEE_CHANGE}`);
    await approveButton();
    store.findVariant(COFFEE_VARIANT)!.variant.version += 1;
    await userEvent.click(await approveButton());
    await userEvent.click(await screen.findByRole("button", { name: "确认批准" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("这条变更没有生效");
    expect(quantity()).toBe(4);
    expect(await approveButton()).toBeInTheDocument();
  });

  it("变更过期时刷新为已过期", async () => {
    const { store, quantity } = open(`/approvals/${COFFEE_CHANGE}`);
    await approveButton();
    store.state.changes[0]!.expiresAt = "2020-01-01T00:00:00Z";
    await userEvent.click(await approveButton());
    await userEvent.click(await screen.findByRole("button", { name: "确认批准" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("没有生效");
    expect(await within(screen.getByRole("article")).findByText("已过期")).toBeInTheDocument();
    expect(quantity()).toBe(4);
  });

  it("拒绝不改动数据", async () => {
    const { quantity } = open(`/approvals/${COFFEE_CHANGE}`);
    await userEvent.click(await screen.findByRole("button", { name: "拒绝" }));
    await userEvent.click(await screen.findByRole("button", { name: "确认拒绝" }));
    expect(await within(await screen.findByRole("article")).findByText("已拒绝")).toBeInTheDocument();
    expect(quantity()).toBe(4);
  });
});

describe("拟方案", () => {
  it("库存行内拟补货只创建待审批变更", async () => {
    const { store, decisions } = open("/inventory");
    await userEvent.click(await screen.findByRole("button", { name: /为拾光 Paws 记忆棉护脊狗床.*拟方案/ }));
    await userEvent.type(screen.getByPlaceholderText("例如：补货到 30 件"), "补货到 30 件{Enter}");
    const answer = await assistantPanel();
    expect(await within(answer).findByText("待审批")).toBeInTheDocument();
    expect(within(answer).getByText("30 件", { selector: "ins" })).toBeInTheDocument();
    expect(await within(answer).findByRole("link", { name: "看完整说明" })).toBeInTheDocument();
    expect(store.state.changes[0]).toMatchObject({ status: "PENDING", requestedByType: "AGENT" });
    expect(store.findVariant("20000000-0000-4000-8000-000000000007")!.variant.availableQty).toBe(3);
    expect(decisions()).toHaveLength(0);
  });

  it("Ctrl+K 提问会打开助手并给出后端指标", async () => {
    open("/catalog");
    await screen.findByRole("heading", { name: "商品" });
    await userEvent.keyboard("{Control>}k{/Control}");
    await userEvent.type(await screen.findByRole("combobox"), "近 30 天卖得怎么样{Enter}");
    const panel = await screen.findByRole("complementary", { name: "运营助手" });
    expect(await within(panel).findByText("成交额")).toBeInTheDocument();
  });
});

describe("在对话里审批", () => {
  async function draftRestock() {
    const backend = open("/");
    await userEvent.click(await screen.findByRole("button", { name: /为拾光 Paws 记忆棉护脊狗床.*拟补货/ }));
    const card = await within(await assistantPanel()).findByRole("region", { name: /变更：.*狗床/ });
    const approve = await within(card).findByRole("button", { name: "批准" });
    await waitFor(() => expect(approve).toBeEnabled());
    const stock = () =>
      backend.store.findVariant("20000000-0000-4000-8000-000000000007")!.variant.availableQty;
    return { ...backend, card, approve, stock };
  }

  it("二次确认后才提交，带幂等键，卡片随之更新", async () => {
    const { card, approve, decisions, stock } = await draftRestock();
    await userEvent.click(approve);
    const confirm = await screen.findByRole("button", { name: "确认批准" });
    expect(decisions()).toHaveLength(0);
    expect(stock()).toBe(3);
    await userEvent.click(confirm);
    expect(await within(card).findByText("已生效")).toBeInTheDocument();
    expect(decisions()).toHaveLength(1);
    expect(decisions()[0]!.headers.get("Idempotency-Key")).toBeTruthy();
    expect(stock()).toBeGreaterThan(3);
    expect(within(card).queryByRole("button", { name: "批准" })).not.toBeInTheDocument();
  });

  it("目标已变化时在卡片上说明没有生效", async () => {
    const { store, card, approve, stock } = await draftRestock();
    store.findVariant("20000000-0000-4000-8000-000000000007")!.variant.version += 1;
    await userEvent.click(approve);
    await userEvent.click(await screen.findByRole("button", { name: "确认批准" }));
    expect(await within(card).findByRole("alert")).toHaveTextContent("这条变更没有生效");
    expect(stock()).toBe(3);
  });
});

describe("新促销", () => {
  it("拟出的是待审批的促销草稿", async () => {
    const { store } = open("/promotions");
    await userEvent.click(await screen.findByRole("button", { name: /拟一个新促销/ }));
    const answer = await assistantPanel();
    expect(await within(answer).findByText("待审批")).toBeInTheDocument();
    expect(store.state.changes[0]).toMatchObject({ changeType: "PROMOTION_UPSERT", status: "PENDING" });
  });
});

describe("今天", () => {
  it("先列待办，再列指标；忽略提醒会同步服务端", async () => {
    const { calls } = open("/");
    expect(await screen.findByRole("link", { name: "去审批" })).toBeInTheDocument();
    expect(await screen.findByText("狗床库存低于安全库存")).toBeInTheDocument();
    expect(await screen.findByText("成交额")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "忽略：狗床库存低于安全库存" }));
    await waitFor(() => expect(calls.some((call) => call.path.endsWith("/dismiss"))).toBe(true));
  });

  it("点指标只把问题填进助手，由商家自己发送", async () => {
    const { calls } = open("/");
    await userEvent.click(await screen.findByRole("button", { name: "问助手：成交额的变化" }));
    const input = within(await assistantPanel()).getByRole("textbox", { name: "输入问题" });
    await waitFor(() => expect((input as HTMLTextAreaElement).value).toContain("近 7 天的成交额"));
    expect(calls.some((call) => call.path.endsWith("/messages"))).toBe(false);
  });

  it("库存已经补上时不再显示低库存提醒", async () => {
    const { store } = installTestBackend("merchant");
    store.findVariant("20000000-0000-4000-8000-000000000007")!.variant.availableQty = 15;
    render(
      <TestProviders>
        <MemoryRouter>
          <App />
        </MemoryRouter>
      </TestProviders>,
    );
    expect(await screen.findByText(/已售罄/)).toBeInTheDocument();
    expect(screen.queryByText("狗床库存低于安全库存")).not.toBeInTheDocument();
  });

  it("指标失败不影响待办", async () => {
    open("/", (call) =>
      call.path.includes("/analytics/overview")
        ? Response.json({ code: "INTERNAL_ERROR", detail: "SQLException" }, { status: 500 })
        : undefined,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("经营指标没有加载出来");
    expect(screen.queryByText(/SQLException/)).not.toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "去审批" })).toBeInTheDocument();
  });
});

it("促销与活动、404 可以打开", async () => {
  open("/promotions");
  expect(await screen.findByText("满 ¥300 减 ¥30")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: "活动" }));
  expect(await screen.findByText("冬日焕新季")).toBeInTheDocument();
});

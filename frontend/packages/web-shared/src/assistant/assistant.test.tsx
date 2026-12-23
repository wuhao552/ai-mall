import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect } from "react";
import { describe, expect, it, vi } from "vitest";
import { installTestBackend, TestProviders, type RecordedCall } from "../testing";
import { AssistantProvider, useAssistant, type AssistantState } from "./AssistantProvider";
import { BlockRegistryProvider, lastBlock } from "./BlockView";
import { Conversation } from "./Conversation";
import { InlineAnswer } from "./InlineAnswer";

const copy = { name: "导购", tagline: "说明", intro: "你好", placeholder: "想买什么？", suggestions: [] };
let assistant: AssistantState;
function Probe() {
  const value = useAssistant();
  useEffect(() => {
    assistant = value;
  });
  return null;
}

const sse = (...events: [string, unknown][]) =>
  new Response(events.map(([event, data]) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`).join(""));
const isSend = (call: RecordedCall) => call.method === "POST" && call.path.endsWith("/messages");

function setup(answer?: () => Response | Promise<Response>) {
  const backend = installTestBackend("shopping", (call) => (answer && isSend(call) ? answer() : undefined));
  render(
    <TestProviders>
      <BlockRegistryProvider
        value={{
          store_policy: ({ payload }) => <p>{payload.body.toUpperCase()}</p>,
          product_cards: () => {
            throw new Error("bad payload");
          },
        }}
      >
        <AssistantProvider channel="shopping">
          <Probe />
          <InlineAnswer surface="home" />
          <Conversation copy={copy} />
        </AssistantProvider>
      </BlockRegistryProvider>
    </TestProviders>,
  );
  return backend;
}

async function send(text: string) {
  await userEvent.type(await screen.findByLabelText("输入问题"), `${text}{Enter}`);
}

describe("助手会话", () => {
  it("流式拼接文本并显示查询步骤", async () => {
    setup(() =>
      sse(
        ["tool_call", { toolName: "search_products", phase: "started" }],
        ["tool_call", { toolName: "search_products", phase: "completed" }],
        ["text_delta", { delta: "推荐**这" }],
        ["text_delta", { delta: "款**" }],
        ["turn_complete", { messageId: "m", finishReason: "stop" }],
      ),
    );
    await send("你好");
    expect(await screen.findByText("这款")).toBeInTheDocument();
    expect(screen.getAllByText("搜索在售商品")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "发送" })).toBeInTheDocument();
  });

  it("没有终态就断流时提示中断，并可以重试", async () => {
    let attempt = 0;
    const backend = setup(() =>
      attempt++ === 0
        ? sse(["text_delta", { delta: "只说了一半" }])
        : sse(
            ["text_delta", { delta: "完整回答" }],
            ["turn_complete", { messageId: "m", finishReason: "stop" }],
          ),
    );
    await send("你好");
    expect(await screen.findByText("连接中断，回答可能不完整。")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "重试" }));
    expect(await screen.findByText("完整回答")).toBeInTheDocument();
    expect(screen.queryByText("只说了一半")).not.toBeInTheDocument();
    const ids = backend.calls
      .filter(isSend)
      .map((call) => (call.body as { clientMessageId: string }).clientMessageId);
    expect(new Set(ids).size).toBe(2);
  });

  it("错误事件不展示服务端原文", async () => {
    setup(() => sse(["error", { code: "INTERNAL_ERROR", message: "NullPointer at X", retryable: false }]));
    await send("你好");
    expect(await screen.findByRole("alert")).toHaveTextContent("助手没能完成这次回答");
    expect(screen.queryByText(/NullPointer/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "重试" })).not.toBeInTheDocument();
  });

  it("模型没有生成可展示回答时提示可重试", async () => {
    setup(() =>
      sse(["error", { code: "LLM_EMPTY_RESPONSE", message: "模型输出为空", retryable: true }]),
    );
    await send("你好");
    expect(await screen.findByRole("alert")).toHaveTextContent("助手没有生成可展示的回答");
    expect(screen.getByRole("button", { name: "重试" })).toBeInTheDocument();
    expect(screen.queryByText(/模型输出为空/)).not.toBeInTheDocument();
  });

  it("回答期间重复提问只发送一次", async () => {
    const backend = setup(() => new Promise(() => undefined));
    await waitFor(() => expect(assistant.historyStatus).toBe("ready"));
    act(() => {
      expect(assistant.ask("一")).toBe(true);
      expect(assistant.ask("二")).toBe(false);
    });
    await waitFor(() => expect(backend.calls.filter(isSend)).toHaveLength(1));
  });

  it("未知、残缺或渲染失败的展示块都降级，且保留文字", async () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    setup(() =>
      sse(
        ["text_delta", { delta: "文字说明" }],
        ["ui", { blockType: "hologram", payload: { html: "<img onerror=alert(1)>" } }],
        ["ui", { blockType: "store_policy", payload: { title: "缺少正文" } }],
        ["ui", { blockType: "product_cards", payload: { items: [{}] } }],
        ["ui", { blockType: "constructor", payload: {} }],
        ["turn_complete", { messageId: "m", finishReason: "stop" }],
      ),
    );
    await send("你好");
    expect(await screen.findByText("文字说明")).toBeInTheDocument();
    expect(screen.getAllByText(/暂时无法显示/)).toHaveLength(4);
    expect(document.querySelector("img")).toBeNull();
  });

  it("模型文本中的 HTML 只按文字显示", async () => {
    setup(() =>
      sse(
        ["text_delta", { delta: "<script>x</script>" }],
        ["turn_complete", { messageId: "m", finishReason: "stop" }],
      ),
    );
    await send("你好");
    expect(await screen.findByText("<script>x</script>")).toBeInTheDocument();
  });

  it("就地提问的回答同时进入对话，收起后对话仍保留", async () => {
    setup();
    await waitFor(() => expect(assistant.historyStatus).toBe("ready"));
    act(() => void assistant.ask("退货怎么算", "home"));
    const inline = await screen.findByRole("region", { name: "助手的回答：退货怎么算" });
    await waitFor(() => expect(inline).toHaveAttribute("aria-busy", "false"));
    await userEvent.click(screen.getByRole("button", { name: "收起回答" }));
    expect(inline).not.toBeInTheDocument();
    expect(screen.getByRole("log")).toHaveTextContent("退货怎么算");
  });
});

describe("后续建议", () => {
  const items = [{ title: "台灯" }, { title: "拼图" }];
  it("只看最后一个展示块；残缺或未知的数据不产生建议", () => {
    const text = { type: "text", text: "说明" };
    const block = (blockType: string, payload: unknown) => ({ type: "ui", blockType, payload });
    const last = (...parts: unknown[]) => lastBlock(parts as Parameters<typeof lastBlock>[0]);
    expect(last(block("product_cards", { items }), text)?.payload).toEqual({ items });
    expect(last(block("product_cards", { items: "坏数据" }))).toBeNull();
    expect(last(block("unknown", {}))).toBeNull();
    expect(last(text)).toBeNull();
  });

  it("预填的问题进入输入框，但不会自动发送", async () => {
    const backend = setup();
    await screen.findByLabelText("输入问题");
    act(() => assistant.suggest("为什么下降？"));
    expect(await screen.findByDisplayValue("为什么下降？")).toBeInTheDocument();
    expect(backend.calls.some(isSend)).toBe(false);
  });
});

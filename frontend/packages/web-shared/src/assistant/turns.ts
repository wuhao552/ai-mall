import type { AgentEvent, AgentMessage, MessagePart } from "../types/agent";

export interface ToolStep {
  toolName: string;
  phase: "started" | "completed" | "failed";
}

export interface Turn {
  id: string;
  /** 提问发生的页面位置；历史消息没有。 */
  surface: string | null;
  question: string;
  parts: MessagePart[];
  tools: ToolStep[];
  status: "streaming" | "done" | "stopped" | "error";
  error: { message: string; retryable: boolean } | null;
}

export function newTurn(id: string, question: string, surface: string | null): Turn {
  return { id, surface, question, parts: [], tools: [], status: "streaming", error: null };
}

/** 把一个 SSE 事件并入回合。工具失败也保留在步骤里，让用户看到哪一步没有成功。 */
export function applyEvent(turn: Turn, message: AgentEvent): Turn {
  switch (message.event) {
    case "text_delta": {
      const last = turn.parts.at(-1);
      if (last?.type === "text") {
        return {
          ...turn,
          parts: [...turn.parts.slice(0, -1), { type: "text", text: last.text + message.data.delta }],
        };
      }
      return { ...turn, parts: [...turn.parts, { type: "text", text: message.data.delta }] };
    }
    case "tool_call": {
      const { toolName, phase } = message.data;
      const open =
        phase === "started"
          ? -1
          : turn.tools.findIndex((step) => step.toolName === toolName && step.phase === "started");
      const tools =
        open === -1
          ? [...turn.tools, { toolName, phase }]
          : turn.tools.map((step, index) => (index === open ? { toolName, phase } : step));
      return { ...turn, tools };
    }
    case "ui":
      return { ...turn, parts: [...turn.parts, { type: "ui", ...message.data }] };
    case "turn_complete":
      return { ...turn, status: "done" };
    case "error":
      return {
        ...turn,
        status: "error",
        error: { message: errorCopy(message.data.code), retryable: message.data.retryable },
      };
    default:
      return turn;
  }
}

function errorCopy(code: string): string {
  if (code === "RATE_LIMITED") return "提问太频繁了，请稍等片刻再试。";
  if (code === "SERVICE_UNAVAILABLE") return "助手暂时不可用，请稍后重试。页面上的其他功能不受影响。";
  if (code === "LLM_RESPONSE_TRUNCATED") return "回答超出输出上限，请稍后重试，或把问题拆小一些再问。";
  if (code === "LLM_EMPTY_RESPONSE") return "助手没有生成可展示的回答，请稍后重试。";
  return "助手没能完成这次回答。页面上的其他功能不受影响。";
}

/** 历史消息 → 回合。接口可能正序或倒序返回，这里统一按时间排序。 */
export function turnsFromMessages(messages: AgentMessage[]): Turn[] {
  const turns: Turn[] = [];
  const ordered = [...messages].sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  for (const message of ordered) {
    const last = turns.at(-1);
    if (message.role === "user") {
      const question = message.parts.map((part) => (part.type === "text" ? part.text : "")).join("");
      turns.push({ ...newTurn(message.id, question, null), status: "done" });
    } else if (last) {
      last.parts = [...last.parts, ...message.parts];
    } else {
      turns.push({ ...newTurn(message.id, "", null), parts: message.parts, status: "done" });
    }
  }
  return turns;
}

const EVENTS = new Set([
  "text_delta",
  "tool_call",
  "ui",
  "cart_update",
  "change_update",
  "turn_complete",
  "error",
]);

export function parseAgentEvent(event: string, data: string): AgentEvent | null {
  if (!EVENTS.has(event)) return null;
  try {
    const parsed: unknown = JSON.parse(data);
    return parsed && typeof parsed === "object" ? ({ event, data: parsed } as AgentEvent) : null;
  } catch {
    return null;
  }
}

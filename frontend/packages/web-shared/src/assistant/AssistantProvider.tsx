import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { agent, ApiError, describeError, request } from "../lib/http";
import { parseSse } from "../lib/sse";
import type { AgentEvent, AgentMessage, Channel, Conversation } from "../types/agent";
import type { Page } from "../types/commerce";
import { applyEvent, newTurn, parseAgentEvent, turnsFromMessages, type Turn } from "./turns";

export interface AssistantState {
  channel: Channel;
  turns: Turn[];
  busy: boolean;
  historyStatus: "loading" | "ready" | "error";
  /** 正在回答时返回 false，不会重复发送。 */
  ask: (question: string, surface?: string) => boolean;
  retry: (turnId: string) => void;
  stop: () => void;
  startOver: () => void;
  turnFor: (surface: string) => Turn | undefined;
  clearSurface: (surface: string) => void;
  panelOpen: boolean;
  setPanelOpen: (open: boolean) => void;
  /** 打开完整对话：有侧栏的应用打开侧栏，否则由应用决定（例如跳到对话页）。 */
  openConversation: () => void;
  prefill: { id: number; text: string } | null;
  /** 打开对话并把问题填进输入框，不发送。 */
  suggest: (text: string) => void;
  takePrefill: () => void;
}

const AssistantContext = createContext<AssistantState | null>(null);

export function useAssistant(): AssistantState {
  const value = useContext(AssistantContext);
  if (!value) throw new Error("useAssistant 必须在 AssistantProvider 内使用");
  return value;
}

/**
 * 整个应用共用一份会话。页面上的就地提问、侧栏和对话页看到的是同一组回合，
 * 所以在任何位置问过的内容都能接着聊。
 */
export function AssistantProvider({
  channel,
  onEvent,
  onOpenConversation,
  defaultPanelOpen = false,
  children,
}: {
  channel: Channel;
  onOpenConversation?: () => void;
  defaultPanelOpen?: boolean;
  onEvent?: (event: AgentEvent) => void;
  children: ReactNode;
}) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [historyStatus, setHistoryStatus] = useState<AssistantState["historyStatus"]>("loading");
  const [panelOpen, setPanelOpen] = useState(defaultPanelOpen);
  const [prefill, setPrefill] = useState<AssistantState["prefill"]>(null);
  const prefillCount = useRef(0);
  const conversationId = useRef<string | null>(null);
  const inFlight = useRef<AbortController | null>(null);
  const eventHandler = useRef(onEvent);
  useEffect(() => {
    eventHandler.current = onEvent;
  }, [onEvent]);

  const patchTurn = useCallback((id: string, update: (turn: Turn) => Turn) => {
    setTurns((current) => current.map((turn) => (turn.id === id ? update(turn) : turn)));
  }, []);

  const loadHistory = useCallback(async (id: string, signal?: AbortSignal) => {
    const page = await agent<Page<AgentMessage>>(`/conversations/${id}/messages`, {
      query: { limit: 50 },
      signal,
    });
    return turnsFromMessages(page.items);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void (async () => {
      try {
        const { items } = await agent<Page<Conversation>>("/conversations", {
          query: { channel, limit: 1 },
          signal: controller.signal,
        });
        const latest = items[0];
        if (latest) {
          const history = await loadHistory(latest.id, controller.signal);
          if (controller.signal.aborted) return;
          // 加载期间用户可能已经提问并建立了新会话，此时不覆盖。
          if (!conversationId.current && !inFlight.current) {
            conversationId.current = latest.id;
            setTurns(history);
          }
        }
        setHistoryStatus("ready");
      } catch {
        if (!controller.signal.aborted) setHistoryStatus("error");
      }
    })();
    return () => controller.abort();
  }, [channel, loadHistory]);

  useEffect(() => () => inFlight.current?.abort(), []);

  const run = useCallback(
    async (turnId: string, question: string) => {
      const controller = new AbortController();
      inFlight.current = controller;
      setBusy(true);
      try {
        if (!conversationId.current) {
          const created = await agent<Conversation>("/conversations", {
            method: "POST",
            body: { channel },
            signal: controller.signal,
          });
          conversationId.current = created.id;
        }
        const response = await request("agent", `/conversations/${conversationId.current}/messages`, {
          method: "POST",
          body: { content: question, clientMessageId: turnId },
          accept: "text/event-stream",
          signal: controller.signal,
        });
        let finished = false;
        if (response.body) {
          for await (const raw of parseSse(response.body)) {
            const message = parseAgentEvent(raw.event, raw.data);
            if (!message) continue;
            patchTurn(turnId, (turn) => applyEvent(turn, message));
            eventHandler.current?.(message);
            if (message.event === "turn_complete" || message.event === "error") {
              finished = true;
              break;
            }
          }
        }
        if (!finished && !controller.signal.aborted) {
          patchTurn(turnId, (turn) => ({
            ...turn,
            status: "error",
            error: { message: "连接中断，回答可能不完整。", retryable: true },
          }));
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (
          error instanceof ApiError &&
          error.code === "DUPLICATE_CLIENT_MESSAGE" &&
          conversationId.current
        ) {
          // 服务端已经收到过这条消息，以历史记录为准。
          const history = await loadHistory(conversationId.current).catch(() => null);
          if (history) {
            setTurns(history);
            return;
          }
        }
        patchTurn(turnId, (turn) => ({
          ...turn,
          status: "error",
          error: {
            message:
              error instanceof ApiError && error.code === "NOT_FOUND"
                ? "助手服务还没有就绪。你可以先使用页面上的其他功能。"
                : error instanceof ApiError
                  ? describeError(error)
                  : "连接中断，回答可能不完整。",
            retryable: true,
          },
        }));
      } finally {
        if (inFlight.current === controller) {
          inFlight.current = null;
          setBusy(false);
        }
      }
    },
    [channel, loadHistory, patchTurn],
  );

  const ask = useCallback(
    (text: string, surface?: string) => {
      const question = text.trim();
      if (!question || inFlight.current) return false;
      const turn = newTurn(crypto.randomUUID(), question, surface ?? null);
      setTurns((current) => [...current, turn]);
      void run(turn.id, question);
      return true;
    },
    [run],
  );

  const retry = useCallback(
    (turnId: string) => {
      const previous = turns.find((turn) => turn.id === turnId);
      if (!previous || inFlight.current) return;
      const next = newTurn(crypto.randomUUID(), previous.question, previous.surface);
      setTurns((current) => current.map((turn) => (turn.id === turnId ? next : turn)));
      void run(next.id, next.question);
    },
    [run, turns],
  );

  const stop = useCallback(() => {
    inFlight.current?.abort();
    inFlight.current = null;
    setBusy(false);
    setTurns((current) =>
      current.map((turn) => (turn.status === "streaming" ? { ...turn, status: "stopped" } : turn)),
    );
  }, []);

  const startOver = useCallback(() => {
    stop();
    conversationId.current = null;
    setTurns([]);
    setHistoryStatus("ready");
  }, [stop]);

  const clearSurface = useCallback((surface: string) => {
    setTurns((current) =>
      current.map((turn) => (turn.surface === surface ? { ...turn, surface: null } : turn)),
    );
  }, []);

  const openConversation = useCallback(() => {
    if (onOpenConversation) onOpenConversation();
    else setPanelOpen(true);
  }, [onOpenConversation]);

  const suggest = useCallback(
    (text: string) => {
      prefillCount.current += 1;
      setPrefill({ id: prefillCount.current, text });
      openConversation();
    },
    [openConversation],
  );
  const takePrefill = useCallback(() => setPrefill(null), []);

  const value = useMemo<AssistantState>(
    () => ({
      channel,
      turns,
      busy,
      historyStatus,
      ask,
      retry,
      stop,
      startOver,
      turnFor: (surface) => turns.findLast((turn) => turn.surface === surface),
      clearSurface,
      panelOpen,
      setPanelOpen,
      openConversation,
      prefill,
      suggest,
      takePrefill,
    }),
    [
      channel,
      turns,
      busy,
      historyStatus,
      ask,
      retry,
      stop,
      startOver,
      clearSurface,
      panelOpen,
      openConversation,
      prefill,
      suggest,
      takePrefill,
    ],
  );
  return <AssistantContext value={value}>{children}</AssistantContext>;
}

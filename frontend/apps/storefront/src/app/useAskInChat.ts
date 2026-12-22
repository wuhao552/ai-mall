import { useCallback } from "react";
import { useAssistant } from "web-shared";

/** 发出问题并打开完整对话。正在回答时不发送，返回 false。 */
export function useAskInChat() {
  const { ask, openConversation } = useAssistant();
  return useCallback(
    (question: string) => {
      if (!ask(question)) return false;
      openConversation();
      return true;
    },
    [ask, openConversation],
  );
}

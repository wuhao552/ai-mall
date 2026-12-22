import { ArrowUp, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "../components/ui/button";
import { cn } from "../lib/utils";
import { useAssistant } from "./AssistantProvider";

/** 提问输入框。预填只填入草稿，由用户自己决定是否发送。 */
export function Composer({
  placeholder,
  onSend,
  className,
}: {
  placeholder: string;
  /** 返回 false 表示没有发出，草稿会保留。默认发到当前会话。 */
  onSend?: (text: string) => boolean;
  className?: string;
}) {
  const { ask, busy, stop, prefill, takePrefill } = useAssistant();
  const [draft, setDraft] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);

  // 渲染期间接收预填，避免多一次闪烁；取走后清空，重新挂载时不会再次出现。
  const [seen, setSeen] = useState(0);
  if (prefill && prefill.id !== seen) {
    setSeen(prefill.id);
    setDraft(prefill.text);
  }
  const prefillId = prefill?.id;
  useEffect(() => {
    if (prefillId === undefined) return;
    box.current?.focus();
    takePrefill();
  }, [prefillId, takePrefill]);

  const submit = () => {
    const text = draft.trim();
    if (text && (onSend ?? ask)(text)) setDraft("");
  };
  return (
    <form
      className={cn(
        "flex items-end gap-2 rounded-2xl border border-input bg-background py-1.5 pr-1.5 pl-4 shadow-float transition-colors focus-within:border-ai",
        className,
      )}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <textarea
        ref={box}
        aria-label="输入问题"
        rows={1}
        maxLength={2000}
        value={draft}
        placeholder={placeholder}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          // 输入法选词时的回车不发送。
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            submit();
          }
        }}
        className="field-sizing-content max-h-40 min-h-9 min-w-0 flex-1 resize-none bg-transparent py-1.5 text-base outline-none placeholder:text-muted-foreground lg:text-[15px]"
      />
      {busy ? (
        <Button type="button" size="icon" variant="outline" aria-label="停止回答" onClick={stop}>
          <Square className="size-3.5 fill-current" />
        </Button>
      ) : (
        <Button type="submit" size="icon" aria-label="发送" disabled={!draft.trim()}>
          <ArrowUp />
        </Button>
      )}
    </form>
  );
}

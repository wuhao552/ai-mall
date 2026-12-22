import { X } from "lucide-react";
import { AiBadge } from "../components/shared/surface";
import { Button } from "../components/ui/button";
import { cn } from "../lib/utils";
import { useAssistant } from "./AssistantProvider";
import { Answer } from "./TurnView";

/** 在提问的位置就地显示回答。助手面板打开时回答在面板里，这里不重复显示。 */
export function InlineAnswer({ surface, className }: { surface: string; className?: string }) {
  const { turnFor, retry, stop, clearSurface, panelOpen, openConversation } = useAssistant();
  const turn = turnFor(surface);
  if (!turn || panelOpen) return null;
  const streaming = turn.status === "streaming";
  return (
    <section
      aria-label={`助手的回答：${turn.question}`}
      aria-busy={streaming}
      className={cn("rounded-xl border border-ai/25 bg-ai-soft/60 p-4 sm:p-5", className)}
    >
      <div className="mb-3 flex items-start gap-3">
        <AiBadge active={streaming} className="size-7" />
        <p className="min-w-0 flex-1 font-medium wrap-anywhere">{turn.question}</p>
        <Button
          variant="ghost"
          size="icon-sm"
          className="-mt-1 -mr-2 hover:bg-ai/10"
          aria-label="收起回答"
          onClick={() => {
            if (streaming) stop();
            clearSurface(surface);
          }}
        >
          <X />
        </Button>
      </div>
      <Answer turn={turn} onRetry={retry} />
      {!streaming && (
        <Button variant="link" size="sm" className="mt-3 h-auto px-0 text-ai" onClick={openConversation}>
          接着问
        </Button>
      )}
    </section>
  );
}

import { SquarePen } from "lucide-react";
import { AiBadge, Button, ConversationView, useAssistant } from "web-shared";
import { assistantCopy } from "./copy";

export function AssistantPage() {
  const { startOver, turns, busy } = useAssistant();
  return (
    <div className="flex h-[calc(100dvh-var(--notice)-3.75rem)] flex-col">
      <div className="flex items-center gap-3 px-4 pt-4 pb-2">
        <AiBadge active={busy} className="size-9" />
        <div className="min-w-0 flex-1 leading-tight">
          <h1 className="text-base">{assistantCopy.name}</h1>
          <p className="truncate text-[13px] text-muted-foreground">{assistantCopy.tagline}</p>
        </div>
        <Button variant="outline" size="sm" disabled={turns.length === 0} onClick={startOver}>
          <SquarePen /> 新对话
        </Button>
      </div>
      <ConversationView copy={assistantCopy} />
    </div>
  );
}

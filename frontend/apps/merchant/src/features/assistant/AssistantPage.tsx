import { SquarePen } from "lucide-react";
import { AiBadge, Button, ConversationView, Panel, useAssistant } from "web-shared";
import { assistantCopy } from "./copy";

export function AssistantPage() {
  const { startOver, turns, busy } = useAssistant();
  return (
    <Panel className="mx-auto flex h-[calc(100dvh-var(--notice)-3rem)] max-w-3xl flex-col max-lg:h-[calc(100dvh-var(--notice)-9.5rem)]">
      <div className="flex items-center gap-3 border-b px-4 py-3">
        <AiBadge active={busy} />
        <div className="min-w-0 flex-1 leading-tight">
          <h1 className="text-base">{assistantCopy.name}</h1>
          <p className="truncate text-[13px] text-muted-foreground">{assistantCopy.tagline}</p>
        </div>
        <Button variant="outline" size="sm" disabled={turns.length === 0} onClick={startOver}>
          <SquarePen /> 新对话
        </Button>
      </div>
      <ConversationView copy={assistantCopy} />
    </Panel>
  );
}

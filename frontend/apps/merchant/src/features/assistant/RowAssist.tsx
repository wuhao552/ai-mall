import { ArrowUp } from "lucide-react";
import { useState } from "react";
import { AskButton, AskChips, Button, InlineAnswer, useAssistant, type Suggestion } from "web-shared";

export function AssistButton({
  open,
  onClick,
  subject,
}: {
  open: boolean;
  onClick: () => void;
  subject: string;
}) {
  return (
    <AskButton aria-expanded={open} aria-label={`让 AI 为${subject}拟方案`} onClick={onClick}>
      拟方案
    </AskButton>
  );
}

/** 行内拟方案：点常用要求，或直接写自己的要求。结果就地显示。 */
export function RowAssist({
  surface,
  subject,
  suggestions,
  placeholder,
}: {
  surface: string;
  /** 写进问题里的对象名，用户在对话中也能看到。 */
  subject: string;
  suggestions: Suggestion[];
  placeholder: string;
}) {
  const { ask, busy } = useAssistant();
  const [draft, setDraft] = useState("");
  return (
    <div className="space-y-3 rounded-lg bg-ground p-3">
      <div className="flex flex-wrap items-center gap-2">
        <AskChips surface={surface} suggestions={suggestions} />
        <form
          className="flex h-9 min-w-52 flex-1 items-center gap-1 rounded-full border border-input bg-background pr-1 pl-3.5 focus-within:border-ai sm:max-w-72"
          onSubmit={(event) => {
            event.preventDefault();
            if (draft.trim() && ask(`${subject}：${draft.trim()}`, surface)) setDraft("");
          }}
        >
          <input
            value={draft}
            maxLength={200}
            aria-label={`对${subject}的其他要求`}
            placeholder={placeholder}
            onChange={(event) => setDraft(event.target.value)}
            className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
          />
          <Button
            type="submit"
            size="icon-xs"
            className="size-7 rounded-full"
            aria-label="发送要求"
            disabled={busy || !draft.trim()}
          >
            <ArrowUp />
          </Button>
        </form>
      </div>
      <InlineAnswer surface={surface} />
    </div>
  );
}

import { cn } from "../lib/utils";
import { useAssistant } from "./AssistantProvider";

export interface Suggestion {
  label: string;
  /** 实际发送的内容，默认与 label 相同。 */
  question?: string;
}

/** 可以直接点的问题。 */
export function AskChips({
  suggestions,
  surface,
  className,
  onAsked,
}: {
  suggestions: Suggestion[];
  surface?: string;
  className?: string;
  onAsked?: () => void;
}) {
  const { ask, busy } = useAssistant();
  return (
    <div className={cn("flex flex-wrap gap-2", className)}>
      {suggestions.map((item) => (
        <button
          key={item.label}
          type="button"
          disabled={busy}
          onClick={() => {
            if (ask(item.question ?? item.label, surface)) onAsked?.();
          }}
          className="min-h-9 rounded-full border border-input bg-background px-3.5 py-1.5 text-left text-sm font-medium transition-colors hover:border-ai hover:bg-ai-soft hover:text-ai disabled:cursor-not-allowed disabled:opacity-50"
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

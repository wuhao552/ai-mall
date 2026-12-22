import { Check, Loader2, RotateCcw, X } from "lucide-react";
import { RichText } from "../components/shared/RichText";
import { Button } from "../components/ui/button";
import { toolLabel } from "../lib/labels";
import { BlockView } from "./BlockView";
import type { ToolStep, Turn } from "./turns";

/** 助手查了什么。让回答有据可查，也说明等待时在做什么。 */
function Steps({ tools }: { tools: ToolStep[] }) {
  const steps = tools.flatMap((tool) => {
    const label = toolLabel(tool.toolName);
    return label ? [{ ...tool, label }] : [];
  });
  if (steps.length === 0) return null;
  return (
    <ul
      aria-label="助手的查询步骤"
      className="flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-muted-foreground"
    >
      {steps.map((step, index) => (
        <li key={index} className="flex items-center gap-1">
          {step.phase === "started" && <Loader2 aria-hidden className="size-3.5 animate-spin" />}
          {step.phase === "completed" && <Check aria-hidden className="size-3.5 text-ai" />}
          {step.phase === "failed" && <X aria-hidden className="size-3.5 text-destructive" />}
          {step.label}
          {step.phase === "failed" && "（未成功）"}
        </li>
      ))}
    </ul>
  );
}

export function Answer({ turn, onRetry }: { turn: Turn; onRetry: (id: string) => void }) {
  const waiting = turn.status === "streaming" && turn.parts.length === 0;
  const last = turn.parts.at(-1);
  const writing = turn.status === "streaming" && last?.type === "text";
  return (
    <div className="space-y-3">
      <Steps tools={turn.tools} />
      {waiting && (
        <div role="status" aria-label="正在准备回答" className="space-y-2">
          <div className="shimmer h-4 w-3/5 rounded-sm" />
          <div className="shimmer h-4 w-2/5 rounded-sm" />
        </div>
      )}
      {turn.parts.map((part, index) =>
        part.type === "text" ? (
          <RichText key={index} text={part.text} writing={writing && part === last} />
        ) : (
          <BlockView key={index} blockType={part.blockType} payload={part.payload} />
        ),
      )}
      {turn.status === "stopped" && <p className="text-sm text-muted-foreground">已停止回答。</p>}
      {turn.error && (
        <div role="alert" className="flex flex-wrap items-center gap-3 text-sm text-destructive">
          <span>{turn.error.message}</span>
          {turn.error.retryable && (
            <Button variant="outline" size="sm" className="text-foreground" onClick={() => onRetry(turn.id)}>
              <RotateCcw /> 重试
            </Button>
          )}
        </div>
      )}
    </div>
  );
}

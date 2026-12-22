import { ArrowDown, ArrowRight } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { AiMark } from "../components/shared/AiMark";
import { KindIcon, type IconType } from "../components/shared/surface";
import { cn } from "../lib/utils";
import { AskChips, type Suggestion } from "./AskChips";
import { useAssistant } from "./AssistantProvider";
import { Composer } from "./Composer";
import { lastBlock, type TurnBlock } from "./BlockView";
import { Answer } from "./TurnView";

export interface Starter extends Suggestion {
  icon?: IconType;
}

export interface AssistantCopy {
  name: string;
  /** 标题下的一句说明，讲清助手能做到哪一步。 */
  tagline: string;
  intro: string;
  placeholder: string;
  suggestions: Starter[];
  /** 根据回答里的最后一个展示块给出下一步。只用已展示的事实拼问题。 */
  followUps?: (block: TurnBlock) => Suggestion[];
}

/** 开场的提问卡。 */
export function Starters({
  items,
  onAsk,
  className,
}: {
  items: Starter[];
  onAsk?: (question: string) => void;
  className?: string;
}) {
  const { ask, busy } = useAssistant();
  return (
    <ul className={cn("grid gap-2.5", className)}>
      {items.map((item) => (
        <li key={item.label}>
          <button
            type="button"
            disabled={busy}
            onClick={() => (onAsk ?? ask)(item.question ?? item.label)}
            className="group flex h-full w-full items-center gap-3 rounded-lg border bg-background px-3.5 py-3 text-left shadow-card transition-colors hover:border-ai disabled:cursor-not-allowed disabled:opacity-50"
          >
            <KindIcon icon={item.icon ?? AiMark} tone="ai" className="size-8" />
            <span className="min-w-0 flex-1 leading-snug">{item.label}</span>
            <ArrowRight
              aria-hidden
              className="size-4 shrink-0 text-muted-foreground/60 transition-colors group-hover:text-ai"
            />
          </button>
        </li>
      ))}
    </ul>
  );
}

export function Conversation({ copy, className }: { copy: AssistantCopy; className?: string }) {
  const { turns, historyStatus, retry } = useAssistant();
  const scroller = useRef<HTMLDivElement>(null);
  const follow = useRef(true);
  const [away, setAway] = useState(false);

  // 停留在底部时跟随新内容；用户向上翻看时不打扰。
  useEffect(() => {
    const element = scroller.current;
    if (element && follow.current) element.scrollTop = element.scrollHeight;
  }, [turns]);

  const latest = turns.at(-1);
  const block = latest?.status === "done" ? lastBlock(latest.parts) : null;
  const followUps = block ? (copy.followUps?.(block) ?? []) : [];

  return (
    <div className={cn("flex min-h-0 flex-1 flex-col", className)}>
      <div className="relative flex min-h-0 flex-1 flex-col">
        <div
          ref={scroller}
          role="log"
          aria-label="对话内容"
          tabIndex={0}
          onScroll={(event) => {
            const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
            follow.current = scrollHeight - scrollTop - clientHeight < 48;
            setAway(!follow.current);
          }}
          className="relative min-h-0 flex-1 overflow-y-auto overscroll-contain [scrollbar-width:thin] px-4 py-5 -outline-offset-2"
        >
          {turns.length === 0 ? (
            historyStatus === "loading" ? (
              <p className="text-muted-foreground">正在读取之前的对话…</p>
            ) : (
              <div className="space-y-4">
                <p className="max-w-prose text-base">{copy.intro}</p>
                <Starters items={copy.suggestions} />
              </div>
            )
          ) : (
            <ol className="space-y-6">
              {turns.map((turn) => (
                <li key={turn.id} className="space-y-3">
                  {turn.question && (
                    <p className="ml-auto w-fit max-w-[80%] rounded-2xl rounded-br-sm bg-foreground px-3.5 py-2 whitespace-pre-line text-background wrap-anywhere">
                      <span className="sr-only">你：</span>
                      {turn.question}
                    </p>
                  )}
                  <Answer turn={turn} onRetry={retry} />
                </li>
              ))}
            </ol>
          )}
          {followUps.length > 0 && <AskChips suggestions={followUps} className="mt-4" />}
        </div>
        {away && (
          <button
            type="button"
            onClick={() => {
              const element = scroller.current;
              if (element) element.scrollTop = element.scrollHeight;
            }}
            className="absolute bottom-3 left-1/2 flex -translate-x-1/2 items-center gap-1 rounded-full border bg-background px-3.5 py-1.5 text-[13px] font-medium shadow-float hover:border-ai"
          >
            <ArrowDown aria-hidden className="size-3.5" /> 回到最新
          </button>
        )}
      </div>
      <div className="px-4 pt-2 pb-4">
        <Composer placeholder={copy.placeholder} />
      </div>
    </div>
  );
}

import { Maximize2, Minimize2, SquarePen, X } from "lucide-react";
import { useState } from "react";
import { AiBadge } from "../components/shared/surface";
import { Button } from "../components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "../components/ui/sheet";
import { PANEL_DOCKED, useMediaQuery } from "../hooks/useMediaQuery";
import { cn } from "../lib/utils";
import { useAssistant } from "./AssistantProvider";
import { Conversation, type AssistantCopy } from "./Conversation";

/** 宽屏时停靠在右侧，与页面并排，也可以展开；窄屏时覆盖全屏。 */
export function AssistantPanel({ copy }: { copy: AssistantCopy }) {
  const { panelOpen, setPanelOpen, startOver, turns, busy } = useAssistant();
  const docked = useMediaQuery(PANEL_DOCKED);
  const [wide, setWide] = useState(false);
  if (!panelOpen) return null;

  const actions = (
    <div className="flex shrink-0">
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="新对话"
        title="新对话"
        disabled={turns.length === 0}
        onClick={startOver}
      >
        <SquarePen />
      </Button>
      {docked && (
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={wide ? "收窄助手" : "展开助手"}
          title={wide ? "收窄" : "展开"}
          onClick={() => setWide(!wide)}
        >
          {wide ? <Minimize2 /> : <Maximize2 />}
        </Button>
      )}
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label="关闭助手"
        title="关闭"
        onClick={() => setPanelOpen(false)}
      >
        <X />
      </Button>
    </div>
  );
  const header = "flex h-16 shrink-0 items-center gap-3 border-b pr-2 pl-4";
  const tagline = <p className="truncate text-[13px] text-muted-foreground">{copy.tagline}</p>;

  if (docked) {
    return (
      <aside
        aria-label={copy.name}
        className={cn(
          "sticky top-(--notice) flex h-[calc(100dvh-var(--notice))] shrink-0 flex-col border-l bg-background",
          wide ? "w-[min(46vw,720px)]" : "w-[380px]",
        )}
      >
        <div className={header}>
          <AiBadge active={busy} />
          <div className="min-w-0 flex-1 leading-tight">
            <h2 className="text-[15px]">{copy.name}</h2>
            {tagline}
          </div>
          {actions}
        </div>
        <Conversation copy={copy} />
      </aside>
    );
  }
  return (
    <Sheet open onOpenChange={setPanelOpen}>
      <SheetContent
        showCloseButton={false}
        className="h-dvh w-full gap-0 sm:max-w-md"
        onClick={(event) => {
          // 面板盖住了页面，点开商品或审批链接后要让出来。
          if (event.target instanceof Element && event.target.closest("a")) setPanelOpen(false);
        }}
      >
        <div className={header}>
          <AiBadge active={busy} />
          <div className="min-w-0 flex-1 leading-tight">
            <SheetTitle className="text-[15px]">{copy.name}</SheetTitle>
            {tagline}
          </div>
          {actions}
        </div>
        <SheetDescription className="sr-only">{copy.intro}</SheetDescription>
        <Conversation copy={copy} />
      </SheetContent>
    </Sheet>
  );
}

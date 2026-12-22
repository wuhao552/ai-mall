import { Search } from "lucide-react";
import { useState } from "react";
import { AiMark, Button, useAssistant } from "web-shared";
import { useAskInChat } from "../../app/useAskInChat";
import { looksLikeNeed } from "./intent";

/** 关键词直接搜索；写成一句需求时，按钮会变成交给导购，两种都可以手动切换。 */
export function SearchBox({
  initialQuery,
  onSearch,
}: {
  initialQuery: string;
  onSearch: (query: string) => void;
}) {
  const { busy } = useAssistant();
  const askInChat = useAskInChat();
  const [text, setText] = useState(initialQuery);
  const [override, setOverride] = useState<"search" | "ask" | null>(null);
  const value = text.trim();
  const mode = override ?? (looksLikeNeed(text) ? "ask" : "search");

  return (
    <form
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        if (mode === "search") onSearch(value);
        else askInChat(value);
      }}
      className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 sm:w-auto"
    >
      {value && (
        <button
          type="button"
          className="order-last py-1 text-[13px] text-muted-foreground underline underline-offset-4 hover:text-foreground sm:order-first"
          onClick={() => setOverride(mode === "ask" ? "search" : "ask")}
        >
          {mode === "ask" ? "改为按关键词搜索" : "改为让导购挑"}
        </button>
      )}
      <div className="flex h-10 w-full items-center gap-2 rounded-md border border-input bg-background pr-1 pl-3 shadow-card focus-within:border-ai sm:w-80">
        <Search aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        <input
          type="text"
          enterKeyHint="search"
          aria-label="搜索商品，或描述你的需求"
          value={text}
          maxLength={200}
          placeholder="搜索商品名"
          onChange={(event) => {
            setText(event.target.value);
            if (!event.target.value.trim()) setOverride(null);
          }}
          className="min-w-0 flex-1 bg-transparent outline-none placeholder:text-muted-foreground"
        />
        <Button
          type="submit"
          size="sm"
          variant={mode === "ask" ? "default" : "secondary"}
          disabled={mode === "ask" && (busy || !value)}
          className={mode === "ask" ? "bg-ai hover:bg-ai/90" : ""}
        >
          {mode === "ask" && <AiMark className="text-current" />}
          {mode === "ask" ? "让导购挑" : "搜索"}
        </Button>
      </div>
    </form>
  );
}

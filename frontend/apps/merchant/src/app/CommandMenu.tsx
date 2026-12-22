import { useState } from "react";
import { useNavigate } from "react-router";
import {
  AiMark,
  CommandDialog,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  useAssistant,
} from "web-shared";
import { NAV } from "./nav";
import { useProducts } from "./queries";

const QUICK_ASKS = ["今天先处理什么？", "近 7 天经营怎么样？", "哪些商品需要补货？", "拟一个新的促销方案"];

export function CommandMenu({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [search, setSearch] = useState("");
  const { ask, busy, setPanelOpen } = useAssistant();
  const products = useProducts();
  const navigate = useNavigate();
  const text = search.trim();

  const close = () => {
    onOpenChange(false);
    setSearch("");
  };
  const askAssistant = (question: string) => {
    ask(question);
    setPanelOpen(true);
    close();
  };
  const go = (path: string) => {
    void navigate(path);
    close();
  };

  return (
    <CommandDialog
      open={open}
      onOpenChange={(next) => (next ? onOpenChange(true) : close())}
      title="提问或跳转"
      description="输入问题交给助手，或选择要打开的商品和页面"
      showCloseButton={false}
      className="top-[20%] translate-y-0"
    >
      <CommandInput
        value={search}
        onValueChange={setSearch}
        placeholder="输入问题、商品或页面"
        aria-label="输入问题、商品或页面"
      />
      <CommandList className="max-h-[50dvh]">
        <CommandGroup heading="跳转">
          {NAV.map(({ to, label, icon: Icon }) => (
            <CommandItem key={to} value={label} onSelect={() => go(to)}>
              <Icon />
              {label}
            </CommandItem>
          ))}
        </CommandGroup>
        {text && products.data && (
          <CommandGroup heading="商品">
            {products.data.items.map((product) => (
              <CommandItem
                key={product.id}
                value={product.title}
                onSelect={() => go(`/catalog?q=${encodeURIComponent(product.title)}`)}
              >
                <span className="truncate">{product.title}</span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
        <CommandGroup heading="问助手">
          {text ? (
            <CommandItem value={`问助手 ${text}`} disabled={busy} onSelect={() => askAssistant(text)}>
              <AiMark />
              <span className="truncate text-ai">{text}</span>
            </CommandItem>
          ) : (
            QUICK_ASKS.map((question) => (
              <CommandItem
                key={question}
                value={question}
                disabled={busy}
                onSelect={() => askAssistant(question)}
              >
                <AiMark />
                {question}
              </CommandItem>
            ))
          )}
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}

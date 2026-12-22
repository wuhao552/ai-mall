import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import { AiMark, AssistantPanel, cn, DemoNotice, StoreMark, useAssistant } from "web-shared";
import { assistantCopy } from "../features/assistant/copy";
import { isLow } from "../features/inventory/InventoryPage";
import { CommandMenu } from "./CommandMenu";
import { NAV } from "./nav";
import { useChanges, useInventory } from "./queries";

function Navigation({ className }: { className: string }) {
  const pending = useChanges("PENDING").data?.items.length ?? 0;
  const low = useInventory().data?.items.filter(isLow).length ?? 0;
  const counts: Record<string, { count: number; label: string; tone: string }> = {
    "/approvals": { count: pending, label: `${pending} 条待审批`, tone: "bg-violet-soft text-violet" },
    "/inventory": { count: low, label: `${low} 个低库存规格`, tone: "bg-warn-soft text-warn" },
  };
  return (
    <nav aria-label="主导航" className={className}>
      {NAV.map(({ to, label, icon: Icon }) => {
        const badge = counts[to];
        return (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn(
                "flex min-h-9 shrink-0 items-center gap-2.5 rounded-md px-2.5 text-sm whitespace-nowrap -outline-offset-2 transition-colors",
                isActive ? "bg-muted font-semibold" : "text-muted-foreground hover:bg-ground",
              )
            }
          >
            <Icon aria-hidden className="size-4.5 shrink-0 max-lg:hidden" />
            <span className="flex-1">{label}</span>
            {badge && badge.count > 0 && (
              <span
                className={cn("rounded-full px-1.5 text-xs font-semibold tabular-nums", badge.tone)}
                aria-label={badge.label}
              >
                {badge.count}
              </span>
            )}
          </NavLink>
        );
      })}
    </nav>
  );
}

function AssistantToggle({ className }: { className?: string }) {
  const { panelOpen, setPanelOpen, busy } = useAssistant();
  return (
    <button
      type="button"
      aria-expanded={panelOpen}
      onClick={() => setPanelOpen(!panelOpen)}
      className={cn(
        "flex min-h-9 items-center gap-2.5 rounded-md px-2.5 text-left text-sm font-semibold transition-colors",
        panelOpen ? "bg-ai-soft text-ai" : "hover:bg-ground",
        className,
      )}
    >
      <AiMark active={busy} className="size-4.5" />
      <span className="flex-1">助手</span>
      {busy && <span className="size-2 animate-pulse rounded-full bg-ai" aria-label="正在回答" />}
    </button>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  const [commandOpen, setCommandOpen] = useState(false);
  const section = pathname.split("/")[1];
  const chatting = section === "assistant";

  useEffect(() => {
    // 新版浏览器的 scrollTo 返回 Promise，不能作为 effect 的返回值。
    void window.scrollTo(0, 0);
  }, [section]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const command = (
    <button
      type="button"
      onClick={() => setCommandOpen(true)}
      className="flex h-9 w-full min-w-0 items-center gap-2 rounded-md border border-input bg-background px-2.5 text-left text-[13px] text-muted-foreground transition-colors hover:border-foreground"
    >
      <Search aria-hidden className="size-4 shrink-0" />
      <span className="truncate">提问或跳转</span>
      <kbd className="ml-auto hidden font-sans text-xs lg:block">Ctrl K</kbd>
    </button>
  );

  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:bg-background focus:p-2"
      >
        跳到主要内容
      </a>
      <DemoNotice />
      <div className="flex">
        <aside className="sticky top-(--notice) hidden h-[calc(100dvh-var(--notice))] w-[212px] shrink-0 flex-col gap-4 border-r bg-background px-3 py-4 lg:flex">
          <Link to="/" className="flex items-center gap-2.5 px-1">
            <StoreMark className="size-9" />
            <span className="min-w-0 leading-tight">
              <span className="block truncate font-semibold">拾光优选</span>
              <span className="block text-[13px] text-muted-foreground">商家工作台</span>
            </span>
          </Link>
          {command}
          <Navigation className="flex flex-col gap-0.5" />
          {!chatting && <AssistantToggle className="border-t-0" />}
        </aside>
        <div className="flex min-h-[calc(100dvh-var(--notice))] min-w-0 flex-1 flex-col">
          <header className="sticky top-(--notice) z-30 border-b bg-background lg:hidden">
            <div className="flex h-14 items-center gap-2 px-3">
              <Link to="/" aria-label="回到今天">
                <StoreMark />
              </Link>
              {command}
              {!chatting && <AssistantToggle className="shrink-0" />}
            </div>
            <Navigation className="no-scrollbar flex gap-1 overflow-x-auto px-2 pb-2" />
          </header>
          <main id="main" className="@container mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-7">
            <Outlet />
          </main>
        </div>
        {!chatting && <AssistantPanel copy={assistantCopy} />}
      </div>
      <CommandMenu open={commandOpen} onOpenChange={setCommandOpen} />
    </>
  );
}

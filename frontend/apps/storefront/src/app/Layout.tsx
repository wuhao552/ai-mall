import { Package, ShoppingBag, SlidersHorizontal, Store, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router";
import {
  AiMark,
  cn,
  Composer,
  DemoNotice,
  formatMoney,
  StoreMark,
  useAssistant,
  useMediaQuery,
  type IconType,
} from "web-shared";
import { CartPanel } from "../features/cart/CartPanel";
import { useCart } from "../features/cart/useCart";
import { useProduct } from "../features/product/useProduct";
import { track } from "./track";
import { useAskInChat } from "./useAskInChat";

const NAV: { to: string; label: string; icon: IconType }[] = [
  { to: "/", label: "商品", icon: Store },
  { to: "/assistant", label: "导购", icon: AiMark },
  { to: "/orders", label: "订单", icon: Package },
  { to: "/account/preferences", label: "偏好", icon: SlidersHorizontal },
];

function Header() {
  const cart = useCart();
  const { busy } = useAssistant();
  const count = cart.data?.totalQuantity ?? 0;
  return (
    <header className="sticky top-(--notice) z-30 flex h-15 items-center gap-2 border-b bg-background px-3 sm:gap-6 sm:px-5">
      <Link
        to="/"
        aria-label="拾光优选生活馆首页"
        className="flex shrink-0 items-center gap-2.5 font-semibold"
      >
        <StoreMark /> <span className="hidden tracking-tight md:inline">拾光优选生活馆</span>
      </Link>
      <nav aria-label="主导航" className="flex min-w-0 gap-0.5 sm:gap-1">
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn(
                "flex min-h-9 items-center gap-1.5 rounded-md px-2 text-sm whitespace-nowrap transition-colors sm:gap-2 sm:px-3",
                isActive ? "bg-muted font-semibold" : "text-muted-foreground hover:bg-muted/60",
              )
            }
          >
            <span className="relative">
              <Icon className="size-4.5" aria-hidden />
              {to === "/assistant" && busy && (
                <i className="absolute -top-0.5 -right-0.5 size-2 animate-pulse rounded-full bg-ai" />
              )}
            </span>
            <span className="max-[430px]:sr-only">{label}</span>
          </NavLink>
        ))}
      </nav>
      <Link
        to="/cart"
        aria-label={`购物车，${count} 件`}
        className="ml-auto flex h-9 shrink-0 items-center gap-2 rounded-full bg-foreground pr-1.5 pl-3 text-sm font-medium text-background transition-opacity hover:opacity-90"
      >
        <ShoppingBag aria-hidden className="size-4" />
        {count > 0 && cart.data && (
          <span className="hidden tabular-nums sm:inline">
            {formatMoney(cart.data.totalMinor, cart.data.currency)}
          </span>
        )}
        <span
          // 数量变化时重放一次，提示购物车已更新。
          key={count}
          className="grid h-6 min-w-6 animate-in place-items-center rounded-full bg-background px-1.5 text-xs font-bold text-foreground tabular-nums zoom-in-75"
        >
          {count}
        </span>
      </Link>
    </header>
  );
}

/** 每个页面底部都能直接问。看商品时会带上这件商品，也可以去掉。 */
function AskDock({ pathname }: { pathname: string }) {
  const askInChat = useAskInChat();
  const productId = /^\/products\/([^/]+)/.exec(pathname)?.[1];
  const product = useProduct(productId).data;
  const [detached, setDetached] = useState<string | null>(null);
  const subject = product && detached !== product.id ? product.title : null;
  return (
    <div className="pointer-events-none sticky bottom-0 z-20 mt-auto bg-linear-to-t from-ground from-60% to-transparent px-4 pt-8 pb-4 sm:px-6">
      <div className="pointer-events-auto mx-auto max-w-3xl">
        {subject && product && (
          <p className="mb-2 flex w-fit max-w-full items-center gap-1.5 rounded-full border border-ai/30 bg-ai-soft py-1 pr-1 pl-3 text-[13px] text-ai">
            <span className="truncate">正在问：{subject}</span>
            <button
              type="button"
              aria-label="不针对这件商品提问"
              className="grid size-6 shrink-0 place-items-center rounded-full hover:bg-ai/15"
              onClick={() => setDetached(product.id)}
            >
              <X className="size-3.5" />
            </button>
          </p>
        )}
        <Composer
          placeholder={subject ? "想了解这件商品的什么？" : "说说想买什么、给谁用、大概预算"}
          onSend={(text) => askInChat(subject ? `关于「${subject}」：${text}` : text)}
        />
      </div>
    </div>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  const roomy = useMediaQuery("(min-width: 1280px)");
  const chatting = pathname === "/assistant";
  const paying = pathname === "/cart" || pathname === "/checkout";
  useEffect(() => {
    // 新版浏览器的 scrollTo 返回 Promise，不能作为 effect 的返回值。
    void window.scrollTo(0, 0);
    if (pathname === "/assistant") track({ eventType: "assistant_opened" });
  }, [pathname]);
  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:bg-background focus:p-2"
      >
        跳到主要内容
      </a>
      <DemoNotice />
      <Header />
      <div className="flex">
        <div className="flex min-h-[calc(100dvh-var(--notice)-3.75rem)] min-w-0 flex-1 flex-col">
          <main
            id="main"
            className={cn("mx-auto w-full", chatting ? "max-w-3xl" : "max-w-5xl px-4 py-6 sm:px-6 sm:py-8")}
          >
            <Outlet />
          </main>
          {!chatting && pathname !== "/checkout" && <AskDock pathname={pathname} />}
        </div>
        {roomy && !paying && <CartPanel />}
      </div>
    </>
  );
}

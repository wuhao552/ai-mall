import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import {
  AiMark,
  api,
  Button,
  cn,
  EmptyState,
  ErrorState,
  Skeleton,
  useAssistant,
  type Page,
  type ProductSummary,
} from "web-shared";
import { track } from "../../app/track";
import { useAskInChat } from "../../app/useAskInChat";
import { Reminders } from "../proactive/Reminders";
import { ProductTile } from "./ProductTile";
import { SearchBox } from "./SearchBox";
import { RecentOrder, Welcome } from "./Welcome";

const MAX_COMPARE = 3;

export function HomePage() {
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const category = params.get("category") ?? "";
  const { busy } = useAssistant();
  const askInChat = useAskInChat();
  const [selected, setSelected] = useState<ProductSummary[]>([]);

  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: ({ signal }) => api<string[]>("/catalog/categories", { signal }),
    staleTime: 300_000,
  });
  const products = useInfiniteQuery({
    queryKey: ["products", query, category],
    queryFn: ({ pageParam, signal }) =>
      api<Page<ProductSummary>>("/catalog/products", {
        query: { q: query, category, cursor: pageParam, limit: 12 },
        signal,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.nextCursor,
  });
  const items = products.data?.pages.flatMap((page) => page.items) ?? [];
  const { fetchNextPage, hasNextPage, isFetchingNextPage, isFetchNextPageError } = products;
  const loadMoreRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = loadMoreRef.current;
    if (
      !node ||
      !hasNextPage ||
      isFetchingNextPage ||
      isFetchNextPageError ||
      typeof IntersectionObserver === "undefined"
    ) {
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) void fetchNextPage();
      },
      { rootMargin: "200px 0px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [fetchNextPage, hasNextPage, isFetchingNextPage, isFetchNextPageError]);

  const update = (next: { q?: string; category?: string }) => {
    const merged = { q: query, category, ...next };
    setParams(Object.fromEntries(Object.entries(merged).filter(([, value]) => value)));
  };

  return (
    <div className="space-y-6">
      {!query && (
        <>
          <Welcome />
          <Reminders />
          <RecentOrder />
        </>
      )}

      <section aria-label="商品" className="@container space-y-4 pt-2">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-xl tracking-tight">在售商品</h2>
          <SearchBox
            key={query}
            initialQuery={query}
            onSearch={(q) => {
              if (q) track({ eventType: "search_performed", properties: { query: q } });
              update({ q, category: "" });
            }}
          />
        </div>
        <div
          className="no-scrollbar -mx-1 flex gap-2 overflow-x-auto px-1 py-1 text-sm"
          role="group"
          aria-label="按分类筛选"
        >
          {["", ...(categories.data ?? [])].map((item) => (
            <button
              key={item || "all"}
              type="button"
              aria-pressed={category === item}
              className={cn(
                "min-h-9 rounded-full border px-3.5 whitespace-nowrap transition-colors",
                category === item
                  ? "border-foreground bg-foreground font-medium text-background"
                  : "bg-background text-muted-foreground hover:border-foreground hover:text-foreground",
              )}
              onClick={() => {
                if (item) track({ eventType: "category_viewed", properties: { category: item } });
                update({ category: item });
              }}
            >
              {item || "全部"}
            </button>
          ))}
        </div>

        {query && products.isSuccess && (
          <p className="text-muted-foreground" role="status">
            “{query}”的搜索结果
            <Button variant="link" size="sm" onClick={() => update({ q: "" })}>
              清除
            </Button>
          </p>
        )}
        {products.isPending && (
          <div className="grid grid-cols-2 gap-3 @2xl:grid-cols-3 @4xl:grid-cols-4" aria-label="正在读取商品">
            {Array.from({ length: 6 }, (_, index) => (
              <Skeleton key={index} className="aspect-4/5" />
            ))}
          </div>
        )}
        {products.isError && (
          <ErrorState
            title="商品没有加载出来"
            error={products.error}
            onRetry={() => void products.refetch()}
          />
        )}
        {products.isSuccess && items.length === 0 && (
          <EmptyState
            title="没有找到在售商品"
            action={
              query ? (
                <Button
                  className="bg-ai hover:bg-ai/90"
                  disabled={busy}
                  onClick={() => askInChat(`我想找${query}，店里有合适的吗？`)}
                >
                  <AiMark className="text-current" /> 让导购找相近的
                </Button>
              ) : (
                <Button variant="outline" onClick={() => update({ category: "" })}>
                  查看全部商品
                </Button>
              )
            }
          >
            换个关键词试试，或者描述一下用途。
          </EmptyState>
        )}
        <ul className="grid grid-cols-2 gap-3 @2xl:grid-cols-3 @4xl:grid-cols-4">
          {items.map((product) => (
            <ProductTile
              key={product.id}
              product={product}
              selected={selected.some((item) => item.id === product.id)}
              selectable={selected.length < MAX_COMPARE}
              onSelect={(on) =>
                setSelected((current) =>
                  on ? [...current, product] : current.filter((item) => item.id !== product.id),
                )
              }
            />
          ))}
        </ul>
        {hasNextPage && (
          <>
            <div ref={loadMoreRef} aria-hidden="true" />
            <Button variant="outline" disabled={isFetchingNextPage} onClick={() => void fetchNextPage()}>
              {isFetchingNextPage ? "正在加载更多" : "加载更多"}
            </Button>
          </>
        )}
      </section>

      {selected.length > 0 && (
        <div
          role="region"
          aria-label="商品对比"
          className="sticky bottom-24 z-30 mx-auto flex w-full max-w-md items-center gap-3 rounded-lg bg-foreground py-2 pr-2 pl-4 text-background shadow-lg"
        >
          <span className="mr-auto text-sm" role="status">
            {selected.length < 2 ? "再选一件就能对比" : `已选 ${selected.length} 件`}
          </span>
          <Button
            variant="ghost"
            size="sm"
            className="hover:bg-background/15 hover:text-background"
            onClick={() => setSelected([])}
          >
            清空
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={selected.length < 2 || busy}
            onClick={() => {
              askInChat(`帮我对比${selected.map((item) => `「${item.title}」`).join("和")}`);
            }}
          >
            <AiMark /> 让导购对比
          </Button>
        </div>
      )}
    </div>
  );
}

import { useState } from "react";
import { useSearchParams } from "react-router";
import {
  attributeLabel,
  attributeValue,
  EmptyState,
  ErrorState,
  formatMoney,
  Input,
  MediaImage,
  PageHeader,
  Panel,
  Pill,
  Skeleton,
  type MerchantProduct,
} from "web-shared";
import { useProducts } from "../../app/queries";
import { PRODUCT_STATUS } from "../approvals/describe";
import { AssistButton, RowAssist } from "../assistant/RowAssist";

function ProductRow({ product }: { product: MerchantProduct }) {
  const [open, setOpen] = useState(false);
  const image = product.images[0];
  const subject = `「${product.title}」`;
  return (
    <li>
      <Panel className="p-4 sm:p-5">
        <div className="flex gap-4">
          <MediaImage src={image?.url} alt="" className="size-16 shrink-0 rounded-lg sm:size-24" />
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
              <h2 className="text-base">{product.title}</h2>
              <AssistButton open={open} subject={product.title} onClick={() => setOpen(!open)} />
            </div>
            <p className="max-w-prose text-muted-foreground">{product.description}</p>
            <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
              <Pill tone={product.status === "ACTIVE" ? "ok" : "muted"} dot>
                {PRODUCT_STATUS[product.status]}
              </Pill>
              <span>{product.category}</span>
              {Object.entries(product.attributes)
                .filter(([key]) => key !== "brand")
                .slice(0, 3)
                .map(([key, value]) => (
                  <span key={key} className="max-sm:hidden">
                    {attributeLabel(key)}：{attributeValue(value)}
                  </span>
                ))}
            </p>
            <ul className="pt-1 text-sm">
              {product.variants.map((variant) => (
                <li key={variant.id} className="flex flex-wrap gap-x-4">
                  <span className="min-w-28">{variant.title}</span>
                  <span className="font-semibold tabular-nums">
                    {formatMoney(variant.priceMinor, variant.currency)}
                  </span>
                  <span className="text-muted-foreground tabular-nums">库存 {variant.availableQty}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
        {open && (
          <div className="mt-3">
            <RowAssist
              surface={`product:${product.id}`}
              subject={subject}
              placeholder="例如：调价到 249 元"
              suggestions={[
                { label: "优化商品描述", question: `优化${subject}的商品描述` },
                { label: "拟调价方案", question: `给${subject}拟一个调价方案` },
                { label: "近期卖得怎么样？", question: `${subject}近期卖得怎么样？` },
              ]}
            />
          </div>
        )}
      </Panel>
    </li>
  );
}

export function CatalogPage() {
  const products = useProducts();
  const [params, setParams] = useSearchParams();
  const query = params.get("q") ?? "";
  const needle = query.trim().toLowerCase();
  const items = (products.data?.items ?? []).filter((product) =>
    `${product.title}${product.category}`.toLowerCase().includes(needle),
  );
  return (
    <>
      <PageHeader
        title="商品"
        description="修改标题、描述或价格时让助手拟方案，批准后生效。"
        actions={
          <Input
            type="search"
            aria-label="筛选商品"
            placeholder="按名称或分类筛选"
            className="w-64 max-w-full bg-background"
            value={query}
            onChange={(event) =>
              setParams(event.target.value ? { q: event.target.value } : {}, { replace: true })
            }
          />
        }
      />
      {products.isPending && <Skeleton className="h-96" aria-label="正在读取商品" />}
      {products.isError && (
        <ErrorState title="商品没有加载出来" error={products.error} onRetry={() => void products.refetch()} />
      )}
      {products.isSuccess && items.length === 0 && (
        <EmptyState title={query ? `没有匹配“${query}”的商品` : "还没有商品"} />
      )}
      <ul className="space-y-3">
        {items.map((product) => (
          <ProductRow key={product.id} product={product} />
        ))}
      </ul>
      {products.data?.nextCursor && (
        <p className="mt-4 text-sm text-muted-foreground">只显示前 100 件商品。</p>
      )}
    </>
  );
}

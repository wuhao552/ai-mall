import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import {
  AiBadge,
  ApiError,
  AskChips,
  attributeLabel,
  attributeValue,
  Button,
  cn,
  EmptyState,
  ErrorState,
  formatMoney,
  InlineAnswer,
  MediaImage,
  Panel,
  Skeleton,
  type ProductDetail,
} from "web-shared";
import { track } from "../../app/track";
import { useCartActions } from "../cart/useCart";
import { useProduct } from "./useProduct";

function Detail({ product }: { product: ProductDetail }) {
  const { add } = useCartActions();
  const [variantId, setVariantId] = useState(
    () => (product.variants.find((item) => item.available) ?? product.variants[0])?.id,
  );
  const variant = product.variants.find((item) => item.id === variantId);
  const image = product.images[0];
  const surface = `product:${product.id}`;
  const about = `关于「${product.title}」：`;

  return (
    <article className="grid items-start gap-6 md:grid-cols-2 lg:gap-8">
      <MediaImage
        eager
        src={image?.url}
        alt={image?.alt ?? product.title}
        className="aspect-4/3 w-full rounded-2xl border shadow-card md:sticky md:top-28"
      />
      <div className="space-y-4">
        <Panel className="space-y-5 p-5">
          <div className="space-y-2">
            <p className="text-[13px] text-muted-foreground">{product.category}</p>
            <h1 className="text-2xl tracking-tight">{product.title}</h1>
            <p className="text-muted-foreground">{product.description}</p>
            {variant && (
              <p className="pt-1 text-3xl font-semibold tracking-tight tabular-nums">
                {formatMoney(variant.priceMinor, variant.currency)}
              </p>
            )}
          </div>

          {product.variants.length > 1 && (
            <fieldset>
              <legend className="mb-2 text-sm text-muted-foreground">款式</legend>
              <div className="flex flex-wrap gap-2">
                {product.variants.map((item) => (
                  <label
                    key={item.id}
                    className={cn(
                      "cursor-pointer rounded-md border px-4 py-2 has-focus-visible:outline-2 has-focus-visible:outline-offset-2",
                      item.id === variantId
                        ? "border-foreground bg-muted font-medium"
                        : "text-muted-foreground",
                    )}
                  >
                    <input
                      type="radio"
                      name="variant"
                      className="sr-only"
                      checked={item.id === variantId}
                      onChange={() => setVariantId(item.id)}
                    />
                    {item.title}
                    {!item.available && "（无货）"}
                  </label>
                ))}
              </div>
            </fieldset>
          )}

          <Button
            size="lg"
            className="w-full"
            disabled={!variant?.available || add.isPending}
            onClick={() =>
              variant && add.mutate({ productId: product.id, variantId: variant.id, quantity: 1 })
            }
          >
            {variant?.available ? "加入购物车" : "暂时无货"}
          </Button>
        </Panel>

        <Panel title="拿不准？问导购" icon={<AiBadge className="size-7" />}>
          <div className="space-y-4 px-4 pt-1 pb-5 sm:px-5">
            <AskChips
              surface={surface}
              suggestions={[
                { label: "适合什么人用？", question: `${about}适合什么人用？` },
                { label: "规格上要注意什么？", question: `${about}规格上要注意什么？` },
                { label: "和同类比怎么选？", question: `${about}和同类比怎么选？` },
                { label: "不合适能退吗？", question: `${about}不合适能退吗？` },
              ]}
            />
            <InlineAnswer surface={surface} />
          </div>
        </Panel>

        <Panel title="规格">
          <dl className="px-4 pb-4 sm:px-5">
            {Object.entries(product.attributes).map(([key, value]) => (
              <div key={key} className="flex gap-4 border-b py-2 last:border-0">
                <dt className="w-28 shrink-0 text-muted-foreground">{attributeLabel(key)}</dt>
                <dd>{attributeValue(value)}</dd>
              </div>
            ))}
          </dl>
        </Panel>
      </div>
    </article>
  );
}

export function ProductPage() {
  const { productId = "" } = useParams();
  const product = useProduct(productId);
  const loadedId = product.data?.id;
  useEffect(() => {
    if (loadedId) track({ eventType: "product_viewed", productId: loadedId });
  }, [loadedId]);

  if (product.isPending) return <Skeleton className="h-96" aria-label="正在读取商品" />;
  if (product.isError) {
    if (product.error instanceof ApiError && product.error.code === "NOT_FOUND")
      return (
        <EmptyState
          title="这件商品目前买不到"
          action={
            <Button asChild>
              <Link to="/">看看其他商品</Link>
            </Button>
          }
        >
          它可能已经下架或售完。
        </EmptyState>
      );
    return (
      <ErrorState title="商品没有加载出来" error={product.error} onRetry={() => void product.refetch()} />
    );
  }
  return <Detail key={product.data.id} product={product.data} />;
}

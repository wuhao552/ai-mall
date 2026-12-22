import { Link } from "react-router";
import {
  AiMark,
  Checkbox,
  cn,
  formatPriceRange,
  MediaImage,
  useAssistant,
  type ProductSummary,
} from "web-shared";
import { useAskInChat } from "../../app/useAskInChat";

export function ProductTile({
  product,
  selected,
  selectable,
  onSelect,
}: {
  product: ProductSummary;
  selected: boolean;
  selectable: boolean;
  onSelect: (selected: boolean) => void;
}) {
  const askInChat = useAskInChat();
  const { busy } = useAssistant();
  const image = product.images[0];
  return (
    <li
      className={cn(
        "relative flex flex-col overflow-hidden rounded-xl border bg-background shadow-card transition-shadow hover:shadow-float",
        selected && "border-ai ring-1 ring-ai",
      )}
    >
      <Link to={`/products/${product.id}`} className="group flex flex-1 flex-col -outline-offset-2">
        <MediaImage src={image?.url} alt={image?.alt ?? product.title} className="aspect-4/3 w-full" />
        <span className="flex flex-col gap-0.5 px-3 pt-3">
          <span className="text-xs text-muted-foreground">{product.category}</span>
          <span className="line-clamp-2 text-sm leading-snug font-medium group-hover:underline group-hover:underline-offset-2">
            {product.title}
          </span>
        </span>
      </Link>
      <button
        type="button"
        disabled={busy}
        title="问导购"
        aria-label={`问导购：${product.title}`}
        onClick={() => askInChat(`介绍一下「${product.title}」`)}
        className="absolute top-2 right-2 grid size-9 place-items-center rounded-full bg-background shadow-float transition-colors hover:bg-ai-soft disabled:opacity-60"
      >
        <AiMark />
      </button>
      <div className="flex items-center justify-between gap-2 px-3 pt-1.5 pb-2.5">
        <span className="font-semibold tabular-nums">
          {formatPriceRange(product.minPriceMinor, product.maxPriceMinor, product.currency)}
        </span>
        <label
          className={cn(
            "flex cursor-pointer items-center gap-1.5 py-1 text-[13px] text-muted-foreground",
            !selectable && !selected && "cursor-not-allowed opacity-50",
          )}
        >
          <Checkbox
            checked={selected}
            disabled={!selectable && !selected}
            aria-label={`对比${product.title}`}
            className="data-[state=checked]:border-ai data-[state=checked]:bg-ai"
            onCheckedChange={(value) => onSelect(value === true)}
          />
          对比
        </label>
      </div>
    </li>
  );
}

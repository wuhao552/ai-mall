import { Eye, PackageCheck, ShoppingBag, TrendingDown, X } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import {
  Button,
  formatRelative,
  KindIcon,
  toInternalPath,
  useProactiveActions,
  type IconType,
  type ProactiveAction,
} from "web-shared";

const REASONS: Record<string, string> = {
  PRICE_DROP: "你最近看过或加购过这件商品，它的价格刚刚下调。",
  BACK_IN_STOCK: "你最近看过的商品恢复了库存。",
  ABANDONED_CART: "购物车里还有没结算的商品。",
  BROWSE_FOLLOW_UP: "你最近看过这件商品。",
};

const ICONS: Record<string, IconType> = {
  PRICE_DROP: TrendingDown,
  BACK_IN_STOCK: PackageCheck,
  ABANDONED_CART: ShoppingBag,
};

function Reminder({
  action,
  onOpen,
  onDismiss,
}: {
  action: ProactiveAction;
  onOpen: (path: string) => void;
  onDismiss: () => void;
}) {
  const [explained, setExplained] = useState(false);
  const path = toInternalPath(action.deepLink);
  return (
    <li className="rounded-2xl border border-ai/25 bg-ai-soft/70 p-4">
      <div className="flex items-start gap-3">
        <KindIcon icon={ICONS[action.triggerType] ?? Eye} tone="ai" className="bg-background" />
        <div className="min-w-0 flex-1">
          <p>
            <span className="font-medium">{action.title}</span>{" "}
            <span className="text-muted-foreground">{action.body}</span>
          </p>
          <div className="mt-1 flex flex-wrap gap-x-4 text-sm">
            {path && (
              <Button variant="link" size="sm" className="h-7 px-0 text-ai" onClick={() => onOpen(path)}>
                去看看
              </Button>
            )}
            <Button
              variant="link"
              size="sm"
              className="h-7 px-0 text-muted-foreground"
              aria-expanded={explained}
              onClick={() => setExplained(!explained)}
            >
              为什么提醒我
            </Button>
          </div>
          {explained && (
            <p className="mt-1 max-w-prose text-sm text-muted-foreground">
              {REASONS[action.triggerType] ?? "根据你在店里的浏览和购物车内容。"}
              {action.expiresAt && `这条提醒 ${formatRelative(action.expiresAt)}失效。`}
              <Link to="/account/preferences" className="ml-1 text-foreground underline underline-offset-2">
                关闭主动提醒
              </Link>
            </p>
          )}
        </div>
        <Button
          variant="ghost"
          size="icon-sm"
          className="-mt-0.5 text-muted-foreground"
          aria-label={`忽略提醒：${action.title}`}
          onClick={onDismiss}
        >
          <X />
        </Button>
      </div>
    </li>
  );
}

/** 主动提醒：安静地排在页面里，最多两条，不弹窗。 */
export function Reminders() {
  const { actions, ack, dismiss } = useProactiveActions();
  const navigate = useNavigate();
  if (actions.length === 0) return null;
  return (
    <section aria-label="给你的提醒">
      <ul className="space-y-3">
        {actions.slice(0, 2).map((action) => (
          <Reminder
            key={action.id}
            action={action}
            onOpen={(path) => {
              ack(action.id);
              void navigate(path);
            }}
            onDismiss={() => dismiss(action.id)}
          />
        ))}
      </ul>
    </section>
  );
}

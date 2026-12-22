import { ArrowDownRight, ArrowUpRight, type LucideIcon } from "lucide-react";
import { useId, type ComponentProps, type ComponentType, type ReactNode } from "react";
import { cn } from "../../lib/utils";
import { AiMark } from "./AiMark";

export type Tone = "ok" | "warn" | "danger" | "info" | "violet" | "ai" | "muted";
export type IconType = LucideIcon | ComponentType<{ className?: string }>;

const TONES: Record<Tone, string> = {
  ok: "bg-ok-soft text-ok",
  warn: "bg-warn-soft text-warn",
  danger: "bg-danger-soft text-destructive",
  info: "bg-info-soft text-info",
  violet: "bg-violet-soft text-violet",
  ai: "bg-ai-soft text-ai",
  muted: "bg-muted text-muted-foreground",
};

/** 状态标签；`dot` 用于会变化的状态，而不是分类。 */
export function Pill({
  tone = "muted",
  dot = false,
  className,
  children,
}: {
  tone?: Tone;
  dot?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={cn(
        "inline-flex w-fit shrink-0 items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap",
        TONES[tone],
        className,
      )}
    >
      {dot && <i aria-hidden className="size-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

/** 行首的彩色图标，说明这一行是什么事。 */
export function KindIcon({
  icon: Icon,
  tone = "muted",
  className,
}: {
  icon: IconType;
  tone?: Tone;
  className?: string;
}) {
  return (
    <span
      aria-hidden
      className={cn("grid size-9 shrink-0 place-items-center rounded-md", TONES[tone], className)}
    >
      <Icon className="size-[55%]" />
    </span>
  );
}

/** 助手的实心标记，用在面板标题这类代表助手本身的位置。 */
export function AiBadge({ active, className }: { active?: boolean; className?: string }) {
  return (
    <span aria-hidden className={cn("grid size-8 shrink-0 place-items-center rounded-md bg-ai", className)}>
      <AiMark active={active} className="size-[58%] text-white" />
    </span>
  );
}

export function StoreMark({ className }: { className?: string }) {
  return (
    <span
      aria-hidden
      className={cn("grid size-8 shrink-0 place-items-center rounded-md bg-foreground", className)}
    >
      <AiMark className="size-[62%] text-brand" />
    </span>
  );
}

export function Panel({
  title,
  detail,
  action,
  icon,
  className,
  children,
  ...props
}: Omit<ComponentProps<"section">, "title"> & {
  title?: ReactNode;
  detail?: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <section className={cn("rounded-2xl border bg-background shadow-card", className)} {...props}>
      {title && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 pt-3.5 pb-2 sm:px-5">
          {icon}
          <h2 className="text-base">{title}</h2>
          {detail && <span className="text-sm text-muted-foreground">{detail}</span>}
          {action && <div className="ml-auto flex items-center gap-2">{action}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

/** 交给助手的小按钮。行、卡片和指标旁统一用它。 */
export function AskButton({ className, children, ...props }: ComponentProps<"button">) {
  return (
    <button
      type="button"
      className={cn(
        "inline-flex min-h-8 shrink-0 items-center gap-1.5 rounded-sm border border-input bg-background px-2.5 text-[13px] font-medium whitespace-nowrap transition-colors hover:border-ai hover:bg-ai-soft hover:text-ai disabled:cursor-not-allowed disabled:opacity-50 aria-expanded:border-ai aria-expanded:bg-ai-soft aria-expanded:text-ai",
        className,
      )}
      {...props}
    >
      <AiMark className="size-3.5" />
      {children}
    </button>
  );
}

const FILLS: Record<Tone, string> = {
  ok: "bg-ok",
  warn: "bg-[#d98b12]",
  danger: "bg-destructive",
  info: "bg-info",
  violet: "bg-violet",
  ai: "bg-ai",
  muted: "bg-muted-foreground",
};

/** 0 到 1 的占比条，只作辅助，旁边必须有数字。 */
export function MiniBar({
  value,
  tone = "muted",
  className,
}: {
  value: number;
  tone?: Tone;
  className?: string;
}) {
  const width = Math.max(0, Math.min(1, Number.isFinite(value) ? value : 0)) * 100;
  return (
    <span aria-hidden className={cn("block h-1.5 overflow-hidden rounded-full bg-muted", className)}>
      <span className={cn("block h-full rounded-full", FILLS[tone])} style={{ width: `${width}%` }} />
    </span>
  );
}

/** 走势面积图，末端标出最近一段。 */
export function Sparkline({
  points,
  label,
  className,
}: {
  points: number[];
  label: string;
  className?: string;
}) {
  const gradient = useId();
  if (points.length < 2) return null;
  const [width, height, pad] = [200, 48, 5];
  const max = Math.max(...points, 1);
  const place = points.map((value, index) => [
    (index / (points.length - 1)) * (width - pad * 2) + pad,
    height - pad - (value / max) * (height - pad * 2),
  ]) as [number, number][];
  const line = `M${place.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join("L")}`;
  const [endX, endY] = place.at(-1)!;
  return (
    <div role="img" aria-label={label} className={cn("relative h-12", className)}>
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" className="size-full">
        <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stopColor="var(--foreground)" stopOpacity=".16" />
          <stop offset="1" stopColor="var(--foreground)" stopOpacity="0" />
        </linearGradient>
        <path d={`${line}L${endX},${height}L${pad},${height}Z`} fill={`url(#${gradient})`} />
        <path
          d={line}
          fill="none"
          stroke="var(--foreground)"
          strokeWidth="1.75"
          strokeLinejoin="round"
          strokeLinecap="round"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <i
        className="absolute size-2 -translate-1/2 rounded-full border-2 border-foreground bg-background"
        style={{ left: `${(endX / width) * 100}%`, top: `${(endY / height) * 100}%` }}
      />
    </div>
  );
}

/** 与上一段等长时间相比的变化。上一段为 0 时没有意义，不显示。 */
export function ChangePill({ current, previous }: { current: number; previous: number | undefined }) {
  if (!previous) return null;
  const percent = Math.round(((current - previous) / previous) * 100);
  const Arrow = percent < 0 ? ArrowDownRight : ArrowUpRight;
  return (
    <Pill tone={percent > 0 ? "ok" : percent < 0 ? "danger" : "muted"} className="gap-0.5 tabular-nums">
      {percent !== 0 && <Arrow aria-hidden className="size-3" />}
      <span className="sr-only">{percent < 0 ? "下降" : "上升"}</span>
      {Math.abs(percent)}%
    </Pill>
  );
}

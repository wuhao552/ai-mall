import { cn } from "../../lib/utils";

/** 助手标记：地平线上的半个太阳，取自店名“拾光”。只出现在 AI 内容旁。 */
export function AiMark({ active = false, className }: { active?: boolean; className?: string }) {
  return (
    <svg viewBox="0 0 16 16" aria-hidden="true" className={cn("size-4 shrink-0 text-ai", className)}>
      <path d="M3.5 10.5a4.5 4.5 0 0 1 9 0z" fill="currentColor" className={active ? "animate-pulse" : ""} />
      <path
        d="M1 13h14M8 1.5v2M2.7 4.2l1.3 1.3M13.3 4.2 12 5.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}

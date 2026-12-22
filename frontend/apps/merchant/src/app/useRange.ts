import { useQueries } from "@tanstack/react-query";
import { api, type AnalyticsOverview } from "web-shared";
import type { Range } from "./queries";

const DAY = 86_400_000;

export function lastDays(days: number): Range {
  const to = Date.now();
  return { from: new Date(to - days * DAY).toISOString(), to: new Date(to).toISOString() };
}

/** 紧挨在前面的等长时间段，用于对比。 */
export function previousRange({ from, to }: Range): Range {
  const start = Date.parse(from);
  return { from: new Date(start - (Date.parse(to) - start)).toISOString(), to: from };
}

/** 把时间段等分；首尾相接，不重叠也不遗漏。 */
export function splitRange({ from, to }: Range, parts: number): Range[] {
  const start = Date.parse(from);
  const step = (Date.parse(to) - start) / parts;
  const edge = (index: number) => new Date(Math.round(start + step * index)).toISOString();
  return Array.from({ length: parts }, (_, index) => ({ from: edge(index), to: edge(index + 1) }));
}

/**
 * 走势。契约没有时间序列接口，这里按段读取同一个概览接口；
 * 任意一段失败就不画，避免用缺口误导人。
 */
export function useTrend(range: Range, parts: number): AnalyticsOverview["metrics"][] | null {
  return useQueries({
    queries: splitRange(range, parts).map((part) => ({
      queryKey: ["analytics", "overview", part],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        api<AnalyticsOverview>("/merchant/analytics/overview", { query: { ...part }, signal }),
      staleTime: 300_000,
    })),
    combine: (results) =>
      results.every((result) => result.isSuccess) ? results.map((result) => result.data.metrics) : null,
  });
}

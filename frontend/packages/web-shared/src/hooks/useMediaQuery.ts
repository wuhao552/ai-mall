import { useSyncExternalStore } from "react";

/** 助手面板从这个宽度起停靠在页面右侧。 */
export const PANEL_DOCKED = "(min-width: 1180px)";

export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (notify) => {
      const media = window.matchMedia(query);
      media.addEventListener("change", notify);
      return () => media.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
  );
}

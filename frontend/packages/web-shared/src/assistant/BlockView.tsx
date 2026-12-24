import { Component, createContext, useContext, type ComponentType, type ReactNode } from "react";
import type { BlockPayloads, MessagePart } from "../types/agent";

export type BlockRegistry = {
  [K in keyof BlockPayloads]?: ComponentType<{ payload: BlockPayloads[K] }>;
};

const RegistryContext = createContext<BlockRegistry>({});
export const BlockRegistryProvider = RegistryContext.Provider;

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);
const hasItems = (value: unknown) =>
  isObject(value) && Array.isArray(value.items) && value.items.every(isObject);

/** 渲染前的最小结构检查；字段级缺失由错误边界兜底。 */
const GUARDS: Record<keyof BlockPayloads, (payload: unknown) => boolean> = {
  product_cards: hasItems,
  product_comparison: (p) => hasItems(p) && Array.isArray((p as { attributes?: unknown }).attributes),
  shopping_plan: (p) =>
    isObject(p) &&
    typeof p.title === "string" &&
    typeof p.totalMinor === "number" &&
    Array.isArray(p.steps) &&
    p.steps.every((step) => isObject(step) && isObject(step.item)),
  order_summary: (p) => isObject(p) && hasItems(p.order),
  checkout_handoff: (p) => isObject(p) && typeof p.checkoutUrl === "string" && hasItems(p.cart),
  store_policy: (p) => isObject(p) && typeof p.title === "string" && typeof p.body === "string",
  cart_snapshot: (p) => isObject(p) && hasItems(p.cart),
  change_preview: (p) => isObject(p) && isObject(p.change) && Array.isArray(p.change.diff),
  analytics_summary: (p) => isObject(p) && isObject(p.metrics) && Array.isArray(p.definitions),
  inventory_summary: hasItems,
};

export type TurnBlock = {
  [K in keyof BlockPayloads]: { blockType: K; payload: BlockPayloads[K] };
}[keyof BlockPayloads];

/** 回答里最后一个结构完整的展示块。 */
export function lastBlock(parts: MessagePart[]): TurnBlock | null {
  const part = parts.findLast((item) => item.type === "ui");
  if (part?.type !== "ui" || !Object.hasOwn(GUARDS, part.blockType)) return null;
  const valid = GUARDS[part.blockType as keyof BlockPayloads](part.payload);
  return valid ? ({ blockType: part.blockType, payload: part.payload } as TurnBlock) : null;
}

function Fallback() {
  return <p className="text-sm text-muted-foreground">这部分内容暂时无法显示，请以文字说明为准。</p>;
}

class BlockBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? <Fallback /> : this.props.children;
  }
}

/** 只渲染已注册且通过结构校验的展示块；模型内容不会作为 HTML 或脚本执行。 */
export function BlockView({ blockType, payload }: { blockType: string; payload: unknown }) {
  const registry = useContext(RegistryContext);
  // 类型必须同时存在于本地组件注册表和结构守卫中，未知类型直接降级。
  if (!Object.hasOwn(registry, blockType) || !Object.hasOwn(GUARDS, blockType)) return <Fallback />;
  const key = blockType as keyof BlockPayloads;
  const Block = registry[key] as ComponentType<{ payload: unknown }> | undefined;
  // 类型合法还不够，payload 也必须满足该展示块的结构约束。
  if (!Block || !GUARDS[key](payload)) return <Fallback />;
  // 单个展示块渲染异常由错误边界兜底，不拖垮整段回答。
  return (
    <BlockBoundary>
      <Block payload={payload} />
    </BlockBoundary>
  );
}

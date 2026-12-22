import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Route, Routes } from "react-router";
import { AssistantProvider, BlockRegistryProvider } from "web-shared";
import { ApprovalsPage } from "../features/approvals/ApprovalsPage";
import { AssistantPage } from "../features/assistant/AssistantPage";
import { merchantBlocks } from "../features/assistant/blocks";
import { CatalogPage } from "../features/catalog/CatalogPage";
import { InventoryPage } from "../features/inventory/InventoryPage";
import { OverviewPage } from "../features/overview/OverviewPage";
import { PromotionsPage } from "../features/promotions/PromotionsPage";
import { Layout } from "./Layout";
import { NotFoundPage } from "./NotFoundPage";

export function App() {
  // 屏幕够宽时助手默认陪在旁边；之后由用户自己开关。
  const [roomy] = useState(() => window.matchMedia("(min-width: 1360px)").matches);
  const client = useQueryClient();
  return (
    <BlockRegistryProvider value={merchantBlocks}>
      <AssistantProvider
        channel="merchant"
        defaultPanelOpen={roomy}
        onEvent={(message) => {
          if (message.event !== "change_update") return;
          void client.invalidateQueries({ queryKey: ["changes"] });
          void client.invalidateQueries({ queryKey: ["change", message.data.change.id] });
          void client.invalidateQueries({ queryKey: ["analytics"] });
        }}
      >
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<OverviewPage />} />
            <Route path="assistant" element={<AssistantPage />} />
            <Route path="approvals/:changeId?" element={<ApprovalsPage />} />
            <Route path="catalog" element={<CatalogPage />} />
            <Route path="inventory" element={<InventoryPage />} />
            <Route path="promotions" element={<PromotionsPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </AssistantProvider>
    </BlockRegistryProvider>
  );
}

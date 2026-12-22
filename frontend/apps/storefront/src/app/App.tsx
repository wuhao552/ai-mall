import { useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { Route, Routes, useNavigate } from "react-router";
import { AssistantProvider, BlockRegistryProvider } from "web-shared";
import { PreferencesPage } from "../features/account/PreferencesPage";
import { AssistantPage } from "../features/assistant/AssistantPage";
import { shoppingBlocks } from "../features/assistant/blocks";
import { CartPage } from "../features/cart/CartPage";
import { CheckoutPage } from "../features/cart/CheckoutPage";
import { CART_KEY } from "../features/cart/useCart";
import { HomePage } from "../features/catalog/HomePage";
import { OrdersPage } from "../features/orders/OrdersPage";
import { ProductPage } from "../features/product/ProductPage";
import { Layout } from "./Layout";
import { NotFoundPage } from "./NotFoundPage";

export function App() {
  const client = useQueryClient();
  const navigate = useNavigate();
  const openConversation = useCallback(() => void navigate("/assistant"), [navigate]);
  return (
    <BlockRegistryProvider value={shoppingBlocks}>
      <AssistantProvider
        channel="shopping"
        onOpenConversation={openConversation}
        onEvent={(message) => {
          if (message.event !== "cart_update") return;
          client.setQueryData(CART_KEY, message.data.cart);
          void client.invalidateQueries({ queryKey: CART_KEY });
        }}
      >
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<HomePage />} />
            <Route path="products/:productId" element={<ProductPage />} />
            <Route path="cart" element={<CartPage />} />
            <Route path="checkout" element={<CheckoutPage />} />
            <Route path="orders" element={<OrdersPage />} />
            <Route path="assistant" element={<AssistantPage />} />
            <Route path="account/preferences" element={<PreferencesPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </AssistantProvider>
    </BlockRegistryProvider>
  );
}

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { AppProviders, configureClient, identityFor } from "web-shared";
import { App } from "./app/App";
import "./styles/index.css";

configureClient({
  apiBase: import.meta.env.VITE_API_BASE_URL || "/api",
  agentBase: import.meta.env.VITE_AGENT_BASE_URL || "/agent",
  identityHeaders: identityFor("merchant", import.meta.env.VITE_DEMO_MERCHANT_ID),
});

if (__DEMO_MODE__) {
  const { createDemoBackend } = await import("web-shared/demo");
  configureClient({ fetch: createDemoBackend({ channel: "merchant" }).fetch });
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AppProviders>
      <BrowserRouter basename="/merchant">
        <App />
      </BrowserRouter>
    </AppProviders>
  </StrictMode>,
);

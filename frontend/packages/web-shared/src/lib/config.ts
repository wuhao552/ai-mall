/** 主体请求头集中在这里：接入正式认证时只需替换 `identityHeaders`。 */

export interface ClientConfig {
  apiBase: string;
  agentBase: string;
  identityHeaders: () => Record<string, string>;
  fetch: typeof fetch;
}

let config: ClientConfig = {
  apiBase: "/api",
  agentBase: "/agent",
  identityHeaders: () => ({}),
  fetch: (...args) => globalThis.fetch(...args),
};

export function configureClient(next: Partial<ClientConfig>) {
  config = { ...config, ...next };
}

export function clientConfig(): ClientConfig {
  return config;
}

export function identityFor(role: "customer" | "merchant", id: string | undefined) {
  const header = role === "customer" ? "X-Demo-Customer-Id" : "X-Demo-Merchant-Id";
  return (): Record<string, string> => (id ? { [header]: id } : {});
}

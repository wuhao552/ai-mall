import { createAppConfig } from "../../packages/web-shared/vite.shared.ts";

export default createAppConfig({ base: "/merchant/", port: 5174, proxyMedia: true });

import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig, type ViteUserConfigFnObject } from "vitest/config";

/** 仓库根目录：两个应用都从根目录的 `.env` 读取 `VITE_*`。 */
const envDir = fileURLToPath(new URL("../../../", import.meta.url));

export function createAppConfig(options: {
  base: string;
  port: number;
  /** 商品图片只放在 storefront；其他应用在开发时从那里取，生产环境由 Nginx 同源提供。 */
  proxyMedia?: boolean;
}): ViteUserConfigFnObject {
  return defineConfig(({ mode }) => {
    const env = loadEnv(mode, envDir, "VITE_");
    const proxy = {
      "/api": { target: env.VITE_API_TARGET || "http://localhost:8080", changeOrigin: true },
      "/agent": { target: env.VITE_AGENT_TARGET || "http://localhost:8000", changeOrigin: true },
      ...(options.proxyMedia && {
        "/media": { target: env.VITE_MEDIA_TARGET || "http://localhost:5173", changeOrigin: true },
      }),
    };
    return {
      base: options.base,
      envDir,
      plugins: [react(), tailwindcss()],
      // 构建时常量：非 demo 模式下为 false，演示代码会被整体剔除。
      define: { __DEMO_MODE__: JSON.stringify(mode === "demo") },
      server: { port: options.port, strictPort: true, proxy },
      preview: { port: options.port, strictPort: true, proxy },
      test: {
        environment: "jsdom",
        globals: true,
        css: false,
        setupFiles: [fileURLToPath(new URL("./src/testing/setup.ts", import.meta.url))],
      },
    };
  });
}

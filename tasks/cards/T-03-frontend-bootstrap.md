---
id: T-03
title: React 前端工程初始化
workstream: frontend
suggested_owner: frontend-agent
owner: unassigned
status: todo
depends_on: []
integrates_with: [T-15, T-16]
---

# T-03 React 前端工程初始化

> 当前进展（2026-12-22）：`frontend/` 已按双应用工作区预留 `apps/storefront`、`apps/merchant`、`packages/web-shared` 目录及商品图片；工程配置、依赖和源码尚未生成，由本任务初始化。

## 目标

在 `frontend/` 建立可运行、可构建、可测试的 React 双应用工作区基线：pnpm workspace + Vite + TypeScript + Tailwind CSS + shadcn/ui，包含 storefront、merchant 两个独立应用和 `web-shared` 共享包，带开发代理和基础 API/SSE 客户端。

## 范围

- 使用 pnpm workspace，固定目录为 `frontend/apps/storefront/`、`frontend/apps/merchant/`、`frontend/packages/web-shared/`；三个 package 的包名、脚本和依赖版本以实际可安装结果为准并写入 README。
- 两个应用分别使用 Vite + React + TypeScript（`strict`）+ Tailwind CSS；初始化 shadcn/ui 并配置路径别名。基础 UI（至少 Button、Card、Badge）、共享样式和通用组件优先放 `web-shared`，由两个应用复用；应用级样式入口各自保留。
- 路由壳：storefront 应用的 `/`；merchant 应用的 `/merchant`（Vite base `/merchant/`、React Router basename `/merchant`），各自提供未知路径 404。只做导航/占位，不实现业务页面。
- 使用 React Router、TanStack Query；应用级 providers 和根布局由各应用提供。首版不实现登录、角色切换或跨端跳转。
- 开发代理：两个应用的开发服务器都把 `/api` → `VITE_API_TARGET`（默认 8080）、`/agent` → `VITE_AGENT_TARGET`（默认 8000）；前端通过 `VITE_API_BASE_URL=/api`、`VITE_AGENT_BASE_URL=/agent` 访问同源路径。T-03 决定并记录 Vite 如何读取根目录 `.env`（例如设置 `envDir`）或提供 `frontend/.env.example`。
- 工作区脚本：根目录至少提供 `dev`、`build`、`lint`、`test`；`pnpm dev` 同时启动 storefront（默认 `http://localhost:5173/`）和 merchant（默认 `http://localhost:5174/merchant/`）；两个应用都能独立构建为静态产物。
- 基础客户端（非业务）放在 `packages/web-shared/`：类型化 `fetch` 包装、错误结构解析、可取消的 SSE 事件解析器（处理分块、多行 `data`、心跳和流结束），并配单元测试。
- ESLint/Prettier（或仓库明确选择的等价工具）、Vitest + Testing Library；工作区根脚本覆盖两个应用和共享包；配置类型检查。
- 更新 `frontend/README.md`：工作区结构、依赖版本/锁定方式、命令、两个应用的启动 URL、代理配置、环境变量和共享包边界；如新增前端环境变量，更新 `.env.example` 并说明。
- 不改动根目录契约文档；若必须新增或调整前端环境变量，更新 `.env.example` 并说明。

## 不包含

- 商品、购物车、助手聊天、审批列表等业务功能（T-15、T-16）。
- 后端或 AI 服务实现；正式认证；真实支付页面。
- 引入 Next.js、Remix、微前端或额外状态库。

## 交付物

- `frontend/package.json`、`pnpm-workspace.yaml`、lockfile；两个应用的 Vite/TypeScript/Tailwind/ESLint/Vitest 配置、入口与壳路由；`packages/web-shared/` 的配置与导出。
- 初始化后的 shadcn/ui 基础组件、共享基础样式、API/SSE 客户端骨架及测试。
- 更新后的 `frontend/README.md`。

## 验收标准

- [ ] 按 README 安装依赖后，工作区 `pnpm lint`、`pnpm test`、`pnpm build` 均通过，两个应用都能独立构建。
- [ ] `pnpm dev` 启动后，storefront 的 `http://localhost:5173/` 和 merchant 的 `http://localhost:5174/merchant/` 能渲染对应壳页面；各应用未知路径显示 404。
- [ ] 两个应用的代理配置可由环境变量调整，默认指向 8080/8000；路径常量与 [`docs/api-and-events.md`](../../docs/api-and-events.md) 一致。
- [ ] 类型检查为严格模式；核心文件没有 `any` 规避类型；无硬编码密钥。
- [ ] `web-shared` 的 API/SSE 基础工具有单元测试，至少覆盖分块和多行 data；README 中的命令已验证。
- [ ] 仓库中没有业务 mock 数据作为生产路径的数据源；未修改参考项目。

## 依赖与协作

- 无开工依赖；T-15 以 `apps/storefront` 和 `web-shared` 为起点，T-16 以 `apps/merchant` 和 `web-shared` 为起点。
- 与 T-01/T-02 对齐错误响应、请求 ID 和路径约定；本任务不实现业务接口。
- 若使用环境变量或目录约定变更，通知 T-15/T-16 和 T-17。

## 参考

- [`docs/architecture.md`](../../docs/architecture.md)
- [`docs/conventions.md`](../../docs/conventions.md)
- [`docs/api-and-events.md`](../../docs/api-and-events.md)
- 参考项目 `examples/retail/storefront-web/`、`examples/retail/merchant-web/` 与 `examples/web-shared/` 的双应用/共享包组织（只读参考；本项目使用 Vite，不复制 Next.js 实现）

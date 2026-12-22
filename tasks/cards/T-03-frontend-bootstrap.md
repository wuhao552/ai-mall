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

## 目标

在 `frontend/` 建立可运行、可构建、可测试的 React SPA 基线：Vite + TypeScript + Tailwind CSS + shadcn/ui，带两个功能区壳、开发代理和基础 API/SSE 客户端。

## 范围

- 使用 pnpm；Vite + React + TypeScript（`strict`）；Tailwind CSS；初始化 shadcn/ui，配置路径别名并生成基础组件（至少 Button、Card、Badge）。
- React Router、TanStack Query；全局 providers 和基础布局。
- 路由壳：storefront 的 `/` 与 merchant console 的 `/merchant`，以及未知路径的 404 页。只做导航/占位，不实现业务页面。
- 开发代理：`/api` → `VITE_API_TARGET`（默认 8080），`/agent` → `VITE_AGENT_TARGET`（默认 8000）。前端通过 `VITE_API_BASE_URL=/api`、`VITE_AGENT_BASE_URL=/agent` 访问同源路径。决定并记录 Vite 如何读取根目录 `.env`（例如设置 `envDir`）或提供 `frontend/.env.example`。
- 基础客户端（非业务）：类型化 `fetch` 包装、错误结构解析、可取消的 SSE 事件解析器（处理分块、多行 `data`、心跳和流结束），各配单元测试。
- ESLint/Prettier（或仓库明确选择的等价工具）、Vitest + Testing Library；脚本至少包含 `dev`、`build`、`lint`、`test`。
- 根布局包含跳转到两个功能区的导航，不实现登录。
- 更新 `frontend/README.md`：依赖版本/锁定方式、命令、目录、代理配置和环境变量。
- 不改动根目录契约文档；若必须新增前端环境变量，更新 `.env.example` 并说明。

## 不包含

- 商品、购物车、助手聊天、审批列表等业务功能（T-15、T-16）。
- 后端或 AI 服务实现；正式认证；真实支付页面。
- 引入 Next.js、Remix、微前端或额外状态库。

## 交付物

- `frontend/package.json`、lockfile、Vite/TypeScript/Tailwind/ESLint/Vitest 配置、应用入口与壳路由。
- 初始化后的 shadcn/ui 和基础组件、API/SSE 客户端骨架及测试。
- 更新后的 `frontend/README.md`。

## 验收标准

- [ ] 按 README 安装依赖后，`pnpm lint`、`pnpm test`、`pnpm build` 均通过。
- [ ] `pnpm dev` 启动后 `/` 和 `/merchant` 能渲染对应的壳页面，未知路径显示 404。
- [ ] 代理配置可由环境变量调整，默认指向 8080/8000；路径常量与 [`docs/api-and-events.md`](../../docs/api-and-events.md) 一致。
- [ ] 类型检查为严格模式；核心文件没有 `any` 规避类型；无硬编码密钥。
- [ ] API/SSE 基础工具有单元测试，至少覆盖分块和多行 data；README 中的命令已验证。
- [ ] 仓库中没有业务 mock 数据作为生产路径的数据源；未修改参考项目。

## 依赖与协作

- 无开工依赖；T-15、T-16 以本任务产物为起点。
- 与 T-01/T-02 对齐错误响应、请求 ID 和路径约定；本任务不实现业务接口。
- 若使用环境变量或目录约定变更，通知 T-15/T-16 和 T-17。

## 参考

- [`docs/architecture.md`](../../docs/architecture.md)
- [`docs/conventions.md`](../../docs/conventions.md)
- [`docs/api-and-events.md`](../../docs/api-and-events.md)
- 参考项目 `examples/web-shared/` 的界面组织（只读参考；本项目不复制 Next.js 实现）

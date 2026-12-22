# frontend

React + TypeScript + Vite 的单页应用，采用 Tailwind CSS 与 shadcn/ui。一个应用包含两个功能区：消费者 storefront（`/`）与商家 console（`/merchant`）。

> 当前状态：目录骨架，尚未生成 `package.json`、Vite 配置或组件源码（T-03 负责初始化，T-15/T-16 实现业务界面）。演示用的 9 张商品图片已先落在 `public/media/products/`，授权与来源见该目录的 `IMAGE-CREDITS.md`。

## 目录

```text
frontend/
├── public/
│   └── media/products/            本地商品演示图片与 IMAGE-CREDITS.md
└── src/
    ├── app/                        路由、providers、布局
    ├── components/ui/              shadcn/ui 生成的基础组件
    ├── components/shared/          跨功能区共享的业务无关组件
    ├── features/
    │   ├── storefront/             消费者功能区
    │   │   ├── catalog/ product/ cart/ assistant/ account/ ...
    │   └── merchant/               商家功能区
    │       ├── overview/ assistant/ approvals/ catalog/ inventory/ promotions/ campaigns/ ...
    ├── lib/                        API 客户端、SSE 解析、格式化等工具
    ├── hooks/                      通用 hooks
    ├── styles/                     全局样式（Tailwind 入口等）
    └── types/                      与后端契约对应的类型
```

## 路由规划

| 路径 | 功能区 | 主要任务 |
|---|---|---|
| `/` | storefront | T-15 商品发现 |
| `/products/:productId` | storefront | T-15 商品详情 |
| `/cart`、`/checkout`、`/orders` | storefront | T-15 购物车、演示结账、订单 |
| `/assistant` | storefront | T-15 导购对话；记录路径可在 T-15 中调整 |
| `/account/preferences` | storefront | T-15 同意与记忆 |
| `/merchant`、`/merchant/assistant`、`/merchant/approvals` | merchant | T-16 经营概览、对话、审批 |
| `/merchant/catalog`、`/merchant/inventory`、`/merchant/promotions` | merchant | T-16 商品、库存、促销/活动读取 |

路径以契约和任务卡为准；如果实现中变更，应同步更新本 README 和 T-17 的演示资料。

## 数据流

- 浏览器只通过同源 `/api/*` 访问 Spring Boot，通过 `/agent/*` 访问 AI 服务；开发期由 Vite 代理，生产中由 Nginx 路由。
- 商品图片由后端返回 `images[].url`（如 `/media/products/coffee-machine.webp`），前端从同源静态资源加载，不依赖外链或自行拼接路径。
- 服务端是价格、购物车、订单和审批状态的事实源。前端不自行重算金额或库存，不假设 Agent 声称的变更已经生效。
- SSE 只用于 Agent 流式事件；历史数据和待办通过普通 HTTP API 获取。
- shadcn/ui 的 `src/components/ui/` 由 CLI 生成并维护；业务组件放在 `features/` 或 `components/shared/`。
- 展示块按 `blockType` 注册渲染，未知类型安全降级；不渲染模型生成的 HTML。

## 配置

本地开发变量见根目录 `.env.example`：`VITE_API_TARGET`、`VITE_AGENT_TARGET`、`VITE_API_BASE_URL`、`VITE_AGENT_BASE_URL`、`VITE_DEMO_CUSTOMER_ID`、`VITE_DEMO_MERCHANT_ID`。`VITE_*` 会暴露到浏览器，不能放密钥。

## 命令与质量

T-03 在本 README 固定真实安装和脚本，预期至少包括：

- `pnpm install` / `pnpm dev`；
- `pnpm lint`、`pnpm test`、`pnpm build`。

样式、组件和类型约定见 [`docs/conventions.md`](../docs/conventions.md) 第 5 节。接口/SSE 契约见 [`docs/api-and-events.md`](../docs/api-and-events.md)。

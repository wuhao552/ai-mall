# frontend

`frontend/` 是 pnpm workspace，采用 Vite + React + TypeScript（严格模式）+ Tailwind CSS + shadcn/ui。它按参考项目的双应用方式拆分为两个独立 Vite 应用和一个共享包：

- `apps/storefront/`：消费者 storefront，路径以 `/` 开始。
- `apps/merchant/`：商家 console，路径以 `/merchant` 开始，Vite base 为 `/merchant/`。
- `packages/web-shared/`：两个应用共用的 API/SSE 客户端、类型、hooks、基础 UI 和共享组件。

> 当前状态（2026-12-23）：T-03、T-15、T-16 的界面与测试已完成，待评审。已在本机与真实 Spring Boot 和 AI 服务完成联调（导购/商家对话、SSE/UI 块、记忆、主动动作、审批与经营数据，无头浏览器验证）；`pnpm dev:demo` 仍可在不启动后端时演示。最终容器/CI 验收见 T-17。

## 快速开始

需要 Node.js 22.12 以上和 pnpm（`npm install -g pnpm@12.30.1`）。

```powershell
pnpm install
```

不启动任何后端，用浏览器内的虚构数据查看两个应用：

```powershell
pnpm dev:demo
```

连接真实服务（先把根目录 `.env.example` 复制为 `.env`）：

```powershell
pnpm dev
```

- 消费者端：`http://localhost:5173/`
- 商家端：`http://localhost:5174/merchant/`

也可以使用启动脚本一键启动真实前端（Linux / macOS / WSL，可从任意目录调用，缺少 `node_modules` 时会先执行 `pnpm install --frozen-lockfile`）：

```bash
cd frontend
./start.sh
```

脚本固定执行 `pnpm dev`，同时启动消费者端和商家端并代理到真实后端，不会进入演示模式，也不会自动启动后端或 AI 服务；如需同时启动 Spring Boot、AI 服务和双前端，请在仓库根目录运行 `./start.sh`（详见根目录 [`README.md`](../README.md)）；如需演示模式仍使用 `pnpm dev:demo`。

演示模式只替换网络层：页面、契约类型和错误处理与真实模式相同，助手回复来自固定脚本，不是模型结果。页面顶部始终显示“演示模式”。数据存在浏览器本地，可点“重置数据”恢复。`pnpm build` 的产物不包含演示代码。

## AI 在界面里的位置

| 位置 | 做法 |
|---|---|
| 消费者端所有页面 | 底部常驻输入框，发送后进入导购对话；在商品页自动带上这件商品，可以去掉 |
| 消费者首页 | 四个可直接点的开场问题，以及“导购记得你”的偏好 |
| 商品区搜索框 | 关键词走搜索，一句需求交给导购；按钮写明将执行哪一种，可以切换 |
| 导购对话 | 商品卡、对比表、成套清单（步骤与预算条）、购物车和结算卡；回答后给出下一步建议 |
| 商品页、购物车、订单 | 可直接点的问题，回答就地展开，“接着问”进入对话 |
| 商品对比 | 勾选 2 至 3 件，由导购并排列出差异 |
| 主动提醒 | 排在首页，不弹窗；可看原因、忽略，在“偏好”里关闭 |
| 商家助手栏 | 宽屏默认打开，可拉宽或关闭；打开时所有回答都在这里显示 |
| 商家首页 | 待审批提示、经营数据、待办；点指标把问题填进助手但不发送，低库存可直接拟补货方案 |
| 库存、商品、促销的每一行 | “拟方案”生成待审批变更，不直接改数据 |
| 审批 | 审批页和对话里的变更卡片都能处理；使用同一个确认框，二次确认后才提交 |
| 任意商家页面 | `Ctrl+K` 提问或跳转 |

强调色 `--ai` 只用于 AI 入口、AI 内容和批准动作。助手会话由 `AssistantProvider` 统一管理，行内回答和侧栏是同一段对话。后续建议由各应用 `features/assistant/copy.ts` 的 `followUps` 根据展示块生成。

## 目录

```text
frontend/
├── apps/
│   ├── storefront/
│   │   ├── public/media/products/      商品图片与 IMAGE-CREDITS.md
│   │   └── src/
│   │       ├── app/                    路由、providers、根布局
│   │       ├── features/               account/ assistant/ cart/ catalog/ orders/ proactive/ product/
│   │       └── styles/                 应用级样式入口
│   └── merchant/
│       └── src/
│           ├── app/                    路由、providers、根布局
│           ├── features/               overview/ assistant/ approvals/ catalog/ inventory/ promotions/
│           └── styles/                 应用级样式入口
└── packages/
    └── web-shared/
        └── src/
            ├── assistant/              会话状态、行内回答、侧栏、展示块注册表
            ├── demo/                   演示模式的浏览器内后端（不进入生产构建）
            ├── testing/                测试用后端与 providers
            ├── components/ui/          shadcn/ui 生成的基础组件
            ├── components/shared/      跨应用共享组件
            ├── hooks/                  通用 hooks
            ├── lib/                    API/SSE 客户端与格式化工具
            ├── styles/                 共享基础样式
            └── types/                  与后端契约对应的共享类型
```

## 路由规划

| 路径 | 应用 | 功能区 | 主要任务 |
|---|---|---|---|
| `/` | storefront | 消费者 | T-15 商品发现 |
| `/products/:productId` | storefront | 消费者 | T-15 商品详情 |
| `/cart`、`/checkout`、`/orders` | storefront | 消费者 | T-15 购物车、演示结账、订单 |
| `/assistant` | storefront | 消费者 | T-15 导购对话；记录路径可在 T-15 中调整 |
| `/account/preferences` | storefront | 消费者 | T-15 同意与记忆 |
| `/merchant`、`/merchant/assistant`、`/merchant/approvals` | merchant | 商家 | T-16 经营概览、对话、审批 |
| `/merchant/catalog`、`/merchant/inventory`、`/merchant/promotions` | merchant | 商家 | T-16 商品、库存、促销/活动读取 |

路径以契约和任务卡为准；如果实现中变更，应同步更新本 README 和 T-17 的演示资料。

## 开发与部署

- `pnpm dev` 同时启动两个应用：
  - storefront：`http://localhost:5173/`
  - merchant：`http://localhost:5174/merchant/`（Vite base `/merchant/`、React Router basename `/merchant`）
- 两个应用的 Vite 开发服务器都把 `/api` 代理到 `VITE_API_TARGET`（默认 `http://localhost:8080`）、把 `/agent` 代理到 `VITE_AGENT_TARGET`（默认 `http://localhost:8000`）；应用通过 `VITE_API_BASE_URL=/api`、`VITE_AGENT_BASE_URL=/agent` 访问同源路径。
- 商品图片只放在 storefront；商家端开发服务器把 `/media` 代理到 `VITE_MEDIA_TARGET`（默认 `http://localhost:5173`），storefront 未启动时显示占位图。
- 生产环境由 Nginx 把 `/` 路由到 storefront 构建产物、把 `/merchant` 路由到 merchant 构建产物、把 `/media` 路由到 storefront 的静态资源，并把 `/api`、`/agent` 路由到相应服务。两个应用是独立静态构建，不共享运行时状态。
- 首版不实现登录、角色切换或跨端跳转；两个应用的本地入口分别记录在本 README 和 T-17 的演示说明中。

## 共享包边界

- API/SSE 客户端、错误结构解析、契约类型、通用 hooks 和基础 UI 放在 `packages/web-shared/`，由两个应用按 workspace 依赖引用。
- 应用专属页面、功能组件和路由只放在对应的 `apps/<app>/src/features/` 或 `src/app/`，不要反向依赖另一个应用。
- 两个应用都可以独立构建；改动共享包时需同时验证 storefront 和 merchant。

## 数据流

- 浏览器通过同源 `/api/*` 访问 Spring Boot，通过 `/agent/*` 访问 AI 服务；开发期由 Vite 代理，生产中由 Nginx 路由。
- 商品图片由后端返回 `images[].url`（如 `/media/products/coffee-machine.webp`），前端从同源静态资源加载，不依赖外链或自行拼接路径。
- 服务端是价格、购物车、订单和审批状态的事实源。前端不自行重算金额或库存，不假设 Agent 声称的变更已经生效。
- SSE 只用于 Agent 流式事件；历史数据和待办通过普通 HTTP API 获取。
- 展示块按 `blockType` 注册渲染，未知类型安全降级；不渲染模型生成的 HTML。

## 配置

本地开发变量见根目录 `.env.example`：`VITE_API_TARGET`、`VITE_AGENT_TARGET`、`VITE_MEDIA_TARGET`、`VITE_API_BASE_URL`、`VITE_AGENT_BASE_URL`、`VITE_DEMO_CUSTOMER_ID`、`VITE_DEMO_MERCHANT_ID`。两个应用都通过 Vite `envDir` 读取仓库根目录的 `.env`。`VITE_*` 会暴露到浏览器，不能放密钥。

## 命令与质量

| 命令 | 作用 |
|---|---|
| `pnpm dev` / `pnpm dev:demo` | 同时启动两个应用（真实服务 / 演示数据） |
| `pnpm lint` | ESLint 与 Prettier 检查 |
| `pnpm typecheck` | TypeScript 严格检查 |
| `pnpm test` | 共享包与两个应用的测试，不需要后端或模型 |
| `pnpm build` | 类型检查并构建两个应用 |

样式、组件和类型约定见 [`docs/conventions.md`](../docs/conventions.md) 第 5 节。接口/SSE 契约见 [`docs/api-and-events.md`](../docs/api-and-events.md)。

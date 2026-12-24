# 主动式智能导购与商家运营系统

**Proactive Commerce** 是一个面向消费者与商家的双角色电商智能体系统。消费者侧由导购 Agent 基于店铺真实数据提供商品发现、比较、成套推荐、购物车与结账交接，并在合适的时机给出站内主动提醒；商家侧由运营 Agent 提供经营洞察和运营建议，商品、库存、促销与活动的变更必须经人工审批后才会生效。

> [!IMPORTANT]
> 当前状态（2026-12-23）：Spring Boot 后端、AI Agent 服务（导购与商家 Agent、会话与 SSE、记忆、主动引擎）以及 React 双端界面均已实现，并在本机与真实 Spring Boot、AI 服务、真实 LLM 和双端界面完成联调；真实模式与演示模式均可用。尚未完成：容器化、CI 与全量端到端验收；生产级认证、支付等不在首版范围内。本地可用根目录 `./start.sh` 一键启动 Spring Boot、AI 服务和双前端（见“快速开始”）。各模块详情见 [`backend/README.md`](backend/README.md)、[`ai-agent/README.md`](ai-agent/README.md)、[`frontend/README.md`](frontend/README.md) 和 [`database/README.md`](database/README.md)。

## 界面预览

以下截图来自本地真实模式（Spring Boot + AI 服务 + 真实 LLM），数据为演示种子和联调过程中产生的虚构数据。

| 消费者端 · 首页 | 消费者端 · 导购对话 |
| --- | --- |
| ![消费者端首页：导购记忆、站内主动提醒、商品发现与购物车](assets/screenshots/storefront-home.png) | ![导购对话：商品卡由结构化数据渲染](assets/screenshots/storefront-assistant.png) |
| 导购记得你的偏好，站内主动提醒不弹窗；商品发现与购物车同屏。 | 商品卡、价格与库存来自服务端；回答附带下一步建议。 |

| 消费者端 · 偏好与记忆 | 商家端 · 经营概览 |
| --- | --- |
| ![偏好与记忆：主动提醒开关与可删除的导购记忆](assets/screenshots/storefront-preferences.png) | ![商家端经营概览：经营指标、待办与运营助手](assets/screenshots/merchant-overview.png) |
| 用户决定是否接收主动提醒，并可查看、删除导购记住的事实。 | 经营指标、待处理事项与商品销售；助手在旁边解读数据并拟方案。 |

| 商家端 · 运营助手 | 商家端 · 审批 |
| --- | --- |
| ![商家端运营助手：创建待审批的库存调整](assets/screenshots/merchant-assistant.png) | ![商家端审批：查看库存变更 diff 并批准或拒绝](assets/screenshots/merchant-approvals.png) |
| 助手只能提交待审批变更，并明确说明批准前不会生效。 | 审批页展示改动内容、理由和影响；只有人工可以批准或拒绝。 |

## 核心能力

### 消费者端

- **对话式导购**：用自然语言说明用途、对象和预算，Agent 通过工具读取商品、库存、订单和店铺政策，生成商品卡、对比表、成套清单、订单摘要、店铺政策和结账交接等结构化展示块。商品名称、价格、库存、图片和链接都来自后端，模型负责组织文案与推荐理由。
- **完整的购物流程**：支持搜索与分类筛选、2–3 件商品对比、购物车增减、结账交接与订单查询；金额和最佳促销由后端计算，下单由用户在结账页确认，助手不会扣款或承诺下单成功。
- **站内主动提醒**：降价、补货、弃购、浏览后跟进等提醒以页面内卡片呈现，不弹窗；是否展示由同意、退订、频控、静默时段、去重、事实新鲜度和动作有效期共同决定。
- **可管理的记忆与选择权**：只从用户明确陈述中提取预算和偏好类目两类事实；用户可在“偏好”页查看、删除记忆并关闭主动提醒。记忆按主体隔离，删除后不再参与推荐。
- **随处可问**：商品区提供搜索和提问入口，商品卡、商品详情、购物车、订单页都可以就地提问；页面底部有常驻输入框，对话页保存完整会话。

### 商家端

- **经营概览**：GMV、订单数、销量及与上一周期的对比、低库存规格数、待审批变更数、活跃促销与活动数、商品销售排行；指标口径由后端定义并随响应返回，前端不自行计算业务事实。
- **运营助手**：解读经营数据，读取商品、库存、促销、活动与店铺政策，为补货、调价、修改商品或创建促销/活动拟定方案。
- **人工审批**：Agent 只能创建状态为 `PENDING` 的 staged change，不能直接应用；审批页展示改动前后对比、理由、批准后的影响和过期时间，由人工批准或拒绝，服务端在事务中再次校验版本、过期与权限并记录审批决定。仓库中没有 Agent 可调用的批准或直写接口。
- **运营提醒与快捷入口**：低库存、销售异常等商家提醒只在工作台内呈现；侧栏展示待审批和低库存计数，`Ctrl+K` 可提问或跳转，指标和库存、商品、促销行可直接带入问题或拟方案，但不会自动发送或生效。

### 贯穿实现的安全基线

- 服务端是价格、优惠、库存、订单状态、经营指标和审批结果的最终裁决者；模型不负责权威计算，也不负责权限控制。
- 主体（customer / merchant）由会话绑定注入，工具参数不能切换主体；可用工具由代码注册表决定。
- 模型输出只以经过校验的结构化 UI payload 渲染，不执行模型返回的 HTML、JavaScript 或任意 URL。
- 密钥只从环境变量读取，日志只输出白名单字段并做脱敏处理。

## 系统架构

```text
                            浏览器
                   React 前端（storefront / merchant 双应用）
                        /api/*            /agent/*
                           │                  │
                           ▼                  ▼
               ┌─────────────────┐  ┌──────────────────────┐
               │ Spring Boot     │  │ FastAPI + LangChain  │
               │ 业务事实源       │  │ 导购 / 商家 Agent     │
               │ 审批、outbox     │  │ 会话、记忆、主动引擎   │
               └───────┬─────────┘  └────┬────────────┬────┘
                       │ 内部 API / 领域事件  │            │
                       │◄───────────────────►│            │ 模型调用
                       │                     │            ▼
                       ▼                     ▼        LLM 供应商
               ┌─────────────────┐  ┌─────────────┐
               │ commerce DB     │  │ agent DB    │
               │ PostgreSQL      │  │ PostgreSQL  │
               │ Flyway          │  │ Alembic     │
               └─────────────────┘  └─────────────┘
```

- **Spring Boot 后端**拥有 `commerce` 库，是商品、价格、库存、客户与同意状态、购物车、订单、促销、活动、经营指标和待审批变更的事实源。它向浏览器提供 `/api/v1/**`，向 AI 服务提供 `/internal/v1/**`，并在业务事务中写入 outbox 事件。
- **FastAPI + LangChain AI 服务**拥有 `agent` 库，保存会话、消息、记忆、主动动作和已处理事件。它向浏览器提供 `/agent/v1/**`，接收 Spring Boot 投递的事件，通过类型化客户端调用后端内部 API 读取业务事实或创建待审批变更。
- **React 前端**是 pnpm workspace：storefront 与 merchant 是两个独立 Vite 应用，共享 `web-shared` 中的 API/SSE 客户端、类型、hooks、基础 UI 和组件。Agent 的流式回复通过 SSE 返回，历史数据和主动动作通过普通 HTTP API 读取。
- **异步协作**：后端用事务性 outbox 以至少一次语义投递领域事件，AI 服务按事件 ID 幂等去重；主动引擎在生成和送达前检查策略并进行事实复核。跨服务只通过 API、事件和各自的数据库交互，两个数据库之间没有外键，也不允许跨服务直接访问对方数据库。

## 技术栈与默认端口

| 模块 | 技术基线 | 默认端口 | 目录 |
|---|---|---|---|
| 后端业务系统 | Java 21、Spring Boot 4.2.x、Maven、Spring Data JPA、Flyway、PostgreSQL | 8080 | [`backend/`](backend/README.md) |
| AI Agent 服务 | Python 3.12、FastAPI、LangChain、Pydantic v2、SQLAlchemy 2、Alembic | 8000 | [`ai-agent/`](ai-agent/README.md) |
| Web 前端（双应用） | React、TypeScript、Vite、Tailwind CSS、shadcn/ui、React Router、TanStack Query | 5173 / 5174 | [`frontend/`](frontend/README.md) |
| 数据库 | PostgreSQL 16+，`commerce` 与 `agent` 两个库 | 5432 | [`database/`](database/README.md) |

两个前端应用分别通过 Vite 开发服务器把 `/api/*` 代理到 Spring Boot（8080）、把 `/agent/*` 代理到 AI 服务（8000）；storefront 默认 5173，merchant 默认 5174（路径 `/merchant`）。代码代号为 `proactive-commerce`；Java 基础包为 `com.proactivecommerce`，Python 包为 `commerce_agent`。生产化部署（Nginx 路由、容器与 CI）尚未落地。

## 快速开始

### 前置条件

- JDK 21 及以上（编译目标为 Java 21；Maven 由 `./mvnw` 提供）
- Python 3.12
- Node.js 22.12+ 与 pnpm（`npm install -g pnpm@12.30.1`）
- PostgreSQL 16+
- 一个兼容 Anthropic Messages 协议的模型端点与 API Key（默认示例使用千问 AI 平台的 Anthropic 兼容端点调用 DeepSeek）

### 一键启动前后端与 AI 服务

准备好 `.env`（见下方第 1 步）并确保 PostgreSQL 中已创建 `commerce`、`agent` 数据库后，在仓库根目录运行（Linux / WSL）：

```bash
./start.sh
```

脚本会自动完成以下步骤：

1. 检查 `.env` 必填配置、Java / Python / Node / pnpm 以及 8080、8000、5173、5174（含自定义 `BACKEND_PORT`、`AI_SERVICE_PORT`）端口占用；端口已被占用时会直接报错，不会杀掉已有进程。
2. 检查 PostgreSQL 中 `commerce` 与 `agent` 数据库连通性，必要时补齐 AI 的 `.venv` / 依赖与前端的 `node_modules`，执行幂等的 `alembic upgrade head`。
3. 执行 `./mvnw -q -DskipTests package` 打包后端并以 `local` profile 启动 jar（启动时 Flyway 自动应用 `commerce` 迁移），同时启动 AI 服务（`uvicorn`）和双前端（`pnpm dev`）。
4. 轮询后端 `/readyz`、AI `/readyz` 和两个前端页面直到就绪（默认超时 180 秒，可用 `STARTUP_TIMEOUT_SECONDS` 调整），再打印访问地址并保持前台运行。

- 消费者端：`http://localhost:5173/`
- 商家端：`http://localhost:5174/merchant/`
- 运行日志：`logs/backend.log`、`logs/ai-agent.log`、`logs/frontend.log`（每次运行脚本会重新清空，可用 `tail -f` 查看）。
- 停止：在该终端按 `Ctrl+C`，脚本只停止本次启动的服务进程组，不会停止外部 PostgreSQL，也不会清空数据库数据。
- 边界：脚本不负责启动 PostgreSQL、建库或导入快照/种子；首次准备数据库请按下面第 2 步操作。若 `.env` 修改了 `BACKEND_PORT` / `AI_SERVICE_PORT`，请同步调整 `.env` 中对应的 `AI_SERVICE_BASE_URL`、`BACKEND_INTERNAL_URL`、`VITE_API_TARGET` 和 `VITE_AGENT_TARGET`。

下面第 1–5 步仍可单独手工执行，便于调试单个服务。

### 1. 配置环境变量

```bash
cp .env.example .env
```

按本机环境填写 `.env`：数据库连接（`SPRING_DATASOURCE_*`、`AGENT_DATABASE_URL`）、两个不同的内部令牌（`INTERNAL_BACKEND_TOKEN`、`INTERNAL_AGENT_TOKEN`）以及 `LLM_MODEL`、`LLM_BASE_URL`、`LLM_API_KEY`（可选备用模型 `LLM_FALLBACK_*`）。`.env` 已被 `.gitignore` 忽略，不要提交真实密钥。Spring Boot 与 AI 服务不会自动读取仓库根目录的 `.env`，启动前需要在当前 shell 中导出；前端 Vite 会自动读取根目录 `.env`。

### 2. 准备数据库

最快的方式是导入演示快照（面向空的 `commerce` 与 `agent` 数据库；不要导入已有数据的库）：

```bash
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE commerce;"
psql -h <host> -p 5432 -U <admin-user> -d postgres -c "CREATE DATABASE agent;"
psql -h <host> -p 5432 -U <user> -d commerce -v ON_ERROR_STOP=1 -f database/snapshots/commerce.sql
psql -h <host> -p 5432 -U <user> -d agent -v ON_ERROR_STOP=1 -f database/snapshots/agent.sql
```

也可以按 [`database/README.md`](database/README.md) 从迁移与演示种子从源码重建：后端启动时由 Flyway 应用 `commerce` 迁移；AI 服务虚拟环境就绪后执行 `.venv/bin/alembic upgrade head` 应用 `agent` 迁移，再从仓库根目录用 `ai-agent/.venv/bin/python database/seeds/load_demo_data.py` 加载种子。详细说明与快照限制见 [`database/snapshots/README.md`](database/snapshots/README.md)。

### 3. 启动后端

```bash
cd backend
./mvnw test
./mvnw package
set -a; . ../.env; set +a
SPRING_PROFILES_ACTIVE=local java -jar target/commerce-backend-0.1.0-SNAPSHOT.jar
```

也可以使用 `SPRING_PROFILES_ACTIVE=local ./mvnw spring-boot:run`。启动后可检查 `http://localhost:8080/healthz`、`http://localhost:8080/readyz`，接口文档见 `http://localhost:8080/v3/api-docs`。

### 4. 启动 AI 服务

```bash
cd ai-agent
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
set -a; . ../.env; set +a
.venv/bin/uvicorn commerce_agent.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

检查 `http://localhost:8000/healthz` 与 `http://localhost:8000/readyz`。AI 服务的必填配置、模型适配和可选参数见 [`ai-agent/README.md`](ai-agent/README.md)。

### 5. 启动前端

```bash
cd frontend
pnpm install
pnpm dev
```

- 消费者端：`http://localhost:5173/`
- 商家端：`http://localhost:5174/merchant/`

不启动任何后端，仅用浏览器内的固定数据查看界面：

```bash
cd frontend
pnpm dev:demo
```

演示模式只替换网络层：页面、契约类型和错误处理与真实模式相同，助手回复来自固定脚本而非模型；页面顶部始终显示“演示模式”，数据保存在浏览器本地，可点“重置数据”恢复。若真实模式的 Vite 正在运行，请先停止或改用其他端口。

> [!NOTE]
> 本地 `local` profile 使用演示主体请求头，不包含生产级认证。消费者演示主体 ID 为 `00000000-0000-0000-0000-000000000001`，商家演示主体 ID 为 `00000000-0000-0000-0000-000000000002`；前端根据 `.env` 中的 `VITE_DEMO_CUSTOMER_ID`、`VITE_DEMO_MERCHANT_ID` 自动携带 `X-Demo-Customer-Id` 与 `X-Demo-Merchant-Id`。非 `local` 环境会拒绝未认证请求，生产认证完成前不要公网部署。

### 6. 测试与质量检查

默认测试不依赖真实 LLM，也不需要预先存在的 PostgreSQL（真实数据库集成测试为可选，按各模块 README 说明准备独立测试库后运行）。

| 模块 | 命令 |
|---|---|
| 后端 | `cd backend && ./mvnw test` |
| AI 服务 | `cd ai-agent && .venv/bin/pytest`、`.venv/bin/ruff check .`、`.venv/bin/ruff format --check .` |
| 安全与评测基线 | `cd ai-agent && .venv/bin/python -m commerce_agent.evals` |
| 前端 | `cd frontend && pnpm test && pnpm typecheck && pnpm lint && pnpm build` |

## 核心边界

以下边界在实现中不可绕过；技术选型、默认实现方式和首版范围属于当前默认路线，可按 [`AGENTS.md`](AGENTS.md) 的“约束层级与接管模式”重新评估。

1. **Spring Boot 是业务事实源。** 商品、价格、库存、购物车、订单、促销、经营指标和审批都以它为准；AI 服务不直接访问 `commerce` 库。
2. **AI 服务只通过内部 API 读写业务动作。** 导购和商家 Agent 的工具调用都落到 Spring Boot 的内部接口；AI 自己拥有 `agent` 库中的会话、消息、记忆、主动动作与事件消费去重记录。
3. **商家变更必须人工审批。** Agent 只能创建 staged change（待审批变更），不能直接应用；批准动作由前端调用 Spring Boot 完成，并在事务中校验版本、记录审批决定。
4. **主动触达先过策略门。** 客户侧主动触达必须检查同意与退订，所有主动动作都要检查频控、静默时段、去重和时效性；商家侧站内运营提醒不套用客户营销同意，但同样受频控与审计约束。模型只能基于后端提供的事实组织内容。
5. **结账只交接、不扣款。** 导购 Agent 的结账工具只返回结账页链接；支付不在首版范围内。
6. **模型输出是建议，不是权限。** 权限、作用域、金额、库存和状态由服务端代码决定；模型生成的第三方商品文案只能作为被隔离的数据处理。

## 目录与文档

```text
.
├── backend/                 Spring Boot 业务事实源、审批执行与 outbox
├── ai-agent/                FastAPI + LangChain：导购/商家 Agent、会话、记忆、主动引擎
├── frontend/                pnpm workspace：storefront / merchant 两个 Vite 应用 + web-shared 共享包
├── database/                双库迁移、演示种子、SQL 快照与数据库说明
├── assets/screenshots/      README 使用的界面截图
├── AGENTS.md                Agent 协作规则与硬性边界
├── start.sh                 Linux/WSL 一键启动 Spring Boot、AI 服务和双前端
├── README.md
└── 参考项目-commerce-agents/ 只读参考实现（不参与构建，已被 .gitignore 排除）
```

- 后端启动、接口、环境变量与已知限制：[`backend/README.md`](backend/README.md)
- AI 服务、Agent 能力、配置、迁移与评测：[`ai-agent/README.md`](ai-agent/README.md)
- 消费者端与商家端界面、演示模式、共享包边界与前端命令：[`frontend/README.md`](frontend/README.md)
- 双库结构、迁移、种子数据与数据库测试：[`database/README.md`](database/README.md)
- 可直接导入的演示数据库快照：[`database/snapshots/README.md`](database/snapshots/README.md)
- Agent 协作规则与硬性边界：[`AGENTS.md`](AGENTS.md)

## 首版范围与已知限制

首版聚焦单商家部署的完整闭环：消费者搜索、比较、购物车、结账交接与主动提醒，商家查看洞察、与 Agent 对话并审批变更。

- 多商家 marketplace、真实支付与退款、履约物流、外部消息推送（邮件/短信/IM）、生产级身份认证与多租户隔离不在首版内。
- 主动消息目前只在站内呈现；商家侧提醒同样只出现在商家控制台。
- 尚未完成容器化、Nginx 配置、CI 与可重复演示脚本。主动调度目前是单实例进程内轮询，多实例部署前需要迁移到共享队列或数据库锁。
- 记忆只支持预算和偏好类目两类白名单事实；商品搜索使用 SQL，不包含向量检索。
- 没有生产级认证；非 `local` 环境拒绝未认证主体，完成正式认证前不得公网部署。
- 首版只应用单个最佳购物车级促销，不支持叠加；订单确认后即为 `CONFIRMED`，不提供取消、退款、支付或履约。
- 审批过期在首次决定时判定并落库，没有后台过期任务；outbox 事件达到最大重试次数后会标记失败，不会自动重放。
- 商家店铺政策首版只读；变更的 `requested_by_id` 当前记录商家 ID，尚未绑定 Agent 会话。

以上范围是当前基线，不是永久技术上限；接管、重构或新需求证明有必要时，按“协作与演进”调整并记录。

## 协作与演进

接手者先读 [`AGENTS.md`](AGENTS.md) 和本 README。安全、权限和数据边界不可绕过；技术选型、首版范围和默认实现方式是**当前默认路线**，不是创意上限。需要挑战这些默认时，按 [`AGENTS.md`](AGENTS.md) 的“约束层级与接管模式”记录理由、影响和迁移方式，并同步相关文档、契约与实现。

## 参考项目

[`参考项目-commerce-agents/`](参考项目-commerce-agents/README.md) 是 Anthropic 的公开参考实现，仅作为设计参考保留，不参与本项目的构建，也不在本项目中修改。

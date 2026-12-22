# 主动式智能导购与商家运营系统

**Proactive Commerce**：一个面向消费者与商家的双角色电商智能体系统。消费者侧由导购 Agent 提供有依据的商品发现、比较、购物车与结账交接能力，并在合适的时机主动提醒；商家侧由运营 Agent 提供经营洞察，并在人工审批后执行商品、库存、促销与活动变更。

> [!IMPORTANT]
> 当前进度以各子项目 README 与任务卡为准。已实现、待评审：AI 服务基础（T-02）、通用 LangChain 模型适配层、agent 库模型（T-05）、共享安全护栏与评测基线（T-14），Spring Boot 后端（T-01、T-04、T-06 至 T-09），以及 React 双端界面（T-03、T-15、T-16，已用演示数据验证，尚未联调）；相关说明见 [`frontend/README.md`](frontend/README.md)、[`ai-agent/README.md`](ai-agent/README.md)、[`backend/README.md`](backend/README.md) 和 [`database/README.md`](database/README.md)。尚未完成：导购/商家 Agent 与主动引擎（T-10 至 T-13）以及最终集成（T-17）。双库迁移、14 张业务表、演示种子与可直接导入的 [SQL 快照](database/snapshots/README.md) 已落地。

## 技术栈与默认端口

| 模块 | 技术基线 | 默认端口 | 目录 |
|---|---|---|---|
| 后端业务系统 | Java 21、Spring Boot 4.2.x、Maven、Spring Data JPA、Flyway、PostgreSQL | 8080 | [`backend/`](backend/README.md) |
| AI Agent 服务 | Python 3.12、FastAPI、LangChain、Pydantic v2、SQLAlchemy 2、Alembic | 8000 | [`ai-agent/`](ai-agent/README.md) |
| Web 前端（双应用） | React、TypeScript、Vite、Tailwind CSS、shadcn/ui、React Router、TanStack Query | 5173 / 5174 | [`frontend/`](frontend/README.md) |
| 数据库 | PostgreSQL 16+，`commerce` 与 `agent` 两个库 | 5432 | [`database/`](database/README.md) |

两个前端应用分别通过 Vite 开发服务器把 `/api/*` 代理到 Spring Boot（8080）、把 `/agent/*` 代理到 AI 服务（8000）；storefront 默认 5173，merchant 默认 5174（路径 `/merchant`）。生产形态由 Nginx 承担 `/`、`/merchant`、`/api`、`/agent` 路由。代码代号为 `proactive-commerce`；Java 基础包为 `com.proactivecommerce`，Python 包为 `commerce_agent`。

## 目录

```text
.
├── backend/                 Spring Boot 业务事实源与审批执行
├── ai-agent/                FastAPI + LangChain：导购/商家 Agent、记忆、主动引擎
├── frontend/                pnpm workspace：storefront/merchant 两个 Vite 应用 + web-shared 共享包
├── database/                演示数据、数据库说明与共享约定
├── infra/                   容器、Nginx、PostgreSQL 初始化脚本
├── scripts/                 开发、种子数据、冒烟测试脚本
├── docs/                    架构、领域模型、接口契约、规范、任务计划
├── tasks/                   任务卡模板与可按任务分配的任务卡
└── 参考项目-commerce-agents/ 只读参考实现（不参与构建，已被 .gitignore 排除）
```

主要入口：

- 架构与边界：[`docs/architecture.md`](docs/architecture.md)
- 领域与数据归属：[`docs/domain-model.md`](docs/domain-model.md)
- API、事件与 SSE 契约：[`docs/api-and-events.md`](docs/api-and-events.md)
- 编码、安全与测试规范：[`docs/conventions.md`](docs/conventions.md)
- 任务看板与依赖关系：[`docs/task-plan.md`](docs/task-plan.md)
- 与参考项目的对应关系：[`docs/reference-mapping.md`](docs/reference-mapping.md)
- Agent 协作规则：[`AGENTS.md`](AGENTS.md)

## 核心边界

以下核心边界在实现中不可绕过；技术选型、任务拆分和首版范围属于当前默认路线，可按 [`AGENTS.md`](AGENTS.md) 的“约束层级与接管模式”重新评估。

1. **Spring Boot 是业务事实源。** 商品、价格、库存、购物车、订单、促销、经营指标和审批都以它为准；AI 服务不直接访问 `commerce` 库。
2. **AI 服务只通过内部 API 读写业务动作。** 导购和商家 Agent 的工具调用都落到 Spring Boot 的内部接口；AI 自己拥有 `agent` 库中的会话、消息、记忆、主动动作与事件消费去重记录。
3. **商家变更必须人工审批。** Agent 只能创建 staged change（待审批变更），不能直接应用；批准动作由前端调用 Spring Boot 完成，并在事务中校验版本、记录审批决定。
4. **主动触达先过策略门。** 客户侧主动触达必须检查同意与退订，所有主动动作都要检查频控、静默时段、去重和时效性；商家侧站内运营提醒不套用客户营销同意，但同样受频控与审计约束。模型只能基于后端提供的事实组织内容。
5. **结账只交接、不扣款。** 导购 Agent 的结账工具只返回结账页链接；支付不在首版范围内。
6. **模型输出是建议，不是权限。** 权限、作用域、金额、库存和状态由服务端代码决定；模型生成的第三方商品文案只能作为被隔离的数据处理。

## 接管与演进

新的接管者先读 [`AGENTS.md`](AGENTS.md) 和本 README。安全、权限和数据边界不可绕过；[`docs/architecture.md`](docs/architecture.md)、[`docs/conventions.md`](docs/conventions.md)、任务卡中的技术选型、默认流程、“不包含”项与“首版范围”是**当前默认路线**，不是创意上限。需要挑战这些默认时，按 [`AGENTS.md`](AGENTS.md) 的“约束层级与接管模式”记录理由、影响和迁移方式，并同步相关文档、任务卡与契约，再实施。

## 任务分发

任务拆分覆盖工程初始化、后端域、AI Agent、主动引擎、前端双端和端到端集成，共 17 张可直接分发或复制的任务卡。给执行者分配任务时：

1. 从 [`docs/task-plan.md`](docs/task-plan.md) 选择任务，确认硬依赖已经完成。
2. 把对应 [`tasks/cards/`](tasks/cards) 中的文件交给执行者，补齐 owner 和排期。
3. 执行者完成任务卡中的验收标准后，再进入下游任务。

推荐的推进顺序：

| 阶段 | 任务 |
|---|---|
| 基础并行 | T-01 后端初始化、T-02 AI 初始化、T-03 前端初始化 |
| 数据与安全基线 | T-04 业务库、T-05 Agent 库、T-14 安全与评测基线；T-15/T-16 可在 T-03 后启动 |
| 核心域 | T-06 商品与库存、T-07 客户与行为事件 → T-08 购物车/订单/促销 → T-09 商家审批 |
| Agent 与主动能力 | T-10 导购 Agent → T-11 记忆 → T-12 主动引擎 → T-13 商家 Agent |
| 最终集成 | T-17 端到端演示、种子数据与 CI |

完整依赖、所有任务和建议分工见 [`docs/task-plan.md`](docs/task-plan.md)。

## 首版范围

首版聚焦单商家部署的完整闭环：消费者搜索/比较/购物车/结账交接与主动提醒，商家查看洞察、与 Agent 对话、审批变更。多商家 marketplace、真实支付、履约物流、外部消息推送（邮件/短信/IM）、生产级身份认证与多租户隔离不在首版内；相关位置预留了扩展点。完整列表见 [`docs/architecture.md`](docs/architecture.md)。以上范围是当前基线，不是永久技术上限；接管、重构或新需求证明有必要时，可按“接管与演进”调整并记录。

## 参考项目

[`参考项目-commerce-agents/`](参考项目-commerce-agents/README.md) 是 Anthropic 的公开参考实现，仅作为设计参考保留，不修改、不参与本项目的构建。借用与改造关系见 [`docs/reference-mapping.md`](docs/reference-mapping.md)。

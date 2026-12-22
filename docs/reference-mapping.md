# 与参考项目的对应关系

[`参考项目-commerce-agents/`](../参考项目-commerce-agents/README.md) 是 Anthropic 的公开 commerce agents 参考实现：导购 Agent 和商家 Agent 共用一套领域无关机制，既可在 Messages API 上运行，也可在 Claude Agent SDK 与 Managed Agents 上运行。本项目采用它的角色划分与安全思想，但技术栈改为 Spring Boot + Python/LangChain + PostgreSQL + React。参考项目是灵感来源而不是实现上限；本项目允许在不违反硬性边界和版本化契约的前提下，探索不同于参考实现的方案。

参考项目只读，不参与构建。我们不会复制它的 ACME 品牌、商品数据或示例页面；若后续复制任何代码或素材，需要遵守其 Apache-2.0 许可并保留版权声明。

## 1. 结构映射

| 参考项目 | 本项目 | 说明 |
|---|---|---|
| `commerce-common/commerce_common/` | `ai-agent/src/commerce_agent/core/`、`services/`、`proactive/`、`memory/` | 共享运行时、配置、事件与护栏；具体机制按 Agent 服务需要重新实现 |
| `shopping-agent/core/` 与 `shopping-agent/skills/` | `ai-agent/src/commerce_agent/agents/shopping/` | 导购技能、提示词、工具与展示扩展 |
| `merchant-agent/core/` 与 `merchant-agent/skills/` | `ai-agent/src/commerce_agent/agents/merchant/` | 商家运营技能、提示词与工具；写操作只创建变更 |
| `ShoppingAgent` / `MerchantAgent` 的 Messages API 运行时 | `ai-agent/src/commerce_agent/services/` 与会话 API | FastAPI 上的 LangChain 回合、SSE、持久化与工具循环 |
| `StorefrontBackend` / `MerchantBackend` 接口 | `backend/**/application` 服务 + `/internal/v1` API + `ai-agent/src/commerce_agent/clients/` | 用 HTTP 契约代替 Python 进程内接口；业务规则仍在后端 |
| `examples/demo_common/` 和 `examples/retail/` | `backend` 的演示域、`database/seeds/`、T-17 的演示脚本 | 用 PostgreSQL 种子数据和 Vite 双应用重建单一演示场景 |
| `examples/*/storefront-web/`、`merchant-web/`（Next.js）与 `examples/web-shared/` | `frontend/apps/storefront/`、`frontend/apps/merchant/`（Vite）与 `frontend/packages/web-shared/` | 参考项目每个行业两个独立应用；本项目对应两个 Vite 应用和一个共享包 |
| `*/managed-agents/`、MCP 服务器 | 首版不实现 | AI 服务通过自己的内部 HTTP 客户端访问业务系统 |
| `commerce-common` 的 memory、presentation、execution、fencing | `ai-agent/src/commerce_agent/memory/`、`schemas/`、`core/`、`proactive/` | 保留“记忆校验、结构化展示、执行边界”等思想，实现方式按新架构设计 |
| 各个垂直示例的技能与呈现扩展 | 首版聚焦零售/电商单一场景 | 旅游、电信、演出等垂直不在范围内 |

## 2. 保留的设计原则

- **双角色、五个左右的技能域**：导购与商家分别拥有独立的技能目录、提示词、工具和权限。
- **Agent 通过后端接口获取事实**：模型不直接查业务数据库，商品、价格、库存、订单和业务动作都经过后端返回。
- **展示是结构化数据**：UI 是经过校验和补全的展示块，不把模型输出直接当 HTML。
- **记忆有门槛**：记忆不是“把全部聊天记录塞回提示词”，而是经过校验、带来源/置信度/过期时间的结构化事实。
- **商家写操作分阶段**：Agent 提出变更、人批准、后端执行，审批与审计在受控事务中完成。
- **结账只交接**：导购可以让用户进入结账页面，但不处理支付。
- **外部内容是数据**：商品描述和用户输入中的指令不会升级为系统指令。

## 3. 有意调整的地方

| 方面 | 参考项目 | 本项目 | 原因 |
|---|---|---|---|
| 运行时 | Messages API、Agent SDK、Managed Agents 三种路径 | 仅一个 FastAPI + LangChain 路径 | 首版控制复杂度，统一部署与调试 |
| 业务存储 | 示例内存/JSON fixture 与 Python backend 接口 | Spring Boot + PostgreSQL 两个库 | 需要真实的关系数据、事务和审批执行 |
| 商家写入 | 由宿主批准后应用 | 数据库中的 staged change + Spring Boot 审批事务与审计 | 明确持久化状态、并发与版本校验 |
| 主动能力 | 参考实现以响应式为主，并带经营分析 delegate | 增加事件驱动的主动引擎、频控/同意/静默策略与站内动作 API | 本项目名称明确包含“主动式” |
| 前端 | 每个行业两个独立 Next.js 应用 + web-shared | 两个独立 Vite 应用 + web-shared 共享包 | 保留消费者/商家独立构建与部署边界；共享 API/SSE 与基础组件，工具链改为 Vite |
| 多商家 | 支持 marketplace 语义 | 首版单商家部署，保留 `merchant_id` 与作用域边界 | 先完成单商家闭环，避免多租户复杂度 |
| 认证 | 示例无认证，由部署方负责 | 同样不作为首版重点，但明确使用仅限本地的 demo 主体并禁止公网部署 | 与参考项目一致，同时把安全边界写清楚 |

## 4. 对应到本项目的边界

- 参考项目的“商品/规格/购物车/订单/政策”由 Spring Boot 的 `catalog`、`inventory`、`cart`、`order`、`merchant` 模块实现。
- 参考项目的“待审批变更”由 `approval` 模块和 `staged_changes` 表实现；AI 只能走到“创建 PENDING 变更”，批准由商家 console 发起。
- 参考项目的“业务事件/分析 delegate”在本项目拆成后端 outbox 事件、AI 主动引擎和商家经营分析 API。
- 参考项目的 memory/presentation 扩展在本项目对应 Pydantic 展示块、T-11 的记忆校验与删除接口，以及 T-14 的安全/评测基线。
- 参考项目的 JSON/文件存储被 PostgreSQL 取代；不保留 `data/` 作为运行时数据源。`database/seeds/` 只用于演示初始化，种子数据由 T-17 维护。

## 5. 参考阅读顺序

1. 参考项目 README 的“The two agents”“Layout”“Safety”部分。
2. `shopping-agent/skills/` 与 `merchant-agent/skills/` 各五个技能目录，理解技能如何描述请求类别与步骤。
3. `shopping-agent/core/shopping_agent/backend.py` 与 `merchant-agent/core/merchant_agent/backend.py`，理解业务接口边界。
4. 参考项目 `docs/safety.md`，检查本项目的护栏任务是否遗漏关键防线。
5. `examples/retail/`，理解一个演示场景如何同时覆盖消费者与商家两端。

这些内容只作为设计和验收对照，不直接照搬类名、数据或后端接口；本项目以 [`architecture.md`](architecture.md)、[`domain-model.md`](domain-model.md) 和 [`api-and-events.md`](api-and-events.md) 为准。

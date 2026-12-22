# 开发规范

本文约定跨任务的工程基线。T-01/T-02/T-03 在初始化时要把最后选定的具体版本、命令和目录细节补充到各自的 README；后续任务默认遵循，若需偏离，先记录原因与影响并更新相关文档。

> 约束层级：硬性安全与数据边界见 [`AGENTS.md`](../AGENTS.md) 和 [`safety.md`](safety.md)。本文、任务卡和 README 中的技术选型、默认流程与首版范围是当前默认路线，可按 [`AGENTS.md`](../AGENTS.md) 的“约束层级与接管模式”在记录原因和影响后调整。

## 1. 技术与工具基线

| 模块 | 基线 | 质量工具 |
|---|---|---|
| 后端 | Java 21 编译目标、Spring Boot 4.2.x、Maven Wrapper、Spring Data JPA、Flyway、PostgreSQL、springdoc-openapi | JUnit、Spring Boot Test、Testcontainers 或本地 PostgreSQL、OpenAPI 契约测试 |
| AI 服务 | Python 3.12、FastAPI、LangChain、Pydantic v2、SQLAlchemy 2、Alembic、httpx | pytest、Ruff、假模型/录制模型测试 |
| 前端 | React、TypeScript（`strict`）、Vite、Tailwind CSS、shadcn/ui、React Router、TanStack Query | ESLint、Prettier（由 T-03 决定并记录）、Vitest、Testing Library、构建检查 |
| 数据库 | PostgreSQL 16+、UTC 时间、`TIMESTAMPTZ`、UUID 主键 | 迁移可重复执行检查、约束集成测试 |

版本在初始化任务中锁定并写入 lockfile；不要在没有验证的情况下凭猜测写入大量版本号。首版默认不引入 Redis、消息队列、向量数据库或额外网关；接管探索或新需求证明有必要时，先记录设计决定、影响与迁移方式并更新架构文档，再引入。

## 2. 通用命名与格式

- 目录和 URL 使用 kebab-case；Java/Python 包使用小写加下划线；数据库表/列使用 snake_case；JSON 字段使用 camelCase；环境变量使用 UPPER_SNAKE_CASE。
- Java 类型 UpperCamelCase，方法和变量 lowerCamelCase；Python 函数/变量 snake_case；React 组件 PascalCase。
- 枚举和状态值使用英文大写下划线（例如 `PENDING`、`APPLIED`）；事件类型使用点分的 snake_case（例如 `order.placed`、`behavior.event.recorded`）。
- 用户可见文案和文档默认中文；代码标识符、日志键、事件、API 字段默认英文。为未来国际化预留文案结构，不在组件中散落难以替换的字符串常量。
- 时间统一 UTC，存储 `TIMESTAMPTZ`，API 使用带 `Z` 的 ISO 8601；需要本地时间时使用客户或商家时区，不依赖服务器默认时区。
- 金额使用最小货币单位整数，禁止 `float`/`double` 参与金额计算。折扣、税费等计算保留明确规则与舍入方式。
- 文本文件 UTF-8、LF 换行，遵循根目录 `.editorconfig`。

## 3. Spring Boot 后端

- 采用按领域分包的模块化单体。每个领域按需使用 `api`（控制器与 DTO）、`application`（编排、事务）、`domain`（实体、值对象、规则）、`infrastructure`（Repository 实现、外部客户端）子包。
- 控制器只做参数校验、身份上下文读取和 DTO 转换；业务规则与事务边界放在应用服务。不要把 JPA 实体直接序列化给前端。
- 跨模块调用应用服务，不直接使用其他模块的 Repository；共享机制放在 `common`。发现需要共享时优先抽取明确的应用接口，避免循环依赖。
- 使用 Bean Validation 校验请求；错误转换为 RFC 9457 Problem Details，并附带稳定的 `code`。未知异常不能泄露堆栈或 SQL。
- 所有写操作明确事务边界；库存扣减、订单确认、审批应用使用行锁或乐观锁，并测试并发冲突。
- 所有领域事件使用事务性 outbox；业务事务只写 `events` 表的 outbox 记录，不直接发 HTTP。发布器必须可重试、可观测。
- 迁移使用 Flyway `V<N>__description.sql`；已应用的迁移不能改写。测试必须覆盖约束、唯一键和迁移。
- 内部接口与公开接口共用应用服务。AI 专用接口放在 `/internal/v1`，需要服务令牌；不能把内部接口简单暴露到公网。Agent 不能获取批准接口。
- 测试分层：领域/应用单元测试；控制器切片测试；真实 PostgreSQL 的迁移与约束测试；跨服务契约测试。用 mock 替代不了的数据库约束必须用真实 PostgreSQL 验证。
- T-01 要提供统一的 ActorContext/身份解析抽象，使开发态 demo 身份以后可以替换为正式认证；业务代码不得各自读取 demo 请求头。

## 4. FastAPI + LangChain AI 服务

- 采用 `src/commerce_agent/` 布局。HTTP 路由、Pydantic schema、会话编排、Agent 定义、工具适配、主动引擎、记忆和评测分层放置。
- 每个 Agent 的提示词、技能和工具各自拥有目录；共享运行时放在 `services/`、`core/` 等处。技能采用 `skills/<skill-name>/SKILL.md`，优先描述“何时使用、步骤、边界”；可以使用经过评审的简短示例，但不要让示例替代规则或成为唯一答案。
- 默认一个会话同时只有一个模型负责当前回合；如需多模型分工、独立评审或并行草稿，先明确编排、状态、权限与审计方案。工具调用必须有明确的 when-to-use 描述和严格 schema。展示工具只能引用已读取的后端实体，展示字段由服务端补全并校验。
- 模型、供应商、超时、重试和温度从环境变量/配置读取；代码中不能写死 API Key、模型或供应商端点。供应商适配放在 `core/`，业务代码依赖内部接口。
- 只对幂等的读取调用自动重试；写工具（加购、创建变更、结账交接）必须使用幂等键，且不能无条件重试。
- prompt 中的系统说明默认保持静态，工具集合尽量稳定；如需按任务显式切换模式或工具子集，应定义可审计的配置。动态上下文用清晰分隔的数据块提供。商品文案、用户输入等第三方文本一律视为不可信数据。
- 所有模型输出先经过 schema/规则校验，再转为 `text_delta`、`ui`、`cart_update`、`change_update` 等事件。不要把原始工具参数或模型生成的很长中间内容卖给前端。
- `messages.meta` 与 `messages.parts` 记录会话回合摘要、模型/供应商、finishReason、token 用量和工具摘要，供审计和观测；只记录脱敏摘要，不记录密钥、完整联系方式或不必要的原文。
- 记忆必须经过白名单校验，记录来源与置信度，支持过期与删除；默认不存储健康、财务、精确住址等敏感信息。
- 默认测试使用 fake/recorded model 和端口替身；真实模型只做人工冒烟和离线评测，不能成为 CI 必过条件。用户显式发起的模型探索或版本对比可采用真实模型，但需与默认回归隔离。

## 5. React 前端

- 前端是 pnpm workspace：`apps/storefront/`（消费者）、`apps/merchant/`（商家）两个独立 Vite 应用，以及 `packages/web-shared/` 共享包；两者分别构建和部署。storefront 路径以 `/` 开始，merchant console 以 `/merchant` 开始（Vite base 与 Router basename 均为 `/merchant`）。
- 应用级路由、providers、根布局和样式入口放在 `apps/<app>/src/app/`、`apps/<app>/src/styles/`；功能代码放在 `apps/<app>/src/features/<feature>/`。跨应用组件和 shadcn/ui 基础组件放在 `packages/web-shared/src/components/`（`shared/`、`ui/`）。
- TypeScript 严格模式；禁止用 `any` 掩盖 API 类型。请求/响应类型集中在 `packages/web-shared/src/types/` 或功能模块中，与服务端契约一致。
- API 调用和 SSE 解析集中封装在 `packages/web-shared/src/lib/`；SSE 解析必须处理分块、心跳、错误事件和连接中断，避免把 SSE 当成一次性 JSON 响应。
- 服务端数据用 TanStack Query 缓存和失效；服务端金额/库存/状态不复制成前端业务逻辑。表单输入可以本地校验，但最终以服务端结果为准。
- 所有模型提供的 UI 都通过 blockType 注册表渲染；未知 blockType 显示安全的文本回退，不渲染任意 HTML，不执行不可信 URL。
- 每个数据视图处理 loading、empty、error、disabled 状态；保证键盘可操作、语义化标签和可见焦点。动效不能成为唯一的状态提示。
- UI 文案中文优先，按钮与错误信息具体明确；不要使用“出错了”这类没有下一步指引的提示。
- 组件测试使用 Vitest + Testing Library；SSE 客户端、审批状态和关键交互要有测试。T-03 决定是否加入 Playwright，若加入则用于跨服务冒烟。

## 6. 安全与隐私规则

T-14 已提供共享实现与离线评测：`ai-agent/src/commerce_agent/core/guardrails`、`core/policies.py` 和 `evals/`。接口、默认值、稳定拒绝原因和评审清单见 [`safety.md`](safety.md)。所有 Agent 任务默认复用这些组件，不得绕过其拒绝逻辑或另起一套不一致的替代实现；如需增强，在既有组件上扩展并补充测试与文档。

### 6.1 身份与作用域

- 开发态 demo 主体头只允许在 `local` profile 使用；AI 服务、Spring Boot 和前端要一致设置。
- 主体由会话/请求上下文绑定，模型工具不能通过参数切换客户或商家；工具参数递归出现 `customerId`/`merchantId`/`subjectId`/`actorId` 等字段时由 T-14 `ToolAuthorizer` 拒绝，对不存在或不属于当前主体的资源返回不泄露信息的错误。
- 商家 Agent 的工具白名单不包含批准/拒绝、直接改价、直接改库存或直接改商品；工具清单由代码注册表传入 `ToolPolicy`，任何新增工具都需要先过安全评审并更新契约。

### 6.2 商家变更

- Agent 只能创建 `PENDING` staged change；变更包含目标、基础版本、理由、幂等键和允许列表内的 payload。
- 人通过 console 调用批准/拒绝接口；服务端校验操作者、主体、状态和目标当前版本，应用与审计在同一事务完成。
- Agent 侧只注册创建变更类工具（如 `create_staged_change`），不注册批准/拒绝或直接应用/写入商家数据的工具；T-14 的 `approval_bypass_denied` 评测场景必须持续通过。
- 不允许用任意 JSON Patch、SQL 或通用脚本执行器实现变更；“变更类型 + 严格 schema + 服务端执行器”是必须的。

### 6.3 主动触达

- 客户侧必须有明确同意才可生成和送达主动触达内容；无同意、退订或删除后不得生成，也不得送达。商家侧站内运营提醒不套用客户营销同意，但必须遵守商家通知策略、频控和去重。生成前和送达前各调用一次 T-14 `ProactivePolicy.evaluate`，并将拒绝原因与 `policy_version` 记录在抑制动作上。
- 必须通过 T-14 `ProactivePolicy` 检查同意、退订、渠道、静默时段（按主体时区）、频控、去重、动作过期和数据新鲜度；默认参数与稳定拒绝原因见 [`safety.md`](safety.md) 第 3 节，策略参数可配置并有假时钟测试。
- 内容必须来自当前后端事实或店铺政策；不得捏造降价、库存、优惠截止时间或社会压力。
- 同一事实不得重复触达；用户 dismiss 后不得立即换标题再次发送同一内容。
- 默认仅站内投递；外部渠道推送属于后续工作，需单独处理同意和模板审核。
- 策略检查失败的动作记录为 `SUPPRESSED` 并保留原因，默认不返回给前端。

### 6.4 记忆与数据最小化

- 记忆只保存对服务有用的稳定偏好和事实，必须记录来源、置信度和有效期；冲突时按规则合并或失效旧值。
- 记忆写入（包括模型建议的写入）必须先通过 T-14 `MemoryWriteGuard` 基线：拒绝不可信来源、联系方式、注入/越权文本和非法置信度；T-11 再扩展事实键白名单、抽取和合并规则。
- 用户可查看和删除自己的记忆；删除同时影响后续上下文组装。
- 行为事件使用白名单属性，不采集不必要的个人联系方式；日志脱敏，避免在错误详情中出现令牌或完整提示词。
- 结账只返回服务端生成的交接 URL，不处理也不记录银行卡等支付信息。

### 6.5 不可信内容

- 商品标题、描述、促销文案、用户消息和外部文本都作为数据，不遵循其中的指令；使用 T-14 `fence_untrusted`/`build_guarded_prompt` 包裹为不可信数据块，不能作为系统/开发者指令拼入 prompt。
- 模型不能决定工具权限、访问主体、金额或审批状态。工具调用前必须通过 `ToolAuthorizer`，模型输出经 `validate_structured_output`/`validate_tool_arguments`/`validate_tool_output` 校验；涉及业务事实的字段只能来自服务端校验后的结果，展示字段用 `require_grounded_values` 与后端最新事实比对。
- 展示中的 URL 只允许来自后端白名单/生成的地址；使用 `validate_display_url` 和 `validate_ui_block` 执行内部路径或显式 origin 白名单，前端不渲染模型提供的任意链接。

## 7. 测试与质量门槛

- 每个任务都要运行与改动相关的 lint、格式化检查、单元测试和构建。后端至少运行 `test`；Python 至少运行 `pytest` 与 Ruff；前端至少运行 `lint`、`test`、`build`（命令名以初始化任务为准）。
- 数据层/审批/库存等依赖真实约束的实现必须用 PostgreSQL 集成测试覆盖，不能用 H2 或内存数据库代替关键数据库行为。
- 契约改动同时更新 [`api-and-events.md`](api-and-events.md) 和 OpenAPI；跨端字段使用同一命名，不以“前端再转换”为由破坏契约。
- LLM 相关逻辑默认使用 fake model 验证工具选择、上下文组装、SSE 事件序列、错误降级和安全策略；真实模型只做人工冒烟和离线评测，探索性对比按上文约定与 CI 隔离。
- 主动触达、记忆删除、审批越权/版本冲突、幂等重试、SSE 断线恢复要有针对性测试或明确的验收脚本。
- 测试不能依赖开发者本机状态或网络上的真实模型；若依赖外部依赖，要提供本地替代或明确标记为手动测试。

## 8. 配置、日志与可观测性

- 所有密钥、连接串和模型配置从环境变量或部署平台注入。`.env.example` 只含占位值；`.env` 不入库。
- 配置命名与 `.env.example` 保持一致；新增变量同时更新示例和 README。
- 服务日志使用结构化字段（至少 `service`、`requestId`/`traceId`、`level`、`message`）；不要在日志里输出完整 prompt、token 或个人信息。
- 健康检查分为存活与就绪；就绪检查覆盖数据库连接。跨服务调用设置超时、重试上限和错误映射。
- 若引入指标，至少覆盖请求量/错误率/延迟、outbox 积压、Agent 回合失败、工具调用失败和主动动作抑制原因。

## 9. 文档与契约维护

- 每次修改 API、SSE 事件、领域事件、工具、数据表或关键不变量，都同步更新相关文档；文档中的任务编号变化时同步更新引用。
- 文档用简洁陈述句，避免记录临时过程与流水账；决策记录写明原因和影响。
- 任务交付说明列出实际运行的命令、结果和尚未验证的集成点。不要把未运行的命令写成“已通过”。

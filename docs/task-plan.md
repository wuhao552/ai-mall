# 任务计划与看板

本项目把可并行的工作拆成 17 个任务。每张任务卡包含目标、范围、不包含、交付物、验收标准、依赖与协作点；任务卡位于 [`tasks/cards/`](../tasks/cards/)，模板位于 [`tasks/TEMPLATE.md`](../tasks/TEMPLATE.md)。

任务卡是默认推进路线，不是问题边界；接管、重构或用户提出更大目标时，可在不违反硬性边界和版本化契约的前提下调整范围，记录原因并更新看板与下游。

## 1. 任务分配方式

- **depends_on**：开工前置。缺少这些产物时，任务无法完成可验证的实现。
- **integrates_with**：最终验收需要的上下游集成。任务卡可以在契约/mock 上先开发，但交付时必须说明尚未联调的部分；不能把未验证的集成写成已完成。
- **owner**：先由执行者认领并在任务卡 frontmatter 更新；建议执行者只是默认角色。
- **status**：`todo` → `in_progress` → `review` → `done`；受阻时改用 `blocked`，并写明依赖任务或环境。依赖任务处于 `review` 且产物可用时，可视为满足下游开工前置；最终验收仍由评审关闭。
- 同一时间优先认领本任务的硬依赖已经全部满足的卡片。共享文件（契约文档、基础目录、公共运行时）的修改需要通知相关任务执行者。

## 2. 任务看板

| ID | 任务 | 建议执行者 | depends_on | integrates_with | 任务卡 |
|---|---|---|---|---|---|
| T-01 | Spring Boot 后端工程初始化 | backend-agent | — | — | [T-01](../tasks/cards/T-01-backend-bootstrap.md) |
| T-02 | AI 服务工程初始化 | ai-agent | — | — | [T-02](../tasks/cards/T-02-ai-service-bootstrap.md) |
| T-03 | React 前端工程初始化 | frontend-agent | — | T-15、T-16 | [T-03](../tasks/cards/T-03-frontend-bootstrap.md) |
| T-04 | commerce 数据库模型与迁移 | backend-agent | T-01 | T-06、T-08、T-09 | [T-04](../tasks/cards/T-04-commerce-schema.md) |
| T-05 | agent 数据库模型与迁移 | ai-agent | T-02 | T-10、T-11、T-12 | [T-05](../tasks/cards/T-05-agent-schema.md) |
| T-06 | 商品与库存后端 | backend-agent | T-01、T-04 | T-07、T-08、T-09 | [T-06](../tasks/cards/T-06-catalog-inventory.md) |
| T-07 | 客户、行为事件与 outbox | backend-agent | T-01、T-04 | T-06、T-08、T-09、T-12 | [T-07](../tasks/cards/T-07-customer-behavior-outbox.md) |
| T-08 | 购物车、订单与促销 | backend-agent | T-01、T-04、T-06、T-07 | T-09 | [T-08](../tasks/cards/T-08-cart-order-promotion.md) |
| T-09 | 商家运营与变更审批 | backend-agent | T-01、T-04、T-06、T-08 | T-07、T-13 | [T-09](../tasks/cards/T-09-merchant-operations-approvals.md) |
| T-10 | 导购 Agent 与共享会话运行时 | ai-agent | T-02、T-05、T-06、T-07、T-08、T-14 | T-09、T-11 | [T-10](../tasks/cards/T-10-shopping-agent.md) |
| T-11 | 记忆与个性化 | ai-agent | T-07、T-10、T-14 | T-12 | [T-11](../tasks/cards/T-11-memory.md) |
| T-12 | 主动触达引擎与顾客侧规则 | ai-agent | T-07、T-10、T-11、T-14 | T-08、T-09、T-13 | [T-12](../tasks/cards/T-12-proactive-engine.md) |
| T-13 | 商家运营 Agent 与主动提醒 | ai-agent | T-02、T-05、T-09、T-10、T-12、T-14 | T-06、T-08 | [T-13](../tasks/cards/T-13-merchant-agent.md) |
| T-14 | 安全护栏、触达策略与评测基线 | ai-agent | T-02、T-05 | T-09、T-10、T-11、T-12、T-13、T-17 | [T-14](../tasks/cards/T-14-safety-evals.md) |
| T-15 | 消费者端 storefront 界面 | frontend-agent | T-03 | T-06、T-07、T-08、T-10、T-11、T-12 | [T-15](../tasks/cards/T-15-storefront-ui.md) |
| T-16 | 商家 console 界面 | frontend-agent | T-03 | T-06、T-09、T-12、T-13 | [T-16](../tasks/cards/T-16-merchant-console-ui.md) |
| T-17 | 端到端演示、种子数据与 CI | platform-qa | T-01、T-02、T-03 | 全部任务（最终验收） | [T-17](../tasks/cards/T-17-e2e-demo-ci.md) |

T-17 的依赖表示可以开始搭建基础设施的时机；它只有在 T-04–T-16 全部通过后才能最终验收。

## 3. 推进顺序建议

- **基础并行**：T-01、T-02、T-03 可以同时开始；T-15/T-16 在 T-03 后可按契约和 mock 先行。
- **数据与安全基线**：T-04 依赖 T-01；T-05 依赖 T-02；T-14 依赖 T-02、T-05，应尽早完成以便 Agent 任务接入。
- **后端主线**：T-06 与 T-07 在 T-04 后可并行；T-08 随后依赖两者；T-09 依赖 T-08。
- **AI 主线**：T-10 依赖 T-06、T-07、T-08、T-14；T-11 依赖 T-10；T-12 依赖 T-11；T-13 依赖 T-09、T-10、T-12、T-14。
- **前端主线**：T-15/T-16 在 T-03 后可先行开发；分别与 T-06/T-07/T-08/T-10/T-11/T-12 和 T-06/T-09/T-12/T-13 完成联调。
- **最终集成**：T-17 可在 T-01–T-03 后先做种子、容器和 CI 脚手架，最终验收等待 T-04–T-16。

## 4. 建议分工

- **backend-agent**：T-01、T-04、T-06、T-07、T-08、T-09（可由两人拆分：数据/审批一人，商品/交易一人）。
- **ai-agent**：T-02、T-05、T-10、T-11、T-12、T-13、T-14（可拆为 Agent 运行时、主动/记忆、商家 Agent 三人）。
- **frontend-agent**：T-03、T-15、T-16（可拆为 storefront 与 merchant console 两人）。
- **platform-qa**：T-17；同时负责 CI、演示脚本和跨任务验收记录。

任务卡模板支持按子域再拆分；拆分后的子任务要更新本看板并标明依赖。扩大原任务范围前需说明原因并通知下游；接管/重构按 [`AGENTS.md`](../AGENTS.md) 的“约束层级与接管模式”处理。

## 5. 跨任务协作点

- **契约**：以 [`api-and-events.md`](api-and-events.md) 为基线；任何接口/事件/工具变更先更新文档，再修改任务卡和实现。
- **数据模型**：T-04/T-05 建立核心表；后续任务追加迁移，必须保留旧迁移不改。
- **共享 outbox**：T-07 提供基础设施；T-08/T-09 在自己的业务事务中写 outbox，T-12 消费。
- **共享 Agent 运行时**：T-10 提供会话、流式与工具执行机制；T-13 复用而不是复制一套。
- **主动引擎**：T-12 提供策略门、动作落库与 `/agent/v1/proactive-actions` API；T-13 只注册商家侧评估器/生成商家内容。
- **安全基线**：T-14 提供可复用的策略和校验组件；T-10/T-11/T-12/T-13 接入反馈，最后由 T-17 跑全量验收。
- **前端 UI 注册表**：T-15/T-16 要能渲染 [`api-and-events.md`](api-and-events.md) 中列出的 blockType；新增 blockType 由服务端与前端同时更新。

## 6. 状态维护

任务执行者在本卡 frontmatter 中更新 `owner` 和 `status`；评审者在交付记录中填写实际验证过的命令与结果。看板表中的状态以任务卡 frontmatter 为准，避免多个地方分别维护产生分歧。

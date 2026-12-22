# backend

Spring Boot 4.2.x 后端，JDK 21 编译目标，Maven Wrapper，基础包 `com.proactivecommerce`。它是业务事实源：商品、价格、库存、购物车、订单、促销、活动、经营指标和待审批变更都在这里裁决。

> 当前状态：Java 工程仍为目录骨架，尚未生成 `pom.xml`、Maven Wrapper 或 Java 源码（由 T-01 负责）。`commerce` 的 Flyway 基线已先行提供为 [`V1__commerce_core.sql`](src/main/resources/db/migration/V1__commerce_core.sql)，覆盖 9 张精简表；正式构建接入与迁移测试待 T-01 完成后补齐。

## 职责

- 对外提供 `/api/v1/**`（React 使用）和 `/internal/v1/**`（AI 服务作为工具调用）。
- 用事务性 outbox 发布领域事件给 AI 服务；AI 服务不直接访问 `commerce` 数据库。
- 验证并执行人工批准的商家变更，记录审批决定；批准接口只允许人工 console 主体调用。
- 校验当前主体与作用域；本地 `local` profile 支持 demo 主体头，非 `local` profile 不接受。
- 不调用 LLM，不实现 Agent 对话或主动策略。

## 包结构

```text
src/main/java/com/proactivecommerce/
├── common/      统一错误、分页、trace、安全上下文、outbox 基础设施
├── catalog/     商品分类文本、商品、规格、商品读取
├── inventory/   规格库存字段、原子扣减、补货
├── customer/    客户资料、主动触达同意状态、demo 主体校验
├── behavior/    行为事件接收、兴趣查询
├── cart/        购物车与金额/促销计算
├── order/       结账确认、订单快照、订单查询
├── promotion/   促销规则与校验
├── campaign/    营销活动
├── merchant/    商家信息、政策、经营分析与内部上下文
└── approval/    待审批变更、执行与审批决定记录
```

T-01 会在每个领域模块下按需建立 `api`、`application`、`domain`、`infrastructure` 子包。遵循 [`docs/conventions.md`](../docs/conventions.md) 的约定。

## 数据与迁移

- 拥有 `commerce` 数据库；Flyway 迁移位于 `src/main/resources/db/migration/`。
- 当前基线是 `V1__commerce_core.sql`（9 张表）；T-01 接入 Spring Boot 后由应用启动时的 Flyway 管理，已应用后只能追加迁移。
- 当前基线已用 Flyway CLI 在 PostgreSQL 16 上验证；演示数据与图片见 [`database/README.md`](../database/README.md)，数据库测试使用真实 PostgreSQL。
- 数据库表、约束和不变量见 [`docs/domain-model.md`](../docs/domain-model.md)。
- 与 AI 服务 `agent` 库之间不建立外键。

## 接口

契约基线在 [`docs/api-and-events.md`](../docs/api-and-events.md)：消费者侧 `/api/v1/**`、商家侧 `/api/v1/merchant/**`、内部 `/internal/v1/**`，以及到 AI 的事件投递。每个任务的 OpenAPI 描述和 controller 必须与文档一致；破坏性变更需升级版本。

## 配置

本地开发配置来自根目录 `.env.example` 的变量（数据库、端口、内部令牌、`AI_SERVICE_BASE_URL`、`FRONTEND_BASE_URL` 等）。实现时只从环境变量/外部化配置读取，不在仓库中写密钥。

## 命令

初始化后由 T-01 在本 README 中固定真实命令，至少包括：

- 依赖安装/构建与测试（预期 `./mvnw test`）；
- 以 `local` profile 启动；
- 数据库迁移与 PostgreSQL 集成测试的前提；
- OpenAPI/健康检查地址。

在命令尚未验证前，不要把它们标记为可运行。

## 相关任务

T-01（初始化）、T-04（数据库）、T-06/T-07/T-08/T-09（领域与审批）、T-17（集成与演示）。任务卡见 [`tasks/cards/`](../tasks/cards)。

# backend

Spring Boot 后端，Java 21 编译目标，Maven Wrapper，基础包 `com.proactivecommerce`。它是业务事实源：商品、价格、库存、购物车、订单、促销、活动、经营指标和待审批变更都在这里裁决。

> 当前状态（T-01、T-04、T-06、T-07、T-08、T-09 实现完成，待评审）：Maven 工程、Wrapper、公共错误处理、`X-Request-Id`、分页基础类型、`ActorContext` 与 local demo 主体解析及数据库存在性校验、内部服务令牌守卫、健康检查和 OpenAPI 已落地并有测试；`commerce` 基线迁移已由应用启动时的 Flyway 管理，并补齐了真实 PostgreSQL 的迁移/约束测试；T-06 已实现商品/库存的 JPA 实体、查询 API、商家作用域与并发的原子库存扣减；T-07 已实现客户资料/同意、行为事件入口、内部兴趣查询和共享事务性 outbox 发布器；T-08 已实现购物车、最佳促销计算、结账交接、订单确认/幂等/并发库存扣减与事件写入；T-09 已实现商家经营分析、促销/活动/政策/上下文读取、五类 staged change 严格 payload 校验、人工批准/拒绝、审批详情快照与 diff、事务内目标应用与事件写入、版本冲突/过期/幂等/并发处理及真实 PostgreSQL 集成测试。

## 版本与工具链

| 项目 | 版本/约定 |
|---|---|
| Spring Boot | 4.2.1（Maven 父 POM 管理依赖版本） |
| Java | 编译目标 21（`java.version=21`，`--release 21`）；当前验证环境使用 JDK 25 运行时 |
| 构建工具 | Maven Wrapper 3.3.4，下载并使用 Maven 3.9.16 |
| Web 与校验 | `spring-boot-starter-webmvc`、`spring-boot-starter-validation` |
| 数据访问 | Spring Data JPA / Hibernate（`ddl-auto=validate`）、`spring-boot-starter-flyway`、Flyway 12.11.0（含 `flyway-database-postgresql`）、PostgreSQL JDBC 驱动（均由 Boot BOM 管理版本） |
| 可观测性 | Spring Boot Actuator、JSON 结构化日志（ECS 格式） |
| API 文档 | springdoc-openapi 3.3.0，`GET /v3/api-docs` |
| 测试 | JUnit、AssertJ、Mockito、Spring Boot Test、Spring MVC Test |

实际验证环境：`./mvnw test`、`./mvnw package` 与 `local` profile 启动均已在本机执行；启动验证连接的是 PostgreSQL 18.3（项目基线要求 16+）。

## 职责

- 对外提供 `/api/v1/**`（React 使用）和 `/internal/v1/**`（AI 服务作为工具调用）。
- 用事务性 outbox 发布领域事件给 AI 服务；AI 服务不直接访问 `commerce` 数据库。
- 验证并执行人工批准的商家变更，记录审批决定；批准接口只允许人工 console 主体调用。
- 校验当前主体与作用域；本地 `local` profile 支持 demo 主体头，非 `local` profile 不接受。
- 不调用 LLM，不实现 Agent 对话或主动策略。

## 目录结构

```text
backend/
├── mvnw / mvnw.cmd / .mvn/         Maven Wrapper
├── pom.xml
└── src/
    ├── main/java/com/proactivecommerce/
    │   ├── ProactiveCommerceApplication.java
    │   ├── common/
    │   │   ├── api/                Problem Details、ApiException、分页类型
    │   │   ├── config/             WebMvc 配置、OpenAPI 元数据
    │   │   ├── health/             /healthz、/readyz 与数据库就绪探针
    │   │   ├── outbox/             事务性 outbox 写入、信封构造、发布器
    │   │   ├── security/           ActorContext、demo 主体解析、内部令牌拦截器
    │   │   └── web/                X-Request-Id 过滤器、公共请求头常量
    │   ├── catalog/                商品分类文本、商品、规格、商品读取
    │   ├── inventory/              规格库存字段、原子扣减、补货
    │   ├── customer/               客户资料、主动触达同意状态、demo 主体校验
    │   ├── behavior/               行为事件接收、兴趣查询
    │   ├── cart/                   购物车与金额/促销计算
    │   ├── order/                  结账确认、订单快照、订单查询
    │   ├── promotion/              促销规则与校验
    │   ├── campaign/               营销活动
    │   ├── merchant/               商家信息、政策、经营分析与内部上下文
    │   └── approval/               待审批变更、执行与审批决定记录
    ├── main/resources/
    │   ├── application.yml         公共配置
    │   ├── application-local.yml   local profile
    │   ├── application-test.yml    test profile
    │   └── db/migration/           Flyway 迁移（当前只有 V1__commerce_core.sql）
    └── test/java/com/proactivecommerce/
        ├── approval/  ChangePayloadParserTest（T-09 默认单元测试）
        ├── common/    公共能力的单元测试与 MVC 切片测试
        ├── behavior/  CustomerBehaviorOutboxIT（T-07 真实 PostgreSQL + stub 集成测试）
        ├── cart/      CartOrderPromotionIT（T-08 真实 PostgreSQL 集成测试）
        ├── catalog/   CatalogInventoryIT（T-06 真实 PostgreSQL 集成测试）
        ├── merchant/  MerchantOperationsApprovalIT（T-09 真实 PostgreSQL 集成测试）
        └── schema/    CommerceSchemaIT（迁移/约束测试）
```

后续任务在各领域模块下按需建立 `api`、`application`、`domain`、`infrastructure` 子包，遵循 [`docs/conventions.md`](../docs/conventions.md)。

## 本地启动与验证

前提：可连接的 PostgreSQL 16+ 实例、`commerce` 数据库和有权限的账号；根目录存在未入库的 `.env`（从 `.env.example` 复制并填写）。Spring Boot 不会自动读取 `.env`，需要先导出环境变量。

```bash
cd backend

# 1. 测试：不加载 .env、不要求 PostgreSQL 或 Docker
./mvnw test

# 2. 打包
./mvnw package

# 3. 导出根目录 .env 并以 local profile 启动
set -a; . ../.env; set +a
SPRING_PROFILES_ACTIVE=local ./mvnw spring-boot:run

# 或使用打包产物
SPRING_PROFILES_ACTIVE=local java -jar target/commerce-backend-0.1.0-SNAPSHOT.jar
```

启动时 Flyway 自动校验并应用 `db/migration` 中的迁移。`commerce` 已存在迁移历史时只做校验；首版基线和演示种子已由前序工作应用，**不要同时运行 Flyway CLI 与 Spring Boot 迁移入口**。迁移一旦应用只能追加，不能改写历史；迁移与约束的真实 PostgreSQL 测试使用 `./mvnw verify -Ppostgres-it` 运行，说明见 [`database/README.md`](../database/README.md)。

启动后可验证：

```bash
curl -i http://localhost:8080/healthz          # 200 {"status":"UP"}，不检查数据库
curl -i http://localhost:8080/readyz           # 200 {"status":"UP"}；数据库不可用时 503 {"status":"DOWN"}
curl -i http://localhost:8080/actuator/health  # Actuator health，包含数据库健康
curl -i http://localhost:8080/v3/api-docs      # OpenAPI JSON
curl -i http://localhost:8080/api/v1/does-not-exist
```

- `GET /healthz`：存活检查，不依赖数据库。
- `GET /readyz`：就绪检查，执行 `SELECT 1`；数据库不可用时返回 `503`。
- `GET /actuator/health`：Actuator health，当前暴露 `health`、`info` 端点。
- `GET /v3/api-docs`：OpenAPI 文档。springdoc 默认启用；生产部署前应按环境关闭或限制访问。
- 未匹配路径、HTTP 方法不支持、请求体不可读、参数校验失败等均返回 `application/problem+json`，包含稳定 `code` 和 `requestId`，不包含堆栈；`errors` 数组元素形如 `{ "field": "...", "message": "..." }`。

### 请求追踪

每个请求由 `RequestIdFilter` 确定 `X-Request-Id`：合法（1～128 位字母、数字、`.`、`_`、`-`）则沿用，否则生成 UUID；响应头回传同一个值，并写入请求属性和日志 MDC。Problem Details 的 `requestId` 与之保持一致。

### local 开发态身份（仅 local profile）

- 请求必须且只能携带 `X-Demo-Customer-Id` 或 `X-Demo-Merchant-Id` 之一。
- 缺失主体头返回 `401 UNAUTHENTICATED`；同时携带两个头或 UUID 格式非法返回 `400 VALIDATION_FAILED`。
- 非 `local` profile 由 `RejectingActorContextResolver` 忽略 demo 头并返回 `401 UNAUTHENTICATED`。
- 控制器通过 `ActorContext` 参数取得主体，由 `ActorContextArgumentResolver` 注入；业务代码不得直接读取 demo 头。
- T-07 起在 `local` profile 校验主体存在性：customer 头必须在 `customers` 表中，merchant 头必须在 `merchants` 表中，否则返回 `401 UNAUTHENTICATED`；接口角色仍由控制器/应用服务按主体类型校验，不符返回 `403 FORBIDDEN`。

### 内部接口令牌

`/internal/v1/**` 由 `InternalTokenInterceptor` 统一要求 `X-Internal-Token`，期望值来自环境变量 `INTERNAL_BACKEND_TOKEN`，使用固定长度摘要的恒定时间比较；令牌为空时 fail-closed（拒绝所有内部请求）。T-06 起内部目录/库存接口复用该守卫，工具型内部接口同时按接口要求绑定主体；T-07 的客户上下文要求 customer 主体与路径 `customerId` 一致，兴趣查询是 service-only（只需要令牌，不接受模型工具入口）。

## 客户、行为事件与共享 outbox（T-07）

- `GET /api/v1/me`：按当前主体返回资料；customer 返回 `customerId` 所属商家信息和 `locale`，merchant 返回商家名称、时区、币种（`locale=null`）。响应字段见 [`docs/api-and-events.md`](../docs/api-and-events.md) 2.1 节。
- `GET/PUT /api/v1/me/consents`：只允许当前 customer 读写自己的主动触达同意；默认 `granted=false`，只支持 `proactive_outreach` + `in_app`。值变化时同一事务写入 `customer.consent.updated`，值未变化时幂等返回且不重复写事件。
- `POST /api/v1/events`：只接受 customer 主体，成功返回 `202 Accepted`；`eventId` 为业务幂等键。事件写入 `events` 表（`event_type=behavior.event.recorded`），同一行保存 outbox 状态。白名单事件类型、属性字段、必填商品/规格引用和 `202` 语义见 API 契约；非法类型、非法属性或跨商家引用返回 `400 VALIDATION_FAILED`。
- 内部接口：`GET /internal/v1/customers/{customerId}/context`（工具型，需 matched customer 主体与令牌，返回客户资料/时区/同意摘要，不返回 Agent 记忆）；`GET /internal/v1/behavior/interests`（service-only，参数 `variantId`、`since`、`limit`、`cursor`，返回 `customerId`/`lastOccurredAt`，按规格所属商家过滤，不返回联系方式）。
- `OutboxService.append(...)` / `appendIfAbsent(...)` 使用 `Propagation.MANDATORY`，要求调用方已有事务；业务写与事件写一起提交或回滚。`OutboxPublisher` 使用 `FOR UPDATE SKIP LOCKED` 竞争领取 `PENDING` 事件，通过 `RestClient` 向 `${AI_SERVICE_BASE_URL}/internal/v1/events` 发送 `X-Internal-Token: ${INTERNAL_AGENT_TOKEN}`；只有 2xx 标记 `PUBLISHED`，超时/网络错误/非 2xx 递增 `attempts`、记录 `last_error` 并按 `available_at` 退避，达到最大尝试次数后标记 `FAILED`。发布器默认随应用启动并每 5 秒轮询。
- 可通过 Spring 属性覆盖发布器配置（不是新增环境变量）：`app.outbox.ai-base-url`（默认 `${AI_SERVICE_BASE_URL:http://localhost:8000}`）、`app.outbox.internal-token`（默认 `${INTERNAL_AGENT_TOKEN:}`）、`app.outbox.poll-interval-ms`（5000）、`app.outbox.initial-delay-ms`（5000）、`app.outbox.batch-size`（20）、`app.outbox.max-attempts`（5）、`app.outbox.backoff-base-ms`（5000）、`app.outbox.backoff-max-ms`（300000）、`app.outbox.timeout-ms`（3000）。本地只验证后端时可临时设置较大的 `app.outbox.poll-interval-ms` 避免轮询。

## 商品与库存接口（T-06）

- 消费者目录（需要 customer 主体）：`GET /api/v1/catalog/products`、`GET /api/v1/catalog/products/{productId}`、`GET /api/v1/catalog/categories`。
- 商家目录与库存（需要 merchant 主体）：`GET /api/v1/merchant/catalog/products`、`GET /api/v1/merchant/catalog/products/{productId}`、`GET /api/v1/merchant/inventory`。
- 内部目录/库存（需要 `X-Internal-Token` 和对应主体）：`GET /internal/v1/catalog/products`、`GET /internal/v1/catalog/products/{productId}`、`GET /internal/v1/merchants/{merchantId}/catalog/products`、`GET /internal/v1/merchants/{merchantId}/catalog/products/{productId}`、`GET /internal/v1/merchants/{merchantId}/inventory`。商家路径的 `merchantId` 必须与当前 merchant 主体一致，否则返回 `403 FORBIDDEN`。
- 可售定义：商品 `status=ACTIVE` 且至少一个规格 `status=ACTIVE`、`available_qty > 0`。消费者列表与详情只返回可售商品，详情只返回 ACTIVE 规格；商家列表与详情返回包含非 ACTIVE 商品在内的全部商家数据；另一商家的商品按不存在处理（`404`）。
- 图片：只根据数据库中的媒体 key 生成 `/media/<key>` URL；不返回外部 URL。
- 应用服务：`CatalogLookupService` 为 T-08 提供规格快照（含订单快照所需的首图 key）；`InventoryService.deduct` 使用行锁原子扣减库存，返回扣减前后值、安全库存与阈值跨越标记，可在 T-08 的同一事务中调用（默认 `REQUIRED` 传播）；`ProductAdminService.updateProduct`、`VariantAdminService.updatePrice`、`InventoryService.adjust` 只供审批执行调用，校验 `base_version` 并递增版本，没有 HTTP 直写接口；T-09 通过 `CatalogLookupService.getProductForAdmin`/`getVariantForAdmin` 读取审批目标快照。
- 响应字段与分页规则见 [`docs/api-and-events.md`](../docs/api-and-events.md) 第 1、2、4 节及 `/v3/api-docs`。

## 购物车、订单与促销（T-08）

- 购物车（customer 主体）：`GET /api/v1/cart`、`POST /api/v1/cart/items`、`PATCH /api/v1/cart/items/{itemId}`、`DELETE /api/v1/cart/items/{itemId}`、`POST /api/v1/cart/checkout-handoff`。写操作成功返回完整购物车；客户端传来的价格等未知字段被忽略，金额始终来自当前规格价格与有效促销。同一客户 + 规格再次加购时数量累加；加购/改数量校验商品可售、币种与当前库存但不占库存；条目必须属于当前客户。空购物车返回 0 金额、商家币种、`promotion=null`。
- 促销引擎：`marketing_items` 由 `MarketingItem` 实体映射；`PromotionRuleValidator` 提供严格 allowlist 校验，`PromotionService.validateRule` 返回归一化规则供 T-09 的 `PROMOTION_UPSERT` 复用；`PromotionService.chooseBestPromotion` 只选择状态 `ACTIVE`、处于 `[startsAt, endsAt)` 有效期且满足门槛的单个最佳促销。规则、舍入、平手顺序（折扣最大 → `endsAt` 更早 → UUID 字符串更小）已写入 `docs/domain-model.md` 2.3。T-09 通过 `PromotionService.listByKind`、`listPage`、`findById`、`countActive` 提供促销读取、分页与计数能力。
- 结账交接只返回 `${FRONTEND_BASE_URL}/checkout`，不创建订单、不扣库存、不写事件、不发起支付或预留。URL 由 `app.frontend.base-url`（默认取环境变量 `FRONTEND_BASE_URL`，缺省 `http://localhost:5173`）生成；前端 `/checkout` 路由负责演示确认页。
- 订单：`POST /api/v1/orders` 必须带 `Idempotency-Key`（1–200 字符），成功新订单返回 `201`，同客户重复键返回原订单 `200`（不重复扣库存/事件）；同键被其他客户使用返回 `409 IDEMPOTENCY_CONFLICT`；空购物车返回 `409 CONFLICT`。订单在事务内按规格 ID 固定顺序调用 `InventoryService.deduct` 行锁扣减，重新读取扣减后的规格快照生成 `orders.items` JSONB（含 `imageKey`/标题/单价/数量/小计/币种），状态 `CONFIRMED`，清空购物车。使用 PostgreSQL 事务级 advisory lock 串行化同一幂等键与同一客户的并发下单。
- 订单查询：`GET /api/v1/orders`（`limit`/`cursor`，按 `createdAt` 降序、ID 降序）、`GET /api/v1/orders/{orderId}`；只能访问当前客户订单，其他订单按不存在返回 `404`。响应中的 `imageUrl` 由快照 `imageKey` 生成。
- 内部工具：`/internal/v1/customers/{customerId}/cart` 系列、`GET/POST /internal/v1/customers/{customerId}/orders`、`GET /internal/v1/orders/{orderId}`；均需要 `X-Internal-Token` 和匹配的 customer 主体。公开与内部订单创建都要求 `Idempotency-Key`。
- 事件：购物车实际变更写 `cart.updated`（`reason`：`ITEM_ADDED`/`ITEM_QUANTITY_UPDATED`/`ITEM_REMOVED`；订单清空购物车写 `ORDER_PLACED`）；新订单写 `order.placed`；库存扣减跨越 0 或安全库存阈值时写 `inventory.level.changed`（`reason=ORDER_DEDUCTION`）。事件与订单/库存/购物车变更在同一事务写入 `events` outbox；幂等重放和失败事务不产生新事件。购物车条目写接口目前不单独持久化 `Idempotency-Key`，AI 工具/调用方需对购物车写调用做重放保护。
- 促销规则与选择逻辑、响应字段、事件最小载荷见 [`docs/api-and-events.md`](../docs/api-and-events.md) 与 [`docs/domain-model.md`](../docs/domain-model.md) 2.3 节。

## 商家经营分析与变更审批（T-09）

- 商家读取（merchant 主体）：`GET /api/v1/merchant/analytics/overview?from=&to=`、`/analytics/products`、`/promotions`、`/campaigns`、`/policies`。时间范围必须为 ISO 8601 UTC 且 `from < to`；GMV/订单数/销量按 `[from,to)` 内 `CONFIRMED` 订单（按 `orders.created_at`）计算；低库存规格数、待审批变更数、活跃促销/活动数是请求时刻的实时快照。无订单时销售指标为 0、商品表现为空数组；响应始终带 `definitions`。促销/活动支持 `limit`/`cursor` 并返回 `{items,nextCursor}`；政策返回 `[{type,title,body}]`。
- 内部商家读取（`X-Internal-Token` + 与路径一致的 merchant 主体）：`/internal/v1/merchants/{merchantId}/analytics/overview|products`、`/promotions`、`/campaigns`、`/policies`、`/context`。`context` 返回商家资料及政策；`GET /api/v1/store-policies` 与 `/internal/v1/store-policies` 按 customer 主体读取其所属商家政策。
- 变更入口：公开 `GET/POST /api/v1/merchant/changes`、`GET /api/v1/merchant/changes/{changeId}`、`POST .../{id}/approve|reject`；内部 `POST/GET /internal/v1/merchants/{merchantId}/changes`、`GET .../{id}`。公开创建记录 `HUMAN`、内部创建记录 `AGENT`，两者都只创建 `PENDING`；内部没有批准/拒绝端点。批准/拒绝只接受人工 merchant 主体，带非空 `X-Internal-Token` 的公开批准/拒绝请求返回 403。`requested_by_id` 当前记录 merchant ID。
- `CreateStagedChangeRequest` 的 `changeType` 支持 `PRODUCT_UPDATE`、`VARIANT_PRICE_UPDATE`、`INVENTORY_ADJUST`、`PROMOTION_UPSERT`、`CAMPAIGN_UPSERT`；`ChangePayloadParser` 做严格 allowlist 解析并在创建和批准时都执行。商品/规格/已有营销项变更必须提供 `targetId` 与 `baseVersion`；新建促销/活动省略二者；创建时校验目标当前版本，批准时再次校验。详细 schema 与错误码见 [`docs/api-and-events.md`](../docs/api-and-events.md) 和 [`docs/domain-model.md`](../docs/domain-model.md) 2.4。
- 创建使用 `Idempotency-Key`（1–200）和数据库 advisory lock：同商家重试返回原变更（200），跨商家复用键返回 `409 IDEMPOTENCY_CONFLICT`；变更加唯一键兜底。批准/拒绝也要求 `Idempotency-Key`，但决定幂等以变更行锁 + 状态为准：重复相同决定返回当前详情且无第二次副作用，相反决定/终态冲突返回 409；默认 48 小时过期，过期在第一次决定尝试时持久化为 `EXPIRED` 并返回 409。
- 审批执行：`StagedChangeService` 在变更行锁内校验状态、到期、目标和版本，调用 `ProductAdminService.updateProduct`、`VariantAdminService.updatePrice`、`InventoryService.adjust`、`MarketingAdminService.create/update`，写 `decided_by`/`decided_at`/`applied_at`/`decision_note`，并在同事务通过 `OutboxService` 写适用事件（`price.changed`、`inventory.level.changed` reason `INVENTORY_ADJUST`、`promotion.activated`）。T-09 新增 `OrderAnalyticsService`、`StagedChangePreviewBuilder`、`MerchantAnalyticsService`、`MerchantReadService` 等；目标应用服务均校验 `base_version` 并递增目标版本。变更详情在 `PENDING` 时返回目标当前快照与最小 diff，终态不返回预览。审批/拒绝/变更响应字段见契约文档。
- T-09 测试：默认单元测试 `ChangePayloadParserTest`（五类严格 payload）；`MerchantOperationsApprovalIT` 覆盖分析指标/零值/时间范围/定义、商家读取与政策隔离、五类变更校验与幂等、审批应用与事件/审计、拒绝/过期/版本冲突/权限、并发审批最多一个成功。

## 环境变量

变量名均来自根目录 [`.env.example`](../.env.example)；密钥和连接串只写在本机 `.env` 或部署环境，不入库。

| 变量 | 当前是否读取 | 说明 |
|---|---|---|
| `SPRING_PROFILES_ACTIVE` | 是 | 本地使用 `local`；测试使用 `test` |
| `BACKEND_PORT` | 是 | 服务端口，未设置时默认 `8080` |
| `SPRING_DATASOURCE_URL` | 是 | JDBC URL，必须指向 `commerce` 库 |
| `SPRING_DATASOURCE_USERNAME` | 是 | 数据库账号 |
| `SPRING_DATASOURCE_PASSWORD` | 是 | 数据库密码 |
| `INTERNAL_BACKEND_TOKEN` | 是 | 校验 `/internal/v1/**` 的 `X-Internal-Token` |
| `COMMERCE_TEST_DATABASE_URL` | 否（仅 `-Ppostgres-it` 测试） | 迁移/约束集成测试用的独立测试库 JDBC URL |
| `COMMERCE_TEST_DATABASE_USERNAME` | 否（仅 `-Ppostgres-it` 测试） | 测试库账号 |
| `COMMERCE_TEST_DATABASE_PASSWORD` | 否（仅 `-Ppostgres-it` 测试） | 测试库密码 |
| `AI_SERVICE_BASE_URL` | 是（T-07 outbox 发布器） | outbox 事件投递目标 |
| `INTERNAL_AGENT_TOKEN` | 是（T-07 outbox 发布器） | 后端调用 AI 服务的服务令牌 |
| `FRONTEND_BASE_URL` | 是（T-08） | 生成结账交接 URL（可被 `app.frontend.base-url` 覆盖） |

## 测试说明

- `./mvnw test` 不启动数据源、Flyway 或 JPA，不依赖本机 PostgreSQL 或 Docker；测试在默认测试配置下运行，公共能力的 MVC 测试使用 `@WebMvcTest` 切片并 mock 数据就绪探针与主体解析器。
- 已覆盖（不依赖数据库）：Problem Details（404、校验错误、类型错误、未预期异常不泄露细节）、`X-Request-Id` 传播、分页默认值与边界、游标编解码、`ActorContext` 合法头/双头/缺失/非法 UUID/非 `local` 拒绝/不存在的 demo 主体拒绝、主体角色与跨主体拒绝、图片 key/URL 安全映射、内部令牌校验、`/healthz` 与 `/readyz`。

### 真实 PostgreSQL 集成测试

默认 `./mvnw test` 不运行 `*IT`。真实 PostgreSQL 集成测试由 `postgres-it` profile 通过 Maven Failsafe 执行，当前测试类为 `CommerceSchemaIT`（迁移/约束）、`CatalogInventoryIT`（T-06 目录/库存，完整 Spring 上下文 + JPA `validate` + MockMvc）、`CustomerBehaviorOutboxIT`（T-07 客户/同意/行为事件/兴趣查询/outbox，真实 PostgreSQL + 本地 stub HTTP server）、`CartOrderPromotionIT`（T-08 购物车/促销/结账/订单/并发与回滚，真实 PostgreSQL + MockMvc）和 `MerchantOperationsApprovalIT`（T-09 商家分析/读取/变更/审批/并发，真实 PostgreSQL + MockMvc）；先按 [`database/README.md`](../database/README.md) 准备独立的 `commerce_test` 数据库并设置 `COMMERCE_TEST_DATABASE_URL`、`COMMERCE_TEST_DATABASE_USERNAME`、`COMMERCE_TEST_DATABASE_PASSWORD`，同时确保已导出 `INTERNAL_BACKEND_TOKEN` 和 `INTERNAL_AGENT_TOKEN`，然后：

```bash
set -a; . ../.env; set +a
./mvnw verify -Ppostgres-it
```

每个集成测试类在 `commerce_test` 中创建独立随机 schema（结束时删除）：`CommerceSchemaIT` 验证重复迁移、9 张业务表、索引与唯一键、默认值、唯一键/外键/CHECK、JSONB 结构、审批与营销约束及并发版本更新；`CatalogInventoryIT` 验证搜索/分类/游标分页、不可售隐藏、图片 URL、商家作用域、内部令牌与主体绑定、库存并发扣减和版本化更新；`CustomerBehaviorOutboxIT` 验证 demo 主体存在性、同意默认值/更新/事件、行为事件白名单与幂等、内部客户上下文鉴权、兴趣查询商家作用域与分页、outbox 事务回滚、stub 5xx/超时重试、请求头令牌、有效载荷信封与失败状态；`CartOrderPromotionIT` 验证购物车服务端金额与最小事件载荷、促销选择/门槛/平手、结账交接无副作用、订单快照/库存扣减/购物车清空、幂等重试与冲突、订单列表游标分页、存储失败整体回滚、并发最后一件仅一个成功、内部接口令牌与主体绑定；`MerchantOperationsApprovalIT` 验证经营指标/零值/时间范围/定义、促销活动与政策上下文分页及商家隔离、五类变更 payload 严格校验与创建幂等、审批应用/审计字段/事件、拒绝/过期/版本冲突/权限、内部无批准端点、重复决定与并发审批最多一个成功。它们不读取或修改业务库中的既有表。

## 配置说明

- `application.yml`：端口、数据源环境变量占位、Flyway、JPA `ddl-auto=validate`、禁用静态资源映射并让未匹配路径抛异常（统一进入 Problem Details 处理）、Actuator health/info、springdoc、ECS JSON 日志。
- `application-local.yml`：结构化日志环境标记为 `local`；demo 身份解析由 `@Profile("local")` 的 bean 负责，不依赖配置开关。
- `application-test.yml`：测试环境的日志级别与环境标记；默认测试不连接数据库。
- T-07 的 outbox 发布器默认启用（`@EnableScheduling`），Spring 属性 `app.outbox.*` 的可选覆盖见“客户、行为事件与共享 outbox（T-07）”一节；`AI_SERVICE_BASE_URL` 与 `INTERNAL_AGENT_TOKEN` 只从环境变量读取。
- T-08 的结账交接 URL 由 `app.frontend.base-url` 生成，默认从环境变量 `FRONTEND_BASE_URL` 取（缺省 `http://localhost:5173`），再拼接 `/checkout`。
- 不在仓库中写入密码、令牌或 API Key。

## 已知限制

- 已完成工程初始化、公共能力、`commerce` 数据模型迁移/约束测试、商品/库存、客户/行为事件/outbox、购物车/订单/促销、商家经营读取与变更审批后端。
- 没有生产级认证；非 `local` profile 对所有需要主体解析的请求返回 401。
- 购物车条目写接口（加购/改数量/删除）未在后端单独持久化 `Idempotency-Key`；订单创建与后续审批变更强制校验幂等键，AI 工具/调用方需对购物车写操作做重放保护。
- 审批/拒绝的 `Idempotency-Key` 必填，但决定幂等采用“变更行锁 + 状态”语义，不单独持久化决定幂等键；重复相同决定返回当前详情且不产生第二次副作用。过期状态在首次批准/拒绝尝试时落库，没有后台过期扫描任务。
- 公开与内部变更的 `requested_by_id` 当前均记录 merchant ID；尚无 Agent 会话 ID 绑定，后续由会话上下文扩展时需更新契约。
- 店铺政策首版只读，只从 `merchants.policies` 输出，不提供商家直接写政策的 API；后续若允许编辑必须扩展审批变更类型。
- 首版只应用单个最佳购物车级促销，不支持叠加；订单确认后即 `CONFIRMED`，不实现取消、退款、支付或履约，因此没有相应状态迁移接口。
- outbox 发布器默认启用；AI 服务不可达时会按退避重试并在达到最大尝试次数后标记 `FAILED`，不会自动重放 `FAILED` 事件；本地只验证后端时可通过 `app.outbox.poll-interval-ms` 暂缓轮询。
- 后端通过 `spring.web.resources.add-mappings=false` 不提供静态资源，商品图片 `/media/products/**` 由前端/Nginx 等静态托管提供（当前演示直接由 `frontend/public/media/products/` 提供）。
- springdoc 接口默认启用；生产环境需按部署策略关闭或限制 `/v3/api-docs`、`/swagger-ui/**`。
- 尚未包含 AI 服务、前端、容器、Nginx 和 CI（由 T-17 等任务负责）。

## 相关任务

T-01（初始化）、T-04（数据库）、T-06/T-07/T-08/T-09（领域与审批）、T-17（集成与演示）。任务卡见 [`tasks/cards/`](../tasks/cards)。

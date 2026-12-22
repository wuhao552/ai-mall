# 领域模型与数据归属

本文是当前数据库契约。经过 2026-12-22 的精简，数据库共 **14 张表**：13 张核心表和 1 张促销/活动表。

- `commerce` 库：9 张表，其中 8 张核心表 + `marketing_items`。
- `agent` 库：5 张核心表。
- 迁移工具自身的 `flyway_schema_history`（commerce）和 `alembic_version`（agent）不计入这 14 张业务表。
- 旧的 25 表方案已收口，简化对照见第 5 节。

## 1. 归属与通用约定

- **Spring Boot 拥有 `commerce`**：商品、规格与库存、客户、购物车、订单、领域事件/outbox、待审批变更、营销项和店铺政策。
- **AI 服务拥有 `agent`**：会话、消息、记忆、主动动作和事件消费去重。
- 两个数据库之间**不建立外键**；只保存对方实体的 UUID。
- 主键统一使用 UUID，由应用生成。
- 时间使用 `TIMESTAMPTZ`，应用层按 UTC 处理，API 使用带 `Z` 的 ISO 8601。
- 金额使用最小货币单位整数（人民币为“分”），列名以 `_minor` 结尾，同时保存三位货币代码。禁止用浮点数存金额。
- 数据库列使用 `snake_case`；JSONB 内字段使用 `camelCase`。状态、种类等枚举使用英文大写下划线（如 `PENDING`、`APPLIED`）。协议字段保留既有小写值：`conversations.channel` 为 `shopping`/`merchant`，`messages.role` 为 `user`/`assistant`。
- 需要更新时间的表有 `created_at`/`updated_at`；追加型表只保留发生时间或 `created_at`。
- 软删除只在必要时使用；默认使用状态字段或保留历史记录。
- 商家数据都保留 `merchant_id`，即使首版是单商家部署。客户、商品、购物车、订单、事件、审批和营销项都必须按商家隔离。
- 商品图片的文件不存进数据库；数据库只保存媒体 key、替代文本和尺寸。

## 2. `commerce` 库

### 2.1 表清单

| 表 | 关键字段 | 说明 |
|---|---|---|
| `merchants` | `id`, `name`, `timezone`, `currency`, `policies` (jsonb), `created_at`, `updated_at` | 商家与店铺政策；`policies` 是策略对象数组，每项含 `type`、`title`、`body`。首版只有一个商家也可保留租户字段。 |
| `customers` | `id`, `merchant_id`, `display_name`, `locale`, `timezone`, `proactive_opt_in`, `proactive_opt_in_updated_at`, `created_at`, `updated_at` | 客户最小资料。`proactive_opt_in` 是当前唯一的主动触达同意开关，默认 `false`。首次记录同意时写 `proactive_opt_in_updated_at`。 |
| `products` | `id`, `merchant_id`, `title`, `category`, `description`, `images` (jsonb), `attributes` (jsonb), `status`, `version`, `created_at`, `updated_at` | 商品 SPU。`category` 是文本分类，不另建类目树表。`status`：`DRAFT`/`ACTIVE`/`ARCHIVED`。 |
| `product_variants` | `id`, `product_id`, `sku`, `title`, `attributes` (jsonb), `price_minor`, `currency`, `available_qty`, `safety_stock`, `status`, `version`, `created_at`, `updated_at` | SKU 与库存合并在同一行。`sku` 全局唯一；`available_qty` 是当前可售数量，`safety_stock` 是低库存阈值；二者都不能为负。`status`：`ACTIVE`/`INACTIVE`。 |
| `cart_items` | `id`, `customer_id`, `merchant_id`, `variant_id`, `quantity`, `created_at`, `updated_at` | 当前购物车条目；不再有 `carts` 头表。同一客户 + 规格只能有一条，`quantity > 0`。购物车不占库存。 |
| `orders` | `id`, `customer_id`, `merchant_id`, `status`, `subtotal_minor`, `discount_minor`, `total_minor`, `currency`, `items` (jsonb), `idempotency_key`, `created_at`, `confirmed_at`, `cancelled_at`, `updated_at` | 订单与不可变明细快照。`status`：`CREATED`/`CONFIRMED`/`CANCELLED`。`total_minor = subtotal_minor - discount_minor`，`discount_minor` 不超过 `subtotal_minor`。`idempotency_key` 唯一。 |
| `events` | `event_id` (PK), `event_type`, `schema_version`, `occurred_at`, `merchant_id` (nullable), `customer_id` (nullable), `payload` (jsonb), `trace_id`, `status`, `attempts`, `available_at`, `published_at`, `last_error`, `created_at`, `updated_at` | **行为事件与领域事件 outbox 合一**。`event_id` 是幂等键；`status` 为 `PENDING`/`PUBLISHED`/`FAILED`。发布器按 `status` + `available_at` 轮询，失败按 `attempts`/`available_at` 退避。 |
| `staged_changes` | `id`, `merchant_id`, `change_type`, `target_type`, `target_id` (nullable), `proposed_payload` (jsonb), `rationale`, `status`, `requested_by_type`, `requested_by_id`, `idempotency_key`, `base_version` (nullable), `decided_by`, `decided_at`, `applied_at`, `decision_note`, `expires_at`, `created_at`, `updated_at` | 商家写操作的唯一入口。`status`：`PENDING`/`APPLIED`/`REJECTED`/`EXPIRED`；`requested_by_type`：`AGENT`/`HUMAN`；`expires_at` 到期后不能批准。审批决定字段本身就是可追溯记录。 |
| `marketing_items` | `id`, `merchant_id`, `kind`, `name`, `status`, `starts_at`, `ends_at`, `rule` (jsonb), `content` (jsonb), `version`, `created_at`, `updated_at` | 促销和活动合表。`kind`：`PROMOTION`/`CAMPAIGN`；`status`：`DRAFT`/`ACTIVE`/`ENDED`/`CANCELLED`。 |

### 2.2 商品图片

`products.images` 是有序 JSONB 数组；第一项是主图，数组顺序就是展示顺序：

```json
[
  {
    "key": "products/coffee-machine.webp",
    "alt": "意式半自动咖啡机",
    "width": 682,
    "height": 512
  }
]
```

- 数据库只保存相对 `key`，不存二进制、Large Object 或完整 URL。
- 后端/API 用 `key` 生成 `/media/products/...` 形式的 `url` 后再返回；客户端不应自行拼接任意媒体地址。
- 当前演示图片位于 `frontend/apps/storefront/public/media/products/`，授权和来源记录在该目录的 `IMAGE-CREDITS.md`。
- 后续接入商家媒体上传时仍保持 `key` 字段和图片顺序语义，可换成对象存储。
- 商品接口不再使用单个 `image_url` 字段。

### 2.3 关键约束与不变量

- `customers.proactive_opt_in` 默认 `false`；没有明确同意时不得生成或送达客户侧主动触达。当前只持久化这一项主动触达同意（语义为 `proactive_outreach` + `in_app`）；不同用途/渠道的扩展需要新增模型或迁移。
- 商品分类是 `products.category` 文本；可浏览类目由在售商品的分类去重得到，没有独立类目表或类目 ID。
- 商品、规格、营销项创建时从 `version = 1` 开始，任何受审批控制的修改都在同一事务中比较 `base_version` 并递增 `version`。
- 购物车没有独立 `cartId`/`carts` 记录；当前购物车由该客户的 `cart_items` 集合表示，按 `customer_id` + `merchant_id` 定位。加购校验可售与库存，但不预占库存。
- 订单确认时在一个事务中校验库存、扣减 `available_qty`、写入订单并清空对应购物车条目；失败时整体回滚。同一客户相同 `Idempotency-Key` 的重试返回已有订单且不再次扣库存；订单创建使用数据库事务锁串行化同一幂等键和同一客户，并按规格 ID 固定顺序加锁库存行以避免死锁。
- `orders.status` 只允许 `CREATED`/`CONFIRMED`/`CANCELLED`；首版确认后即 `CONFIRMED`。
- `orders.items` 是下单时的不可变快照。当前条目结构：

  ```json
  {
    "productId": "uuid",
    "variantId": "uuid",
    "sku": "SG-LMP-001-WHT",
    "productTitle": "商品标题快照",
    "variantTitle": "规格标题快照",
    "imageKey": "products/desk-lamp.webp",
    "unitPriceMinor": 26900,
    "quantity": 1,
    "lineTotalMinor": 26900,
    "currency": "CNY"
  }
  ```

- `events` 替代旧的 `behavior_events` 与 `outbox_events`。事件业务载荷放在 `payload`，信封字段（类型、发生时间、主体、追踪 ID）用列保存。`status` 从 `PENDING` 到 `PUBLISHED`/`FAILED`；发布器允许多实例竞争，消费端也必须幂等。
- `events` 只存白名单字段；属性中的自由文本按不可信数据处理。`customer.consent.updated` 和审批结果等事件与对应业务变更同事务写入。
- `staged_changes` 只允许：
  - `change_type`：`PRODUCT_UPDATE`、`VARIANT_PRICE_UPDATE`、`INVENTORY_ADJUST`、`PROMOTION_UPSERT`、`CAMPAIGN_UPSERT`；
  - `target_type`：`PRODUCT`、`PRODUCT_VARIANT`、`MARKETING_ITEM`。
  - 新建促销/活动时目标与 `base_version` 可以为空；更新已有目标时必须提供目标和非空基础版本。`target_id` 为空只允许用于促销/活动 upsert。
  - `idempotency_key` 唯一；`rationale` 非空；批准/拒绝只能由人工侧发起，重复决定必须幂等。审批的审计信息保存在 `decided_by`、`decided_at`、`applied_at`、`decision_note`，不再单独建 `audit_logs`。
  - 创建/审批执行/拒绝不能绕过本表；不允许任意 JSON Patch 或直接改业务表的接口。
- 促销规则由后端引擎解释，规则结构当前为：
  - `PERCENT_OFF`：`percentOff`（1–100）、可选 `minSubtotalMinor`、可选 `maxDiscountMinor`；
  - `FIXED_AMOUNT_OFF`：`amountOffMinor`、可选 `minSubtotalMinor`；
  - 活动使用 `kind=CAMPAIGN`，`rule` 可为空对象，展示文案放 `content`。
  - 规则校验由 T-08 的 `PromotionRuleValidator` / `PromotionService.validateRule` 统一提供，T-09 的 `PROMOTION_UPSERT` 必须复用。规则为严格 allowlist：`PERCENT_OFF` 只允许 `type`/`percentOff`/`minSubtotalMinor`/`maxDiscountMinor`，`percentOff` 为 1–100 的整数；`FIXED_AMOUNT_OFF` 只允许 `type`/`amountOffMinor`/`minSubtotalMinor`，`amountOffMinor` 为正整数；`minSubtotalMinor >= 0`，`maxDiscountMinor > 0`；所有金额为最小货币单位整数，未知字段、缺失必填字段、非整数或越界值均返回 `VALIDATION_FAILED`。
  - 只有 `kind=PROMOTION`、`status=ACTIVE` 且处于有效期内的促销参与计算。有效期判定为：`startsAt` 为空或 `startsAt <= now`，且 `endsAt` 为空或 `now < endsAt`（左闭右开，空边界开放）。`DRAFT`/`ENDED`/`CANCELLED`、未开始或已结束的促销不参与。
  - 折扣计算：`PERCENT_OFF` 先判断 `subtotalMinor >= minSubtotalMinor`（缺省为 0），不满足则折扣为 0；否则按整数向下取整计算 `floor(subtotalMinor * percentOff / 100)`，再受 `maxDiscountMinor` 和小计限制。`FIXED_AMOUNT_OFF` 在满足门槛后取 `min(amountOffMinor, subtotalMinor)`。任何折扣不会超过小计；折扣为 0 的促销不应用。
  - 选择规则：同一购物车只应用一个折扣金额最大的促销；折扣平手时选择 `endsAt` 更早者（`endsAt` 为 `null` 视为无限晚，输给任何有结束时间的促销），仍平手则选择 UUID 字符串字典序更小者。购物车和订单的 `subtotalMinor` 为各行 `unitPriceMinor * quantity` 之和，`discountMinor` 为选中促销折扣，`totalMinor = subtotalMinor - discountMinor`。
- 店铺政策保存于 `merchants.policies`，首版只读；不提供绕过审批的商家直写策略接口。后续若允许编辑政策，必须扩展 `staged_changes.change_type` 并走人工审批。

### 2.4 变更 payload、审批与经营指标（T-09）

- 五类变更的 `proposed_payload` 采用严格 allowlist（未知字段、缺失必填字段、错误类型或越界值均拒绝）：

  | changeType | 允许字段 | 约束 |
  |---|---|---|
  | `PRODUCT_UPDATE` | `title`、`description`、`category`、`attributes`、`status` | 至少一个字段；`title`/`category` 非空；`status` 为 `DRAFT`/`ACTIVE`/`ARCHIVED` |
  | `VARIANT_PRICE_UPDATE` | `priceMinor`、`currency` | 两者必填；`priceMinor >= 0` 整数；`currency` 为三位大写币种且必须等于商家币种 |
  | `INVENTORY_ADJUST` | `availableQty`、`safetyStock` | 至少一个；绝对值，均 `>= 0` 整数 |
  | `PROMOTION_UPSERT` | `name`、`status`、`startsAt`、`endsAt`、`rule`、`content` | `name`/`content`/`rule` 必填；`rule` 必须通过 T-08 `PromotionRuleValidator`；`status` 为 `DRAFT`/`ACTIVE`/`ENDED`/`CANCELLED`；同时提供时间时 `endsAt > startsAt` |
  | `CAMPAIGN_UPSERT` | `name`、`status`、`startsAt`、`endsAt`、`rule`、`content` | `name`/`content` 必填；`rule` 省略/null 或必须是空对象；时间约束同上 |

- 目标类型必须与 `changeType` 匹配：商品信息 → `PRODUCT`，价格/库存 → `PRODUCT_VARIANT`，促销/活动 → `MARKETING_ITEM`。商品、规格和已有营销项的变更必须提供 `targetId` 与正整数 `baseVersion`，创建时校验当前商家归属且目标当前版本等于 `baseVersion`；新建促销/活动必须省略 `targetId`/`baseVersion`。创建成功后目标版本变化不会自动更新 `staged_changes.base_version`，批准时再次比较，过期版本返回 `409 STALE_TARGET_VERSION` 并回滚。营销项新建/更新由 `MarketingAdminService` 执行，新建从 `version=1` 开始，更新在同一事务内校验 `baseVersion` 并递增版本。
- `staged_changes` 由公开入口 `HUMAN` 或内部入口 `AGENT` 创建，初始且只能为 `PENDING`；`requested_by_id` 当前记录 merchant ID（尚无会话 ID 绑定）。单条变更的默认有效期为创建后 48 小时；到期后第一次决定尝试在同一事务内标记 `EXPIRED` 并返回 `409`，不修改目标；当前没有后台过期扫描，因此尚未尝试决定的过期记录在列表/详情中可能仍显示 `PENDING`，但绝不会被批准应用。
- 批准/拒绝使用公开人工 merchant 端点，接受 `Idempotency-Key` 但决定幂等以行锁 + 状态为准：已 `APPLIED` 的再次批准、已 `REJECTED` 的再次拒绝返回当前详情且无第二次副作用；相反决定或对 `EXPIRED` 的决定返回冲突。审批行锁与目标应用服务的行锁/版本校验共同保证同一变更、同一目标并发下最多一个结果成功。
- 批准事务内依次校验状态、到期和 `base_version`，调用 T-06/T-08 应用服务（商品更新、价格更新、库存调整、营销项 upsert）处理目标，写入 `decided_by`/`decided_at`/`applied_at`/`decision_note` 并置 `APPLIED`；拒绝只写 `decided_by`/`decided_at`/`decision_note` 并置 `REJECTED`。不存在直接编辑商品、价格、库存、促销、活动或店铺政策的 HTTP 接口，也不存在内部批准/拒绝端点。
- 审批成功时事件与目标、版本、变更状态同事务写入 outbox：`price.changed`（价格或币种实际变化时）、`inventory.level.changed`（`availableQty`/`safetyStock` 实际变化时，`reason=INVENTORY_ADJUST`）、`promotion.activated`（`PROMOTION_UPSERT` 结果为 `ACTIVE` 时）。商品更新、活动 upsert、拒绝、过期、版本冲突和重复决定不写事件。
- 经营分析口径：GMV、订单数、销量按 `[from,to)`（UTC，`orders.created_at`）内 `status=CONFIRMED` 的订单及其 `items` JSONB 快照确定性计算；无订单时销售指标为 0、商品表现为空数组。低库存规格数、待处理变更数、活跃促销/活动数是请求时刻的实时快照，不随 `from`/`to` 变化；低库存按全部规格的 `available_qty <= safety_stock` 计数，活跃促销/活动要求 `status=ACTIVE` 且处于有效期。指标定义随响应返回，指标不落固定表。

### 2.5 首版不做/预留

- 不建地址、支付、发货、退款、发票与评价表。
- 不建类目树、图片表、购物车头表、订单明细表、审计日志表、独立促销/活动表。
- 不建多商家佣金、结算与入驻表。
- 经营指标由查询计算，不单独建固定指标表。

## 3. `agent` 库

### 3.1 表清单

| 表 | 关键字段 | 说明 |
|---|---|---|
| `conversations` | `id`, `channel`, `customer_id` (nullable), `merchant_id` (nullable), `title`, `status`, `last_message_at`, `created_at`, `updated_at` | `channel` 为 `shopping`/`merchant`；`status` 为 `ACTIVE`/`ARCHIVED`。主体绑定在创建时确定，之后不允许由工具修改。 |
| `messages` | `id`, `conversation_id`, `role`, `parts` (jsonb), `meta` (jsonb), `client_message_id` (nullable), `created_at` | 会话消息历史。`parts` 是数组，保存文本片段和结构化 UI 块；`meta` 是内部运行摘要对象。同一会话内非空 `client_message_id` 唯一。 |
| `memory_facts` | `id`, `subject_type`, `subject_id`, `fact_key`, `value` (jsonb), `confidence`, `source_type`, `source_id`, `status`, `sensitivity`, `expires_at`, `created_at`, `updated_at` | 记忆事实。`subject_type`：`CUSTOMER`/`MERCHANT`；`status`：`ACTIVE`/`INVALIDATED`/`DELETED`；`sensitivity`：`LOW`/`MEDIUM`/`HIGH`。`source_type`/`source_id` 必填。 |
| `proactive_actions` | `id`, `subject_type`, `subject_id`, `trigger_type`, `dedupe_key`, `status`, `title`, `body`, `payload` (jsonb), `deep_link`, `policy_version`, `reason`, `scheduled_at`, `delivered_at`, `expires_at`, `created_at`, `updated_at` | 主动动作记录。`subject_type` 同上；`status`：`SUPPRESSED`/`SCHEDULED`/`DELIVERED`/`ACKED`/`DISMISSED`/`EXPIRED`/`FAILED`。被抑制的动作也保留原因。 |
| `processed_events` | `event_id` (PK), `event_type`, `processed_at`, `outcome` | 跨服务事件幂等消费表；`outcome` 记录处理结果或错误摘要。 |

### 3.2 关键约束与不变量

- `conversations`：`shopping` 必须有 `customer_id` 且 `merchant_id IS NULL`；`merchant` 必须有 `merchant_id` 且 `customer_id IS NULL`。两条规则由 CHECK 约束在数据库层强制。
- `messages.parts` 必须是 JSON 数组，`messages.meta` 必须是 JSON 对象；不保存模型生成的任意 HTML。`messages.meta` 用于运行摘要（例如 `provider`、`model`、`finishReason`、`usage`、`traceId` 等），`messages.parts` 可以携带脱敏后的工具状态摘要。旧的 `agent_runs` 和 `tool_calls` 表不再单建。
- `memory_facts` 必须有来源（`source_type`、`source_id`），`confidence` 在 `[0, 1]`；允许被查询和删除/失效的记忆。同一主体 + 同一 `fact_key` 只能有一条 `ACTIVE` 记录（部分唯一索引）；旧值通过状态或历史记录保留。具体事实键白名单、敏感信息过滤和合并规则由 T-11 实现并写入文档；当前演示数据使用 `MESSAGE` 作为来源类型。
- `proactive_actions.dedupe_key` 唯一，必须覆盖“主体 + 触发类型 + 触发事实 + 时间窗口”；同一事实不重复触达。动作必须过同意、频控、静默时段、去重与新鲜度检查；客户侧未同意时只能记录为 `SUPPRESSED`（例如 `reason=CONSENT_MISSING`）。`deep_link` 只能是服务端生成的白名单内部路径。为排期扫描建立 `(status, scheduled_at)` 索引。
- `processed_events` 的主键就是 `event_id`；成功消费时记录 `processed_at`/`outcome`。处理失败不得永久标记成功，重试与失败需要可观测。
- Agent 库不建跨库外键；`conversations.customer_id`、`merchant_id`、`memory_facts.subject_id`、`proactive_actions.subject_id` 均只保存 UUID 值。

## 4. 跨服务、事件与安全边界

- AI 服务只能通过 Spring Boot 的 `/internal/v1/**` 读取或改变业务状态，不能连接 `commerce` 数据库。Spring Boot 不访问 `agent` 数据库。
- 业务事实（价格、库存、优惠、订单状态、经营指标）只能由 Spring Boot 返回；AI 只能在事件消费或用户回合后按需重新读取并组织内容。
- `events` 的名称和载荷由 [`api-and-events.md`](api-and-events.md) 维护；AI 用 `processed_events` 去重，事件只保证至少一次投递。
- 不保存密钥、令牌、支付信息、完整联系方式或健康/精确住址等敏感数据。模型回合摘要和日志必须脱敏。

## 5. 从旧模型到精简模型

旧方案为 `commerce` 18 张表 + `agent` 7 张表（共 25 张）。本次精简为 9 + 5 张（共 14 张）：

| 旧的表/字段 | 当前处理 |
|---|---|
| `categories` | 改为 `products.category` 文本；浏览类目由在售商品去重得到，不建类目树表。 |
| `customer_consents` | 合并为 `customers.proactive_opt_in` + `proactive_opt_in_updated_at`。 |
| `store_policies` | 合并为 `merchants.policies` JSONB 数组。 |
| `inventory` | 合并为 `product_variants.available_qty` 和 `safety_stock`；去掉 `reserved_qty`。 |
| `carts` | 移除购物车头表；当前购物车由 `cart_items` 的客户/商家归属表示，不再提供独立 `cartId`。 |
| `order_items` | 合并为 `orders.items` JSONB 快照。 |
| `promotions` + `campaigns` | 合并为 `marketing_items`，用 `kind` 区分促销和活动。 |
| `behavior_events` + `outbox_events` | 合并为 `events`；行为事实和 outbox 状态共享同一行。 |
| `audit_logs` | 移除；审批记录保留在 `staged_changes` 的请求人、决定人、决定时间、应用时间和决定备注字段。 |
| `agent_runs` + `tool_calls` | 移除；运行/工具摘要写入 `messages.meta`/`messages.parts` 和结构化日志。 |
| `products.image_url` | 改为 `products.images` JSONB 数组，保存媒体 key 与展示元数据。 |
| `product_variants` 的库存 | 不再单独连接 `inventory` 表；库存与价格、版本同在规格行。 |

## 6. 迁移与种子

- `commerce` 使用 Flyway，当前基线为 [`V1__commerce_core.sql`](../backend/src/main/resources/db/migration/V1__commerce_core.sql)。
- `agent` 使用 Alembic：`0001_baseline`（空基线）之后追加 [`0002_agent_core_tables.py`](../ai-agent/alembic/versions/0002_agent_core_tables.py)。
- 迁移一旦应用到共享环境，不得重写历史；只能追加迁移。字段、约束、事件或 API 变更必须同步更新本文和 [`api-and-events.md`](api-and-events.md)。
- 演示数据不属于 DDL；加载脚本在 [`database/seeds/load_demo_data.py`](../database/seeds/load_demo_data.py)，操作说明见 [`database/README.md`](../database/README.md)。种子中的固定主体 ID、商品、图片、会话和主动动作全部是虚构演示数据。
- 另提供由同一迁移和种子生成的 SQL 快照 [`database/snapshots/`](../database/snapshots/README.md)，面向 PostgreSQL 16+；它用于快速导入演示库，不替代迁移，schema 或演示数据变更后需要重新生成。

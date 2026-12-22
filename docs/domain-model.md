# 领域模型与数据归属

本文是 T-04（`commerce` 库）和 T-05（`agent` 库）的初始数据契约。字段清单是实现基线；若任务中发现必须调整，先更新本文并在任务交付中说明影响。

## 1. 归属与通用约定

- **Spring Boot 拥有 `commerce`**：商品、库存、客户、同意、购物车、订单、促销、活动、店铺政策、经营数据、待审批变更、审计、outbox。
- **AI 服务拥有 `agent`**：会话、消息、Agent 运行、工具调用、记忆、主动动作、事件消费去重。
- 两库之间没有外键，只保存对方实体的 UUID。
- 主键统一使用 UUID，由应用生成；需要有序查询时同时依赖时间字段。
- 时间使用 `TIMESTAMPTZ`，在应用层以 UTC 处理，API 使用 ISO 8601。
- 金额使用最小货币单位整数（人民币为“分”），列名以 `_minor` 结尾；同时保存三位货币代码。禁止使用浮点数存金额。
- 状态、类型等枚举使用英文大写下划线值；数据库约束和 API DTO 使用同一组值。
- 每张业务表至少包含 `created_at`、`updated_at`；追加型表可以只保留 `created_at`/发生时间。
- 软删除只在确有必要时使用；默认用状态或保留历史记录。

## 2. `commerce` 库

### 2.1 实体清单

| 表 | 关键字段 | 说明 |
|---|---|---|
| `merchants` | `id`, `name`, `status`, `timezone`, `currency`, `created_at`, `updated_at` | 首版单商家部署，但所有数据保留 `merchant_id` |
| `categories` | `id`, `name`, `slug`, `parent_id`, `sort_order` | 类目树；首版可只使用一层 |
| `products` | `id`, `merchant_id`, `category_id`, `title`, `description`, `image_url`, `attributes` (jsonb), `status`, `version`, `created_at`, `updated_at` | 商品 SPU；`status` 如 `DRAFT`/`ACTIVE`/`ARCHIVED`；`version` 用于变更审批乐观锁；`image_url` 只接受本地/白名单资源 |
| `product_variants` | `id`, `product_id`, `sku`, `title`, `attributes` (jsonb), `price_minor`, `currency`, `status`, `version`, `created_at`, `updated_at` | SKU；价格存放在规格层，`sku` 唯一；`version` 随价格或属性更新递增 |
| `inventory` | `variant_id` (PK/FK), `merchant_id`, `available_qty`, `reserved_qty`, `safety_stock`, `updated_at`, `version` | 数量不得为负；用于原子扣减和低库存判断 |
| `customers` | `id`, `display_name`, `locale`, `timezone`, `created_at`, `updated_at` | 仅保存首版所需最小资料 |
| `customer_consents` | `id`, `customer_id`, `purpose`, `channel`, `granted`, `updated_at`, `source` | 首版至少支持 `purpose=proactive_outreach`、`channel=in_app`；同一客户+用途+渠道唯一 |
| `store_policies` | `id`, `merchant_id`, `policy_type`, `title`, `body`, `updated_at` | 店铺政策（配送、退换等）；首版只读，编辑可后续扩展 |
| `carts` | `id`, `customer_id`, `merchant_id`, `status`, `created_at`, `updated_at` | 每位客户每商家最多一个 `ACTIVE` 购物车 |
| `cart_items` | `id`, `cart_id`, `variant_id`, `quantity`, `created_at`, `updated_at` | 只存数量，金额由服务端按当前规则计算；同一购物车+规格唯一 |
| `orders` | `id`, `customer_id`, `merchant_id`, `status`, `subtotal_minor`, `discount_minor`, `total_minor`, `currency`, `idempotency_key`, `created_at`, `confirmed_at`, `cancelled_at` | `status`：`CREATED`/`CONFIRMED`/`CANCELLED`；总额为快照 |
| `order_items` | `id`, `order_id`, `product_id`, `variant_id`, `product_title_snapshot`, `variant_title_snapshot`, `unit_price_minor`, `quantity`, `line_total_minor`, `currency` | 下单时快照商品标题、规格和单价 |
| `promotions` | `id`, `merchant_id`, `name`, `status`, `starts_at`, `ends_at`, `rule` (jsonb), `version`, `created_at`, `updated_at` | 规则由后端促销引擎解释；不把规则解释交给模型 |
| `campaigns` | `id`, `merchant_id`, `name`, `channel`, `status`, `goal`, `content` (jsonb), `starts_at`, `ends_at`, `version`, `created_at`, `updated_at` | 营销活动；首版不负责实际外部投放 |
| `behavior_events` | `id`, `event_id` (unique), `customer_id` (nullable), `session_id`, `event_type`, `merchant_id`, `product_id` (nullable), `variant_id` (nullable), `properties` (jsonb), `occurred_at`, `received_at` | 追加写入；`event_id` 幂等；不保存不必要的敏感字段 |
| `outbox_events` | `id`, `event_id` (unique), `type`, `aggregate_type`, `aggregate_id`, `payload` (jsonb), `status`, `attempts`, `available_at`, `published_at`, `last_error`, `created_at` | 业务事务内写入；发布器轮询并投递到 AI |
| `staged_changes` | `id`, `merchant_id`, `change_type`, `target_type`, `target_id` (nullable), `proposed_payload` (jsonb), `rationale`, `status`, `requested_by_type`, `requested_by_id`, `idempotency_key`, `base_version` (nullable), `decided_by`, `decided_at`, `applied_at`, `decision_note`, `expires_at`, `created_at`, `updated_at` | 状态：`PENDING`/`APPLIED`/`REJECTED`/`EXPIRED`；创建时记录目标版本；`requested_by_type` 为 `AGENT`/`HUMAN`；新建活动/促销时目标与基础版本可为空 |
| `audit_logs` | `id`, `actor_type`, `actor_id`, `action`, `target_type`, `target_id`, `metadata` (jsonb), `created_at` | 审批和其他敏感动作的审计记录 |

补充约束：

- `outbox_events` 的 `status` 至少区分待发送、已发送和失败；轮询用 `available_at` 做退避，避免同一事件被多个实例重复发布。
- `staged_changes.idempotency_key` 唯一；批准操作只允许从 `PENDING` 进入 `APPLIED`/`REJECTED`，并检查 `base_version` 是否与目标当前版本一致。
- 新建促销或活动时 `target_id`、`base_version` 为空，由执行器创建新实体；更新已有目标时必须填写二者并校验版本（无版本目标的变更类型不允许）。
- 商品、规格、促销、活动在创建和任何更新时递增 `version`；审批执行在同一事务中比较 `base_version` 并递增目标 `version`。
- `staged_changes.expires_at` 到期后不能再批准，状态可懒更新或在清理任务中更新为 `EXPIRED`。
- `orders.idempotency_key` 唯一，避免重复提交产生重复订单。
- `cart_items.quantity` 必须大于 0；加购时校验规格可售与库存是否足够（不在购物车阶段占用库存）。
- 购买成功（订单确认）时，在订单事务中原子扣减库存并防止超卖；任何一步失败则回滚。
- `customer_consents` 的默认值为无同意：没有明确记录时不得假设用户同意主动触达。
- `behavior_events` 只保存受限白名单字段；属性中的自由文本按不可信数据处理。

### 2.2 首版不做/预留

- 不建地址、支付、发货、退款、发票与评价表；
- 不建多商家佣金、结算与入驻表；
- `promotions.rule` 的具体结构由 T-08 定义并写入本文档的更新记录；T-09 的变更类型校验必须复用它；
- 经营指标由查询或后续聚合表提供，不单独建固定指标表；T-04 只需提供订单、商品、行为等原始数据。

## 3. `agent` 库

### 3.1 实体清单

| 表 | 关键字段 | 说明 |
|---|---|---|
| `conversations` | `id`, `channel`, `customer_id` (nullable), `merchant_id` (nullable), `title`, `status`, `created_at`, `updated_at`, `last_message_at` | `channel` 为 `shopping` 或 `merchant`；主体绑定在创建时确定，之后不可由工具修改 |
| `messages` | `id`, `conversation_id`, `role`, `parts` (jsonb), `client_message_id` (nullable), `created_at` | `role` 为 `user`/`assistant`；`parts` 保存文本和 UI 块，供历史恢复；同一会话内 `client_message_id` 唯一 |
| `agent_runs` | `id`, `conversation_id`, `assistant_message_id`, `agent_role`, `provider`, `model`, `status`, `started_at`, `finished_at`, `latency_ms`, `input_tokens`, `output_tokens`, `cache_read_tokens`, `finish_reason`, `error_code`, `trace_id` | 每次模型回合一条；用于审计、观测和成本分析 |
| `tool_calls` | `id`, `run_id`, `name`, `arguments` (jsonb), `result` (jsonb), `status`, `error_code`, `started_at`, `finished_at` | 记录经过脱敏的工具入参和结果摘要；不得保存密钥 |
| `memory_facts` | `id`, `subject_type`, `subject_id`, `fact_key`, `value` (jsonb), `confidence`, `source_type`, `source_id`, `status`, `sensitivity`, `expires_at`, `created_at`, `updated_at` | 记忆必须有来源；默认允许的 key、敏感级别和校验规则由 T-11 定义 |
| `proactive_actions` | `id`, `subject_type`, `subject_id`, `trigger_type`, `dedupe_key` (unique), `status`, `title`, `body`, `payload` (jsonb), `deep_link`, `policy_version`, `reason`, `scheduled_at`, `delivered_at`, `expires_at`, `created_at` | 状态：`SUPPRESSED`/`SCHEDULED`/`DELIVERED`/`ACKED`/`DISMISSED`/`EXPIRED`/`FAILED`；被抑制的动作也保留用于审计 |
| `processed_events` | `event_id` (PK), `event_type`, `processed_at`, `outcome` | 跨服务事件幂等消费；`outcome` 记录处理结果或错误摘要 |

补充约束：

- `conversations` 中 `shopping` 会话必须绑定 `customer_id`，`merchant` 会话必须绑定 `merchant_id`；两种主体不能交叉。
- `parts` 是消息的结构化内容，例如文本片段、UI 块和工具状态摘要；不得存模型生成的任意 HTML。
- `memory_facts` 的唯一性和合并规则由 T-11 定义（可对“同一主体+同一有效 key”建立部分唯一索引），但保留被替换/过期记录以便追溯。
- `proactive_actions.dedupe_key` 必须覆盖“主体 + 触发类型 + 触发事实 + 时间窗口”的语义；同一事实不重复触达。
- `processed_events` 处理失败时不应永久标记成功；重试与失败状态需可观测。
- 记忆、主动动作与会话中的敏感信息应支持按客户删除/过期，并遵守同意状态。

### 3.2 与 `commerce` 库的关系

- `conversations.customer_id`、`conversations.merchant_id`、`memory_facts.subject_id`、`proactive_actions.subject_id` 指向后端实体，但不建立数据库外键。
- AI 服务通过后端内部 API 校验主体存在和读取其资料；不能通过 id 猜测权限。
- `proactive_actions.payload` 只保存渲染和跳转所需的最小字段；价格、库存等事实在生成时由后端提供，展示前按其有效期规则校验。

## 4. 领域事件

事件类型、载荷字段与生产/消费关系见 [`api-and-events.md`](api-and-events.md)。事件载荷必须包含足以幂等处理的身份与版本信息，但不携带不必要的人信息。

## 5. 数据迁移与演进

- Spring Boot 使用 Flyway，迁移放在 `backend/src/main/resources/db/migration/`。
- AI 服务使用 Alembic，迁移放在 `ai-agent/alembic/versions/`。
- 迁移版本号、文件名和基线由 T-04/T-05 确定；后续任务只能追加迁移，不能修改已应用的迁移。
- 共享环境应用过的迁移如果写错，使用新迁移修复，不重写历史。

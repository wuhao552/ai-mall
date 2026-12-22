# API、事件与 SSE 契约

本文是跨端协作的初始契约。字段和路径在实现前可按任务讨论调整，但调整必须先更新本文；实现后的破坏性变更必须升级路径版本或事件 `schemaVersion`。

## 1. 通用约定

| 项目 | 约定 |
|---|---|
| 基础路径 | Spring Boot 对外 `/api/v1`，Spring Boot 对内 `/internal/v1`，AI 服务对外 `/agent/v1`；健康检查为各服务的 `/healthz`、`/readyz` |
| 数据格式 | JSON；字段使用 camelCase；枚举值使用英文大写下划线或约定的 snake_case |
| 标识 | 实体 ID 为 UUID 字符串 |
| 商品图片 | 数据库只保存 `products.images` 的 key；商品 API 返回 `images` 数组，每项包含服务端生成的 `url`（`/media/products/...`）、`alt`、`width`、`height` |
| 购物车 | 当前购物车按 `customerId` + `merchantId` 定位，没有独立 `cartId`；返回当前客户的 `cart_items` 聚合快照 |
| 时间 | ISO 8601 UTC，例如 `2026-12-22T08:00:00Z` |
| 金额 | 最小货币单位整数，字段以 `Minor` 结尾，同时携带 `currency`（ISO 4217，三位大写） |
| 分页 | 请求 `limit`（默认 20，最大 100）与不透明 `cursor`；返回 `items` 和 `nextCursor`（无下一页为 `null`） |
| 幂等 | `POST /api/v1/orders`、staged change 的创建/批准/拒绝必须带 `Idempotency-Key` 头；其他写操作建议带；事件使用 body 内的 `eventId` |
| 错误 | `application/problem+json`，遵循 RFC 9457，包含 `type`、`title`、`status`、`detail`、`instance`，并附加 `code` 与可选的 `errors` |
| 追踪 | 服务间传播 `X-Request-Id`；模型回合的 `traceId` 记录在 AI 服务的 `messages.meta` 和结构化日志中 |

错误示例：

```json
{
  "type": "https://proactive-commerce.local/errors/conflict",
  "title": "Change cannot be applied",
  "status": 409,
  "detail": "Target inventory changed after this proposal was created.",
  "instance": "/api/v1/merchant/changes/2f1c...",
  "code": "STALE_TARGET_VERSION"
}
```

常用错误码包括 `VALIDATION_FAILED`、`NOT_FOUND`、`CONFLICT`、`STALE_TARGET_VERSION`、`IDEMPOTENCY_CONFLICT`、`DUPLICATE_CLIENT_MESSAGE`、`RATE_LIMITED`、`UNAUTHENTICATED`、`FORBIDDEN`、`METHOD_NOT_ALLOWED`、`SERVICE_UNAVAILABLE` 和 `INTERNAL_ERROR`。SSE 流中的错误使用同一组 `code` 语义。

### 1.1 开发态身份（仅 local profile）

首版不实现生产级认证。为了让前端、后端和 AI 服务并行开发，本地 `local` profile 允许使用 demo 主体请求头：

- `X-Demo-Customer-Id`：消费者主体 UUID（storefront、导购 Agent、购物车、订单）。
- `X-Demo-Merchant-Id`：商家主体 UUID（merchant console、商家 Agent、经营与变更接口）。

受保护请求必须携带且只携带一个主体头；服务端要验证该主体已由种子数据创建，并绑定正确的角色。非 `local` profile 必须忽略这些头并拒绝未认证请求。AI 服务调用工具型内部 API 时，同时携带 `X-Internal-Token` 和对应的 demo 主体头；后端必须重新校验主体，而不是相信 AI 的声明。

AI 服务使用 `AGENT_ENV` 标识运行环境；只有 `AGENT_ENV=local` 接受上述 demo 主体头，其他取值必须拒绝未认证请求（生产认证尚未实现）。

明确标记为 service-only 的内部接口（例如兴趣查询和事件投递）只需要服务令牌，不代表某个终端用户，也不得被包装成模型工具。它们处理跨主体数据时必须自行限制查询范围并记录审计信息。

本地种子约定使用以下两个主体 ID（T-17 的种子数据必须包含它们，前端 `.env.example` 也引用这两个值）：

- 消费者：`00000000-0000-0000-0000-000000000001`
- 商家：`00000000-0000-0000-0000-000000000002`

工具绑定的主体来自会话记录，不能来自模型生成的工具参数。生产部署前必须用正式认证替换这套机制，且内部接口不得暴露到公网。

### 1.2 服务间令牌

| 方向 | 请求头 | 环境变量 | 用途 |
|---|---|---|---|
| AI → Spring Boot `/internal/v1/**` | `X-Internal-Token` | `INTERNAL_BACKEND_TOKEN` | 工具调用与读取内部数据 |
| Spring Boot → AI `/internal/v1/events` | `X-Internal-Token` | `INTERNAL_AGENT_TOKEN` | outbox 事件投递 |

令牌只从环境变量读取。两个方向的令牌不同；比较使用恒定时间比较。首版健康检查不要求令牌。

## 2. 浏览器 → Spring Boot

### 2.1 消费者侧

| 方法与路径 | 用途与要点 |
|---|---|
| `GET /api/v1/catalog/products` | 查询参数 `q`、`category`（分类文本）、`limit`、`cursor`；只返回可售商品摘要，图片在 `images` 中返回 |
| `GET /api/v1/catalog/products/{productId}` | 商品详情：规格、图片、价格、库存可售性、分类和店铺信息 |
| `GET /api/v1/catalog/categories` | 可浏览类目；由在售商品的 `category` 文本去重得到，没有独立类目 ID |
| `GET /api/v1/store-policies` | 店铺政策原文与类型；AI 客服回答必须基于此数据源 |
| `GET /api/v1/cart` | 当前消费者的购物车（`cart_items` 聚合），金额由服务端计算 |
| `POST /api/v1/cart/items` | body：`{ "variantId", "quantity" }`；校验可售与库存；不接受客户端价格 |
| `PATCH /api/v1/cart/items/{itemId}` | body：`{ "quantity" }` |
| `DELETE /api/v1/cart/items/{itemId}` | 删除条目 |
| `POST /api/v1/cart/checkout-handoff` | 返回 `{ "checkoutUrl": "..." }`；不创建订单、不扣款；URL 由服务端生成 |
| `POST /api/v1/orders` | 从当前购物车创建并确认订单；必须带 `Idempotency-Key`；首版为演示性确认，不接支付 |
| `GET /api/v1/orders` | 当前消费者的订单列表 |
| `GET /api/v1/orders/{orderId}` | 订单详情；只能读取自己的订单 |
| `POST /api/v1/events` | 行为事件上报；body 带 `eventId`、`eventType`、`sessionId`、可选的商品/规格 ID 和 `properties`；幂等 |
| `GET /api/v1/me` | 当前 demo/认证主体资料 |
| `GET /api/v1/me/consents` | 主动触达同意状态 |
| `PUT /api/v1/me/consents` | body：`{ "purpose", "channel", "granted" }`；变更后写事件 |

行为事件的 `eventType` 首版白名单：`product_viewed`、`search_performed`、`category_viewed`、`cart_item_added`、`cart_item_removed`、`checkout_handoff_requested`、`assistant_opened`。属性中只放白名单字段，不发送联系方式和自由文本。

当前类目只有 `products.category` 文本，没有类目 ID；`category_viewed` 使用 `properties.category` 携带分类文本。当前主动触达同意存储只支持 `purpose=proactive_outreach`、`channel=in_app` 这一组值；其他组合返回 `VALIDATION_FAILED`。

### 2.2 商家侧

商家侧读取接口都按当前商家主体隔离。商品、价格、库存、促销和活动**没有绕过审批的直接写接口**。

| 方法与路径 | 用途与要点 |
|---|---|
| `GET /api/v1/merchant/analytics/overview` | 时间范围参数 `from`、`to`；销售额、订单数、销量、低库存商品数、待处理变更数等后端计算结果 |
| `GET /api/v1/merchant/analytics/products` | 时间范围内的商品表现；必须返回指标定义 |
| `GET /api/v1/merchant/catalog/products` | 商家商品与规格列表（包括非可售状态） |
| `GET /api/v1/merchant/catalog/products/{productId}` | 商品管理详情 |
| `GET /api/v1/merchant/inventory` | 规格库存与安全库存 |
| `GET /api/v1/merchant/promotions` | 促销列表与规则 |
| `GET /api/v1/merchant/campaigns` | 营销活动列表 |
| `GET /api/v1/merchant/policies` | 店铺政策；首版只读 |
| `GET /api/v1/merchant/changes` | 待审批变更列表；支持 `status`、`limit`、`cursor` |
| `POST /api/v1/merchant/changes` | 人工发起变更建议；body 含 `changeType`、`targetType`、`targetId`、`proposedPayload`、`rationale`；必须带 `Idempotency-Key` |
| `GET /api/v1/merchant/changes/{changeId}` | 变更详情、状态与审计摘要；待审批时返回目标当前快照与服务端计算的最小 diff，供 console 展示 |
| `POST /api/v1/merchant/changes/{changeId}/approve` | 人工批准并应用；可选 body：`{ "note" }`；必须带 `Idempotency-Key`；不允许 Agent 调用 |
| `POST /api/v1/merchant/changes/{changeId}/reject` | 人工拒绝；可选 body：`{ "note" }`；必须带 `Idempotency-Key` |

`changeType` 是服务端 allowlist，初始支持商品信息、规格价格、库存调整、促销、活动五类；具体 payload schema 由 T-09 定义，并同步到本文。批准接口返回结果或 `409`（目标版本过期、状态已变化、幂等键冲突）。批准和拒绝都只允许从 `PENDING` 状态转换，重复决定的处理必须可幂等且可审计。

## 3. 浏览器 → AI 服务

基础路径 `/agent/v1`。除健康和主动/对话接口的主体绑定外，所有会话和动作只能由创建它的主体读取或修改；越权请求返回 `404`，避免泄露资源是否存在。

### 3.1 会话与消息

| 方法与路径 | 用途与要点 |
|---|---|
| `POST /agent/v1/conversations` | body：`{ "channel": "shopping" \| "merchant" }`；服务端从当前主体绑定会话并返回会话对象 |
| `GET /agent/v1/conversations` | 查询参数 `channel`、`limit`、`cursor`；返回当前主体的会话摘要 |
| `GET /agent/v1/conversations/{conversationId}/messages` | 按时间倒序或正序游标返回消息及结构化 `parts`，用于刷新/重连 |
| `POST /agent/v1/conversations/{conversationId}/messages` | body：`{ "content": "...", "clientMessageId": "uuid" }`；响应为 `text/event-stream`；`clientMessageId` 用于防止同一条用户消息被重复处理 |
| `DELETE /agent/v1/conversations/{conversationId}` | 可选，后续扩展；首版未实现时必须返回 404/405，不得伪造成功 |

`shopping` 会话必须绑定 `customer_id`，`merchant` 会话必须绑定 `merchant_id`。创建后主体绑定不可更改；消息体中的任何 ID 都不是切换主体的依据。重复的 `clientMessageId` 不得创建第二条用户消息；服务端完成去重后返回 `409` 且 `code=DUPLICATE_CLIENT_MESSAGE`，客户端应重新读取历史。

**SSE 响应**使用 `Content-Type: text/event-stream`，并设置 `Cache-Control: no-cache`、`X-Accel-Buffering: no`。每个事件包含 `event:` 和 JSON 格式的 `data:`；流结束前最后一条必须是 `turn_complete` 或 `error`。心跳使用注释行 `: keep-alive`。

| 事件 | data 示例/字段 | 说明 |
|---|---|---|
| `text_delta` | `{ "delta": "..." }` | 文本增量 |
| `tool_call` | `{ "toolName": "search_products", "phase": "started" \| "completed" \| "failed" }` | 仅暴露工具名和阶段，不向前端暴露原始参数/结果 |
| `ui` | `{ "blockType": "product_cards", "payload": { ... } }` | 已由服务端校验、补全的结构化展示块 |
| `cart_update` | `{ "cart": { ... } }` | 工具改变购物车后发送完整购物车快照 |
| `change_update` | `{ "change": { ... } }` | 创建或状态变化后的 staged change 快照 |
| `turn_complete` | `{ "messageId": "...", "finishReason": "...", "usage": { "inputTokens": 0, "outputTokens": 0 } }` | 回合正常结束；`messageId` 是持久化的 assistant 消息 ID |
| `error` | `{ "code": "...", "message": "...", "retryable": true }` | 回合失败；流随后关闭，客户端可展示可重试错误 |

历史消息示例（`parts` 是持久化规范，SSE 是传输格式）：

```json
{
  "items": [
    {
      "id": "5a5c...",
      "role": "assistant",
      "createdAt": "2026-12-22T08:00:02Z",
      "parts": [
        { "type": "text", "text": "我找到两款适合...的商品。" },
        { "type": "ui", "blockType": "product_cards", "payload": { "items": [] } }
      ]
    }
  ],
  "nextCursor": null
}
```

`ui` 块类型（前端必须忽略不认识的类型并保留文本内容）：

| blockType | 主要 payload | 用途 |
|---|---|---|
| `product_cards` | 服务端补全的商品/规格摘要、图片 URL、价格、可售性、推荐理由 | 商品推荐 |
| `product_comparison` | 后端补全的对齐属性、价格与差异 | 商品比较 |
| `order_summary` | 订单快照与状态 | 订单查询/客服 |
| `checkout_handoff` | 已由服务端生成的 `checkoutUrl` 与购物车摘要 | 结账交接 |
| `store_policy` | 政策类型、标题、原文 | 店铺政策问答 |
| `cart_snapshot` | 完整购物车快照 | 对话历史中的购物车状态 |
| `change_preview` | 待审批变更、目标差异、状态 | 商家变更建议 |
| `analytics_summary` | 时间范围、指标定义、数据 | 商家经营概览 |
| `inventory_summary` | 规格、库存、安全库存、状态 | 商家库存概览 |

只允许模型通过服务端提供的展示工具引用已读取到的后端实体 ID；块中的名称、价格、库存、URL 等展示字段必须由服务端用最新事实补全，不能直接采用模型自行填写的内容。

### 3.2 主动动作与记忆

| 方法与路径 | 用途与要点 |
|---|---|
| `GET /agent/v1/proactive-actions` | 默认只返回当前主体 `DELIVERED` 且未过期的动作；返回 `items`、`nextCursor`；卡片包含 `id`、`triggerType`、`title`、`body`、`payload`、`deepLink`、`expiresAt` |
| `POST /agent/v1/proactive-actions/{actionId}/ack` | 标记已读；幂等 |
| `POST /agent/v1/proactive-actions/{actionId}/dismiss` | 标记忽略；幂等；不再在默认列表出现 |
| `GET /agent/v1/memories` | 返回当前主体的可见记忆事实与来源摘要、过期时间 |
| `DELETE /agent/v1/memories/{factId}` | 删除/失效一条记忆；幂等；不得影响其他主体 |

主动动作是站内消息，不负责远端推送。商家和消费者使用同一个端点，返回内容由当前主体和会话角色限定。被策略门抑制的动作不会出现在列表中，但会保留在 AI 服务用于审计。

### 3.3 健康检查

- `GET /healthz`：进程存活，不访问外部依赖；返回 `200` 与 `{"status":"ok"}`。
- `GET /readyz`：数据库可用，必要时校验关键依赖；可用时返回 `200` 与 `{"status":"ready"}`，暂不可用时返回 `503` 的 `application/problem+json`，`code` 为 `SERVICE_UNAVAILABLE`。

## 4. AI 服务 → Spring Boot 内部工具接口

所有接口位于 Spring Boot 的 `/internal/v1`，必须携带 `X-Internal-Token`。工具型接口还必须携带由 AI 服务从会话绑定转发的对应主体上下文；service-only 接口（如兴趣查询）只接受服务令牌，不能由模型工具或浏览器调用。接口复用应用服务，不做第二套业务规则。

| 方法与路径 | 用途 |
|---|---|
| `GET /internal/v1/customers/{customerId}/context` | 客户资料、locale/timezone、同意状态摘要；不返回 Agent 记忆 |
| `GET /internal/v1/merchants/{merchantId}/context` | 商家资料、时区/币种、店铺政策摘要 |
| `GET /internal/v1/behavior/interests` | 查询对某规格近期有浏览/加购行为的客户 ID 与时间；参数 `variantId`、`since`、`limit`、`cursor`；仅供主动引擎内部使用，不得注册为模型工具 |
| `GET /internal/v1/store-policies` | 店铺政策 |
| `GET /internal/v1/catalog/products` | 搜索/列商品，参数与消费者公开查询对应 |
| `GET /internal/v1/catalog/products/{productId}` | 商品、规格、价格与可售库存 |
| `GET /internal/v1/customers/{customerId}/cart` | 当前购物车 |
| `POST /internal/v1/customers/{customerId}/cart/items` | 加购；AI 工具必须传入幂等键 |
| `PATCH /internal/v1/customers/{customerId}/cart/items/{itemId}` | 修改数量 |
| `DELETE /internal/v1/customers/{customerId}/cart/items/{itemId}` | 删除条目 |
| `POST /internal/v1/customers/{customerId}/cart/checkout-handoff` | 获取结账交接 URL，不创建支付 |
| `GET /internal/v1/customers/{customerId}/orders` | 订单列表 |
| `GET /internal/v1/orders/{orderId}` | 订单详情（受当前主体约束） |
| `GET /internal/v1/merchants/{merchantId}/analytics/overview` | 经营概览与指标定义 |
| `GET /internal/v1/merchants/{merchantId}/analytics/products` | 商品表现 |
| `GET /internal/v1/merchants/{merchantId}/catalog/products` | 商品管理读取 |
| `GET /internal/v1/merchants/{merchantId}/inventory` | 库存读取 |
| `GET /internal/v1/merchants/{merchantId}/promotions` | 促销读取 |
| `GET /internal/v1/merchants/{merchantId}/campaigns` | 活动读取 |
| `POST /internal/v1/merchants/{merchantId}/changes` | Agent 创建待审批变更；只创建，不能批准 |
| `GET /internal/v1/merchants/{merchantId}/changes` | 变更列表 |
| `GET /internal/v1/merchants/{merchantId}/changes/{changeId}` | 变更详情 |

不存在 Agent 可直接调用的批准/拒绝、直接改库存、直接改价格或直接改商品接口。批准/拒绝对应的公开端点只接受人工 console 的身份上下文。

工具契约的初始清单：

- 导购：`search_products`、`get_product`、`get_customer_context`、`get_cart`、`add_to_cart`、`update_cart_item`、`remove_cart_item`、`request_checkout_handoff`、`list_orders`、`get_order`、`get_store_policy`。
- 导购展示：`present_product_cards`、`present_product_comparison`、`present_order_summary`、`present_checkout_handoff`、`present_store_policy`。
- 商家：`get_analytics_overview`、`get_product_performance`、`list_products`、`get_product`、`list_inventory`、`list_promotions`、`list_campaigns`、`get_staged_changes`、`get_staged_change`、`create_staged_change`、`get_store_policies`。
- 商家展示：`present_change_preview`、`present_analytics_summary`、`present_inventory_summary`。

工具入参不得包含可自由指定的 `customerId`/`merchantId` 作为主体切换开关；客户端在工具执行层从会话绑定注入主体。写工具必须支持幂等。任何工具失败都返回结构化错误，模型不得把失败包装成成功。

## 5. Spring Boot → AI 服务的事件

### 5.1 投递方式

- 入口：`POST /internal/v1/events`，带 `X-Internal-Token`（`INTERNAL_AGENT_TOKEN`）。
- 事件由 Spring Boot 事务性 outbox 发布；至少一次投递。AI 服务按 `eventId` 在 `processed_events` 中去重。
- 接受后返回 `202 Accepted`，body：`{ "accepted": true, "eventId": "..." }`。落库但暂时无法处理时仍应接受并异步处理；确实无法接收时返回 `5xx`，由 outbox 退避重试。
- 事件顺序不保证。消费方在处理前按需重新读取后端最新事实（例如当前价格/库存），不能只依赖事件中的旧值。

事件信封：

```json
{
  "eventId": "3f3c4f8e-...",
  "type": "order.placed",
  "schemaVersion": 1,
  "occurredAt": "2026-12-22T08:00:00Z",
  "subject": { "customerId": "uuid", "merchantId": "uuid" },
  "data": { },
  "traceId": "uuid"
}
```

### 5.2 事件类型

| type | 生产者 | `data` 关键字段 | 主要用途 |
|---|---|---|---|
| `behavior.event.recorded` | 行为事件接收（T-07） | `sessionId`、`eventType`、`productId?`、`variantId?`、`properties?`、`occurredAt` | 浏览/加购/搜索等触发评估 |
| `customer.consent.updated` | 客户模块（T-07） | `customerId`、`purpose`、`channel`、`granted`、`updatedAt` | 立即抑制已退订主体的动作 |
| `cart.updated` | 购物车模块（T-08） | `customerId`、`merchantId`、`itemCount`、`totalQuantity`、`subtotalMinor`、`currency`、`reason`、`updatedAt` | 弃购计时、重复加购去重 |
| `order.placed` | 订单模块（T-08） | `orderId`、`customerId`、`merchantId`、`totalMinor`、`currency`、`occurredAt` | 订单后跟进、停止弃购提醒等 |
| `inventory.level.changed` | 库存/审批执行（T-08、T-09） | `variantId`、`merchantId`、`availableQty`、`previousQty`、`safetyStock`、`reason`、`occurredAt` | 补货、低库存、回补通知 |
| `price.changed` | 商品/审批执行（T-09） | `variantId`、`merchantId`、`oldPriceMinor`、`newPriceMinor`、`currency`、`occurredAt` | 降价提醒、价格相关洞察 |
| `promotion.activated` | 促销/审批执行（T-09） | `promotionId`、`merchantId`、`name`、`startsAt`、`endsAt`、`occurredAt` | 促销匹配主动提醒 |

注意：

- 当前购物车没有独立 `cartId`；`cart.updated` 以 `customerId` + `merchantId` 定位，消费方通过内部购物车接口重新读取条目和金额。
- 库存事件不必为每次数量变化发送；至少要在可用量跨越 0 或安全库存阈值的状态变化时发送。
- 事件产生时写入 outbox 与业务变更在同一个事务中；不要先业务写入再尽最大努力发 HTTP。
- 事件中不得放入完整购物车、联系方式、完整提示词或密钥；只放消费所需的最小字段。
- `behavior/interests` 是跨客户查询，只允许后端内部服务令牌调用，不能被实现为 Agent 工具，也不得返回联系方式；查询结果仍要按商家归属过滤。

### 5.3 outbox 状态机

`events` 表中的 `status` 状态机为 `PENDING → PUBLISHED | FAILED`（可将超过最大重试次数的记录标记为 `FAILED` 并告警）。发布器以 `event_id` 保证幂等，按 `available_at` 退避，允许多实例竞争；消费端也不能假设只收到一次。

## 6. 版本与契约维护

- 2026-12-22 精简数据模型带来的契约调整：类目查询参数由 `categoryId` 改为 `category` 文本；`cart.updated` 移除 `cartId`；`category_viewed` 改用 `properties.category`；模型回合的 `traceId` 记录在 `messages.meta`。对应存储模型见 [`domain-model.md`](domain-model.md)。这些调整尚无已发布客户端，按基线收敛处理。
- 新增可选字段、新的 UI 块类型、新的展示/数据工具属于兼容变更；消费者必须忽略未知字段和未知 UI 块。
- 删除或重命名字段、改变字段语义、改变工具/事件载荷、收紧权限属于破坏性变更；必须升级 `/v2` 或事件 `schemaVersion`，并通知所有执行者。
- 工具和 HTTP 接口的权威机器可读描述由 Spring Boot 的 OpenAPI 与 AI 服务的 OpenAPI 生成；首版契约以本文为人工基线。契约变更需同时更新本文和任务卡中受影响的验收项。

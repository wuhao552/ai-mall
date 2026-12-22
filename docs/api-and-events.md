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
| 错误 | `application/problem+json`，遵循 RFC 9457，包含 `type`、`title`、`status`、`detail`、`instance`，并附加 `code`、`requestId` 与可选的 `errors`；`errors` 每项为 `{ "field": "...", "message": "..." }` |
| 追踪 | 服务间传播 `X-Request-Id`；每个 HTTP 响应都回传该头，请求未携带或值不合法时由服务生成；Problem Details 的 `requestId` 与响应头一致；模型回合的 `traceId` 记录在 AI 服务的 `messages.meta` 和结构化日志中 |

错误示例：

```json
{
  "type": "https://proactive-commerce.local/errors/conflict",
  "title": "Change cannot be applied",
  "status": 409,
  "detail": "Target inventory changed after this proposal was created.",
  "instance": "/api/v1/merchant/changes/2f1c...",
  "code": "STALE_TARGET_VERSION",
  "requestId": "3f3c4f8e-..."
}
```

常用错误码包括 `VALIDATION_FAILED`、`NOT_FOUND`、`CONFLICT`、`STALE_TARGET_VERSION`、`IDEMPOTENCY_CONFLICT`、`DUPLICATE_CLIENT_MESSAGE`、`RATE_LIMITED`、`UNAUTHENTICATED`、`FORBIDDEN`、`METHOD_NOT_ALLOWED`、`NOT_ACCEPTABLE`、`UNSUPPORTED_MEDIA_TYPE`、`SERVICE_UNAVAILABLE` 和 `INTERNAL_ERROR`。未知路径、方法不支持、媒体类型不支持等框架层错误也使用同一 Problem Details 结构，不泄露堆栈或内部异常消息。SSE 流中的错误使用同一组 `code` 语义。

### 1.1 开发态身份（仅 local profile）

首版不实现生产级认证。为了让前端、后端和 AI 服务并行开发，本地 `local` profile 允许使用 demo 主体请求头：

- `X-Demo-Customer-Id`：消费者主体 UUID（storefront、导购 Agent、购物车、订单）。
- `X-Demo-Merchant-Id`：商家主体 UUID（merchant console、商家 Agent、经营与变更接口）。

受保护请求必须携带且只携带一个主体头；服务端要验证该主体已由种子数据创建，并绑定正确的角色。非 `local` profile 必须忽略这些头并拒绝未认证请求。AI 服务调用工具型内部 API 时，同时携带 `X-Internal-Token` 和对应的 demo 主体头；后端必须重新校验主体，而不是相信 AI 的声明。

首版开发态解析的错误语义：缺少主体头返回 `401 UNAUTHENTICATED`；同时携带两个主体头或 UUID 格式非法返回 `400 VALIDATION_FAILED`；`local` profile 下主体 ID 必须存在于对应表（客户在 `customers`、商家在 `merchants`），不存在返回 `401 UNAUTHENTICATED`；非 `local` profile 一律返回 `401 UNAUTHENTICATED`。角色由所用的主体头确定，与接口要求的角色不符时返回 `403 FORBIDDEN`。

当前 T-06 目录/库存接口的角色规则：消费者目录（`/api/v1/catalog/**` 与 `/internal/v1/catalog/**`）只接受 customer 主体；商家目录与库存（`/api/v1/merchant/**`、`/internal/v1/merchants/{merchantId}/...`）只接受 merchant 主体且主体 ID 必须等于路径中的 `merchantId`。角色不符或越权返回 `403 FORBIDDEN`；不存在的资源或不属于当前商家的资源返回 `404 NOT_FOUND`。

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
| `GET /api/v1/catalog/products` | 查询参数 `q`、`category`（分类文本）、`limit`、`cursor`；只返回可售商品摘要，返回结构见“商品目录响应（T-06）” |
| `GET /api/v1/catalog/products/{productId}` | 商品详情：规格、图片、价格、库存可售性、分类和店铺信息；不可售或不存在返回 `404 NOT_FOUND` |
| `GET /api/v1/catalog/categories` | 可浏览类目；由在售商品的 `category` 文本去重得到，返回字符串数组，没有独立类目 ID |
| `GET /api/v1/store-policies` | 返回当前客户所属商家的政策数组 `[{type,title,body}]`；只接受 customer 主体；AI 客服回答必须基于此数据源 |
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

#### 商品目录响应（T-06）

- `GET /api/v1/catalog/products` 返回 `{ "items": [...], "nextCursor": ... }`，按商品 UUID 降序稳定分页；每项为 `{ id, merchantId, title, category, description, images, minPriceMinor, maxPriceMinor, currency }`。只有商品 `status=ACTIVE` 且至少存在一个 `status=ACTIVE`、`available_qty > 0` 的规格时才出现在结果中；`q` 对标题和描述做不区分大小写的包含搜索，`category` 精确匹配分类文本。
- `GET /api/v1/catalog/products/{productId}` 返回 `{ id, merchantId, title, category, description, attributes, images, variants, store }`；`variants` 只包含 ACTIVE 规格，按 SKU 升序，每项为 `{ id, sku, title, attributes, priceMinor, currency, available }`，`available` 表示 `available_qty > 0`；`store` 为 `{ id, name, timezone, currency }`。不可售商品和不存在商品都返回 `404 NOT_FOUND`。
- `GET /api/v1/catalog/categories` 返回可售商品的分类文本去重后的字符串数组。
- `images` 每项为 `{ url, alt, width, height }`；`url` 只由数据库中的媒体 key 生成为 `/media/<key>`（例如 `products/coffee-machine.webp` → `/media/products/coffee-machine.webp`），不接受或返回任意外部 URL。

#### 客户资料、同意与行为事件（T-07）

- `GET /api/v1/me` 返回 `{ actorType, id, merchantId, displayName, locale, timezone, currency }`。客户为 `actorType=CUSTOMER`、`id=customerId`，`locale` 为客户资料中的值；商家为 `actorType=MERCHANT`、`id=merchantId`、`displayName=商家名称`，`locale` 为 `null`。客户响应的 `currency` 取所属商家币种。
- `GET /api/v1/me/consents` 返回 `{ purpose, channel, granted, updatedAt }`，当前只支持 `purpose=proactive_outreach`、`channel=in_app`；默认 `granted=false`、`updatedAt=null`。`GET/PUT /api/v1/me/consents` 都只接受当前 customer 主体；`PUT` 请求体为 `{ purpose, channel, granted }`，只允许修改自己的同意，其他 `purpose`/`channel` 返回 `400 VALIDATION_FAILED`。同意值发生变化时，同一事务写入 `customer.consent.updated` 事件；值未变化时幂等返回当前状态且不重复写事件。
- `POST /api/v1/events` 只接受 customer 主体，成功返回 `202 Accepted` 与 `{ accepted: true, eventId }`；相同 `eventId` 重复上报仍返回 202，但只保存一条 `events` 记录。事件记录同时承担 outbox 状态，`event_type=behavior.event.recorded`，`data` 为 `{ sessionId, eventType, productId?, variantId?, properties?, occurredAt }`，其中 `occurredAt` 由服务端生成。`eventId` 必须为 UUID，`sessionId` 为最长 128 字符的字符串。
- 行为事件属性白名单（未知属性或非法值返回 `400 VALIDATION_FAILED`）：
  - `product_viewed`：无属性；顶层必须至少提供 `productId` 或 `variantId`。
  - `search_performed`：必须提供 `properties.query`（非空字符串，最长 200）；不接受商品/规格 ID。
  - `category_viewed`：必须提供 `properties.category`（非空字符串，最长 100）；不接受商品/规格 ID。
  - `cart_item_added` / `cart_item_removed`：必须提供 `variantId`；`productId` 可选但必须与规格所属商品一致；`properties.quantity` 可选，必须为 1～100000 的整数。
  - `checkout_handoff_requested` / `assistant_opened`：不接受商品/规格 ID，也不接受属性。
  - 顶层的 `productId`/`variantId` 必须存在且属于当前客户所属商家；服务端按规格补全缺失的 `productId`。事件 `subject` 的 `customerId` 来自会话主体，`merchantId` 来自客户所属商家（不信任客户端追加的主体字段）。
- 内部客户上下文 `GET /internal/v1/customers/{customerId}/context` 返回 `{ customerId, merchantId, displayName, locale, timezone, consent }`；`consent` 形状与 `/api/v1/me/consents` 相同；不包含任何 Agent 记忆。该接口必须携带客户主体且与路径 `customerId` 一致。

#### 购物车、订单与促销（T-08）

- 购物车响应：`{ customerId, merchantId, items, itemCount, totalQuantity, subtotalMinor, discountMinor, totalMinor, currency, promotion }`。`items` 按创建时间、ID 稳定排序，每项为 `{ id, variantId, productId, productTitle, variantTitle, sku, attributes, imageUrl, unitPriceMinor, currency, quantity, lineTotalMinor, available, availableQty }`；`imageUrl` 只由数据库媒体 key 生成为 `/media/<key>`；`available` 表示商品和规格均为 ACTIVE 且 `availableQty >= quantity`；`availableQty` 是当前库存。空购物车 `items=[]`、各项金额为 0、`currency` 为商家币种、`promotion=null`。
- 购物车读取与变更：`GET /api/v1/cart`；`POST /api/v1/cart/items` body `{ variantId, quantity }`；`PATCH /api/v1/cart/items/{itemId}` body `{ quantity }`；`DELETE /api/v1/cart/items/{itemId}`。写操作成功返回完整购物车（200），客户端提交的价格字段被忽略。加购校验当前商品/规格可售、币种和库存，不占库存；同一客户 + 规格再次加购时数量累加。修改数量为相同值时不产生变更事件；条目必须属于当前客户，否则返回 `404 NOT_FOUND`。`quantity <= 0` 返回 `400 VALIDATION_FAILED`；不可售或库存不足返回 `409 CONFLICT`；其他商家的商品按不存在返回 `404`。
- 促销：只有 `kind=PROMOTION`、`status=ACTIVE` 且处于有效期 `[startsAt, endsAt)` 的促销参与；只应用一个购物车级最佳促销，规则、舍入和平手选择（折扣最大，其次 `endsAt` 更早，再次 UUID 字符串升序）见 [`domain-model.md`](domain-model.md) 2.3。`promotion` 为 `{ promotionId, name, type, discountMinor }` 或 `null`；`totalMinor = subtotalMinor - discountMinor`，折扣不超过小计。
- 结账交接：`POST /api/v1/cart/checkout-handoff` 返回 `{ "checkoutUrl": "${FRONTEND_BASE_URL}/checkout" }`（拼接前去掉基础 URL 末尾的 `/`）；只返回 URL，不创建订单、不扣库存、不写事件、不发起支付或预留。前端 `/checkout` 路由负责演示确认页。
- 订单创建：`POST /api/v1/orders` 无请求体，必须带 `Idempotency-Key`（1–200 字符）。新订单返回 `201 Created`；同一客户使用相同键重试返回原订单（`200 OK`），不重复扣库存或写事件；键已被其他客户使用返回 `409 IDEMPOTENCY_CONFLICT`；缺少/空键返回 `400 VALIDATION_FAILED`；购物车为空返回 `409 CONFLICT`。订单重新校验购物车、可售性、当前价格、库存和促销，在事务中按规格 ID 固定顺序调用库存行锁原子扣减，生成 `orders.items` JSONB 不可变快照，状态为 `CONFIRMED`，并清空当前客户购物车。任一失败（库存不足、不可售、存储失败等）整体回滚。
- 订单快照在数据库中的明细结构保持数据库模型约定的 `productId`、`variantId`、`sku`、`productTitle`、`variantTitle`、`imageKey`、`unitPriceMinor`、`quantity`、`lineTotalMinor`、`currency`；API 响应中的明细使用 `{ productId, variantId, sku, productTitle, variantTitle, imageUrl, unitPriceMinor, quantity, lineTotalMinor, currency }`，其中 `imageUrl` 由快照的 `imageKey` 生成（无图为 `null`）。
- 订单响应：`{ id, customerId, merchantId, status, items, subtotalMinor, discountMinor, totalMinor, currency, createdAt, confirmedAt }`。`GET /api/v1/orders` 返回 `{ items, nextCursor }`，仅包含当前客户订单，按 `createdAt` 降序、ID 降序稳定分页；`GET /api/v1/orders/{orderId}` 仅返回当前客户订单，否则 `404 NOT_FOUND`。首版不提供取消、退款、支付或履约。
- 内部对应接口：`/internal/v1/customers/{customerId}/cart`、`.../cart/items`、`.../cart/checkout-handoff`、`GET/POST /internal/v1/customers/{customerId}/orders` 与 `GET /internal/v1/orders/{orderId}`；都需要服务令牌和匹配的 customer 主体。公开与内部订单创建都要求 `Idempotency-Key`。
- 购物车条目写接口目前不单独持久化 `Idempotency-Key`；调用方/AI 工具层需要自行对加购、修改、删除做重放保护。订单创建和后续审批变更在后端强制校验幂等键。

### 2.2 商家侧

商家侧读取接口都按当前商家主体隔离。商品、价格、库存、促销和活动**没有绕过审批的直接写接口**。

| 方法与路径 | 用途与要点 |
|---|---|
| `GET /api/v1/merchant/analytics/overview` | 必填时间范围参数 `from`、`to`（ISO 8601 UTC，逻辑范围 `[from,to)`，`from<to`）；销售额、订单数、销量及实时快照指标由后端确定性计算，返回指标定义 |
| `GET /api/v1/merchant/analytics/products` | 必填 `from`、`to`；范围内商品表现（销量、销售额），返回指标定义；无交易时 `items=[]` |
| `GET /api/v1/merchant/catalog/products` | 商家商品与规格列表（包括非可售状态） |
| `GET /api/v1/merchant/catalog/products/{productId}` | 商品管理详情 |
| `GET /api/v1/merchant/inventory` | 规格库存与安全库存 |
| `GET /api/v1/merchant/promotions` | 促销列表与规则；支持 `limit`、`cursor`，返回 `{items,nextCursor}` |
| `GET /api/v1/merchant/campaigns` | 营销活动列表；支持 `limit`、`cursor`，返回 `{items,nextCursor}` |
| `GET /api/v1/merchant/policies` | 当前商家政策数组 `[{type,title,body}]`；首版只读 |
| `GET /api/v1/merchant/changes` | 待审批变更列表；支持 `status`（`PENDING`/`APPLIED`/`REJECTED`/`EXPIRED`）、`limit`、`cursor`；返回 `{items,nextCursor}` |
| `POST /api/v1/merchant/changes` | 人工发起变更建议；body 含 `changeType`、`targetType`、可选 `targetId`、`proposedPayload`、`rationale`、可选 `baseVersion`；必须带 `Idempotency-Key`；只创建 `PENDING` |
| `GET /api/v1/merchant/changes/{changeId}` | 变更详情、状态与审计摘要；待审批时返回目标当前快照与服务端计算的最小 diff，供 console 展示 |
| `POST /api/v1/merchant/changes/{changeId}/approve` | 人工批准并应用；可选 body：`{ "note" }`（最长 1000）；必须带 `Idempotency-Key`；不接受内部服务令牌 |
| `POST /api/v1/merchant/changes/{changeId}/reject` | 人工拒绝；可选 body：`{ "note" }`（最长 1000）；必须带 `Idempotency-Key`；不接受内部服务令牌 |

`changeType` 是服务端 allowlist，只支持 `PRODUCT_UPDATE`、`VARIANT_PRICE_UPDATE`、`INVENTORY_ADJUST`、`PROMOTION_UPSERT`、`CAMPAIGN_UPSERT`；五类 payload schema、目标/基础版本要求和审批语义见本节下方“商家经营分析、变更与审批（T-09）”。

#### 商品与库存读取（T-06）

- `GET /api/v1/merchant/catalog/products` 参数 `q`、`category`、`status`（`DRAFT`/`ACTIVE`/`ARCHIVED`）、`limit`、`cursor`；返回 `{ items, nextCursor }`，每项为 `{ id, merchantId, title, category, description, attributes, images, status, version, createdAt, updatedAt, variants }`，包含非 `ACTIVE` 商品；`variants` 包含该商品全部规格（含 `INACTIVE`），按 SKU 升序，每项为 `{ id, sku, title, attributes, priceMinor, currency, availableQty, safetyStock, status, version }`。
- `GET /api/v1/merchant/catalog/products/{productId}` 返回同上的单个商品对象，按当前商家主体隔离。
- `GET /api/v1/merchant/inventory` 参数 `limit`、`cursor`；返回 `{ items, nextCursor }`，按 SKU 升序；每项为 `{ variantId, productId, productTitle, sku, variantTitle, attributes, priceMinor, currency, availableQty, safetyStock, status, version }`。
- 商品目录按 UUID 降序、库存列表按 SKU 升序稳定分页；非法 `limit`/`cursor`/`status` 返回 `400 VALIDATION_FAILED`。

#### 商家经营分析、变更与审批（T-09）

- **经营概览**：`GET /api/v1/merchant/analytics/overview?from=...&to=...` 返回 `{merchantId,from,to,timezone,currency,metrics,definitions}`。`metrics` 固定包含：
  - `gmvMinor`：`[from,to)` 内 `orders.status=CONFIRMED` 的 `total_minor` 合计；按 `orders.created_at` UTC 归属；
  - `orderCount`：同范围、同状态订单数；
  - `unitsSold`：上述订单 `items` 快照中 `quantity` 合计；
  - `lowStockVariantCount`：当前 `available_qty <= safety_stock` 的规格数；
  - `pendingChangeCount`：当前 `status=PENDING` 的变更数；
  - `activePromotionCount` / `activeCampaignCount`：当前 `status=ACTIVE` 且处于有效期内的促销/活动数。
  - 销售三项按时间范围过滤；低库存、待审批、活跃促销/活动是请求时刻的实时快照，不受 `from`/`to` 影响。`definitions` 每项为 `{key,label,unit,description}`，必须随响应返回；无订单时销售指标返回 0，不报错也不编造数据。`from`、`to` 缺失、非法或 `from>=to` 返回 `400 VALIDATION_FAILED`。
- **商品表现**：`GET /api/v1/merchant/analytics/products?from=...&to=...` 返回 `{merchantId,from,to,timezone,currency,items,definitions}`；`items` 每项为 `{productId,productTitle,unitsSold,salesMinor,currency}`，只包含范围内有 `CONFIRMED` 订单明细的商品，按 `salesMinor` 降序、`unitsSold` 降序、`productId` 升序稳定排序；标题取订单快照，`salesMinor` 为明细 `lineTotalMinor` 合计。无交易时 `items=[]`，仍返回两项指标定义。
- **促销/活动/政策读取**：`GET /api/v1/merchant/promotions` 与 `/campaigns` 返回 `{items,nextCursor}`，`items` 每项为 `{id,merchantId,kind,name,status,startsAt,endsAt,rule,content,version,createdAt,updatedAt}`，按 `createdAt` 降序、ID 降序；`limit` 默认 20、最大 100，游标失败返回 `400 VALIDATION_FAILED`。`GET /api/v1/merchant/policies` 返回政策数组 `[{type,title,body}]`。
- **内部读取**：`GET /internal/v1/merchants/{merchantId}/analytics/overview|products`、`/promotions`、`/campaigns`、`/policies`、`/context` 需要 `X-Internal-Token` 和与路径一致的 merchant 主体，响应结构与公开版本一致。`context` 返回 `{merchantId,name,timezone,currency,policies}`。`GET /internal/v1/store-policies` 需要令牌与 customer 主体，返回该客户所属商家的政策数组。
- **变更创建**：公开 `POST /api/v1/merchant/changes` 记录 `requested_by_type=HUMAN`；内部 `POST /internal/v1/merchants/{merchantId}/changes` 记录 `AGENT`，两者都只创建 `PENDING`，`requested_by_id` 当前都写当前 merchant ID（尚无会话 ID 绑定）。请求体为 `{changeType,targetType,targetId?,proposedPayload,rationale,baseVersion?}`，`rationale` 非空；必须带 `Idempotency-Key`（1–200 字符）。同商家相同键重试返回原变更详情（`200 OK`，不新建），同键被其他商家使用返回 `409 IDEMPOTENCY_CONFLICT`，缺少/空键返回 `400 VALIDATION_FAILED`；新变更返回 `201 Created`。`expires_at` 默认是创建时刻加 48 小时。
- **目标类型与版本**：

  | changeType | targetType | 目标与版本要求 |
  |---|---|---|
  | `PRODUCT_UPDATE` | `PRODUCT` | 必须提供 `targetId` 与正整数 `baseVersion`；创建时校验目标属于当前商家且当前版本等于 `baseVersion` |
  | `VARIANT_PRICE_UPDATE`、`INVENTORY_ADJUST` | `PRODUCT_VARIANT` | 必须提供 `targetId` 与正整数 `baseVersion`；创建时校验规格属于当前商家且当前版本等于 `baseVersion` |
  | `PROMOTION_UPSERT`、`CAMPAIGN_UPSERT`（新建） | `MARKETING_ITEM` | `targetId` 与 `baseVersion` 必须省略或为 null |
  | `PROMOTION_UPSERT`、`CAMPAIGN_UPSERT`（更新） | `MARKETING_ITEM` | 必须提供 `targetId` 与正整数 `baseVersion`；创建时校验营销项属于当前商家、`kind` 与 `changeType` 匹配且当前版本等于 `baseVersion` |

  任何 `targetId`/`baseVersion`/目标类型不匹配、目标不存在或版本过期返回相应 `400`/`404`/`409 STALE_TARGET_VERSION`。创建后到批准前目标被其他变更修改，批准会再次校验并返回 `409 STALE_TARGET_VERSION`，整笔事务回滚且变更保持 `PENDING`。
- **严格 payload schema**（未知字段、缺失必填字段、类型错误或越界值均返回 `400 VALIDATION_FAILED`）：
  - `PRODUCT_UPDATE`：允许 `title`（非空字符串）、`description`（字符串）、`category`（非空字符串）、`attributes`（JSON 对象）、`status`（`DRAFT`/`ACTIVE`/`ARCHIVED`），至少提供一个字段；
  - `VARIANT_PRICE_UPDATE`：必须同时提供 `priceMinor`（≥0 整数，最小货币单位）与 `currency`（三位大写币种代码）；币种必须与商家币种一致；
  - `INVENTORY_ADJUST`：允许 `availableQty`、`safetyStock`（均 ≥0 整数），至少提供一个；表示绝对值而非增量；
  - `PROMOTION_UPSERT`：`name`（非空字符串）、`status`（`DRAFT`/`ACTIVE`/`ENDED`/`CANCELLED`）、`content`（JSON 对象）、`rule`（必填、必须通过 T-08 促销规则严格校验）、可选 `startsAt`/`endsAt`（ISO 8601 UTC 时间，二者同时提供时 `endsAt > startsAt`）；
  - `CAMPAIGN_UPSERT`：`name`、`status`、`content` 同上；`rule` 可省略/null，若提供必须是空对象 `{}`；同样支持可选 `startsAt`/`endsAt`。
- **列表与详情**：列表每项摘要包含 `{id,merchantId,changeType,targetType,targetId,rationale,status,requestedByType,requestedById,idempotencyKey,baseVersion,decidedBy,decidedAt,appliedAt,decisionNote,expiresAt,createdAt,updatedAt}`，按 `createdAt` 降序、ID 降序稳定分页。详情在摘要基础上增加 `proposedPayload`、`currentTarget`、`diff`；仅 `PENDING` 时返回目标当前快照与最小 diff，终态 `currentTarget=null`、`diff=[]`。`diff` 每项为 `{field,currentValue,proposedValue}`，字段名与 payload 字段一致；新建营销项时 `currentTarget=null`，列出将被写入的非空字段。内部列表/详情与公开结构一致，并受路径 merchant 主体约束。
- **审批权限与范围**：批准/拒绝只存在于公开路径，只接受当前 merchant 人工主体；带非空 `X-Internal-Token` 头的公开批准/拒绝请求返回 `403 FORBIDDEN`。不存在内部批准/拒绝端点（访问返回 404）。客户主体调用返回 `403 FORBIDDEN`，缺失主体返回 `401 UNAUTHENTICATED`，其他商家访问变更返回 `404 NOT_FOUND`。内部变更列表/详情同样只允许路径 merchant 主体读取。
- **审批与拒绝语义**：
  - 批准必须处于 `PENDING`、未过期，且当前目标版本仍等于记录的 `baseVersion`；调用 T-06/T-08 应用服务在同一事务内更新目标并递增版本，将变更置为 `APPLIED`，记录 `decided_by`（人工 merchant ID）、`decided_at`、`applied_at` 和 `decision_note`（`note` 去空白，最长 1000）。
  - 拒绝将变更置为 `REJECTED`，记录 `decided_by`、`decided_at`、`decision_note`，`applied_at=null`；不修改目标、不写事件。
  - 批准/拒绝都必须带 `Idempotency-Key`（1–200）。当前决定幂等采用“行锁 + 状态”语义：对已 `APPLIED` 的变更再次批准、对已 `REJECTED` 的变更再次拒绝，均返回 `200 OK` 与当前详情，不重复应用、不递增版本、不重复写事件；相反决定（批准已拒绝、拒绝已批准）或对已 `EXPIRED` 变更的决定返回 `409 CONFLICT`。决定接口的 Idempotency-Key 只要求合法，不另行持久化为决定幂等表。
  - `expires_at` 到期后首次尝试批准/拒绝会把状态持久化为 `EXPIRED` 并返回 `409 CONFLICT`；之后任何决定同样返回 `409`。过期判定发生在决定请求时（惰性），当前没有后台过期扫描任务；列表/详情可能仍显示尚未被决定尝试触发的 `PENDING`，但批准/拒绝绝不会应用已过期变更。
  - 并发批准同一变更由变更行锁串行化，最多一次实际应用；不同变更并发修改同一目标时，目标应用服务的目的行锁和版本校验保证最多一个成功，其余返回 `409 STALE_TARGET_VERSION` 并保持 `PENDING`。并发失败不写事件。
- **审批事件**：批准成功且目标实际变化时，与状态/目标更新在同一事务写 outbox：`price.changed`（价格或币种实际变化时）、`inventory.level.changed`（`availableQty`/`safetyStock` 实际变化时，`reason=INVENTORY_ADJUST`）、`promotion.activated`（`PROMOTION_UPSERT` 应用后 `status=ACTIVE` 时）。商品更新和活动 upsert 当前不写事件；拒绝、过期、版本冲突和重复批准不写事件。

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

所有实际事件必须通过 T-14 `validate_sse_event` 校验数据 schema（`ui` 事件复用 `validate_ui_block`），整条序列通过 `validate_sse_sequence` 校验固定结尾；未知事件、额外字段或缺失终态会被拒绝。拒绝码和接入细节见 [`safety.md`](safety.md) 第 2.4、2.5 节。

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
| `shopping_plan` | 分步骤的成套清单，商品与合计由后端补全 | 按场景和预算配齐（前端已支持，见下方说明） |
| `order_summary` | 订单快照与状态 | 订单查询/客服 |
| `checkout_handoff` | 已由服务端生成的 `checkoutUrl` 与购物车摘要 | 结账交接 |
| `store_policy` | 政策类型、标题、原文 | 店铺政策问答 |
| `cart_snapshot` | 完整购物车快照 | 对话历史中的购物车状态 |
| `change_preview` | 待审批变更、目标差异、状态 | 商家变更建议 |
| `analytics_summary` | 时间范围、指标定义、数据 | 商家经营概览 |
| `inventory_summary` | 规格、库存、安全库存、状态 | 商家库存概览 |

展示块 payload 字段（前端基线，T-10/T-13 按此实现；类型定义见 `frontend/packages/web-shared/src/types/agent.ts` 的 `BlockPayloads`）：

| blockType | payload |
|---|---|
| `product_cards` | `{ items: ProductCard[] }`；`ProductCard` 为 `{ productId, variantId, title, variantTitle, imageUrl, priceMinor, currency, available, reason? }` |
| `product_comparison` | `{ items: ProductCard[], attributes: [{ label, values }] }`；`values` 与 `items` 按下标对应，缺失为 `null`，前端显示“未提供” |
| `shopping_plan` | `{ title, intro?, steps: [{ label, detail?, item: ProductCard }], totalMinor, budgetMinor?, currency }`；`totalMinor` 由服务端计算，前端不求和 |
| `order_summary` | `{ order }`，与 `GET /orders` 的单条订单一致 |
| `checkout_handoff` | `{ checkoutUrl, cart }`；前端只跳转同源地址 |
| `store_policy` | `{ type, title, body }` |
| `cart_snapshot` | `{ cart }`，与 `GET /cart` 一致 |
| `change_preview` | `{ change }`，与 `GET /merchant/changes/{id}` 一致 |
| `analytics_summary` | `{ from, to, currency, metrics, definitions }`，与 `GET /merchant/analytics/overview` 同名字段一致 |
| `inventory_summary` | `{ items }`，条目与 `GET /merchant/inventory` 一致 |

payload 缺少必需字段时，前端用说明文字代替该块，其余内容照常显示。

只允许模型通过服务端提供的展示工具引用已读取到的后端实体 ID；块中的名称、价格、库存、URL 等展示字段必须由服务端用最新事实补全，不能直接采用模型自行填写的内容。

> `shopping_plan` 目前只有前端实现。AI 服务的 `ALLOWED_UI_BLOCK_TYPES`（`guardrails/display.py`）和 [`safety.md`](safety.md) 的白名单尚未包含它，T-10 实现导购展示工具时需要一并加入，否则会被 `validate_ui_block` 拒绝。

展示 block 在发送前必须通过 T-14 `validate_ui_block`（blockType 白名单、可选 payload schema、URL 白名单和额外字段拒绝）；服务端补全后还要用 `require_grounded_values` 校验金额、库存等关键事实，并用 `validate_display_url` 校验最终 URL。

### 3.2 主动动作与记忆

| 方法与路径 | 用途与要点 |
|---|---|
| `GET /agent/v1/proactive-actions` | 默认只返回当前主体 `DELIVERED` 且未过期的动作；返回 `items`、`nextCursor`；卡片包含 `id`、`triggerType`、`title`、`body`、`payload`、`deepLink`、`expiresAt` |
| `POST /agent/v1/proactive-actions/{actionId}/ack` | 标记已读；幂等 |
| `POST /agent/v1/proactive-actions/{actionId}/dismiss` | 标记忽略；幂等；不再在默认列表出现 |
| `GET /agent/v1/memories` | 返回当前主体的可见记忆事实与来源摘要、过期时间；`{ items, nextCursor }`，条目为 `{ id, factKey, value, confidence, sourceSummary, expiresAt, createdAt }` |
| `DELETE /agent/v1/memories/{factId}` | 删除/失效一条记忆；幂等；不得影响其他主体 |

主动动作是站内消息，不负责远端推送。商家和消费者使用同一个端点，返回内容由当前主体和会话角色限定。被策略门抑制的动作不会出现在列表中，但会保留在 AI 服务用于审计。

主动动作在生成前和送达前都必须调用 T-14 `ProactivePolicy.evaluate`；策略默认值、可配置参数和稳定拒绝原因见 [`safety.md`](safety.md) 第 3 节。客户侧主动触达必须有明确同意；商家侧站内运营提醒不套用客户营销同意，但仍须检查商家通知开关、退订、频控、静默时段、去重、动作过期和事实新鲜度。

### 3.3 健康检查

- `GET /healthz`：进程存活，不访问外部依赖；返回 `200` 与 `{"status":"ok"}`。
- `GET /readyz`：数据库可用，必要时校验关键依赖；可用时返回 `200` 与 `{"status":"ready"}`，暂不可用时返回 `503` 的 `application/problem+json`，`code` 为 `SERVICE_UNAVAILABLE`。

## 4. AI 服务 → Spring Boot 内部工具接口

所有接口位于 Spring Boot 的 `/internal/v1`，必须携带 `X-Internal-Token`。工具型接口还必须携带由 AI 服务从会话绑定转发的对应主体上下文；service-only 接口（如兴趣查询）只接受服务令牌，不能由模型工具或浏览器调用。接口复用应用服务，不做第二套业务规则。

| 方法与路径 | 用途 |
|---|---|
| `GET /internal/v1/customers/{customerId}/context` | 客户资料、locale/timezone、同意状态摘要；必须携带 customer 主体且与路径 `customerId` 一致；不返回 Agent 记忆 |
| `GET /internal/v1/merchants/{merchantId}/context` | 商家资料、时区/币种、店铺政策列表；需要令牌和与路径一致的 merchant 主体；返回 `{merchantId,name,timezone,currency,policies}` |
| `GET /internal/v1/behavior/interests` | service-only（只要求服务令牌、不需要主体头）；查询对某规格近期有浏览/加购行为的客户 ID 与时间；参数 `variantId`、`since`（必填 ISO 8601 时间）、`limit`、`cursor`；结果按规格所属商家过滤，返回 `{ items: [{ customerId, lastOccurredAt }], nextCursor }`，不暴露联系方式；仅供主动引擎内部使用，不得注册为模型工具 |
| `GET /internal/v1/store-policies` | 当前 customer 所属商家的政策数组；需要令牌和 customer 主体 |
| `GET /internal/v1/catalog/products` | 搜索/列可售商品，参数与消费者公开查询对应；需要 customer 主体 |
| `GET /internal/v1/catalog/products/{productId}` | 商品、规格、价格与可售库存，响应与消费者详情一致；需要 customer 主体 |
| `GET /internal/v1/customers/{customerId}/cart` | 当前购物车；需要 customer 主体且与路径 `customerId` 一致 |
| `POST /internal/v1/customers/{customerId}/cart/items` | 加购并返回完整购物车；需要 matched customer；AI 工具应自行对写调用做幂等保护 |
| `PATCH /internal/v1/customers/{customerId}/cart/items/{itemId}` | 修改数量并返回完整购物车；需要 matched customer |
| `DELETE /internal/v1/customers/{customerId}/cart/items/{itemId}` | 删除条目并返回完整购物车；需要 matched customer |
| `POST /internal/v1/customers/{customerId}/cart/checkout-handoff` | 获取结账交接 URL，不创建支付；需要 matched customer |
| `GET /internal/v1/customers/{customerId}/orders` | 订单列表（仅该客户，分页）；需要 matched customer |
| `POST /internal/v1/customers/{customerId}/orders` | 从该客户购物车创建并确认订单；需要 matched customer 与 `Idempotency-Key` |
| `GET /internal/v1/orders/{orderId}` | 订单详情（仅当前客户自己的订单）；需要 current customer 主体 |
| `GET /internal/v1/merchants/{merchantId}/analytics/overview` | 经营概览与指标定义；必填 `from`、`to`；需要 matched merchant 主体 |
| `GET /internal/v1/merchants/{merchantId}/analytics/products` | 商品表现；必填 `from`、`to`；需要 matched merchant 主体 |
| `GET /internal/v1/merchants/{merchantId}/catalog/products` | 商家商品管理读取（含非可售）；需要 merchant 主体且与路径 merchantId 一致 |
| `GET /internal/v1/merchants/{merchantId}/catalog/products/{productId}` | 商家商品管理详情（含全部规格与库存）；需要 merchant 主体且与路径 merchantId 一致 |
| `GET /internal/v1/merchants/{merchantId}/inventory` | 库存读取；需要 merchant 主体且与路径 merchantId 一致 |
| `GET /internal/v1/merchants/{merchantId}/promotions` | 促销读取；支持 `limit`、`cursor`；返回 `{items,nextCursor}` |
| `GET /internal/v1/merchants/{merchantId}/campaigns` | 活动读取；支持 `limit`、`cursor`；返回 `{items,nextCursor}` |
| `GET /internal/v1/merchants/{merchantId}/policies` | 商家政策数组；需要 matched merchant 主体 |
| `POST /internal/v1/merchants/{merchantId}/changes` | Agent 创建待审批变更（`requested_by_type=AGENT`）；只创建 `PENDING`，必须带 `Idempotency-Key`，不能批准 |
| `GET /internal/v1/merchants/{merchantId}/changes` | 变更列表；支持 `status`、`limit`、`cursor`；失败返回结构化错误 |
| `GET /internal/v1/merchants/{merchantId}/changes/{changeId}` | 变更详情（待审批时含当前快照与最小 diff） |

不存在 Agent 可直接调用的批准/拒绝、直接改库存、直接改价格或直接改商品接口。批准/拒绝对应的公开端点只接受人工 console 的身份上下文，且带非空内部服务令牌的请求会被 `403 FORBIDDEN` 拒绝。T-06/T-08/T-09 已实现的内部目录、库存、购物车、订单与商家读取端点复用公开响应结构；除 `X-Internal-Token` 外，仍需按上表绑定对应主体（`behavior/interests` 等 service-only 接口除外）。

工具契约的初始清单：

- 导购：`search_products`、`get_product`、`get_customer_context`、`get_cart`、`add_to_cart`、`update_cart_item`、`remove_cart_item`、`request_checkout_handoff`、`list_orders`、`get_order`、`get_store_policy`。
- 导购展示：`present_product_cards`、`present_product_comparison`、`present_order_summary`、`present_checkout_handoff`、`present_store_policy`。
- 商家：`get_analytics_overview`、`get_product_performance`、`list_products`、`get_product`、`list_inventory`、`list_promotions`、`list_campaigns`、`get_staged_changes`、`get_staged_change`、`create_staged_change`、`get_store_policies`。
- 商家展示：`present_change_preview`、`present_analytics_summary`、`present_inventory_summary`。

工具入参不得包含可自由指定的 `customerId`/`merchantId` 作为主体切换开关；客户端在工具执行层从会话绑定注入主体。写工具必须支持幂等。任何工具失败都返回结构化错误，模型不得把失败包装成成功。

工具执行前必须使用 T-14 `ToolAuthorizer` 校验代码注册表白名单并递归拒绝参数中的主体选择字段；工具参数和输出分别通过 `validate_tool_arguments`/`validate_tool_output`，模型输出通过 `validate_structured_output`；形成展示块前通过 `validate_ui_block`；日志使用 T-14 脱敏组件且不记录原始 prompt/工具参数。批准/拒绝与直接写商家数据的工具永不注册，详见 [`safety.md`](safety.md)。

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

- 当前购物车没有独立 `cartId`；`cart.updated` 以 `customerId` + `merchantId` 定位，消费方通过内部购物车接口重新读取条目和金额。首版 `reason` 为 `ITEM_ADDED`、`ITEM_QUANTITY_UPDATED`、`ITEM_REMOVED` 或 `ORDER_PLACED`；订单清空购物车时也写一条 `ORDER_PLACED` 的空购物车摘要。
- 库存事件不必为每次数量变化发送；至少要在可用量跨越 0 或安全库存阈值的状态变化时发送。当前实现中，订单扣减只在跨越 0 或安全库存阈值时写（`reason=ORDER_DEDUCTION`）；审批的 `INVENTORY_ADJUST` 只要 `availableQty` 或 `safetyStock` 实际变化就写（`reason=INVENTORY_ADJUST`）；订单幂等重放和重复批准不重复写事件。
- `price.changed` 只在批准 `VARIANT_PRICE_UPDATE` 且价格或币种实际变化时写入；`promotion.activated` 只在批准 `PROMOTION_UPSERT` 且结果为 `ACTIVE` 时写入。`PRODUCT_UPDATE`、`CAMPAIGN_UPSERT`、拒绝、过期、版本冲突和重复决定均不写事件。审批成功时事件与目标、版本、变更状态在同一事务提交或回滚。
- 事件产生时写入 outbox 与业务变更在同一个事务中；不要先业务写入再尽最大努力发 HTTP。
- 事件中不得放入完整购物车、联系方式、完整提示词或密钥；只放消费所需的最小字段。
- `behavior/interests` 是跨客户查询，只允许后端内部服务令牌调用，不能被实现为 Agent 工具，也不得返回联系方式；查询结果仍要按商家归属过滤。

### 5.3 outbox 状态机

`events` 表中的 `status` 状态机为 `PENDING → PUBLISHED | FAILED`（可将超过最大重试次数的记录标记为 `FAILED` 并告警）。发布器以 `event_id` 保证幂等，按 `available_at` 退避，允许多实例竞争；消费端也不能假设只收到一次。

T-07 发布器使用 `FOR UPDATE SKIP LOCKED` 竞争领取事件，只有 2xx 才标记 `PUBLISHED`；超时、网络错误和非 2xx 会递增 `attempts`、记录 `last_error` 并按 `available_at` 退避重试，达到最大次数后标记 `FAILED`。轮询间隔、批量大小、最大尝试次数、退避和超时可通过 `app.outbox.*` 属性覆盖，默认值见 [`backend/README.md`](../backend/README.md)。

## 6. 版本与契约维护

- 2026-12-22 精简数据模型带来的契约调整：类目查询参数由 `categoryId` 改为 `category` 文本；`cart.updated` 移除 `cartId`；`category_viewed` 改用 `properties.category`；模型回合的 `traceId` 记录在 `messages.meta`。对应存储模型见 [`domain-model.md`](domain-model.md)。这些调整尚无已发布客户端，按基线收敛处理。
- 新增可选字段、新的 UI 块类型、新的展示/数据工具属于兼容变更；消费者必须忽略未知字段和未知 UI 块。
- 删除或重命名字段、改变字段语义、改变工具/事件载荷、收紧权限属于破坏性变更；必须升级 `/v2` 或事件 `schemaVersion`，并通知所有执行者。
- 工具和 HTTP 接口的权威机器可读描述由 Spring Boot 的 OpenAPI 与 AI 服务的 OpenAPI 生成；首版契约以本文为人工基线。契约变更需同时更新本文和任务卡中受影响的验收项。

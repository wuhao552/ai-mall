---
id: T-06
title: 商品与库存后端
workstream: backend
suggested_owner: backend-agent
owner: backend-agent
status: review
depends_on: [T-01, T-04]
integrates_with: [T-07, T-08, T-09]
---

# T-06 商品与库存后端

## 目标

实现类目、商品、规格（SKU）和库存的读取及领域服务，使消费者可以浏览和搜索商品、库存可以被可靠地查询与扣减，同时为后续订单和审批任务提供可复用的事务内应用服务。

## 范围

- JPA 实体/Repository、应用服务和 DTO，覆盖 `products`、`product_variants` 及规格上的 `available_qty`/`safety_stock`；分类使用 `products.category` 文本，不建类目表或类目树。
- 消费者读取 API：
  - `GET /api/v1/catalog/products`（`q`、`category`、`limit`、`cursor`）；
  - `GET /api/v1/catalog/products/{productId}`（规格、图片、价格、可售性和分类）；
  - `GET /api/v1/catalog/categories`（从在售商品的 `category` 文本去重；没有类目表或类目 ID）。
  只返回可售商品；列表使用稳定排序和游标分页；搜索基于 PostgreSQL，不引入外部搜索引擎。商品读取 DTO 的 `images` 由 `products.images` 的 key 生成 `/media/products/...` URL，并返回 alt/width/height，不返回任意外部 URL。
- 商家/内部读取：
  - `GET /api/v1/merchant/catalog/products`、`/api/v1/merchant/catalog/products/{productId}`、`GET /api/v1/merchant/inventory`；
  - 对应的 `/internal/v1/merchants/{merchantId}/catalog/products`、`/internal/v1/merchants/{merchantId}/inventory`，以及 `/internal/v1/catalog/products` 系列查询。
  商家读取要校验当前商家作用域，可返回非 ACTIVE 商品。
- 应用服务（不暴露 HTTP 写接口）：
  - 查询商品/规格/库存及可售性；
  - 订单确认所需的原子库存扣减；使用行锁或等价机制，返回扣减前后的可用量、安全库存与是否跨阈值；
  - 供审批执行调用的商品元数据、价格和库存调整方法，递增 `version` 并由调用方在同一事务中处理 outbox。
- 把规格价格、可售性、库存阈值等业务校验放在领域/应用层；DTO 不暴露 JPA 实体，金额使用最小货币单位整数。
- 测试：搜索与分类文本过滤、分页、不可售商品隐藏、图片 key/URL 映射、商家作用域、库存查询、非法参数；用 PostgreSQL 验证库存原子更新的并发安全。
- 同步更新 `backend/README.md` 中本模块的接口/命令说明；必要时更新 OpenAPI 描述。

## 不包含

- 直接的商品、价格、库存写 HTTP 接口（T-09 只通过审批执行）。
- 购物车/订单创建及促销计算（T-08）。
- 商品推荐的 LLM 逻辑、主动规则（AI 服务）。
- 商家后台页面。

## 交付物

- `catalog`、`inventory` 包的实体、Repository、应用服务、控制器和 DTO。
- 库存并发/扣减服务及测试。
- 商品搜索和只读 API、OpenAPI 描述。
- 更新后的模块 README。

## 验收标准

- [x] 消费者可以按关键词/分类文本分页查询，并得到规格、图片、价格、库存可售性；不可售商品不出现在消费者结果中；游标翻页不重复、不漏项。
- [x] 商家读取只能看到自己的数据；缺少/混用主体上下文时被拒绝。
- [x] 库存服务在并发扣减下不出现负库存或超卖；扣减应用服务可被 T-08 在同一事务中调用。
- [x] 商品/规格/库存的更新应用方法支持版本检查并递增版本；没有绕过审批的 HTTP 直写接口。
- [x] 相关测试通过（包括真实 PostgreSQL 的并发/约束测试），命令写入 README。
- [x] 金额、时间和状态字段符合 [`docs/domain-model.md`](../../docs/domain-model.md)，没有暴露内部实体或敏感配置。

## 依赖与协作

- 开工依赖 T-01、T-04。
- 上游数据模型：T-04；下游消费者：T-08（购物车、订单）、T-09（审批应用）、T-10/T-13（工具读取）。
- 库存事件（`inventory.level.changed`）由实际触发业务变更的事务通过 T-07 的 outbox 助手写入；本任务返回必要的前后值，不自行发明第二套事件发布。
- 价格/库存变更的事件由 T-09 的审批事务负责写入。

## 参考

- [`docs/domain-model.md`](../../docs/domain-model.md) 第 2 节
- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 2、4、5 节
- 参考项目 `docs/backends.md` 中商品、选项、库存的结构说明（只读参考）

---
id: T-08
title: 购物车、订单与促销
workstream: backend
suggested_owner: backend-agent
owner: backend-agent
status: review
depends_on: [T-01, T-04, T-06, T-07]
integrates_with: [T-09]
---

# T-08 购物车、订单与促销

## 目标

实现从加购、价格与优惠计算、结账交接，到订单确认和库存扣减的完整交易闭环。所有金额与库存以服务端计算为准。

## 范围

- 购物车 API（消费者及内部工具接口）：读取当前购物车、添加条目、修改数量、删除条目；当前购物车由 `cart_items` 表示，没有 `carts` 头表或独立 `cartId`；同一客户 + 规格唯一；加购只校验、不占库存。
- 购物车金额由服务端按当前规格价格和有效促销重新计算；客户端不能提交价格。
- 促销引擎：
  - 促销和活动统一存储于 `marketing_items`（用 `kind` 区分）；本任务实现规则校验与读取，商家写接口通过 T-09 的审批链路提供。
  - 初始仅支持购物车级单一最佳促销；定义并文档化两种规则：
    - `PERCENT_OFF`：`percentOff`（1–100）、可选 `minSubtotalMinor`、`maxDiscountMinor`；
    - `FIXED_AMOUNT_OFF`：`amountOffMinor`、可选 `minSubtotalMinor`。
  - 仅当促销状态为 ACTIVE 且在有效期内时参与；同一购物车选择折扣最大者，平手按结束时间更早、再按 ID；优惠不超过小计；
  - 将规则结构与选择规则更新到 [`docs/domain-model.md`](../../docs/domain-model.md)，防止 T-09/T-13 凭猜测生成规则。
  - 提供可由 T-09 调用的促销规则校验方法。
- 结账交接：`POST /api/v1/cart/checkout-handoff` 返回基于 `FRONTEND_BASE_URL` 的结账页 URL；不创建订单、不扣款、不预留库存。
- 订单 API：
  - `POST /api/v1/orders`（消费者与内部工具对应入口）：要求 `Idempotency-Key`；重新校验购物车、可售性、价格与促销；在事务中通过 T-06 的库存应用服务原子扣减库存；生成不可变订单快照并写入 `orders.items` JSONB；将订单创建为演示性 `CONFIRMED`；清空当前客户的 `cart_items`；
  - `GET /api/v1/orders`、`GET /api/v1/orders/{orderId}`，仅返回当前客户订单；
  - 首版不实现取消、退款、支付或履约。
- 在订单事务内通过 T-07 outbox 助手写入：
  - `cart.updated`（购物车每次实际变更时；以 `customerId` + `merchantId` 定位，包含最小购物车摘要和原因，不携带 `cartId`）；
  - `order.placed`；
  - 库存扣减后达到 0/安全库存阈值时写入 `inventory.level.changed`（含前后值、`reason`）。
- 并发与幂等测试：
  - 两个并发的最后一件库存订单只有一个成功；
  - 相同幂等键重试返回同一个订单，不重复扣库存；
  - 存储失败时订单、库存、购物车变更和 outbox 一起回滚。
- 更新模块 README/OpenAPI，并记录促销规则和测试命令。

## 不包含

- 真实支付、地址、物流、履约、取消/退款。
- 商家的促销/活动管理写接口（T-09 的审批执行处理）。
- AI 导购对话、主动触发逻辑（AI 服务）。
- 跨商家拆单；首版为单商家部署。

## 交付物

- `cart`、`order`、`promotion` 包的实体、服务、控制器和 DTO。
- 促销规则 schema/校验、订单幂等和原子库存流程。
- PostgreSQL 集成测试（含并发/回滚）和更新后的文档。

## 验收标准

- [x] 加购、改数量、删除和购物车金额计算正确；客户端传入的价格被忽略。
- [x] 结账交接只返回 URL，不创建订单、不扣库存、不发起支付。
- [x] 订单金额使用服务端价格和促销结果；订单明细以标题/规格/单价快照写入 `orders.items`；订单确认后库存原子扣减且购物车条目清空。
- [x] 并发购买最后一件商品不会超卖；幂等键重试不重复下单/扣库存；失败路径整体回滚。
- [x] `cart.updated`、`order.placed`、达到阈值的 `inventory.level.changed` 与业务写入在同一事务进入 outbox；`reason` 和最小载荷符合事件契约。
- [x] 促销规则与选择逻辑已写入文档，T-09 可直接复用校验。
- [x] 相关 PostgreSQL 测试和构建通过，README 给出实际命令。

## 依赖与协作

- 开工依赖 T-01、T-04、T-06、T-07。
- 与 T-06：使用其库存原子扣减和商品/规格读取服务，不复制库存字段写入逻辑。
- 与 T-07：使用 outbox 助手；事件消费者是 T-12，但本任务只负责可靠写入 outbox。
- 与 T-09：提供促销校验/读取能力，供变更审批使用；不实现商家促销管理接口。
- 与 T-10：通过内部工具接口被导购 Agent 调用；结账工具必须永远不扣款。

## 参考

- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 2–5 节
- [`docs/domain-model.md`](../../docs/domain-model.md) 第 2 节
- [`docs/architecture.md`](../../docs/architecture.md) 第 4 节
- 参考项目 `docs/safety.md` 中“结账只交接、不扣款”的原则（只读参考）

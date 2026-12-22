---
id: T-09
title: 商家运营与变更审批
workstream: backend
suggested_owner: backend-agent
owner: backend-agent
status: review
depends_on: [T-01, T-04, T-06, T-08]
integrates_with: [T-07, T-13]
---

# T-09 商家运营与变更审批

## 目标

实现商家经营读取接口和“Agent/人工提出变更 → 人工审批 → 事务内应用与审批决定记录”的完整链路，确保没有任何绕过人工审批的商家写路径。

## 范围

- 商家读取接口：
  - `GET /api/v1/merchant/analytics/overview`、`/analytics/products`（时间范围过滤，返回指标定义）；
  - `GET /api/v1/merchant/promotions`、`/campaigns`、`/policies`；
  - `GET /internal/v1/merchants/{merchantId}/context`；
  - 内部对应分析、促销、活动、政策和上下文接口。
  - 商品目录/库存的商家与内部读取由 T-06 提供，不在本任务重复实现。
- 指标由后端确定性计算，至少包括：GMV（`CONFIRMED` 订单的 `total_minor` 汇总，范围 `[from, to)`、UTC）、订单数、销量、低库存规格数（`available_qty <= safety_stock`）、待处理变更数、活跃促销/活动数；商品表现包含销量和销售额。必须清晰返回时间范围与指标定义。
- 变更类型 allowlist 与严格 payload schema（由服务端验证）：
  - `PRODUCT_UPDATE`：商品标题/描述/分类/属性/状态等；
  - `VARIANT_PRICE_UPDATE`：规格价格与币种；
  - `INVENTORY_ADJUST`：`availableQty` 和/或 `safetyStock` 的绝对值；
  - `PROMOTION_UPSERT`：新建或更新促销，使用 T-08 的规则校验，写入 `marketing_items`（`kind=PROMOTION`）；
  - `CAMPAIGN_UPSERT`：新建或更新营销活动，写入 `marketing_items`（`kind=CAMPAIGN`）。
  - 新建促销/活动的 `targetId` 可为空；已有目标的变更记录其当前 `version` 到 `base_version`。
- staged change API：
  - 公开：`GET/POST /api/v1/merchant/changes`、`GET /api/v1/merchant/changes/{id}`、`POST .../{id}/approve|reject`；
  - 内部：`POST/GET /internal/v1/merchants/{merchantId}/changes`、`GET .../{id}`；
  - 内部来源创建时记录 `requested_by_type=AGENT`，公开来源为 `HUMAN`；二者都只能是 `PENDING`。
  - 批准/拒绝必须要求人工 merchant 主体；对带内部服务令牌的批准/拒绝请求返回拒绝。Agent 工具清单和内部 API 没有批准/拒绝端点。
  - `Idempotency-Key` 必填；批准/拒绝的重复提交语义、过期（`expires_at`）、重复决策和错误码需明确并测试。
- 审批执行：
  - 校验状态为 `PENDING`、未过期、当前目标 `version` 等于 `base_version`；
  - 在同一事务内校验并应用变更（调用 T-06/T-08 的应用服务）、递增目标版本、将变更置为 `APPLIED`/`REJECTED`，并在 `staged_changes` 记录 `decided_by`、`decided_at`、`applied_at`、`decision_note`；
  - 变更详情为待审批项返回当前目标快照与服务端计算的最小 diff，供 console 展示；审批决定摘要来自 `staged_changes` 的 `decided_by`/`decided_at`/`applied_at`/`decision_note`；
  - 在适用时通过 T-07 的共享事件助手写入 `events`（`price.changed`、`inventory.level.changed`、`promotion.activated`）；事件与审批应用在同一事务。
- 测试：指标计算、规则校验、新建与更新、版本冲突/过期/重复决策、幂等、内部/人工来源、审批决定字段、无批准端点、权限错误、并发审批。
- 更新 OpenAPI/README，并将变更类型 schema 与批准语义同步到契约文档。

## 不包含

- 商家 Agent 的提示词、工具调用、商家主动提醒（T-13）。
- 前端 console 的审批界面（T-16）。
- 直接编辑商品/价格/库存/促销的普通 CRUD 接口。
- 多商家权限、审批角色分层、支付。

## 交付物

- `merchant`、`approval` 模块的分析服务、变更服务、执行器、控制器和 DTO。
- 变更类型 schema、版本/幂等/审计逻辑和测试。
- 更新后的文档与 OpenAPI。

## 验收标准

- [x] 经营概览和商品表现的时间范围、订单状态和指标定义明确，结果由数据库数据确定性计算；无交易时返回零值而不是报错/编造。
- [x] Agent 只能创建 `PENDING` 变更；公开/内部查询均按商家主体隔离；不存在批准/拒绝内部接口，带内部令牌访问公开批准接口被拒绝。
- [x] 人工批准成功后目标数据、版本、变更状态、审批决定字段和适用事件在同一事务中生效；目标版本过期、变更已过期/已决定或冲突时返回稳定错误，不应用变更。
- [x] 创建/批准/拒绝的幂等行为符合契约；重复请求不产生第二个副作用；并发审批最多一个成功。
- [x] 至少覆盖五类变更的 payload 校验与执行成功/失败路径；`created` 的新促销/活动可以正确应用。
- [x] 相关 PostgreSQL 测试和构建通过；README 与契约文档已更新。

## 依赖与协作

- 开工依赖 T-01、T-04、T-06、T-08。
- 与 T-06/T-08：通过应用服务读取/更新商品、库存和促销，使用它们返回的版本与阈值信息。
- 与 T-07：使用共享事件助手写入 `price.changed`、`inventory.level.changed`、`promotion.activated`。
- 与 T-13：提供商家工具所需的读取和变更 API；T-13 只创建变更，绝不能调用批准接口。
- 与 T-16：提供审批列表/详情/diff 和决策 API。

## 参考

- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 2、4、5 节
- [`docs/domain-model.md`](../../docs/domain-model.md) 第 2 节
- [`docs/architecture.md`](../../docs/architecture.md) 第 4.3 节
- 参考项目 `merchant-agent/core/merchant_agent/changes.py`、`docs/safety.md` 的审批/来源校验思想（只读参考，不照搬实现）

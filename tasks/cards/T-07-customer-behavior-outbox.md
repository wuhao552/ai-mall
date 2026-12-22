---
id: T-07
title: 客户、行为事件与 outbox
workstream: backend
suggested_owner: backend-agent
owner: backend-agent
status: review
depends_on: [T-01, T-04]
integrates_with: [T-06, T-08, T-09, T-12]
---

# T-07 客户、行为事件与 outbox

## 目标

实现客户资料、主动触达同意、行为事件采集和可靠的 outbox 事件投递，为主动引擎提供事件来源，也为其他后端模块提供统一的事件发布机制。

## 范围

- 客户模块：`/api/v1/me`（按当前主体返回资料，支持客户/商家 demo 主体）、`GET/PUT /api/v1/me/consents`；`customers.proactive_opt_in` 默认未同意，当前只持久化 `proactive_outreach` + `in_app` 一项同意；更新与事件写入在同一事务。
- 内部客户上下文：`/internal/v1/customers/{customerId}/context`，返回最小必要的客户资料、locale/timezone 和同意摘要，不返回 Agent 记忆。
- 行为事件：`POST /api/v1/events`，校验白名单 `eventType` 和属性；business key `eventId` 幂等；写入 `events`，一条记录同时承担事件事实与 outbox 状态，并与业务写入在同一事务中提交。
- 内部兴趣查询：`GET /internal/v1/behavior/interests?variantId=&since=&limit=&cursor=`，返回近期浏览/加购该规格的客户 ID 和最近时间，仅供主动引擎内部使用；必须按规格归属的商家过滤，不返回联系方式，不注册为模型工具。
- 共享 outbox：
  - 事务内写入助手/事件信封构造器（写入 `events` 表），供 T-06/T-08/T-09 使用；
  - 定时发布器，通过 `FOR UPDATE SKIP LOCKED` 等机制竞争领取；
  - 使用 `AI_SERVICE_BASE_URL` 和 `INTERNAL_AGENT_TOKEN` 向 `${AI_SERVICE_BASE_URL}/internal/v1/events` 投递，使用 `X-Internal-Token`；
  - 超时、有限重试、`available_at` 退避、`attempts`、`last_error` 和可观测的失败状态；2xx 才标记成功。
- 在 local profile 下补全 demo 主体存在性与角色校验（客户 ID 必须存在于 `customers`，商家 ID 必须存在于 `merchants`）；非 local profile 继续拒绝 demo 头。
- 测试：事件幂等、非法事件、同意默认值与更新、outbox 事务一致性、用本地 stub HTTP server 验证重试与请求头、兴趣查询作用域、demo 主体校验。
- 更新 `backend/README.md` 中事件/环境变量说明；如有必要更新契约文档。

## 不包含

- 主动触发规则、模型生成、AI 事件消费逻辑（T-12）。
- 外部通知渠道（邮件、短信、IM）。
- 客户注册/登录、订单、购物车业务。
- 其它模块的具体事件载荷（由 T-08/T-09 定义并调用 outbox 助手）。

## 交付物

- `customer`、`behavior` 模块、相关接口和测试。
- `common` 中共享 outbox 写入/发布器、事件信封和客户端。
- 更新后的模块 README。

## 验收标准

- [x] `/api/v1/events` 对相同 `eventId` 只保存一次；非法事件类型/属性返回校验错误；成功事件只落一条 `events` 记录，并由 outbox 发布器在同一事件行上推进状态。
- [x] `customers.proactive_opt_in` 默认未同意；只有当前客户能修改自己的同意；更新后对应的 `customer.consent.updated` 事件写入 `events` 并可由发布器处理。
- [x] outbox 发布器在 stub 服务返回 5xx/超时时不丢事件并按退避重试，成功时携带正确令牌；不会因重试生成新的 `eventId`。
- [x] 兴趣查询只返回指定规格对应商家的近期客户 ID；不暴露联系方式；接口权限不包含模型工具入口。
- [x] 本地 demo 主体存在性/角色校验生效；非 local profile 不接受 demo 头。
- [x] 相关测试通过（包含 PostgreSQL 约束/事务测试和 stub 集成测试），命令已写入 README。
- [x] 没有把 T-12 的触发规则写进本模块，也没有直接调用 LLM。

## 依赖与协作

- 开工依赖 T-01、T-04。
- 提供给 T-08/T-09：outbox 助手和发布器；提供给 T-10/T-13：当前主体/客户上下文；提供给 T-12：事件入口、兴趣查询和事件源。
- 与 T-12 对齐事件信封和 `202` 接受语义；与 T-06 对齐 demo 主体校验入口。
- `AI_SERVICE_BASE_URL`、`INTERNAL_AGENT_TOKEN` 的变量名要与 `.env.example` 一致。

## 参考

- [`docs/api-and-events.md`](../../docs/api-and-events.md) 第 1、4、5 节
- [`docs/domain-model.md`](../../docs/domain-model.md) 第 2、3 节
- [`docs/conventions.md`](../../docs/conventions.md) 第 6、8 节
- 参考项目 `docs/safety.md` 中的外部数据隔离原则（只读参考）
